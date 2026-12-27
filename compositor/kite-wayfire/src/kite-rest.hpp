// Part of kite-away: a window nobody sees is told so, and its program rests.
//
// xdg-shell has a state for it since version 6, "suspended": what the program
// draws is not shown. GTK 4 and Chromium listen. Without it a browser's page in
// a minimised window believes that it is in front of somebody: no
// visibilitychange, its timers at full speed, its videos decoded.
//
// Told are the windows that are minimised or away, REST_MS after they went, so
// that a window minimised and brought back at once hears nothing at all. When
// one comes back it is told before anything of it is drawn, and it is WAKING
// (kite-away-mark.hpp) until it has drawn anew (fresh_t, 200 ms at the most):
// kite-animate holds the first step of its movement, which shows nothing,
// until then. So the first picture one sees is a new one. A window's picture in
// Task view and in the previews stays its last one meanwhile, as in Windows.
//
// Battery: this is what it is for. One timer, set when a window goes, once.
#pragma once

#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>
#include <wayfire/view-helpers.hpp>
#include <wayfire/view.hpp>

#include <wlr/types/wlr_xdg_shell.h>

#include <cmath>
#include <ctime>
#include <memory>
#include <vector>

#include "kite-away-mark.hpp"
#include "kite-away-rules.hpp"

namespace kite
{
namespace away
{
class rests_t
{
    /** On every app window that can be told. */
    struct one_t : public wf::custom_data_t
    {
        int64_t went = 0; // since when nobody sees it (0: it is seen)
        wf::signal::connection_t<wf::view_minimized_signal> on_minimised;
    };

    /** WAKING: until it has drawn anew. */
    struct waking_t : public wf::custom_data_t
    {
        waking_t() : fresh(clock_ms())
        {}

        fresh_t fresh;
        uint32_t serial = 0; // of the news that it is seen
        bool done = false;
        wf::wl_listener_wrapper on_commit, on_gone;
        wf::wl_timer<false> enough;
    };

    static double clock_ms()
    {
        timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        return now.tv_sec * 1000.0 + now.tv_nsec / 1e6;
    }

    wf::wl_timer<false> soon;
    wf::wl_idle_call idle_awake;

    static wlr_xdg_toplevel *xdg(wayfire_view view)
    {
        auto surface  = view->get_wlr_surface();
        auto toplevel = surface ? wlr_xdg_toplevel_try_from_wlr_surface(surface) : nullptr;
        return toplevel && toplevel->base->initialized &&
               (wl_resource_get_version(toplevel->resource) >= XDG_TOPLEVEL_STATE_SUSPENDED_SINCE_VERSION) ?
               toplevel : nullptr;
    }

    static bool seen(wayfire_toplevel_view view)
    {
        auto window = wf::find_topmost_parent(view);
        return view->get_output() && !window->minimized && !view->minimized;
    }

    void look_at(wayfire_toplevel_view view)
    {
        auto one = view->is_mapped() ? view->get_data<one_t>() : nullptr;
        if (!one)
        {
            return;
        }

        if (!seen(view))
        {
            one->went = one->went ?: wf::get_current_time();
            if (!view->has_data(TOLD) && !soon.is_connected())
            {
                soon.set_timeout(REST_MS, [this] { tell_all(); });
            }

            return;
        }

        one->went = 0;
        if (view->has_data(TOLD))
        {
            wake(view);
        }
    }

    void look_at_all_of(wayfire_toplevel_view view)
    {
        for (auto& one : view->enumerate_views(false))
        {
            look_at(one);
        }
    }

    void tell_all()
    {
        const auto now = wf::get_current_time();
        int64_t next   = 0;
        for (auto& view : wf::get_core().get_all_views())
        {
            auto one = view->get_data<one_t>();
            auto top = one && view->is_mapped() ? xdg(view) : nullptr;
            if (!top || !one->went || view->has_data(TOLD))
            {
                continue;
            }

            if (now - one->went >= REST_MS)
            {
                view->erase_data(WAKING);
                view->store_data(std::make_unique<wf::custom_data_t>(), TOLD);
                wlr_xdg_toplevel_set_suspended(top, true);
            } else
            {
                next = std::max(next, REST_MS - (now - one->went));
            }
        }

        if (next)
        {
            soon.set_timeout(next, [this] { tell_all(); });
        }
    }

    void wake(wayfire_toplevel_view view)
    {
        view->erase_data(TOLD);
        auto top = xdg(view);
        if (!top)
        {
            return;
        }

        auto data = std::make_unique<waking_t>();
        data->serial = wlr_xdg_toplevel_set_suspended(top, false);
        const auto id = view->weak_from_this();
        data->on_commit.set_callback([this, id] (void*)
        {
            auto view  = id.lock();
            auto data  = view ? view->get_data<waking_t>(WAKING) : nullptr;
            auto again = view ? xdg(view.get()) : nullptr;
            if (!data || !again || data->done)
            {
                return;
            }

            const auto surface = again->base->surface;
            const bool picture = surface->buffer && (surface->current.committed & WLR_SURFACE_STATE_BUFFER);
            const bool heard   = (int32_t)(again->base->current.configure_serial - data->serial) >= 0;
            if (data->fresh.handed_in(clock_ms(), heard, picture))
            {
                awake(view.get());
                return;
            }

            watch_the_clock(view.get(), *data);
            give_turn(surface); // the next one, at once
        });
        data->on_commit.connect(&top->base->surface->events.commit);
        data->on_gone.set_callback([this, id] (void*)
        {
            if (auto view = id.lock())
            {
                awake(view.get());
            }
        });
        data->on_gone.connect(&top->base->surface->events.destroy);
        watch_the_clock(view, *data);
        view->store_data(std::move(data), WAKING);
#ifdef KITE_REST_TRACE
        static wf::wl_listener_wrapper spy;
        spy.disconnect();
        spy.set_callback([id] (void*) { trace(id.lock()); });
        spy.connect(&top->base->surface->events.commit);
        trace(id.lock());
#endif
        // It may wait for the turn to draw that it was never given.
        give_turn(top->base->surface);
    }

#ifdef KITE_REST_TRACE
    /** How old the picture is of a page that draws the time in 24 squares (for the desk). */
    static void trace(std::shared_ptr<wf::view_interface_t> view)
    {
        auto s = view ? view->get_wlr_surface() : nullptr;
        if (!s || !s->buffer || !s->buffer->texture)
        {
            return;
        }

        static std::vector<uint32_t> px(480);
        const wlr_texture_read_pixels_options o{px.data(), 0x34325241 /* DRM_FORMAT_ARGB8888 */, 480 * 4, 0, 0, {0, 30, 480, 1}};
        const bool ok = wlr_texture_read_pixels(s->buffer->texture, &o);
        int64_t t = 0;
        for (int i = 0; i < 24; i++)
        {
            t |= (int64_t)((px[i * 20 + 10] & 0xff) > 128) << i;
        }

        timespec now;
        clock_gettime(CLOCK_REALTIME, &now);
        const int64_t ms = now.tv_sec * 1000 + now.tv_nsec / 1000000;
        LOGE("trace ", ms, " age ", ok ? ((ms - t) % 16777216 + 16777216) % 16777216 : -1, " buffer ", s->buffer, " waking ",
            view->has_data(WAKING), " serial ", wlr_xdg_surface_try_from_wlr_surface(s)->current.configure_serial);
    }

#endif
    void watch_the_clock(wayfire_view view, waking_t& data)
    {
        const auto id = view->weak_from_this();
        data.enough.disconnect();
        data.enough.set_timeout(std::max(1, (int)std::ceil(data.fresh.deadline() - clock_ms())), [this, id]
        {
            if (auto view = id.lock())
            {
                awake(view.get());
            }
        });
    }

    static void give_turn(wlr_surface *surface)
    {
        timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        wlr_surface_for_each_surface(surface, [] (wlr_surface *one, int, int, void *when)
        {
            wlr_surface_send_frame_done(one, (const timespec*)when);
        }, &now);
    }

    /** It has drawn (not from here: a listener cannot take itself away). */
    void awake(wayfire_view view)
    {
        auto data = view->get_data<waking_t>(WAKING);
        if (data && !data->done)
        {
            data->done = true;
            awoken.push_back(view->weak_from_this());
            idle_awake.run_once([this] ()
            {
                for (auto& one : std::exchange(awoken, {}))
                {
                    auto view = one.lock();
                    auto data = view ? view->get_data<waking_t>(WAKING) : nullptr;
                    if (data && data->done)
                    {
                        view->erase_data(WAKING);
                    }
                }
            });
        }
    }

    std::vector<std::weak_ptr<wf::view_interface_t>> awoken;

    void watch(wayfire_view any)
    {
        auto view = wf::toplevel_cast(any);
        if (!view || view->has_data<one_t>() || !xdg(view))
        {
            return;
        }

        auto one = std::make_unique<one_t>();
        one->on_minimised = [this] (wf::view_minimized_signal *ev) { look_at_all_of(ev->view); };
        view->connect(&one->on_minimised);
        view->store_data(std::move(one));
        look_at(view);
    }

    wf::signal::connection_t<wf::view_mapped_signal> on_mapped = [this] (wf::view_mapped_signal *ev)
    {
        watch(ev->view);
    };

    wf::signal::connection_t<wf::view_unmapped_signal> on_unmapped = [this] (wf::view_unmapped_signal *ev)
    {
        // (its xdg_surface begins anew when it is shown again)
        ev->view->erase_data(WAKING);
        ev->view->erase_data(TOLD);
        ev->view->erase_data<one_t>();
    };

    wf::signal::connection_t<wf::view_set_output_signal> on_output = [this] (wf::view_set_output_signal *ev)
    {
        if (auto view = wf::toplevel_cast(ev->view))
        {
            look_at(view);
        }
    };

  public:
    void init()
    {
        auto& core = wf::get_core();
        core.connect(&on_mapped);
        core.connect(&on_unmapped);
        core.connect(&on_output);
        for (auto& view : core.get_all_views())
        {
            if (view->is_mapped())
            {
                watch(view);
            }
        }
    }

    void fini()
    {
        soon.disconnect();
        idle_awake.disconnect();
        for (auto& view : wf::get_core().get_all_views())
        {
            if (auto top = view->has_data(TOLD) ? xdg(view) : nullptr)
            {
                wlr_xdg_toplevel_set_suspended(top, false);
            }

            view->erase_data(WAKING);
            view->erase_data(TOLD);
            view->erase_data<one_t>();
        }
    }
};
}
}
