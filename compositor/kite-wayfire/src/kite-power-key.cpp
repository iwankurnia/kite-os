// kite-power-key: the power button for the shell, and the screen switched off
// on request (owner, 2026-12-12).
//
// The shell (kiteshell/power.py) decides what a press, two presses or a hold
// of the power button does. It needs two things Wayfire's own key bindings do
// not give it:
//
// - whether the screen was off when the button was pressed. Wayfire's idle
//   plug-in switches the screen back on with the press's own activity, before
//   a key binding fires; this plug-in sees the key first (input_event_signal
//   comes before the seat's activity) and says so with the press;
// - how long the button was held, from the key events' own times. A button
//   whose driver sends down and up together (ACPI's Power Button and
//   intel-hid, as on the owner's Fujitsu) reads 0 ms: that computer cannot
//   report a hold, and the shell learns so.
//
// It also switches every screen off on request (DPMS, as Wayfire's idle
// plug-in does) and back on with the next input: a key, the pointer or a
// touch (seat activity), but not the power key's own release nor anything
// within 300 ms (kite-power-key-state.hpp).
//
// While a watcher is connected the power key goes to the watchers only
// (IGNOREd for Wayfire's bindings and the apps). Without one it is left as it
// was, so the shell's older key binding and logind work as before.
//
// IPC (wayfire's ipc plug-in):
//   kite-power-key/watch       {}: {"result": "ok", "screen_off": bool}; this
//                              connection then receives
//                              {"event": "kite-power-key/press", "screen_was_off": bool}
//                              {"event": "kite-power-key/release", "held_ms": int (-1: no press seen)}
//   kite-power-key/screen-off  {}: every screen off until the next input
//   kite-power-key/state       {}: {"screen_off": bool (any screen in DPMS), "down": bool}
//
// Cost: one comparison per key event; a handler for seat activity only while
// a screen this plug-in switched off is off. No timer.
#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/output-layout.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/util.hpp>

#include <linux/input-event-codes.h>

#include <set>

#include "kite-power-key-state.hpp"

namespace kite
{
class kite_power_key_t : public wf::plugin_interface_t
{
  public:
    void init() override
    {
        ipc->register_method("kite-power-key/watch", on_watch);
        ipc->register_method("kite-power-key/screen-off", on_screen_off);
        ipc->register_method("kite-power-key/state", on_state);
        ipc->connect(&on_client_gone);
        wf::get_core().connect(&on_key);
    }

    void fini() override
    {
        if (state.is_off())
        {
            set_source(wf::OUTPUT_IMAGE_SOURCE_DPMS, wf::OUTPUT_IMAGE_SOURCE_SELF);
            state.woke();
        }

        on_key.disconnect();
        on_activity.disconnect();
        ipc->unregister_method("kite-power-key/watch");
        ipc->unregister_method("kite-power-key/screen-off");
        ipc->unregister_method("kite-power-key/state");
        watchers.clear();
    }

    bool is_unloadable() override
    {
        return true;
    }

  private:
    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> ipc;
    std::set<wf::ipc::client_interface_t*> watchers;
    power_key_state_t state;

    // Is any screen switched off (by this plug-in or Wayfire's idle timer)?
    static bool any_off()
    {
        for (auto& entry : wf::get_core().output_layout->get_current_configuration())
        {
            if (entry.second.source == wf::OUTPUT_IMAGE_SOURCE_DPMS)
            {
                return true;
            }
        }

        return false;
    }

    // Every output whose source is FROM gets TO (Wayfire's idle plug-in does
    // the same for its own timer).
    static void set_source(wf::output_image_source_t from, wf::output_image_source_t to)
    {
        auto config = wf::get_core().output_layout->get_current_configuration();
        bool changed = false;
        for (auto& entry : config)
        {
            if (entry.second.source == from)
            {
                entry.second.source = to;
                changed = true;
            }
        }

        if (changed)
        {
            wf::get_core().output_layout->apply_configuration(config);
        }
    }

    void send(const nlohmann::json& event)
    {
        for (auto c : watchers)
        {
            c->send_json(event);
        }
    }

    // ------------------------------------------------------------ the key --

    wf::signal::connection_t<wf::input_event_signal<wlr_keyboard_key_event>> on_key =
        [this] (wf::input_event_signal<wlr_keyboard_key_event> *ev)
    {
        if (!ev->event || (ev->event->keycode != KEY_POWER))
        {
            return;
        }

        nlohmann::json event;
        if (ev->event->state == WL_KEYBOARD_KEY_STATE_PRESSED)
        {
            event["event"] = "kite-power-key/press";
            event["screen_was_off"] = any_off();
            state.press(ev->event->time_msec);
        } else
        {
            event["event"]   = "kite-power-key/release";
            event["held_ms"] = state.release(ev->event->time_msec);
        }

        if (!watchers.empty())
        {
            send(event);
            ev->mode = wf::input_event_processing_mode_t::IGNORE;
        }
    };

    // ------------------------------------------------------ the screen off --

    wf::signal::connection_t<wf::seat_activity_signal> on_activity = [this] (wf::seat_activity_signal*)
    {
        if (!state.is_off())
        {
            on_activity.disconnect();
            return;
        }

        if (!any_off())
        {
            // Back on already (Wayfire's idle plug-in, a new output).
            state.woke();
            on_activity.disconnect();
            return;
        }

        if (state.wakes(wf::get_current_time()))
        {
            set_source(wf::OUTPUT_IMAGE_SOURCE_DPMS, wf::OUTPUT_IMAGE_SOURCE_SELF);
            on_activity.disconnect();
        }
    };

    nlohmann::json state_json()
    {
        nlohmann::json out;
        out["result"]     = "ok";
        out["screen_off"] = any_off();
        out["down"]       = state.is_down();
        return out;
    }

    wf::ipc::method_callback on_screen_off = [this] (nlohmann::json)
    {
        set_source(wf::OUTPUT_IMAGE_SOURCE_SELF, wf::OUTPUT_IMAGE_SOURCE_DPMS);
        state.switched_off(wf::get_current_time());
        if (!on_activity.is_connected())
        {
            wf::get_core().connect(&on_activity);
        }

        return state_json();
    };

    wf::ipc::method_callback on_state = [this] (nlohmann::json)
    {
        return state_json();
    };

    wf::ipc::method_callback_full on_watch = [this] (nlohmann::json, wf::ipc::client_interface_t *client)
    {
        watchers.insert(client);
        return state_json();
    };

    wf::signal::connection_t<wf::ipc::client_disconnected_signal> on_client_gone =
        [this] (wf::ipc::client_disconnected_signal *ev) { watchers.erase(ev->client); };
};
}

DECLARE_WAYFIRE_PLUGIN(kite::kite_power_key_t);
