// kite-place: keeps every window's title bar on screen (Wayland's version of
// the X11 desktop's kite-window-guard).
//
//   1. A window that opens taller or wider than the work area (the screen
//      minus the taskbar's exclusive zone) is resized to fit it, never below
//      its minimum size, and centred; if even its minimum size does not fit,
//      its top-left corner goes to the work area's top-left, so the title bar
//      shows.
//   2. For every floating window, client-side or server-side decorated: the
//      top edge is never above the work area, the top 32 px never below it,
//      and at least keep_visible (100) px of its width stays inside it (the
//      work area of the desktop the window is on, not of the one on screen).
//      This is checked when it opens, when its geometry changes (the app resizes
//      itself or asks to move), when it changes output, and when the work
//      area changes.
//   3. While the user drags a window (the move plug-in), it may leave the
//      sides and the bottom; only its title bar may not go above the top.
//   4. Maximised, tiled, full screen and minimised windows are left alone.
//
// Wayfire's place plug-in still does the first centring; this corrects after
// it, on the next idle. No per-frame work: only map, geometry, output and
// work area signals.
#include <wayfire/core.hpp>
#include <wayfire/option-wrapper.hpp>
#include <wayfire/output-layout.hpp>
#include <wayfire/output.hpp>
#include <wayfire/per-output-plugin.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/toplevel.hpp>
#include <wayfire/util.hpp>
#include <wayfire/workarea.hpp>
#include <wayfire/workspace-set.hpp>

#include <algorithm>
#include <chrono>
#include <memory>
#include <vector>

namespace kite
{
namespace
{
constexpr int KEEP_TOP = 32; // the title bar's height that must stay above the bottom

// Set on a window that was resized to fit when it opened: the next geometry
// change (the app's answer) centres it again.
struct fitting_t : public wf::custom_data_t
{
    wf::dimensions_t before;  // the size it had before the fit
    std::chrono::steady_clock::time_point asked = std::chrono::steady_clock::now();

    // Still waiting for the app's answer (it has 2 s to give one).
    bool waiting(wf::dimensions_t now) const
    {
        return (now.width == before.width) && (now.height == before.height) &&
               (std::chrono::steady_clock::now() - asked < std::chrono::seconds(2));
    }
};
}

class kite_place_t : public wf::plugin_interface_t, private wf::per_output_tracker_mixin_t<>
{
    wf::option_wrapper_t<int> keep_visible{"kite-place/keep_visible"};

    std::vector<std::weak_ptr<wf::view_interface_t>> just_mapped;
    wf::wl_idle_call after_place;
    bool correcting = false;

  public:
    void init() override
    {
        after_place.set_callback([this] () { fit_new_windows(); });
        init_output_tracking();
    }

    void fini() override
    {
        fini_output_tracking();
        after_place.disconnect();
        just_mapped.clear();
        for (auto& view : wf::get_core().get_all_views())
        {
            view->erase_data<fitting_t>();
        }
    }

    void handle_new_output(wf::output_t *output) override
    {
        output->connect(&on_mapped);
        output->connect(&on_geometry);
        output->connect(&on_workarea);
        output->connect(&on_set_output);
    }

    void handle_output_removed(wf::output_t*) override
    {}

  private:
    static bool floating(wayfire_toplevel_view view)
    {
        return view && view->is_mapped() && view->get_output() && !view->minimized &&
               !view->pending_fullscreen() && !view->pending_tiled_edges() &&
               (view->role == wf::VIEW_ROLE_TOPLEVEL);
    }

    wf::signal::connection_t<wf::view_mapped_signal> on_mapped = [this] (wf::view_mapped_signal *ev)
    {
        if (wf::toplevel_cast(ev->view))
        {
            just_mapped.push_back(ev->view->weak_from_this());
            after_place.run_once();
        }
    };

    wf::signal::connection_t<wf::view_geometry_changed_signal> on_geometry =
        [this] (wf::view_geometry_changed_signal *ev)
    {
        guard(wf::toplevel_cast(ev->view));
    };

    wf::signal::connection_t<wf::view_set_output_signal> on_set_output =
        [this] (wf::view_set_output_signal *ev)
    {
        guard(wf::toplevel_cast(ev->view));
    };

    wf::signal::connection_t<wf::workarea_changed_signal> on_workarea =
        [this] (wf::workarea_changed_signal *ev)
    {
        for (auto& view : ev->output->wset()->get_views(wf::WSET_MAPPED_ONLY))
        {
            guard(view);
        }
    };

    // Rule 1, after the place plug-in has put the new windows somewhere.
    void fit_new_windows()
    {
        auto list = std::move(just_mapped);
        just_mapped.clear();
        for (auto& weak : list)
        {
            auto view = wf::toplevel_cast(weak.lock().get());
            if (!floating(view))
            {
                continue;
            }

            const auto wa = view->get_output()->workarea->get_workarea();
            const auto g  = view->get_pending_geometry();
            if ((g.width <= wa.width) && (g.height <= wa.height))
            {
                guard(view);
                continue;
            }

            // The smallest the app accepts, with the frame around it.
            const auto& margins = view->toplevel()->pending().margins;
            const auto min = view->toplevel()->get_min_size();
            const int min_w = std::max(1, min.width) + margins.left + margins.right;
            const int min_h = std::max(1, min.height) + margins.top + margins.bottom;

            wf::geometry_t fit;
            fit.width  = std::max(std::min(g.width, wa.width), min_w);
            fit.height = std::max(std::min(g.height, wa.height), min_h);
            fit.x = place_axis(wa.x, wa.width, fit.width);
            fit.y = place_axis(wa.y, wa.height, fit.height);
            auto data = std::make_unique<fitting_t>();
            data->before = wf::dimensions(view->get_geometry());
            view->store_data(std::move(data));
            correcting = true;
            view->set_geometry(fit);
            correcting = false;
        }
    }

    // Centred when it fits, else from the start of the work area.
    static int place_axis(int start, int room, int size)
    {
        return (size <= room) ? start + (room - size) / 2 : start;
    }

    // Rules 2 and 3.
    void guard(wayfire_toplevel_view view)
    {
        if (correcting || !floating(view))
        {
            return;
        }

        auto output = view->get_output();
        if (output->is_plugin_active("resize"))
        {
            return; // the user is resizing it; checked again on the next change
        }

        const bool dragging = output->is_plugin_active("move");
        const auto g = view->get_geometry();
        // The work area of the desktop (workspace) the window is on: its
        // coordinates are relative to the one on screen, so a window on
        // another desktop is kept inside that desktop, never pulled onto this
        // one (switching desktops moves every window by a screen's width).
        auto wa = output->workarea->get_workarea();
        if (auto wset = output->wset())
        {
            const auto screen = output->get_screen_size();
            const auto mine   = wset->get_view_main_workspace(view);
            const auto here   = wset->get_current_workspace();
            wa.x += (mine.x - here.x) * screen.width;
            wa.y += (mine.y - here.y) * screen.height;
        }

        int x = g.x, y = g.y;

        if (auto fit = view->get_data<fitting_t>(); fit && !dragging &&
            !fit->waiting(wf::dimensions(g)))
        {
            // The app has answered the fit (or never will): centre what it chose.
            const bool answered = (g.width != fit->before.width) || (g.height != fit->before.height);
            view->erase_data<fitting_t>();
            if (answered)
            {
                x = place_axis(wa.x, wa.width, g.width);
                y = place_axis(wa.y, wa.height, g.height);
            }
        }

        // Never above the top.
        y = std::max(y, wa.y);
        if (!dragging)
        {
            // The title bar stays above the bottom, and some of the width
            // stays inside on the left and the right.
            y = std::min(y, std::max(wa.y, wa.y + wa.height - KEEP_TOP));
            const int keep = std::min(std::max(1, (int)keep_visible), g.width);
            x = std::max(x, wa.x + keep - g.width);
            x = std::min(x, wa.x + wa.width - keep);
        }

        if ((x != g.x) || (y != g.y))
        {
            correcting = true;
            view->move(x, y);
            correcting = false;
        }
    }
};
}

DECLARE_WAYFIRE_PLUGIN(kite::kite_place_t);
