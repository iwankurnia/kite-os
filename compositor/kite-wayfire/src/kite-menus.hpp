// The pop-ups a window has open (those of its dialogs too): menus, which take the keyboard (a grab), and tooltips and
// bubbles, which do not (Brave asks for a site's permissions in one). Whoever takes a window away, or wants the keyboard
// for it, closes its menus. The others go where their window goes (Wayfire's patch 39).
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
inline std::vector<std::shared_ptr<wf::view_interface_t>> popups_of(wayfire_toplevel_view window, bool only_menus)
{
    std::vector<std::shared_ptr<wf::view_interface_t>> popups;
    for (auto& view : wf::get_core().get_all_views())
    {
        auto surface = view->is_mapped() ? view->get_wlr_surface() : nullptr;
        auto popup   = surface ? wlr_xdg_popup_try_from_wlr_surface(surface) : nullptr;
        bool grabs   = false;
        while (popup && popup->parent)
        {
            grabs = grabs || popup->seat;
            if (auto up = wlr_xdg_popup_try_from_wlr_surface(popup->parent))
            {
                popup = up;
                continue;
            }

            auto parent = wf::toplevel_cast(wf::wl_surface_to_wayfire_view(popup->parent->resource));
            if (parent && (grabs || !only_menus) && (wf::find_topmost_parent(parent) == wf::find_topmost_parent(window)))
            {
                popups.push_back(view->shared_from_this());
            }

            break;
        }
    }

    return popups;
}

/** They are not seen any more at once, and closed on the next idle. How many. */
inline int close_menus(wayfire_toplevel_view window)
{
    const auto menus = popups_of(window, true);
    for (auto& menu : menus)
    {
        wf::scene::set_node_enabled(menu->get_root_node(), false);
        menu->close();
    }

    return menus.size();
}
}
