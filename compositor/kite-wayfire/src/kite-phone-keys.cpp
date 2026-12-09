// kite-phone-keys: the keys of a KiteOS Phone window (an Android app shown
// by scrcpy, app id "phone.<phone>.<package>"). Every key reaches the app as
// typed (owner, 2026-12-10), except
//
//   Ctrl+Up / Ctrl+Down   one mouse-wheel step
//
// kite-phone-keymap.hpp has the rules.
//
// - The wheel step (Ctrl): one notch over the window, Down a step down. A
//   wheel goes to the window under the pointer: if the pointer is not over
//   the phone window it is put there for the step and back straight after.
// - Only while a phone window has the keyboard: every other window keeps
//   its keys. A key taken is taken press and release (IGNORE).
// - Held: again after 400 ms, then every 120 ms (the key no longer reaches
//   scrcpy, so its own repeat does not run).
// - warp_cursor alone sends no pointer event, so a zero-length movement of
//   this plug-in's virtual pointer makes Wayfire find the surface under it.
//
// The wheel comes from a virtual wlr_pointer of its own,
// announced as kite-touchpad's is (core.cpp's virtual-pointer way): Wayfire's
// cursor handles it as it handles any mouse.
//
// The Back button kite-decor draws on a phone window's title bar
// (kite-phone-back.hpp) ends here too: a right click inside the window, which
// scrcpy turns into Android's Back (its default mouse binding), sent the same
// way as the wheel step. It is sent once the click on the title bar is over
// (an idle call): sent while the release was still being handled, the title
// bar still held the pointer and the right click went to it, not to the app
// (found on the Fujitsu, 2026-12-08).
//
// Two fingers on the touchpad scroll as they do anywhere else (the finger
// they once moved was removed, owner, 2026-12-10: "just use them as normal").
//
// Battery: a few comparisons per key press; the repeat timer runs only while
// Ctrl+Up / Ctrl+Down is held in a phone window.
#include <memory>
#include <optional>
#include <utility>
#include <string>

#include <linux/input-event-codes.h>

#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/output.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>

extern "C" {
#include <wlr/interfaces/wlr_pointer.h>
}

#include "kite-phone-back.hpp"
#include "kite-phone-keymap.hpp"

namespace kite
{
class phone_keys_t : public wf::plugin_interface_t
{
    wlr_pointer pointer{};
    wlr_pointer_impl impl{"kite-phone-keys"};
    bool have_pointer = false;
    uint32_t held = 0;             // the key taken and held
    kite::phone_keymap::decision_t what;   // what it does
    wf::wl_timer<false> delay;
    wf::wl_timer<true> repeat;
    wf::wl_idle_call back_later;
    std::weak_ptr<wf::toplevel_view_interface_t> back_view;

    static constexpr double STEP = 15.0;       // one wheel notch, as libinput reports it
    static constexpr int32_t STEP_V120 = 120;  // the same in 120ths of a notch

  public:
    void init() override
    {
        wlr_pointer_init(&pointer, &impl, "KiteOS phone keys");
        have_pointer = true;
        wl_signal_emit_mutable(&wf::get_core().backend->events.new_input, &pointer.base);
        wf::get_core().connect(&on_key);
        wf::get_core().connect(&on_back);
    }

    void fini() override
    {
        on_key.disconnect();
        on_back.disconnect();
        back_later.disconnect();
        stop();
        if (have_pointer)
        {
            wlr_pointer_finish(&pointer);
            have_pointer = false;
        }
    }

    bool is_unloadable() override
    {
        return true;
    }

  private:
    static wayfire_toplevel_view phone_window()
    {
        auto view = wf::toplevel_cast(wf::get_core().seat->get_active_view());
        if (view && (view->get_app_id().rfind("phone.", 0) == 0))
        {
            return view;
        }

        return nullptr;
    }

    static wlr_keyboard *keyboard_of(wlr_input_device *dev)
    {
        return (dev && (dev->type == WLR_INPUT_DEVICE_KEYBOARD)) ? wlr_keyboard_from_input_device(dev) : nullptr;
    }

    void stop()
    {
        held = 0;
        what = {};
        delay.disconnect();
        repeat.disconnect();
    }

    wf::signal::connection_t<wf::input_event_signal<wlr_keyboard_key_event>> on_key =
        [this] (wf::input_event_signal<wlr_keyboard_key_event> *ev)
    {
        if (!ev->event || (ev->mode == wf::input_event_processing_mode_t::IGNORE))
        {
            return;
        }

        const auto e = ev->event;
        const uint32_t key = e->keycode;
        if (e->state != WL_KEYBOARD_KEY_STATE_PRESSED)
        {
            if (held && (key == held))
            {
                ev->mode = wf::input_event_processing_mode_t::IGNORE; // its press was ours
                stop();
            }

            return;
        }

        if ((key != KEY_UP) && (key != KEY_DOWN))
        {
            return;
        }

        auto view = phone_window();
        if (!view)
        {
            return;
        }

        auto kbd = keyboard_of(ev->device);
        const uint32_t mods = kbd ? wlr_keyboard_get_modifiers(kbd) : 0;
        const auto d = kite::phone_keymap::decide(key, (mods & WLR_MODIFIER_CTRL) != 0,
            (mods & (WLR_MODIFIER_SHIFT | WLR_MODIFIER_ALT | WLR_MODIFIER_LOGO)) != 0);
        if (d.action == kite::phone_keymap::action_t::PASS)
        {
            return;
        }

        ev->mode = wf::input_event_processing_mode_t::IGNORE;
        stop();
        held = key;
        what = d;
        act(view, e->time_msec);
        if (!d.repeats)
        {
            return;
        }

        delay.set_timeout(kite::phone_keymap::FIRST_REPEAT_MS, [this] ()
        {
            if (!again())
            {
                return;
            }

            repeat.set_timeout(kite::phone_keymap::WHEEL_REPEAT_MS, [this] ()
            {
                return again();
            });
        });
    };

    // The held key once more; false (and stopped) once it no longer applies.
    bool again()
    {
        auto v = phone_window();
        if (!held || !v)
        {
            held = 0;
            what = {};
            return false;
        }

        act(v, wf::get_current_time());
        return true;
    }

    void act(wayfire_toplevel_view view, uint32_t time)
    {
        switch (what.action)
        {
          case kite::phone_keymap::action_t::WHEEL:
            wheel(view, held, time);
            break;

          default:
            break;
        }
    }

    wf::signal::connection_t<kite::phone_back_signal> on_back = [this] (kite::phone_back_signal *ev)
    {
        if (!ev->view || !kite::is_phone_view(ev->view))
        {
            return;
        }

        back_view = ev->view->weak_from_this();
        back_later.run_once([this] ()
        {
            if (auto v = back_view.lock())
            {
                send_back(v.get());
            }
        });
    };

    void send_back(wayfire_toplevel_view view)
    {
        click(view, BTN_RIGHT);
    }

    // A click of WHICH in VIEW's middle (right: Back),
    // the pointer put back after it.
    void click(wayfire_toplevel_view view, uint32_t which)
    {
        const uint32_t time = wf::get_current_time();
        auto [back, ok] = over(view, time, true);
        if (!ok)
        {
            return;
        }

        button(which, WL_POINTER_BUTTON_STATE_PRESSED, time);
        button(which, WL_POINTER_BUTTON_STATE_RELEASED, time);
        if (back)
        {
            wf::get_core().warp_cursor(*back);
            nudge(time);
        }
    }

    // The pointer over VIEW's middle (ALWAYS: also when it is over the window
    // already, as on a click on its title bar): (where it was, to go back
    // to, if it moved; whether it is over the window now).
    std::pair<std::optional<wf::pointf_t>, bool> over(wayfire_toplevel_view view, uint32_t time,
        bool always = false)
    {
        auto out = view->get_output();
        if (!out)
        {
            return {std::nullopt, false};
        }

        const auto g  = view->get_geometry();
        const auto og = out->get_layout_geometry();
        const wf::geometry_t box{g.x + og.x, g.y + og.y, g.width, g.height};
        const wf::pointf_t at = wf::get_core().get_cursor_position();
        if (!always && (box & wf::point_t{(int)at.x, (int)at.y}))
        {
            return {std::nullopt, true};
        }

        wf::get_core().warp_cursor({box.x + box.width / 2.0, box.y + box.height / 2.0});
        nudge(time);
        return {at, true};
    }

    // Ctrl+Up / Ctrl+Down: one wheel notch over VIEW (Down a step down).
    void wheel(wayfire_toplevel_view view, uint32_t key, uint32_t time)
    {
        auto [back, ok] = over(view, time);
        if (!ok)
        {
            return;
        }

        wlr_pointer_axis_event a{};
        a.pointer = &pointer;
        a.time_msec = time;
        a.source = WL_POINTER_AXIS_SOURCE_WHEEL;
        a.orientation = WL_POINTER_AXIS_VERTICAL_SCROLL;
        a.relative_direction = WL_POINTER_AXIS_RELATIVE_DIRECTION_IDENTICAL;
        const int dir = (key == KEY_DOWN) ? 1 : -1;
        a.delta = dir * STEP;
        a.delta_discrete = dir * STEP_V120;
        wl_signal_emit_mutable(&pointer.events.axis, &a);
        wl_signal_emit_mutable(&pointer.events.frame, &pointer);

        if (back)
        {
            wf::get_core().warp_cursor(*back);
            nudge(time);
        }
    }

    void button(uint32_t which, wl_pointer_button_state state, uint32_t time)
    {
        wlr_pointer_button_event b{};
        b.pointer = &pointer;
        b.time_msec = time;
        b.button = which;
        b.state = state;
        wl_signal_emit_mutable(&pointer.events.button, &b);
        wl_signal_emit_mutable(&pointer.events.frame, &pointer);
    }

    // A movement of nothing: Wayfire looks again at what is under the pointer.
    void nudge(uint32_t time)
    {
        wlr_pointer_motion_event m{};
        m.pointer   = &pointer;
        m.time_msec = time;
        wl_signal_emit_mutable(&pointer.events.motion, &m);
        wl_signal_emit_mutable(&pointer.events.frame, &pointer);
    }
};
}

DECLARE_WAYFIRE_PLUGIN(kite::phone_keys_t);
