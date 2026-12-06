// kite-touch: a finger leaves no hover behind (owner, 2026-12-07: "make sure
// there is no hover thing when I use the touchscreen"). The rules, and why
// the mouse pointer's focus was the trouble, are in kite-touch-shield.hpp
// (checked by tests/touch-shield.cpp).
//
// How, in Wayfire 0.9:
//
// - Touches: wf::input_event_signal<wlr_touch_down_event> fires before
//   Wayfire handles a finger (touch.cpp: emit_device_event_signal, then
//   handle_touch_down, which finds the surface under the finger with
//   find_node_at) and wf::post_input_event_signal after it. In between the
//   shield stands aside where that finger is (kite-decor has put the cursor
//   there for the move plugin) and goes up after.
// - Plug-in order (kite-shell-config's OWN_ADDONS lists kite-touch right
//   after ipc): signals run in connection order, so these listeners run
//   after kite-decor's (it puts the cursor under the finger first) and
//   before kite-hang's, which looks up what a touch or a click lands on.
//   kite-hang also asks with the shield standing aside
//   (kite-touch-mark.hpp, find_node_under), so the order is a second guard.
//   kite-decor's post-event listener, which puts the cursor back where the
//   mouse left it, is connected while it handles the touch-down, so it runs
//   after this plug-in's: the shield is up before the cursor goes back, and
//   the surface under the resting mouse never gets an enter from a tap.
// - The shield is a scene node with no picture, at the front of the root's
//   DWIDGET layer (global coordinates, above the lock screen and every
//   output's layers), whose find_node_at answers only for the cursor's exact
//   position. Wayfire's pointer (pointer.cpp, update_cursor_position) asks
//   with exactly that position, so the shield becomes the pointer focus: the
//   surface that had it gets wl_pointer.leave (GTK drops :hover, tooltips and
//   the taskbar's preview timers stop; X11 apps get LeaveNotify; kite-decor's
//   and kite-peek's own hover goes). After adding or removing the node the
//   root is updated with INPUT_STATE, which makes the pointer look again.
// - Pointer and pen input (motion, button, axis, the touchpad's swipe, pinch
//   and hold, a pen's tip, axis, button, proximity) takes the shield down in
//   the pre-event signal, so the event, and the enter just before it, reach
//   what is under the cursor as before. These listeners are connected once,
//   in init, so they keep their place before kite-hang's; with the shield
//   down each costs one comparison.
// - While the shield is up a flag on core says so and a signal tells when it
//   changes (kite-touch-mark.hpp): kite-scale-titles shows no hover from the
//   hidden cursor's position then.
// - The cursor picture: Wayfire already hides it while touch is used and
//   shows it at the first pointer or pen event (cursor.cpp,
//   set_touchscreen_mode). kite-decor and kite-touchpad put the hidden cursor
//   back where it was after using it under the finger, so the mouse pointer
//   comes back where the mouse left it.
//
// Touchpad mode (kite-touchpad turns the screen into a touchpad, its virtual
// pointer is the pointer): touches are left alone, nothing is shielded.
//
// Battery: no timer, no polling. Per touch-down and lift a few comparisons
// and, after the down, one scene update (Wayfire looks once at what is under
// the cursor); the first pointer event after touch takes the node out (one
// more look), every other pointer event costs one comparison. Nothing else
// on a computer without a touch screen.
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include <wayfire/config/config-manager.hpp>
#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/output-layout.hpp>
#include <wayfire/output.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/scene-input.hpp>
#include <wayfire/scene-operations.hpp>
#include <wayfire/scene-render.hpp>
#include <wayfire/scene.hpp>
#include <wayfire/signal-definitions.hpp>

#include <wlr/types/wlr_output_layout.h>
#include <wlr/types/wlr_touch.h>

#include "kite-touch-mark.hpp"
#include "kite-touch-shield.hpp"

namespace kite
{
/** Input only: it is what lies under the cursor while the shield is up. */
class shield_node_t : public wf::scene::node_t
{
  public:
    explicit shield_node_t(const touch_shield_t& rules) : node_t(false), rules(rules)
    {}

    std::string stringify() const override
    {
        return "kite-touch shield";
    }

    std::optional<wf::scene::input_node_t> find_node_at(const wf::pointf_t& at) override
    {
        const auto c = wf::get_core().get_cursor_position();
        if (touch::standing_aside() || !rules.hits({at.x, at.y}, {c.x, c.y}))
        {
            return {};
        }

        wf::scene::input_node_t result;
        result.node = this;
        result.local_coords = {0, 0};
        return result;
    }

    // The pointer's enter, motion and leave go to the default no-op
    // interaction; buttons never arrive (the shield comes down first).

    wf::geometry_t get_bounding_box() override
    {
        return {0, 0, 0, 0};
    }

    void gen_render_instances(std::vector<wf::scene::render_instance_uptr>&,
        wf::scene::damage_callback, wf::output_t*) override
    {}

  private:
    const touch_shield_t& rules;
};

class touch_plugin_t : public wf::plugin_interface_t
{
    touch_shield_t rules;
    std::shared_ptr<shield_node_t> node;

  public:
    void init() override
    {
        node = std::make_shared<shield_node_t>(rules);
        auto& core = wf::get_core();
        core.connect(&on_down);
        core.connect(&on_down_done);
        core.connect(&on_up);
        core.connect(&on_up_done);
        core.connect(&on_motion);
        core.connect(&on_motion_absolute);
        core.connect(&on_button);
        core.connect(&on_axis);
        core.connect(&on_swipe);
        core.connect(&on_pinch);
        core.connect(&on_hold);
        core.connect(&on_tip);
        core.connect(&on_tool_axis);
        core.connect(&on_tool_button);
        core.connect(&on_proximity);
    }

    void fini() override
    {
        on_down.disconnect();
        on_down_done.disconnect();
        on_up.disconnect();
        on_up_done.disconnect();
        on_motion.disconnect();
        on_motion_absolute.disconnect();
        on_button.disconnect();
        on_axis.disconnect();
        on_swipe.disconnect();
        on_pinch.disconnect();
        on_hold.disconnect();
        on_tip.disconnect();
        on_tool_axis.disconnect();
        on_tool_button.disconnect();
        on_proximity.disconnect();
        rules.reset();
        sync();
    }

    bool is_unloadable() override
    {
        return true;
    }

  private:
    static bool touchpad_mode()
    {
        auto mode = wf::get_core().config.get_option<std::string>("kite-touchpad/mode");
        return mode && (mode->get_value() == "touchpad");
    }

    /** The scene and the flag on core follow the rules; then the pointer
     *  looks again at what is under the cursor. */
    void sync()
    {
        auto& core = wf::get_core();
        const bool up = rules.is_raised();
        const bool was = core.has_data(touch::SHIELD_UP);
        if (up && !node->parent())
        {
            wf::scene::add_front(core.scene()->layers[(int)wf::scene::layer::DWIDGET], node);
        } else if (!up && node->parent())
        {
            wf::scene::remove_child(node);
        }

        if (up && !was)
        {
            core.store_data(std::make_unique<touch::flag_t>(), touch::SHIELD_UP);
        } else if (!up && was)
        {
            core.erase_data(touch::SHIELD_UP);
        }

        wf::scene::update(wf::get_core().scene(), wf::scene::update_flag::INPUT_STATE);
        if (up != was)
        {
            touch::shield_signal ev;
            ev.up = up;
            core.emit(&ev);
        }
    }

    /** Where a finger came down, in the output layout, as kite-decor and
     *  kite-hang work it out (Wayfire has not registered the finger yet). */
    static std::optional<touch_shield_t::point_t> touch_point(wlr_touch_down_event *e)
    {
        if (!e->touch)
        {
            return {};
        }

        auto *layout = wf::get_core().output_layout.get();
        wlr_output *mapped = nullptr;
        if (e->touch->output_name)
        {
            for (auto *o : layout->get_outputs())
            {
                if (o->handle && (std::string(o->handle->name) == e->touch->output_name))
                {
                    mapped = o->handle;
                }
            }
        }

        wlr_box box{};
        wlr_output_layout_get_box(layout->get_handle(), mapped, &box);
        if (wlr_box_empty(&box))
        {
            return {};
        }

        return touch_shield_t::point_t{box.x + e->x * box.width, box.y + e->y * box.height};
    }

    /** A mouse, touchpad or pen event, or kite-touchpad's right click. */
    void pointer_input()
    {
        if (rules.pointer_input())
        {
            sync();
        }
    }

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_down_event>> on_down =
        [this] (wf::input_event_signal<wlr_touch_down_event> *ev)
    {
        if (!ev->event || (ev->mode == wf::input_event_processing_mode_t::IGNORE) || touchpad_mode())
        {
            return;
        }

        if (auto at = touch_point(ev->event))
        {
            rules.finger_down(ev->event->touch_id, *at);
        } else
        {
            rules.finger_down(ev->event->touch_id);
        }
    };

    wf::signal::connection_t<wf::post_input_event_signal<wlr_touch_down_event>> on_down_done =
        [this] (wf::post_input_event_signal<wlr_touch_down_event>*)
    {
        if (rules.down_done())
        {
            sync();
        }
    };

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_up_event>> on_up =
        [this] (wf::input_event_signal<wlr_touch_up_event> *ev)
    {
        if (ev->event)
        {
            rules.finger_up(ev->event->touch_id);
        }
    };

    wf::signal::connection_t<wf::post_input_event_signal<wlr_touch_up_event>> on_up_done =
        [this] (wf::post_input_event_signal<wlr_touch_up_event>*)
    {
        if (rules.up_done())
        {
            sync();
        }
    };

    // Connected once, in init: a comparison per event while the shield is down.
    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_motion_event>> on_motion =
        [this] (auto) { pointer_input(); };
    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_motion_absolute_event>> on_motion_absolute =
        [this] (auto) { pointer_input(); };
    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_button_event>> on_button =
        [this] (auto) { pointer_input(); };
    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_axis_event>> on_axis =
        [this] (auto) { pointer_input(); };
    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_swipe_begin_event>> on_swipe =
        [this] (auto) { pointer_input(); };
    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_pinch_begin_event>> on_pinch =
        [this] (auto) { pointer_input(); };
    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_hold_begin_event>> on_hold =
        [this] (auto) { pointer_input(); };
    wf::signal::connection_t<wf::input_event_signal<wlr_tablet_tool_tip_event>> on_tip =
        [this] (auto) { pointer_input(); };
    wf::signal::connection_t<wf::input_event_signal<wlr_tablet_tool_axis_event>> on_tool_axis =
        [this] (auto) { pointer_input(); };
    wf::signal::connection_t<wf::input_event_signal<wlr_tablet_tool_button_event>> on_tool_button =
        [this] (auto) { pointer_input(); };
    wf::signal::connection_t<wf::input_event_signal<wlr_tablet_tool_proximity_event>> on_proximity =
        [this] (auto) { pointer_input(); };
};
}

DECLARE_WAYFIRE_PLUGIN(kite::touch_plugin_t);
