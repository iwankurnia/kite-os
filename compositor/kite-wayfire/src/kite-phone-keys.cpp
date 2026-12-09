// kite-phone-keys: the keys of a KiteOS Phone window (an Android app shown
// by scrcpy, app id "phone.<phone>.<package>"; owner, 2026-12-09):
//
//   with a video in the window (a media player, or a video view):
//   Up / Down             a swipe on the phone (the next video)
//   Space                 play / pause (a tap in the middle with no player)
//   Left / Right          rewind / fast-forward
//   in every phone window:
//   Ctrl+Up / Ctrl+Down   one mouse-wheel step
//
// Everywhere else the keys are the app's, and all of them while the app's
// focus is a text field; kite-phone-keymap.hpp has the rules, and where the
// phone's companion says what its apps are doing. Android apps do not react to the arrow keys scrcpy
// sends, and Android passes the keys scrcpy injects to no accessibility
// service, so all of this is done here.
//
// - The swipe: a left-button drag from the middle of the window through 40 %
//   of its height, which scrcpy passes on as a finger (kite-phone-swipe.hpp
//   has the numbers). Down: the finger goes up (what is further down comes
//   up; TikTok, Reels and Shorts go to the next video); Up: the finger goes
//   down. The pointer is put on the window's middle, moved with the finger
//   with the button held (so every movement goes to the phone window), and
//   put back where it was when the finger is let go.
// - The wheel step (Ctrl): one notch over the window, Down a step down. A
//   wheel goes to the window under the pointer: if the pointer is not over
//   the phone window it is put there for the step and back straight after.
// - The media keys: a gdbus call to the phone agent's MediaKey, which sends
//   the phone's media key (cmd media_session dispatch) to what it plays.
// - Only while a phone window has the keyboard: every other window keeps
//   its keys. A key taken is taken press and release (IGNORE).
// - Held: again after 400 ms, then every 350 ms for swipes and seeking (each
//   swipe over before the next) and every 120 ms for wheel steps (the key no
//   longer reaches scrcpy, so its own repeat does not run). Space does not
//   repeat. A press while a swipe is still on the way starts no second one.
// - warp_cursor alone sends no pointer event, so a zero-length movement of
//   this plug-in's virtual pointer makes Wayfire find the surface under it.
//
// The drag and the wheel come from a virtual wlr_pointer of its own,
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
// Two fingers on the touchpad over the active phone window scroll it as a
// finger on the phone would (owner, 2026-12-10; kite-phone-drag.hpp has the
// rules): the scroll amounts become a left-button drag of the virtual
// pointer, the pointer put back where it was when the finger is lifted. Only
// the touchpad's finger scrolling, with no modifier held, over the window's
// picture (not its title bar); a mouse wheel stays a wheel. Wayfire 0.9 lets
// no plug-in drop a scroll event, so the taken ones go on with their amount
// set to nothing (the app sees a scroll that stops, and no scrolling). Any
// other movement or click of the pointer lifts the finger first.
//
// Battery: a few comparisons per key press (and, for the five keys in a
// phone window, one small file read); the swipe's 8 ms timer runs only for
// the 200 ms of a swipe, the repeat timer only while a key is held in a
// phone window; a media key is one short gdbus process.
#include <cstdlib>
#include <fstream>
#include <memory>
#include <optional>
#include <utility>
#include <vector>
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
#include "kite-phone-drag.hpp"
#include "kite-phone-keymap.hpp"
#include "kite-phone-swipe.hpp"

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

    static constexpr int WHEEL_REPEAT_MS = 120;
    static constexpr double STEP = 15.0;       // one wheel notch, as libinput reports it
    static constexpr int32_t STEP_V120 = 120;  // the same in 120ths of a notch

    // The swipe on the way (kite-phone-swipe.hpp).
    struct swipe_t
    {
        wf::pointf_t from;                 // the window's middle: where the finger touched
        std::optional<wf::pointf_t> back;  // where the pointer was, to go back to
        double height = 0;                 // the window's
        bool down_key = true;
        uint32_t start = 0;                // ms
    };
    std::optional<swipe_t> swipe;
    wf::wl_timer<true> swipe_tick;

    // Two-finger scrolling as a finger (kite-phone-drag.hpp).
    std::optional<kite::phone_drag::drag_t> drag;
    wf::pointf_t drag_back;               // where the pointer was
    wf::wl_timer<false> drag_idle;

  public:
    void init() override
    {
        wlr_pointer_init(&pointer, &impl, "KiteOS phone keys");
        have_pointer = true;
        wl_signal_emit_mutable(&wf::get_core().backend->events.new_input, &pointer.base);
        wf::get_core().connect(&on_key);
        wf::get_core().connect(&on_back);
        wf::get_core().connect(&on_axis);
        wf::get_core().connect(&on_motion);
        wf::get_core().connect(&on_motion_absolute);
        wf::get_core().connect(&on_button);
    }

    void fini() override
    {
        on_key.disconnect();
        on_back.disconnect();
        on_axis.disconnect();
        on_motion.disconnect();
        on_motion_absolute.disconnect();
        on_button.disconnect();
        back_later.disconnect();
        stop();
        end_swipe(wf::get_current_time());
        end_drag(wf::get_current_time());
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

        if ((key != KEY_UP) && (key != KEY_DOWN) && (key != KEY_SPACE) && (key != KEY_LEFT) &&
            (key != KEY_RIGHT))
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
            (mods & (WLR_MODIFIER_SHIFT | WLR_MODIFIER_ALT | WLR_MODIFIER_LOGO)) != 0,
            state_in(view->get_app_id()));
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

        delay.set_timeout(kite::phone_swipe::FIRST_REPEAT_MS, [this] ()
        {
            if (!again())
            {
                return;
            }

            repeat.set_timeout(what.action == kite::phone_keymap::action_t::WHEEL ?
                WHEEL_REPEAT_MS : kite::phone_swipe::REPEAT_MS, [this] ()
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

          case kite::phone_keymap::action_t::SWIPE:
            start_swipe(view, held, time);
            break;

          case kite::phone_keymap::action_t::MEDIA:
            media(view, what.media);
            break;

          case kite::phone_keymap::action_t::TAP:
            click(view, BTN_LEFT);
            break;

          default:
            break;
        }
    }

    // What the phone says about the app in APP_ID, from
    // $XDG_RUNTIME_DIR/kite/phone-apps/<phone> (kite-phone writes it). The
    // phone's own screen mirrored is never known.
    static kite::phone_keymap::app_state_t state_in(const std::string& app_id)
    {
        const std::string phone   = kite::phone_keymap::phone_id(app_id);
        const std::string package = kite::phone_keymap::package_of(app_id);
        const char *run = std::getenv("XDG_RUNTIME_DIR");
        if (phone.empty() || package.empty() || (package == "screen") || !run || !*run)
        {
            return {};
        }

        std::ifstream in(std::string(run) + "/kite/phone-apps/" + phone);
        if (!in)
        {
            return {};
        }

        return kite::phone_keymap::state_of(in, package);
    }

    // A media key to what the phone plays, through the phone agent.
    static void media(wayfire_toplevel_view view, const char *key)
    {
        const std::string phone = kite::phone_keymap::phone_id(view->get_app_id());
        if (phone.empty() || !key)
        {
            return;
        }

        // the phone's id has letters and digits only, the key is one of ours
        wf::get_core().run("gdbus call --session --dest org.kiteos.Phone1 --object-path /org/kiteos/Phone1 "
                           "--method org.kiteos.Phone1.MediaKey " + phone + " " + key + " >/dev/null 2>&1");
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

    // A click of WHICH in VIEW's middle (right: Back; left: a tap there),
    // the pointer put back after it.
    void click(wayfire_toplevel_view view, uint32_t which)
    {
        if (swipe || drag)
        {
            return;     // the left button is down for a swipe or a scroll
        }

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
        if (swipe || drag)
        {
            return;
        }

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

    // Up / Down: the finger touches VIEW's middle now, the 8 ms timer moves
    // it, end_swipe() lets it go. None while one is on the way.
    void start_swipe(wayfire_toplevel_view view, uint32_t key, uint32_t time)
    {
        if (swipe || drag)
        {
            return;
        }

        const double height = view->get_geometry().height;
        auto [back, ok] = over(view, time, true);
        if (!ok)
        {
            return;
        }

        swipe = swipe_t{wf::get_core().get_cursor_position(), back, height, key == KEY_DOWN, time};
        button(BTN_LEFT, WL_POINTER_BUTTON_STATE_PRESSED, time);
        swipe_tick.set_timeout(kite::phone_swipe::TICK_MS, [this] ()
        {
            return move_swipe(wf::get_current_time());
        });
    }

    // One movement of the finger; false (and let go) once its time has run.
    bool move_swipe(uint32_t now)
    {
        if (!swipe)
        {
            return false;
        }

        const int elapsed = (int)(now - swipe->start);
        const double dy = kite::phone_swipe::offset(swipe->height, elapsed, swipe->down_key);
        wf::get_core().warp_cursor({swipe->from.x, swipe->from.y + dy});
        nudge(now);
        if (kite::phone_swipe::done(elapsed))
        {
            end_swipe(now);
            return false;
        }

        return true;
    }

    // Let the finger go, and the pointer back where it was.
    void end_swipe(uint32_t time)
    {
        if (!swipe)
        {
            return;
        }

        auto back = swipe->back;
        swipe.reset();
        swipe_tick.disconnect();
        button(BTN_LEFT, WL_POINTER_BUTTON_STATE_RELEASED, time);
        if (back)
        {
            wf::get_core().warp_cursor(*back);
            nudge(time);
        }
    }

    // ---------------------------------------- two-finger scrolling as a finger

    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_axis_event>> on_axis =
        [this] (wf::input_event_signal<wlr_pointer_axis_event> *ev)
    {
        auto e = ev->event;
        if (!e || (e->pointer == &pointer) || (e->source != WL_POINTER_AXIS_SOURCE_FINGER))
        {
            return;
        }

        const double delta = e->delta;
        if (!drag)
        {
            if ((delta == 0) || swipe || (wf::get_core().seat->get_keyboard_modifiers() != 0))
            {
                return;
            }

            auto box = picture_under_pointer();
            if (!box)
            {
                return;
            }

            const wf::pointf_t at = wf::get_core().get_cursor_position();
            drag.emplace(*box, kite::phone_drag::point_t{at.x, at.y});
            drag_back = at;
        }

        // taken: the app gets the scroll with nothing in it
        e->delta = 0;
        e->delta_discrete = 0;
        if (delta == 0)
        {
            end_drag(e->time_msec);         // the fingers left the touchpad
            return;
        }

        const bool vertical = (e->orientation == WL_POINTER_AXIS_VERTICAL_SCROLL);
        apply(drag->scroll(vertical ? 0 : delta, vertical ? delta : 0), e->time_msec);
        drag_idle.disconnect();
        drag_idle.set_timeout(kite::phone_drag::IDLE_MS, [this] ()
        {
            end_drag(wf::get_current_time());   // the fingers rest: no long press
        });
    };

    // Any other movement or click of a pointer lifts the finger first.
    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_motion_event>> on_motion =
        [this] (wf::input_event_signal<wlr_pointer_motion_event> *ev)
    {
        if (drag && ev->event && (ev->event->pointer != &pointer))
        {
            end_drag(ev->event->time_msec);
        }
    };

    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_motion_absolute_event>> on_motion_absolute =
        [this] (wf::input_event_signal<wlr_pointer_motion_absolute_event> *ev)
    {
        if (drag && ev->event && (ev->event->pointer != &pointer))
        {
            end_drag(ev->event->time_msec);
        }
    };

    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_button_event>> on_button =
        [this] (wf::input_event_signal<wlr_pointer_button_event> *ev)
    {
        if (drag && ev->event && (ev->event->pointer != &pointer))
        {
            end_drag(ev->event->time_msec);
        }
    };

    // The picture of the active phone window, when the pointer is over it (its
    // title bar is not): layout pixels.
    static std::optional<kite::phone_drag::box_t> picture_under_pointer()
    {
        wayfire_view under = wf::get_core().get_cursor_focus_view();
        auto view = wf::toplevel_cast(under);
        if (!view || !kite::is_phone_view(under) || (wf::get_core().seat->get_active_view() != under))
        {
            return std::nullopt;
        }

        auto out = view->get_output();
        if (!out)
        {
            return std::nullopt;
        }

        const auto g  = view->get_geometry();
        const auto og = out->get_layout_geometry();
        const auto m  = view->toplevel()->current().margins;
        const kite::phone_drag::box_t box{(double)(g.x + og.x + m.left), (double)(g.y + og.y + m.top),
            (double)(g.width - m.left - m.right), (double)(g.height - m.top - m.bottom)};
        const wf::pointf_t at = wf::get_core().get_cursor_position();
        if ((box.w < 64) || (box.h < 64) || !kite::phone_drag::inside(box, {at.x, at.y}, 0))
        {
            return std::nullopt;
        }

        return box;
    }

    void apply(const std::vector<kite::phone_drag::op_t>& ops, uint32_t time)
    {
        using kind = kite::phone_drag::op_kind_t;
        for (const auto& op : ops)
        {
            switch (op.kind)
            {
              case kind::PRESS:
                wf::get_core().warp_cursor({op.at.x, op.at.y});
                nudge(time);
                button(BTN_LEFT, WL_POINTER_BUTTON_STATE_PRESSED, time);
                break;

              case kind::MOVE:
                wf::get_core().warp_cursor({op.at.x, op.at.y});
                nudge(time);
                break;

              case kind::RELEASE:
                button(BTN_LEFT, WL_POINTER_BUTTON_STATE_RELEASED, time);
                break;
            }
        }
    }

    // Lift the finger (if down) and put the pointer back where it was.
    void end_drag(uint32_t time)
    {
        if (!drag)
        {
            return;
        }

        drag_idle.disconnect();
        const auto ops = drag->stop();
        drag.reset();
        apply(ops, time);
        wf::get_core().warp_cursor(drag_back);
        nudge(time);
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
