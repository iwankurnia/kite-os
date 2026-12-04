// kite-touchpad: the touch screen acts like a laptop touchpad (Touch mode
// "Touchpad" in quick settings). One finger slides the pointer relative to
// where it is, a tap clicks, two fingers tap = right click, two fingers slide
// = scroll, tap and slide = drag (the gestures are in kite-touchpad-gesture.hpp,
// which tests/touchpad-gesture.cpp checks).
//
// How, in Wayfire 0.9 (src/core/seat/touch.cpp, cursor.cpp, pointer.cpp):
//
// - Every touch down, motion and up is first emitted on the core as
//   wf::input_event_signal<wlr_touch_*_event>; setting `mode` to IGNORE makes
//   Wayfire drop it: no client sees a touch, and none of Wayfire's own touch
//   gestures or hot spots run. Pens are not touch events (they come through
//   wlr_tablet and are left alone), so a pen keeps working directly.
// - The pointer is moved the way a mouse's would be: this plug-in makes one
//   virtual wlr_pointer (wlr_pointer_init, announced on the backend's
//   new_input as the virtual-pointer protocol does in core.cpp) and emits
//   the pointer's own motion / button / axis / frame signals. Wayfire's
//   cursor handles them as it handles any mouse: wlr_cursor_move, pointer
//   focus with enter / leave and hover, bindings, implicit grabs, and the
//   cursor comes back on screen (set_touchscreen_mode(false)). The virtual
//   pointer also gives the seat a pointer capability on a computer that has
//   only a touch screen, which clients need to receive any pointer event.
//
// Switching: kite-shell-config puts this plug-in in Wayfire's plug-in list on
// a computer with a touch screen (and only there), and writes the mode to
// [kite-touchpad] mode (from shell.ini [kite-shell] touch_mode). The mode is
// read when the first finger goes down, so a change applies at the next touch.
//
// Touchscreen mode (the default): touches reach the apps as they always did
// (not IGNOREd) and only a LONG PRESS is watched, as in Windows: one finger
// held still (14 px) for 500 ms sends wl_touch cancel to the app that has it
// (wlr_seat_touch_notify_cancel, wlroots 0.18 types/seat/wlr_seat_touch.c: it
// sends the cancel and drops that client's touch points, so the finger's
// later motion and up reach the app as nothing), then the pointer is warped
// to the finger and a right click goes out through the virtual pointer. The
// rest of that touch stays with Wayfire (its own finger state and focus are
// left consistent); its motion is IGNOREd. A second finger, a movement past
// the slop or lifting early cancels the long press with no side effect; a
// drag on a title bar (kite-decor) moves past the slop, so it is not touched.
// No hint is drawn (Windows' growing circle): it would need a surface or a
// render hook kept alive for every touch.
//
// Battery: touchscreen mode costs a few comparisons per touch event and one
// 500 ms one-shot timer per touch (cancelled by the second finger, movement or
// lift); touchpad mode a few multiplications per event and one 220 ms
// one-shot timer after a tap. Nothing while the screen is not touched.
//
// Not done: touch positions are scaled by the size of the output the pointer
// is on (a touch screen on another output moves the pointer with that scale);
// Wayfire's edge swipes and the 3-finger touch gestures are off in this mode.
#include <algorithm>
#include <cmath>

#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/config/config-manager.hpp>
#include <wayfire/output-layout.hpp>
#include <wayfire/output.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/util.hpp>

extern "C" {
#include <wlr/interfaces/wlr_pointer.h>
}

#include "kite-touchpad-gesture.hpp"

namespace kite
{
class touchpad_plugin_t : public wf::plugin_interface_t
{
    wlr_pointer pointer{};
    wlr_pointer_impl impl{"kite-touchpad"};
    bool have_pointer = false;
    touchpad_t gestures;
    wf::wl_timer<false> timer, lp_timer;
    longpress_t lp;
    bool pad_mode = false; // the mode of the touch in progress
    int active = 0;        // fingers down
    int lp_id = -1;
    double lp_x = 0, lp_y = 0; // where the finger went down, in the layout

  public:
    void init() override
    {
        wlr_pointer_init(&pointer, &impl, "KiteOS touchpad");
        have_pointer = true;
        // As core.cpp does for a virtual pointer: Wayfire attaches it to the
        // cursor and adds the pointer capability to the seat.
        wl_signal_emit_mutable(&wf::get_core().backend->events.new_input, &pointer.base);

        wf::get_core().connect(&on_down);
        wf::get_core().connect(&on_motion);
        wf::get_core().connect(&on_up);
    }

    void fini() override
    {
        on_down.disconnect();
        on_motion.disconnect();
        on_up.disconnect();
        timer.disconnect();
        lp_timer.disconnect();
        release_all(wf::get_current_time());
        if (have_pointer)
        {
            // Wayfire drops its side of the device on `destroy`.
            wlr_pointer_finish(&pointer);
            have_pointer = false;
        }
    }

    bool is_unloadable() override
    {
        return true;
    }

  private:
    /** Options are looked up, not option_wrapper_t: see kite-drag-raise.cpp. */
    template<class T>
    static T option(const char *name, T fallback)
    {
        auto o = wf::get_core().config.get_option<T>(name);
        return o ? o->get_value() : fallback;
    }

    void load_options()
    {
        auto& c = gestures.config;
        c.speed = std::max(0.1, std::min(5.0, option<double>("kite-touchpad/speed", 1.0)));
        c.scroll_speed = std::max(0.1, std::min(5.0, option<double>("kite-touchpad/scroll_speed", 1.0)));
        // The touchpad choices of Settings (Mouse and touchpad) also apply.
        c.natural_scroll = option<bool>("input/natural_scroll", true);
        c.tap_to_click   = option<bool>("input/tap_to_click", true);
    }

    /** Pixels per unit of the 0..1 touch position. */
    static void scale(double& sx, double& sy)
    {
        sx = 1366;
        sy = 768;
        auto &layout = wf::get_core().output_layout;
        auto at     = wf::get_core().get_cursor_position();
        auto output = layout ? layout->get_output_at(at.x, at.y) : nullptr;
        if (!output && layout)
        {
            output = layout->get_next_output(nullptr);
        }

        if (output)
        {
            auto size = output->get_screen_size();
            sx = std::max(1, size.width);
            sy = std::max(1, size.height);
        }
    }

    template<class E>
    void feed(E *e, bool is_down, bool is_motion)
    {
        double sx, sy;
        scale(sx, sy);
        if (is_down)
        {
            load_options();
            gestures.down(e->touch_id, e->time_msec, e->x * sx, e->y * sy);
        } else if (is_motion)
        {
            gestures.motion(e->touch_id, e->time_msec, e->x * sx, e->y * sy);
        }
    }

    /** Touchscreen mode: the long press (see the top). */
    void watch_down(wlr_touch_down_event *e)
    {
        double sx, sy;
        scale(sx, sy);
        lp.down(e->touch_id, e->time_msec, e->x * sx, e->y * sy);
        lp_timer.disconnect();
        if (lp.deadline())
        {
            lp_id = e->touch_id;
            wlr_cursor_absolute_to_layout_coords(wf::get_core().get_wlr_cursor(), &e->touch->base,
                e->x, e->y, &lp_x, &lp_y);
            lp_timer.set_timeout(lp.delay_ms, [=] () { long_press(); });
        }
    }

    void long_press()
    {
        if (!lp.fire(lp.deadline()))
        {
            return;
        }

        // The app that has the finger: cancel its touch (it ignores the rest).
        auto seat  = wf::get_core().get_current_seat();
        auto point = wlr_seat_touch_get_point(seat, lp_id);
        if (point && point->client)
        {
            wlr_seat_touch_notify_cancel(seat, point->client);
        }

        // The right click, at the finger: the pointer goes there (a zero move
        // makes Wayfire work out the pointer focus), presses and lets go.
        const uint32_t now = wf::get_current_time();
        wf::get_core().warp_cursor({lp_x, lp_y});
        touchpad_action_t m{touchpad_action_t::MOVE};
        m.time = now;
        send(m);
        for (bool pressed : {true, false})
        {
            touchpad_action_t b{touchpad_action_t::BUTTON};
            b.button  = TP_BTN_RIGHT;
            b.pressed = pressed;
            b.time    = now;
            send(b);
        }

        wl_signal_emit_mutable(&pointer.events.frame, &pointer);
    }

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_down_event>> on_down =
        [this] (wf::input_event_signal<wlr_touch_down_event> *ev)
    {
        if (!ev->event)
        {
            return;
        }

        if (active == 0)
        {
            pad_mode = (option<std::string>("kite-touchpad/mode", "touchscreen") == "touchpad");
        }

        active++;
        if (!pad_mode)
        {
            watch_down(ev->event);
            return; // the touch goes on to the apps
        }

        ev->mode = wf::input_event_processing_mode_t::IGNORE;
        feed(ev->event, true, false);
        flush();
    };

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_motion_event>> on_motion =
        [this] (wf::input_event_signal<wlr_touch_motion_event> *ev)
    {
        if (!ev->event)
        {
            return;
        }

        if (!pad_mode)
        {
            if (lp.fired(ev->event->touch_id))
            {
                ev->mode = wf::input_event_processing_mode_t::IGNORE;
            } else if (lp.deadline())
            {
                double sx, sy;
                scale(sx, sy);
                lp.motion(ev->event->touch_id, ev->event->x * sx, ev->event->y * sy);
                if (!lp.deadline())
                {
                    lp_timer.disconnect();
                }
            }

            return;
        }

        ev->mode = wf::input_event_processing_mode_t::IGNORE;
        feed(ev->event, false, true);
        flush();
    };

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_up_event>> on_up =
        [this] (wf::input_event_signal<wlr_touch_up_event> *ev)
    {
        if (!ev->event)
        {
            return;
        }

        active = std::max(0, active - 1);
        if (!pad_mode)
        {
            lp.up(ev->event->touch_id);
            lp_timer.disconnect();
            return; // Wayfire and the app see the lift as they always did
        }

        ev->mode = wf::input_event_processing_mode_t::IGNORE;
        gestures.up(ev->event->touch_id, ev->event->time_msec);
        flush();
    };

    /** Send what the gestures decided, and arm the wait for a drag. */
    void flush()
    {
        bool any = false;
        for (auto& a : gestures.take())
        {
            any = true;
            send(a);
        }

        if (any)
        {
            wl_signal_emit_mutable(&pointer.events.frame, &pointer);
        }

        timer.disconnect();
        uint32_t due = gestures.deadline();
        if (due)
        {
            uint32_t now = wf::get_current_time();
            // wf::get_current_time is in ms on the same clock as the touch
            // event times; a tiny wait is fine if they differ.
            timer.set_timeout(std::max<int>(1, std::min<int>(500, (int)(due - now))), [=] ()
            {
                gestures.tick(due);
                flush();
            });
        }
    }

    void release_all(uint32_t t)
    {
        gestures.reset(t);
        for (auto& a : gestures.take())
        {
            send(a);
        }

        if (have_pointer)
        {
            wl_signal_emit_mutable(&pointer.events.frame, &pointer);
        }
    }

    void send(const touchpad_action_t& a)
    {
        switch (a.kind)
        {
          case touchpad_action_t::MOVE:
            {
                wlr_pointer_motion_event e{};
                e.pointer    = &pointer;
                e.time_msec  = a.time;
                e.delta_x    = a.dx;
                e.delta_y    = a.dy;
                e.unaccel_dx = a.dx;
                e.unaccel_dy = a.dy;
                wl_signal_emit_mutable(&pointer.events.motion, &e);
                break;
            }

          case touchpad_action_t::BUTTON:
            {
                wlr_pointer_button_event e{};
                e.pointer   = &pointer;
                e.time_msec = a.time;
                e.button    = a.button;
                e.state     = a.pressed ? WL_POINTER_BUTTON_STATE_PRESSED : WL_POINTER_BUTTON_STATE_RELEASED;
                wl_signal_emit_mutable(&pointer.events.button, &e);
                break;
            }

          case touchpad_action_t::SCROLL:
            axis(a, WL_POINTER_AXIS_VERTICAL_SCROLL, a.dy);
            axis(a, WL_POINTER_AXIS_HORIZONTAL_SCROLL, a.dx);
            break;
        }
    }

    void axis(const touchpad_action_t& a, wl_pointer_axis orientation, double delta)
    {
        // A stop is a zero delta (wlr_seat sends axis_stop for it); a
        // direction with no movement sends nothing.
        if (!a.stop && delta == 0)
        {
            return;
        }

        wlr_pointer_axis_event e{};
        e.pointer = &pointer;
        e.time_msec    = a.time;
        e.source       = WL_POINTER_AXIS_SOURCE_FINGER;
        e.orientation  = orientation;
        e.relative_direction = WL_POINTER_AXIS_RELATIVE_DIRECTION_IDENTICAL;
        e.delta = a.stop ? 0 : delta;
        e.delta_discrete = 0;
        wl_signal_emit_mutable(&pointer.events.axis, &e);
    }
};
}

DECLARE_WAYFIRE_PLUGIN(kite::touchpad_plugin_t);
