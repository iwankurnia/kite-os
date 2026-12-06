// kite-edge: one-finger swipes in from the edges of the touch screen (owner,
// 2026-12-07), as in Windows 11:
//
//   up from the BOTTOM edge     Task view
//   left from the RIGHT edge    notifications and the calendar, sliding in
//                               from the right and following the finger
//   right from the LEFT edge    Back in the app in front: one XF86Back key
//                               press when the finger lifts far enough in
//                               (see "Back" below)
//
// The rules (strip, travel, angle, time) are in kite-edge-swipe.hpp, checked
// by tests/edge-swipe.cpp. Until a swipe is recognised the touch is the app's
// as always, so taps and short moves near an edge keep working. Once it is,
// the app's touch is cancelled (kite-touch-cancel.hpp, as kite-touchpad's
// long press does) and the finger's further motion is IGNOREd; Wayfire still
// gets the lift, so its own finger state and focus stay consistent.
// (Wayfire's own `edge-swipe` activators only fire for three fingers in this
// build, hence a plug-in.)
//
// The shell is told over IPC: a client that calls kite-edge/watch (the
// shell's kiteshell/gestures.py) receives
//   {"event": "edge-swipe", "edge": "bottom"|"right"|"left",
//    "phase": "begin"|"move"|"end"|"cancel", "distance": px, "speed": px/ms,
//    "x": px, "y": px}
// "begin" when it is recognised, "move" for each movement after that (the
// right and left edges: the shell slides the card, or the Back indicator,
// with the finger), "end" when the finger lifts (the shell then opens or
// closes the card by how far and how fast it went), "cancel" when a second
// finger came. X and Y are the finger's layout position. Left-edge events
// add "armed": the finger is past the commit line, "threshold": that line
// (px in from where it went down), and on "end" "commit": Back was sent.
// With nobody watching, the bottom and right edges run
// `kite-shell-action task-view` and `kite-shell-action calendar` once
// recognised; the left edge needs no shell.
//
// Back (owner, 2026-12-07, as Android's back gesture): while the finger
// swipes in from the left edge the shell shows a floating Back indicator
// that follows it (kiteshell/backbubble.py). Back is decided here, once, on
// the lift: only when the finger is still past the commit line
// (edge_swipe_t::commits(), 12 mm); moved back towards the edge first, or
// cancelled by a second finger, nothing is sent. So Back works without the
// shell too (there is then no indicator). The app never sees the touch from
// recognition on, whichever way it ends.
//
// The key goes to "the app in front" (owner, 2026-12-07): the window that
// had the keyboard on that output when the finger went down, or, when none
// had (the desktop had it), the topmost window on the current workspace
// (choose_back_target() in kite-edge-swipe.hpp). It is recorded here before
// Wayfire handles the touch-down, because the 3 mm strip usually lies over
// the desktop (a layer-shell surface that takes the keyboard when touched)
// or the wallpaper, not over a window that is not maximised: the touch-down
// itself moves the keyboard to the desktop, and a key sent to whatever has
// it then went to the desktop. So once the swipe is recognised, the app
// gets its keyboard back if the touch-down took it (the window manager's
// focus_raise_view, as a focus request does: activation and keyboard enter
// stay consistent), and on a committed lift the key goes through the seat
// (wlr_seat_keyboard_notify_key, KEY_BACK = 158, XF86Back in every evdev
// keymap) only when that app (or a dialog of it) has the keyboard: never to
// the desktop. Whichever way the swipe ends (Back, pulled back below the
// line, a second finger) the keyboard is left with the app that had it, and
// the desktop never keeps it (back_end() in kite-edge-swipe.hpp). The
// desktop's own touch is cancelled at recognition, before any lift, so it
// selects nothing either.
// Brave/Chromium, Firefox and GNOME apps go back on it; KiteOS's own apps
// with a Back button answer it too (Gdk.KEY_Back). A pointer button 8 is not
// sent as well, or apps that know both would go back twice.
//
// Not watched: Touchpad mode (kite-touchpad turns the screen into a
// touchpad), Task view (scale on that output: its own touch rules are
// kite-scale-titles'), the lock screen (a touch on the LOCK layer) and any
// touch another plug-in has taken (IGNOREd before this one sees it).
//
// Battery: no timer, no polling, nothing drawn. Per touch-down a few
// comparisons (and, in a strip, one scene lookup for the lock screen; in the
// left strip one look at the active view, and only when no window has the
// keyboard one list of the workspace's windows); per
// motion of a watched finger a few more; one small IPC message per motion
// only while a right- or left-edge swipe follows the finger. Nothing at all on a
// computer without a touch screen.
#include <memory>
#include <set>
#include <string>
#include <vector>

#include <linux/input-event-codes.h>

#include <wayfire/config/config-manager.hpp>
#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/output-layout.hpp>
#include <wayfire/output.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/ipc/ipc-helpers.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#include <wayfire/scene.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>
#include <wayfire/view-helpers.hpp>
#include <wayfire/view.hpp>
#include <wayfire/window-manager.hpp>
#include <wayfire/workspace-set.hpp>

#include "kite-edge-swipe.hpp"
#include "kite-touch-cancel.hpp"
#include "kite-touch-mark.hpp"

namespace kite
{
class edge_plugin_t : public wf::plugin_interface_t
{
    edge_swipe_t swipe;
    bool watching = false;  // the touch in progress started in a strip
    // Back's app: the app in front when the finger went down in the left
    // strip (weak: it may close during the swipe), and whether it had the
    // keyboard then (rather than being the topmost window).
    std::weak_ptr<wf::toplevel_view_interface_t> back_target;
    bool back_target_was_active = false;
    std::set<wf::ipc::client_interface_t*> watchers;
    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> ipc;

  public:
    void init() override
    {
        auto& core = wf::get_core();
        core.connect(&on_down);
        core.connect(&on_motion);
        core.connect(&on_up);
        ipc->register_method("kite-edge/watch", on_watch);
        ipc->connect(&on_client_gone);
    }

    void fini() override
    {
        on_down.disconnect();
        on_motion.disconnect();
        on_up.disconnect();
        on_client_gone.disconnect();
        if (swipe.active())
        {
            tell("cancel"); // unloaded mid-swipe: the shell puts its part away
        }

        ipc->unregister_method("kite-edge/watch");
        watchers.clear();
        swipe.reset();
        watching = false;
        back_target.reset();
    }

    bool is_unloadable() override
    {
        return true;
    }

  private:
    wf::ipc::method_callback_full on_watch = [this] (nlohmann::json, wf::ipc::client_interface_t *client)
    {
        if (client)
        {
            watchers.insert(client);
        }

        return wf::ipc::json_ok();
    };

    wf::signal::connection_t<wf::ipc::client_disconnected_signal> on_client_gone =
        [this] (wf::ipc::client_disconnected_signal *ev) { watchers.erase(ev->client); };

    static bool touchpad_mode()
    {
        auto mode = wf::get_core().config.get_option<std::string>("kite-touchpad/mode");
        return mode && (mode->get_value() == "touchpad");
    }

    /** What lies under P is the lock screen. */
    static bool on_lock_screen(wf::pointf_t p)
    {
        auto& core = wf::get_core();
        auto hit   = kite::touch::find_node_under(p);
        if (!hit || !hit->node)
        {
            return false;
        }

        auto lock = core.scene()->layers[(int)wf::scene::layer::LOCK].get();
        for (wf::scene::node_t *n = hit->node.get(); n; n = n->parent())
        {
            if (n == lock)
            {
                return true;
            }
        }

        return false;
    }

    /** The output the touch screen is mapped to (or the one under P), its
     *  box in the layout and its pixels per millimetre. Returns that output. */
    wf::output_t *set_area(wlr_touch *touch, wf::pointf_t p)
    {
        auto& layout = wf::get_core().output_layout;
        wf::output_t *out = nullptr;
        if (touch && touch->output_name)
        {
            for (auto *o : layout->get_outputs())
            {
                if (o->handle && (std::string(o->handle->name) == touch->output_name))
                {
                    out = o;
                }
            }
        }

        if (!out)
        {
            out = layout->get_output_at(p.x, p.y);
        }

        if (!out)
        {
            swipe.set_area(0, 0, 0, 0, 4.0);
            return nullptr;
        }

        const auto g = out->get_layout_geometry();
        const double phys = out->handle ? out->handle->phys_width : 0;
        swipe.set_area(g.x, g.y, g.width, g.height, kite::px_per_mm(g.width, phys));
        return out;
    }

    static back_candidate_t candidate(wayfire_toplevel_view v)
    {
        back_candidate_t c;
        c.app       = (bool)v;
        c.mapped    = v && v->is_mapped();
        c.focusable = v && v->get_keyboard_focus_surface();
        return c;
    }

    /** Records the app in front on OUT for Back. Called before Wayfire
     *  handles the touch-down, which may give the keyboard to the desktop. */
    void record_back_target(wf::output_t *out)
    {
        back_target.reset();
        back_target_was_active = false;
        if (!out)
        {
            return;
        }

        // What had the keyboard on OUT: an app's window counts; the desktop,
        // the panel, a menu or the lock screen (layer-shell) do not.
        auto active = wf::toplevel_cast(wf::get_active_view_for_output(out));
        if (active && (active->get_output() != out))
        {
            active = nullptr;
        }

        auto choice = choose_back_target(candidate(active), {});
        if (choice.found)
        {
            back_target = active->weak_from_this();
            back_target_was_active = true;
            return;
        }

        // None had: the topmost window on the output's current workspace.
        auto views = out->wset()->get_views(wf::WSET_MAPPED_ONLY | wf::WSET_EXCLUDE_MINIMIZED |
            wf::WSET_CURRENT_WORKSPACE | wf::WSET_SORT_STACKING);
        std::vector<back_candidate_t> stack;
        stack.reserve(views.size());
        for (auto& v : views)
        {
            stack.push_back(candidate(v));
        }

        choice = choose_back_target(candidate(active), stack);
        if (choice.found)
        {
            back_target = views[choice.index]->weak_from_this();
        }
    }

    static bool scale_on_at(wf::pointf_t p)
    {
        auto out = wf::get_core().output_layout->get_output_at(p.x, p.y);
        return out && out->is_plugin_active("scale");
    }

    static wf::pointf_t layout_point(wlr_touch *touch, double x, double y)
    {
        double lx = 0, ly = 0;
        wlr_cursor_absolute_to_layout_coords(wf::get_core().get_wlr_cursor(), &touch->base, x, y, &lx, &ly);
        return {lx, ly};
    }

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_down_event>> on_down =
        [this] (wf::input_event_signal<wlr_touch_down_event> *ev)
    {
        if (!ev->event || !ev->event->touch)
        {
            return;
        }

        if ((ev->mode == wf::input_event_processing_mode_t::IGNORE) || touchpad_mode())
        {
            swipe.down(ev->event->touch_id, ev->event->time_msec, -1e9, -1e9); // counts the finger
            watching = false;
            return;
        }

        const auto p   = layout_point(ev->event->touch, ev->event->x, ev->event->y);
        wf::output_t *out = set_area(ev->event->touch, p);
        const bool recognised_before = (swipe.edge() != edge_t::NONE) && !swipe.cancelled();
        watching = swipe.down(ev->event->touch_id, ev->event->time_msec, p.x, p.y);
        if (recognised_before && swipe.cancelled())
        {
            tell("cancel"); // a second finger on a recognised swipe
        }

        if (watching && (scale_on_at(p) || on_lock_screen(p)))
        {
            watching = false;
            swipe.forget(); // not this touch (the finger still counts)
        }

        if (watching && swipe.may_be(edge_t::LEFT))
        {
            // Now, before Wayfire hands the touch-down on and the keyboard
            // perhaps goes to the desktop under the strip.
            record_back_target(out);
        }
    };

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_motion_event>> on_motion =
        [this] (wf::input_event_signal<wlr_touch_motion_event> *ev)
    {
        if (!ev->event || !ev->event->touch)
        {
            return;
        }

        const int id = ev->event->touch_id;
        if (!watching && !swipe.owns(id))
        {
            return;
        }

        const auto p = layout_point(ev->event->touch, ev->event->x, ev->event->y);
        switch (swipe.motion(id, ev->event->time_msec, p.x, p.y))
        {
          case edge_swipe_t::RECOGNISED:
            ev->mode = wf::input_event_processing_mode_t::IGNORE;
            kite::touch::cancel_client_touch(id);
            recognised();
            break;

          case edge_swipe_t::SWIPING:
            // (also after a second finger cancelled it: the app's touch is gone)
            ev->mode = wf::input_event_processing_mode_t::IGNORE;
            if ((swipe.edge() != edge_t::BOTTOM) && !swipe.cancelled())
            {
                tell("move");
            }

            break;

          case edge_swipe_t::IDLE:
            watching = false; // not an edge swipe after all: the app's
            break;

          case edge_swipe_t::WATCHING:
            break;
        }
    };

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_up_event>> on_up =
        [this] (wf::input_event_signal<wlr_touch_up_event> *ev)
    {
        if (!ev->event)
        {
            return;
        }

        // The lift goes on to Wayfire either way (its finger state and focus);
        // the app's touch points are gone already after a recognised swipe.
        const int id = ev->event->touch_id;
        const bool left_cancelled = swipe.owns(id) && (swipe.edge() == edge_t::LEFT) && swipe.cancelled();
        if (swipe.up(id))
        {
            if (swipe.edge() == edge_t::LEFT)
            {
                // Back only when it commits (before telling: the shell only
                // draws); the keyboard stays with the app either way.
                back_to_app(swipe.commits());
                back_target.reset();
                tell("end");
            } else if (swipe.edge() == edge_t::RIGHT)
            {
                tell("end");
            }
        } else if (left_cancelled)
        {
            // A second finger cancelled it: no Back, and the keyboard goes
            // back to the app if a touch-down gave it to the desktop.
            back_to_app(false);
            back_target.reset();
        }

        watching = false;
    };

    void recognised()
    {
        const edge_t e = swipe.edge();
        if (e == edge_t::LEFT)
        {
            // The desktop under the strip (or a window whose edge is there)
            // took the keyboard at the touch-down: the app in front gets it
            // back now (the desktop's touch is cancelled already, so it
            // selects nothing). Back itself waits for the lift (on_up).
            refocus_app();
            tell("begin");
            return;
        }

        if (!tell("begin"))
        {
            // Nobody watching (the shell is not running its gestures part).
            wf::get_core().run(e == edge_t::BOTTOM ? "kite-shell-action task-view" :
                "kite-shell-action calendar");
        }
    }

    /** Sends PHASE of the swipe to the watchers; false when there are none. */
    bool tell(const char *phase)
    {
        if (watchers.empty())
        {
            return false;
        }

        nlohmann::json event;
        event["event"]    = "edge-swipe";
        event["edge"]     = edge_name(swipe.edge());
        event["phase"]    = phase;
        event["distance"] = swipe.distance();
        event["speed"]    = swipe.speed_px_ms();
        event["x"] = swipe.x();
        event["y"] = swipe.y();
        if (swipe.edge() == edge_t::LEFT)
        {
            event["armed"]     = swipe.armed();
            event["threshold"] = swipe.commit_px();
            if (std::string(phase) == "end")
            {
                event["commit"] = swipe.commits();
            }
        }

        for (auto c : watchers)
        {
            c->send_json(event);
        }

        return true;
    }

    /** What has the keyboard, against the app in front TARGET. */
    static focus_now_t focus_now(wayfire_toplevel_view target)
    {
        auto active = wf::toplevel_cast(wf::get_core().seat->get_active_view());
        if (!active)
        {
            return focus_now_t::NOT_APP; // the desktop, a shell surface, nothing
        }

        return (wf::find_topmost_parent(active) == wf::find_topmost_parent(target)) ?
               focus_now_t::TARGET : focus_now_t::OTHER_APP;
    }

    /** The app in front recorded at the touch-down, if it still exists, is
     *  mapped and can take the keyboard; else null. */
    wayfire_toplevel_view live_target() const
    {
        auto locked = back_target.lock();
        wayfire_toplevel_view target{locked};
        const bool lives = target && target->is_mapped() && target->get_output() &&
            target->get_keyboard_focus_surface();
        if (!lives)
        {
            return nullptr;
        }

        return target;
    }

    /** At recognition: the app in front gets back the keyboard that this
     *  swipe's touch-down took from it. */
    void refocus_app()
    {
        auto target = live_target();
        if (refocus_on_recognition((bool)target, back_target_was_active,
            target ? focus_now(target) : focus_now_t::NOT_APP))
        {
            // As Wayfire does for a focus request: raised, activated, and the
            // keyboard's enter sent to it (no workspace switch).
            wf::get_core().default_wm->focus_raise_view(target);
        }
    }

    /** As the swipe ends: gives the app in front its keyboard back if the
     *  desktop has it (or, when COMMITS, whatever has it), and when COMMITS
     *  sends it Back. */
    void back_to_app(bool commits)
    {
        auto target = live_target();
        const bool lives  = (bool)target;
        const auto action = back_end(commits, lives, back_target_was_active,
            lives ? focus_now(target) : focus_now_t::NOT_APP);
        if ((action == back_end_t::REFOCUS) || (action == back_end_t::REFOCUS_AND_BACK))
        {
            wf::get_core().default_wm->focus_raise_view(target); // as above
        }

        if ((action == back_end_t::BACK) || (action == back_end_t::REFOCUS_AND_BACK))
        {
            back(target);
        }
    }

    /** One XF86Back key press and release for TARGET, the app in front, only
     *  when it (or a dialog of it) really has the keyboard: never the desktop. */
    static void back(wayfire_toplevel_view target)
    {
        auto seat = wf::get_core().get_current_seat();
        if (!target || !seat || !seat->keyboard_state.focused_surface)
        {
            return;
        }

        auto root = wlr_surface_get_root_surface(seat->keyboard_state.focused_surface);
        auto has  = wf::toplevel_cast(wf::wl_surface_to_wayfire_view(root ? root->resource : nullptr));
        if (!has || (wf::find_topmost_parent(has) != wf::find_topmost_parent(target)))
        {
            return; // a grab or the shell kept the keyboard: no stray Back
        }

        const uint32_t now = wf::get_current_time();
        wlr_seat_keyboard_notify_key(seat, now, KEY_BACK, WL_KEYBOARD_KEY_STATE_PRESSED);
        wlr_seat_keyboard_notify_key(seat, now, KEY_BACK, WL_KEYBOARD_KEY_STATE_RELEASED);
    }
};
}

DECLARE_WAYFIRE_PLUGIN(kite::edge_plugin_t);
