// The menus and tooltips a window has open (xdg pop-ups, those of its dialogs too): they are in a layer of the screen
// and not in their window, so whoever takes a window away, or wants the keyboard for it, closes them.
// Needs xdg-shell-protocol.h (meson.build).
#pragma once

#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/scene-operations.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/view-helpers.hpp>
#include <wayfire/view.hpp>

#include <wlr/types/wlr_xdg_shell.h>

#include <memory>
#include <vector>

namespace kite
{
inline std::vector<std::shared_ptr<wf::view_interface_t>> menus_of(wayfire_toplevel_view window)
{
    std::vector<std::shared_ptr<wf::view_interface_t>> menus;
    for (auto& view : wf::get_core().get_all_views())
    {
        auto surface = view->is_mapped() ? view->get_wlr_surface() : nullptr;
        auto popup   = surface ? wlr_xdg_popup_try_from_wlr_surface(surface) : nullptr;
        while (popup && popup->parent)
        {
            if (auto up = wlr_xdg_popup_try_from_wlr_surface(popup->parent))
            {
                popup = up;
                continue;
            }

            auto parent = wf::toplevel_cast(wf::wl_surface_to_wayfire_view(popup->parent->resource));
            if (parent && (wf::find_topmost_parent(parent) == wf::find_topmost_parent(window)))
            {
                menus.push_back(view->shared_from_this());
            }

            break;
        }
    }

    return menus;
}

/** They are not seen any more at once, and closed on the next idle. How many. */
inline int close_menus(wayfire_toplevel_view window)
{
    const auto menus = menus_of(window);
    for (auto& menu : menus)
    {
        wf::scene::set_node_enabled(menu->get_root_node(), false);
        menu->close();
    }

    return menus.size();
}
}
