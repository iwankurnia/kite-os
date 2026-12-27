// One press and release of a key for the app in front, through the seat (kite-edge's Back, and Back and Reload on a
// web app's title bar). The keys of a multimedia keyboard are used, KEY_BACK and KEY_REFRESH: every evdev keymap has
// them as XF86Back and XF86Reload, whatever the person's layout, and no letter or modifier is involved.
#pragma once

#include <linux/input-event-codes.h>
#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>
#include <wayfire/view-helpers.hpp>

namespace kite
{
// Only when TARGET (or a dialog of it, unless ITSELF) really has the keyboard: a grab or the shell may have kept it, and
// a stray key must reach nobody else. Whether it was sent.
inline bool press_app_key(wayfire_toplevel_view target, uint32_t key, bool itself = false)
{
    auto seat = wf::get_core().get_current_seat();
    if (!target || !seat || !seat->keyboard_state.focused_surface)
    {
        return false;
    }

    auto root = wlr_surface_get_root_surface(seat->keyboard_state.focused_surface);
    auto has  = wf::toplevel_cast(wf::wl_surface_to_wayfire_view(root ? root->resource : nullptr));
    if (!has || (itself ? (has != target) : (wf::find_topmost_parent(has) != wf::find_topmost_parent(target))))
    {
        return false;
    }

    const uint32_t now = wf::get_current_time();
    wlr_seat_keyboard_notify_key(seat, now, key, WL_KEYBOARD_KEY_STATE_PRESSED);
    wlr_seat_keyboard_notify_key(seat, now, key, WL_KEYBOARD_KEY_STATE_RELEASED);
    return true;
}
}
