// kite-away: windows that are open and on no screen (docs/WEBAPPS-SHARED.md:
// a web app shared with Brave goes on in the background as its own window).
//
// Away is not minimised: a minimised window has a button in the taskbar, a
// picture in Task view and a turn in Alt+Tab. One that is away is taken off its
// output, out of the set of windows and out of the scene graph, dialogs with
// it. Everything that lists the windows of a screen, Wayfire's plug-ins and
// ours, then has nothing to leave out; it cannot be drawn, clicked or focused;
// and screens can come, go, turn and lock without it. Wayfire's list for
// taskbars leaves out windows without a screen since patch 39.
//
//   expect  the next new window with an app id is away before anybody hears of
//           it: at view_pre_map its own listener is set, which runs first when
//           it is mapped, before the plug-ins that place, animate and list it.
//   put     away; the focus goes where it goes when a window is minimised.
//   bring   back where it was, on the desktop in front, focused.
//   keep    the app's own window is put away when somebody closes it (Wayfire's
//           patch 39 asks before it tells the program). A page's pop-outs have
//           the same app id: own_t in kite-away-rules.hpp tells them apart.
//   close   really closes.
//
// A window is away or it is not. While it is, its program may ask for the full
// screen, another size or the focus: that is noted (Wayfire's patch 39), and
// for the focus whoever watches is told that it asks. Should anybody else put it on a screen, it is
// back, mark and all: on_screen.
//
// The state is the compositor's: the shell may end and start again. When the
// plug-in is taken out of the list, every window comes back.
//
// Battery: nothing runs; it acts on requests and on the windows' own events.
#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/output-layout.hpp>
#include <wayfire/output.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/common/move-drag-interface.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/ipc/ipc-helpers.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#include <wayfire/scene-operations.hpp>
#include <wayfire/scene.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/toplevel.hpp>
#include <wayfire/unstable/wlr-view-events.hpp>
#include <wayfire/util.hpp>
#include <wayfire/util/log.hpp>
#include <wayfire/view-helpers.hpp>
#include <wayfire/window-manager.hpp>
#include <wayfire/workarea.hpp>
#include <wayfire/workspace-set.hpp>

#include <algorithm>
#include <functional>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <vector>

#include "kite-away-mark.hpp"
#include "kite-away-rules.hpp"
#include "kite-menus.hpp"
#include "kite-rest.hpp"
#include "kite-screens-rules.hpp"

namespace kite
{
namespace away
{
using screens::rect_t;

static rect_t rect(const wf::geometry_t& g)
{
    return {g.x, g.y, g.width, g.height};
}

/** Hears when a part of a window (a subsurface) is shown or goes. Brave asks for
 *  a site's permissions in one, over the page; it is no pop-up of the protocol. */
class parts_t
{
    struct part_t
    {
        wf::wl_listener_wrapper on_map, on_unmap, on_gone;
    };

    std::vector<std::unique_ptr<part_t>> parts;
    wf::wl_listener_wrapper on_new, on_window_gone;
    std::function<void()> changed;

    void watch(wlr_subsurface *sub)
    {
        parts.erase(std::remove_if(parts.begin(), parts.end(), [] (auto& p) { return !p->on_gone.is_connected(); }), parts.end());
        parts.push_back(std::make_unique<part_t>());
        auto *part = parts.back().get();
        part->on_map.set_callback([this] (void*) { changed(); });
        part->on_unmap.set_callback([this] (void*) { changed(); });
        part->on_gone.set_callback([part] (void*)
        {
            part->on_map.disconnect();
            part->on_unmap.disconnect();
            part->on_gone.disconnect();
        });
        part->on_map.connect(&sub->surface->events.map);
        part->on_unmap.connect(&sub->surface->events.unmap);
        part->on_gone.connect(&sub->surface->events.destroy);
    }

  public:
    void start(wlr_surface *surface, std::function<void()> changed)
    {
        this->changed = std::move(changed);
        wlr_subsurface *sub;
        wl_list_for_each(sub, &surface->current.subsurfaces_below, current.link)
        {
            watch(sub);
        }

        wl_list_for_each(sub, &surface->current.subsurfaces_above, current.link)
        {
            watch(sub);
        }

        on_new.set_callback([this] (void *data) { watch(static_cast<wlr_subsurface*>(data)); });
        on_new.connect(&surface->events.new_subsurface);
        on_window_gone.set_callback([this] (void*)
        {
            on_new.disconnect();
            on_window_gone.disconnect();
        });
        on_window_gone.connect(&surface->events.destroy);
    }

    /** Is there one over WINDOW that takes a click? (A video's does not.) */
    static bool asking(wlr_surface *window)
    {
        std::pair<wlr_surface*, bool> found{window, false};
        wlr_surface_for_each_surface(window, [] (wlr_surface *one, int, int, void *data)
        {
            auto& [window, asks] = *static_cast<std::pair<wlr_surface*, bool>*>(data);
            asks = asks || ((one != window) && pixman_region32_not_empty(&one->input_region));
        }, &found);
        return found.second;
    }
};

/** On a window that is away (MARK): since when, and how it stood. */
struct away_t : public wf::custom_data_t
{
    int64_t since = 0;
    bool placed   = false; // it had a place on a screen
    bool expected = false; // it has never been on a screen
    bool asks     = false; // for somebody to look at it
    bool floating = false; // of its own: neither maximised nor full screen
    screens::spot_t spot;
    rect_t workarea;
    wf::signal::connection_t<wf::view_unmapped_signal> on_unmapped;
    parts_t parts;
};

/** On a window that is about to be mapped and was expected. */
struct coming_t : public wf::custom_data_t
{
    wf::signal::connection_t<wf::view_mapped_signal> on_mapped;
};

class kite_away : public wf::plugin_interface_t
{
    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> ipc;
    wf::shared_data::ref_ptr_t<wf::move_drag::core_drag_t> drag_helper;
    std::set<wf::ipc::client_interface_t*> watchers;
    rests_t rests;
    bool able = false;
    expected_t expected;
    std::set<std::string> kept;   // app ids
    own_t own;                    // whose window is the app's own
    uint32_t really_closing = 0;  // the id of the window "close" is asking
    std::vector<uint32_t> to_put; // closed a moment ago: put away on the next idle
    std::vector<uint32_t> to_fit; // put on a screen by somebody else a moment ago
    std::set<uint32_t> new_here;  // dialogs mapped in this very moment
    wf::wl_idle_call idle_put, idle_new, idle_tell, idle_lost, idle_fit;

    // ------------------------------------------------------- the windows --

    static away_t *data_of(wayfire_view view)
    {
        return view->get_data<away_t>(MARK).get();
    }

    static wayfire_toplevel_view find(const nlohmann::json& id)
    {
        const auto number = id.get<uint64_t>();
        return number > UINT32_MAX ? nullptr : wf::toplevel_cast(wf::ipc::find_view_by_id((uint32_t)number));
    }

    static bool there(uint32_t id)
    {
        auto view = wf::ipc::find_view_by_id(id);
        return view && view->is_mapped();
    }

    /** VIEW with its dialogs, off its screen and out of the scene graph. */
    static void take_off(wayfire_toplevel_view view)
    {
        const auto wset = view->get_wset();
        wf::emit_view_pre_moved_to_wset_pre(view, wset, nullptr);
        if (wset)
        {
            wset->remove_view(view);
        }

        view->set_output(nullptr); // while it is in the scene still: that hears that the keyboard has to go elsewhere
        wf::scene::remove_child(view->get_root_node());
        wf::emit_view_moved_to_wset(view, wset, nullptr);
    }

    /** VIEW stays MARKed until it is brought back or gone. */
    void mark(wayfire_toplevel_view view, std::unique_ptr<away_t> data)
    {
        data->since = wf::get_current_time();
        data->on_unmapped = [this] (wf::view_unmapped_signal *ev) { gone(ev->view); };
        view->connect(&data->on_unmapped);
        if (auto surface = view->get_wlr_surface())
        {
            data->parts.start(surface, [this] { tell_if_new(); });
        }

        view->store_data(std::move(data), MARK);
        tell();
    }

    /** A window that was away has been unmapped: should it ever be shown
     *  again, it is a new window like any other. */
    void gone(wayfire_view view)
    {
        view->set_output(wf::get_core().seat->get_active_output());
        const auto id = view->get_id();
        idle_gone.push_back(id);
        idle_tell.run_once([this] { tell_now(); });
    }

    std::vector<uint32_t> idle_gone; // (a listener cannot take itself away)

    void put(wayfire_toplevel_view view)
    {
        view = wf::find_topmost_parent(view);
        if (!view || !view->is_mapped() || view->has_data(MARK))
        {
            return;
        }

        for (auto& one : view->enumerate_views())
        {
            if (drag_helper->view == one)
            {
                drag_helper->handle_input_released();
            }
        }

        auto data = std::make_unique<away_t>();
        if (auto *output = view->get_output(); output && view->get_wset())
        {
            going_signal ev;
            ev.view = view;
            wf::get_core().emit(&ev);
            data->placed   = true;
            data->floating = !view->pending_fullscreen() && !view->pending_tiled_edges();
            data->spot   = screens::spot_of(rect(view->get_pending_geometry()),
                output->wset()->get_current_workspace().x, output->get_screen_size().width);
            data->workarea = rect(output->workarea->get_workarea());
        }

        close_menus(view);
        // Marked first: who hears of the move can see what it is.
        mark(view, std::move(data));
        take_off(view);
        LOGI("kite-away: ", view, " is away");
    }

    /** False: there is no screen at all. */
    bool bring(wayfire_toplevel_view view)
    {
        view = wf::find_topmost_parent(view);
        auto& core = wf::get_core();
        if (!view->has_data(MARK) && view->get_output())
        {
            core.default_wm->focus_raise_view(view, true);
            return true;
        }

        auto *output = core.seat->get_active_output();
        if (!output && !core.output_layout->get_outputs().empty())
        {
            output = core.output_layout->get_outputs().front();
        }

        if (!output)
        {
            return false;
        }

        auto was = view->release_data<away_t>(MARK);
        if (was)
        {
            was->on_unmapped.disconnect();
        } else
        {
            was = std::make_unique<away_t>(); // (nobody put it there; it is on no screen all the same)
        }

        view->set_minimized(false);
        wf::start_move_view_to_wset(view, output->wset());
        place(view, *was);
        wf::emit_view_moved_to_wset(view, nullptr, output->wset());
        back_signal ev;
        ev.view  = view;
        ev.first = !was->placed;
        core.emit(&ev);
        core.default_wm->focus_raise_view(view, false);
        LOGI("kite-away: ", view, " is back");
        tell();
        return true;
    }

    /** VIEW, on its screen already, where it was on its desktop, on the one in
     *  front now; its dialogs where they were over it. */
    static void place(wayfire_toplevel_view view, const away_t& was)
    {
        auto *output  = view->get_output();
        const auto ws = output->wset()->get_current_workspace();
        std::vector<std::pair<wayfire_toplevel_view, wf::geometry_t>> dialogs;
        for (auto& one : view->enumerate_views())
        {
            if (one != view)
            {
                dialogs.push_back({one, one->get_pending_geometry()});
            }
        }

        const auto before = view->get_pending_geometry();
        const auto wa     = rect(output->workarea->get_workarea());
        if (view->pending_fullscreen())
        {
            wf::get_core().default_wm->fullscreen_request(view, output, true, ws);
        } else if (view->pending_tiled_edges())
        {
            wf::get_core().default_wm->tile_request(view, view->pending_tiled_edges(), ws);
        } else
        {
            rect_t at = rect(before); // (it may have become another size while it was away)
            const int width = output->get_screen_size().width;
            const auto from = was.placed ? was.workarea : wa;
            const bool left = was.placed && !was.floating; // the full screen, while it was away
            if (was.placed)
            {
                // (A browser that nobody sees does not draw, and so did not take the size it was given back.)
                const auto windowed = wf::get_core().default_wm->get_last_windowed_geometry(view);
                at = left ? screens::spot_of(rect(windowed.value_or(before)), 0, width).at :
                    rect_t{was.spot.at.x, was.spot.at.y, at.width, at.height};
            }

            if (!was.placed || left || !(from == wa))
            {
                if (!was.placed)
                {
                    at.x = wa.x + (wa.width - at.width) / 2;
                    at.y = wa.y + (wa.height - at.height) / 2;
                }

                const auto& margins = view->toplevel()->pending().margins;
                const auto smallest = view->toplevel()->get_min_size();
                at = screens::fit(at, from, wa, std::max(1, smallest.width) + margins.left + margins.right,
                    std::max(1, smallest.height) + margins.top + margins.bottom);
            }

            if ((at.width == before.width) && (at.height == before.height))
            {
                view->move(at.x, at.y);
            } else
            {
                view->set_geometry({at.x, at.y, at.width, at.height});
            }
        }

        const auto now = view->get_pending_geometry();
        for (auto& [dialog, g] : dialogs)
        {
            if (dialog->pending_fullscreen())
            {
                wf::get_core().default_wm->fullscreen_request(dialog, output, true, ws); // noted while it was away
                continue;
            }

            dialog->move(g.x + now.x - before.x, g.y + now.y - before.y);
        }
    }

    // ------------------------------------------------- a new one, expected --

    wf::signal::connection_t<wf::view_pre_map_signal> on_pre_map = [this] (wf::view_pre_map_signal *ev)
    {
        auto view = wf::toplevel_cast(ev->view);
        if (!view || view->parent || expected.empty() || !expected.take(view->get_app_id(), wf::get_current_time()))
        {
            return;
        }

        own.is(view->get_app_id(), view->get_id()); // whatever pop-outs are left of the last one
        auto data = std::make_unique<coming_t>();
        data->on_mapped = [this] (wf::view_mapped_signal *ev)
        {
            // The first to hear of it: from here on it is on no screen, so
            // those after this one place, animate and focus nothing.
            auto view = wf::toplevel_cast(ev->view);
            auto data = std::make_unique<away_t>();
            data->expected = true;
            mark(view, std::move(data));
            take_off(view);
            LOGI("kite-away: ", view, " came, and is away");
        };
        view->connect(&data->on_mapped);
        view->store_data(std::move(data));
    };

    wf::signal::connection_t<wf::view_mapped_signal> on_mapped = [this] (wf::view_mapped_signal *ev)
    {
        ev->view->erase_data<coming_t>();
        auto view = wf::toplevel_cast(ev->view);
        if (view && !view->parent && (view->role == wf::VIEW_ROLE_TOPLEVEL))
        {
            own.comes(view->get_app_id(), view->get_id(), there);
        }

        if (view && view->parent && is_away(view))
        {
            tell(); // it asks something
            new_here.insert(view->get_id()); // Wayfire asks for the focus for it next
            idle_new.run_once([this] { new_here.clear(); });
        } else if (!view && !ev->view->get_output())
        {
            tell_if_new(); // a pop-up of one that is away
        }
    };

    wf::signal::connection_t<wf::view_unmapped_signal> on_unmapped = [this] (wf::view_unmapped_signal *ev)
    {
        auto view = wf::toplevel_cast(ev->view);
        if (view && view->parent && is_away(view))
        {
            tell(); // and does not any more
        } else if (!view)
        {
            tell_if_new(); // (whose pop-up it was cannot be asked any more)
        }

        own.ends(ev->view->get_id());
    };

    // ------------------------------------------------- what others ask for --

    /** The program of VIEW wants somebody to look at it. */
    void wants(wayfire_toplevel_view view)
    {
        auto *data = data_of(wf::find_topmost_parent(view));
        if (data && !data->asks && asks_for_somebody(data->expected, wf::get_current_time() - data->since))
        {
            data->asks = true;
            tell();
        }
    }

    /** Somebody else has put it on a screen: then it is back. */
    wf::signal::connection_t<wf::view_set_output_signal> on_screen = [this] (wf::view_set_output_signal *ev)
    {
        if (!ev->view->get_output() || !ev->view->has_data(MARK) || !ev->view->is_mapped())
        {
            return;
        }

        ev->view->erase_data(MARK);
        LOGI("kite-away: ", ev->view, " has been brought by somebody else");
        tell();
        to_fit.push_back(ev->view->get_id());
        idle_fit.run_once([this] { fit(); }); // (it is only on its way there now)
    };

    /** Full screen and maximised windows fill the screen they have come to,
     *  which need not be as large as the one they were on. */
    void fit()
    {
        for (auto id : std::exchange(to_fit, {}))
        {
            auto view = wf::toplevel_cast(wf::ipc::find_view_by_id(id));
            if (!view || !view->is_mapped() || !view->get_output())
            {
                continue;
            }

            if (view->pending_fullscreen())
            {
                wf::get_core().default_wm->fullscreen_request(view, view->get_output(), true);
            } else if (view->pending_tiled_edges())
            {
                wf::get_core().default_wm->tile_request(view, view->pending_tiled_edges());
            }
        }
    }

    /** A dialog of a window that is away is none any more: a window by itself
     *  now, and away as that one is. */
    wf::signal::connection_t<wf::view_parent_changed_signal> on_parent = [this] (auto)
    {
        idle_lost.run_once([this] { find_lost(); });
    };

    void find_lost()
    {
        for (auto& any : wf::get_core().get_all_views())
        {
            auto view = wf::toplevel_cast(any);
            if (view && lost(view))
            {
                mark(view, std::make_unique<away_t>());
            }
        }
    }

    static bool lost(wayfire_toplevel_view view)
    {
        return view->is_mapped() && !view->parent && !view->get_output() && !view->has_data(MARK) &&
               (view->role == wf::VIEW_ROLE_TOPLEVEL);
    }

    wf::signal::connection_t<wf::view_focus_request_signal> on_focus = [this] (wf::view_focus_request_signal *ev)
    {
        auto view = wf::toplevel_cast(ev->view);
        if (ev->carried_out || !view || !is_away(view))
        {
            return;
        }

        // Never by itself: it would stand over somebody's work. Who watches
        // hears of it, and "bring" is the one way back.
        ev->carried_out = true;
        if (!new_here.count(view->get_id()))
        {
            wants(view);
        }
    };

    /** Its program wants somebody to look. */
    wf::signal::connection_t<attention_signal> on_attention = [this] (attention_signal *ev)
    {
        if (auto view = wf::toplevel_cast(ev->view))
        {
            wants(view);
        }
    };

    wf::signal::connection_t<close_request_signal> on_close = [this] (close_request_signal *ev)
    {
        auto view = wf::toplevel_cast(ev->view);
        if (!view || !view->is_mapped() || ev->carried_out || (view->get_id() == really_closing))
        {
            return;
        }

        const auto what = closing(view->parent != nullptr,
            kept.count(view->get_app_id()) && own.owns(view->get_app_id(), view->get_id()), view->has_data(MARK));
        ev->carried_out = (what != close_t::CLOSE);
        if (what == close_t::PUT_AWAY)
        {
            // Not from here: it is its own title bar that is being clicked.
            to_put.push_back(view->get_id());
            idle_put.run_once([this] ()
            {
                for (auto id : std::exchange(to_put, {}))
                {
                    if (auto view = wf::toplevel_cast(wf::ipc::find_view_by_id(id)))
                    {
                        put(view);
                    }
                }
            });
        }
    };

    // --------------------------------------------------------------- IPC --

    nlohmann::json state() const
    {
        auto out = nlohmann::json::object();
        out["away"] = nlohmann::json::array();
        for (auto& view : wf::get_core().get_all_views())
        {
            if (view->is_mapped() && view->has_data(MARK))
            {
                pid_t pid = -1;
                if (auto client = view->get_client())
                {
                    wl_client_get_credentials(client, &pid, nullptr, nullptr);
                }

                auto dialogs = wf::toplevel_cast(view)->children;
                const bool asks = data_of(view)->asks ||
                    std::any_of(dialogs.begin(), dialogs.end(), [] (auto& d) { return d->is_mapped(); });
                const bool popup = !popups_of(wf::toplevel_cast(view), false).empty() ||
                    (view->get_wlr_surface() && parts_t::asking(view->get_wlr_surface()));
                out["away"].push_back({{"id", view->get_id()}, {"app_id", view->get_app_id()},
                    {"title", view->get_title()}, {"pid", pid}, {"asks", asks},
                    {"popup", popup},
                    {"own", own.owns(view->get_app_id(), view->get_id())}});
            }
        }

        out["keep"] = kept;
        out["own"]  = nlohmann::json::object();
        for (auto& app_id : kept)
        {
            if (auto id = own.of(app_id))
            {
                out["own"][app_id] = id;
            }
        }

        return out;
    }

    /** To whoever watches, once for all that happens now. */
    void tell()
    {
        idle_tell.run_once([this] { tell_now(); });
    }

    /** The same, if anything is different then. */
    wf::wl_idle_call idle_compare;
    nlohmann::json told;
    void tell_if_new()
    {
        if (!watchers.empty())
        {
            idle_compare.run_once([this] ()
            {
                if (state() != told)
                {
                    tell_now();
                }
            });
        }
    }

    void tell_now()
    {
        for (auto id : std::exchange(idle_gone, {}))
        {
            if (auto view = wf::ipc::find_view_by_id(id); view && !view->is_mapped())
            {
                view->erase_data(MARK);
            }
        }

        told = state();
        auto event = told;
        event["event"] = "kite-away/changed";
        for (auto client : watchers)
        {
            client->send_json(event);
        }
    }

    wf::ipc::method_callback on_expect = [this] (nlohmann::json data)
    {
        WFJSON_EXPECT_FIELD(data, "app_id", string);
        WFJSON_OPTIONAL_FIELD(data, "seconds", number);
        expected.add(data["app_id"], data.value("seconds", 20.0), wf::get_current_time());
        return wf::ipc::json_ok();
    };

    wf::ipc::method_callback on_put = [this] (nlohmann::json data)
    {
        WFJSON_EXPECT_FIELD(data, "view_id", number_unsigned);
        auto view = find(data["view_id"]);
        if (!view || !view->is_mapped())
        {
            return wf::ipc::json_error("no such window");
        }

        put(view);
        return wf::ipc::json_ok();
    };

    wf::ipc::method_callback on_bring = [this] (nlohmann::json data)
    {
        WFJSON_EXPECT_FIELD(data, "view_id", number_unsigned);
        auto view = find(data["view_id"]);
        if (!view || !view->is_mapped())
        {
            return wf::ipc::json_error("no such window");
        }

        if (!bring(view))
        {
            return wf::ipc::json_error("no screen");
        }

        return view->get_output() ? wf::ipc::json_ok() : wf::ipc::json_error("it cannot be brought");
    };

    wf::ipc::method_callback on_keep = [this] (nlohmann::json data)
    {
        WFJSON_EXPECT_FIELD(data, "on", boolean);
        WFJSON_OPTIONAL_FIELD(data, "app_id", string);
        WFJSON_OPTIONAL_FIELD(data, "view_id", number_unsigned);
        std::string app_id = data.value("app_id", "");
        if (data.contains("view_id"))
        {
            auto view = find(data["view_id"]);
            if (!view || !view->is_mapped() || view->parent || (!app_id.empty() && (view->get_app_id() != app_id)))
            {
                return wf::ipc::json_error("no such window");
            }

            app_id = view->get_app_id();
            own.is(app_id, view->get_id());
        }

        if (app_id.empty())
        {
            return wf::ipc::json_error("whose window?");
        }

        if (data["on"].get<bool>() ? kept.insert(app_id).second : (kept.erase(app_id) > 0))
        {
            tell();
        }

        return wf::ipc::json_ok();
    };

    wf::ipc::method_callback on_really_close = [this] (nlohmann::json data)
    {
        WFJSON_EXPECT_FIELD(data, "view_id", number_unsigned);
        auto view = find(data["view_id"]);
        if (!view || !view->is_mapped())
        {
            return wf::ipc::json_error("no such window");
        }

        really_closing = view->get_id();
        view->close();
        really_closing = 0;
        return wf::ipc::json_ok();
    };

    wf::ipc::method_callback on_list = [this] (nlohmann::json) { return state(); };

    wf::ipc::method_callback_full on_watch = [this] (nlohmann::json, wf::ipc::client_interface_t *client)
    {
        if (watchers.empty())
        {
            told = state();
        }

        watchers.insert(client);
        return wf::ipc::json_ok();
    };

    wf::signal::connection_t<wf::ipc::client_disconnected_signal> on_client_gone =
        [this] (wf::ipc::client_disconnected_signal *ev) { watchers.erase(ev->client); };

  public:
    void init() override
    {
        auto& core = wf::get_core();
        rests.init();
        able = core.has_data(CORE_KNOWS);
        if (!able)
        {
            LOGI("kite-away: not before the next sign-in, this Wayfire is an older one");
            return;
        }

        core.connect(&on_pre_map);
        core.connect(&on_mapped);
        core.connect(&on_unmapped);
        core.connect(&on_screen);
        core.connect(&on_parent);
        core.connect(&on_focus);
        core.connect(&on_close);
        core.connect(&on_attention);
        std::vector<wayfire_view> all = core.get_all_views();
        std::sort(all.begin(), all.end(), [] (auto& a, auto& b) { return a->get_id() < b->get_id(); });
        for (auto& any : all)
        {
            auto view = wf::toplevel_cast(any); // the oldest of an app is its own
            if (view && view->is_mapped() && !view->parent && (view->role == wf::VIEW_ROLE_TOPLEVEL))
            {
                own.comes(view->get_app_id(), view->get_id(), there);
            }
        }

        ipc->connect(&on_client_gone);
        ipc->register_method("kite-away/expect", on_expect);
        ipc->register_method("kite-away/put", on_put);
        ipc->register_method("kite-away/bring", on_bring);
        ipc->register_method("kite-away/keep", on_keep);
        ipc->register_method("kite-away/close", on_really_close);
        ipc->register_method("kite-away/list", on_list);
        ipc->register_method("kite-away/watch", on_watch);
    }

    void fini() override
    {
        if (!able)
        {
            rests.fini();
            return;
        }

        for (auto m : {"expect", "put", "bring", "keep", "close", "list", "watch"})
        {
            ipc->unregister_method(std::string("kite-away/") + m);
        }

        const bool running = wf::get_core().get_current_state() == wf::compositor_state_t::RUNNING;
        for (auto& view : wf::get_core().get_all_views())
        {
            view->erase_data<coming_t>();
            auto window = wf::toplevel_cast(view);
            if (window && running && view->is_mapped() && (view->has_data(MARK) || lost(window)))
            {
                bring(window);
            }

            view->erase_data(MARK);
        }

        rests.fini();
        watchers.clear();
        idle_put.disconnect();
        idle_new.disconnect();
        idle_tell.disconnect();
        idle_lost.disconnect();
        idle_fit.disconnect();
        idle_compare.disconnect();
    }
};
}
}

DECLARE_WAYFIRE_PLUGIN(kite::away::kite_away);
