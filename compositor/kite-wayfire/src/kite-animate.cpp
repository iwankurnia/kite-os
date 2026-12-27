// kite-animate: Windows 11's window motion for Wayfire 0.9 (KiteOS).
//
//   open      grows from start_scale (0.92) to full size around the centre
//             while fading in, open_duration (180 ms)
//   close     shrinks to start_scale while fading out, close_duration (150 ms)
//   minimise  shrinks and moves towards the taskbar button (the minimise hint
//             a panel sets through foreign-toplevel; bottom centre without
//             one) while fading, minimize_duration (220 ms); restore reverses
//   menus     unmanaged surfaces (menus, tooltips): a fade, menu_duration
//
// Shell surfaces (layer-shell) are left alone: they animate themselves.
// Maximise and snapping are the grid plug-in's (type = crossfade).
//
// Even steps: every frame stands for a whole number of refreshes after the one
// before (kite-beat.hpp), whenever its painting began; "kite-animate/frames"
// over IPC says how many came late.
//
// Battery: nothing runs while no window animates. An animation connects one
// pre-render hook to its view's output and damages only that view; the hook
// is removed the frame the animation ends.
//
// Safety: an animation holds a reference to its view, so a view that is
// destroyed mid-animation stays valid until the animation is dropped; it is
// dropped when the view leaves its output, when the output goes away, when
// the view unmaps during anything but its close animation, and when the
// plug-in unloads. A second animation on the same view starts from the pose
// the first one had reached. Animations are never freed from inside their own
// hook or signal handlers: finished ones are collected on the next idle.
#include <wayfire/core.hpp>
#include <wayfire/opengl.hpp>
#include <wayfire/option-wrapper.hpp>
#include <wayfire/output-layout.hpp>
#include <wayfire/output.hpp>
#include <wayfire/per-output-plugin.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/render-manager.hpp>
#include <wayfire/scene-operations.hpp>
#include <wayfire/scene-render.hpp>
#include <wayfire/scene.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>
#include <wayfire/util/log.hpp>
#include <wayfire/view-transform.hpp>
#include <wayfire/view.hpp>
#include <wayfire/workspace-set.hpp>

#include <algorithm>
#include <functional>
#include <memory>
#include <string>
#include <vector>

#ifdef KITE_HAVE_IPC
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#endif

#include "kite-away-mark.hpp"
#include "kite-beat.hpp"
#include "kite-menus.hpp"
#include "kite-easing.hpp"

// -DKITE_ANIMATE_VERBOSE logs every animation's start and end (for the rig).
#ifdef KITE_ANIMATE_VERBOSE
    #define KITE_LOG(...) LOGI(__VA_ARGS__)
#else
    #define KITE_LOG(...) LOGD(__VA_ARGS__)
#endif

namespace kite
{
namespace
{
const std::string DATA_NAME   = "kite-animate";
const std::string TRANSFORMER = "kite-animate";

// Where a window is drawn relative to where it really is.
struct pose_t
{
    double scale = 1.0;
    double alpha = 1.0;
    double dx    = 0.0;
    double dy    = 0.0;
};

pose_t mix(const pose_t& a, const pose_t& b, double p)
{
    return {
        a.scale + (b.scale - a.scale) * p,
        a.alpha + (b.alpha - a.alpha) * p,
        a.dx + (b.dx - a.dx) * p,
        a.dy + (b.dy - a.dy) * p,
    };
}

enum class kind_t
{
    SHOW,
    CLOSE,
    MINIMIZE,
};

// The picture of a closing window, shown in its place while it fades: its
// surfaces may be gone already.
class snapshot_node_t : public wf::scene::node_t
{
  public:
    explicit snapshot_node_t(wayfire_view view) : node_t(false)
    {
        view->take_snapshot(picture);
        box = view->get_surface_root_node()->get_bounding_box();
    }

    ~snapshot_node_t() override
    {
        OpenGL::render_begin();
        picture.release();
        OpenGL::render_end();
    }

    snapshot_node_t(const snapshot_node_t&) = delete;
    snapshot_node_t& operator =(const snapshot_node_t&) = delete;

    wf::geometry_t get_bounding_box() override
    {
        return box;
    }

    std::string stringify() const override
    {
        return "kite-animate snapshot";
    }

    void gen_render_instances(std::vector<wf::scene::render_instance_uptr>& instances,
        wf::scene::damage_callback push_damage, wf::output_t *shown_on) override
    {
        instances.push_back(std::make_unique<instance_t>(this, push_damage, shown_on));
    }

  private:
    wf::render_target_t picture;
    wf::geometry_t box;

    class instance_t : public wf::scene::simple_render_instance_t<snapshot_node_t>
    {
      public:
        using simple_render_instance_t::simple_render_instance_t;

        void render(const wf::render_target_t& target, const wf::region_t& region) override
        {
            OpenGL::render_begin(target);
            for (const auto& rect : region)
            {
                target.logic_scissor(wlr_box_from_pixman_box(rect));
                OpenGL::render_texture(self->picture.tex, target, self->box);
            }

            OpenGL::render_end();
        }
    };
};

// One view's animation. Stored on the view as custom data; it keeps the view
// drawn (and alive) until it is erased.
class window_animation_t : public wf::custom_data_t
{
  public:
    window_animation_t(wayfire_view v, beats_t& beats, std::function<void(wayfire_view)> when_done) :
        view(v->shared_from_this()), beats(beats), done(std::move(when_done))
    {
        transformer = std::make_shared<wf::scene::view_2d_transformer_t>(v);
        view->get_transformed_node()->add_transformer(transformer, wf::TRANSFORMER_HIGHLEVEL,
            TRANSFORMER);
        // Keeps a closing or minimising view drawn: core disables the node.
        wf::scene::set_node_enabled(view->get_root_node(), true);
        view->connect(&on_set_output);
        view->connect(&on_unmapped);
        KITE_LOG("kite-animate: start ", view->get_id());
    }

    ~window_animation_t() override
    {
        attach(nullptr);
        on_set_output.disconnect();
        on_unmapped.disconnect();
        drop_snapshot();
        view->get_transformed_node()->rem_transformer(transformer);
        wf::scene::set_node_enabled(view->get_root_node(), false);
        damage_touched();
        KITE_LOG("kite-animate: drop ", view->get_id());
    }

    window_animation_t(const window_animation_t&) = delete;
    window_animation_t& operator =(const window_animation_t&) = delete;

    // The pose the view was last drawn in.
    pose_t current() const
    {
        return finished ? to : drawn;
    }

    void run(kind_t new_kind, const pose_t& start, const pose_t& end, int duration_ms)
    {
        kind     = new_kind;
        from     = start;
        to       = end;
        length   = std::max(1, duration_ms);
        began    = beats.time.now();
        finished = false;
        if (kind == kind_t::CLOSE)
        {
            take_snapshot();
        } else
        {
            drop_snapshot();
        }

        apply(from);
        attach(view->get_output());
        if (!output)
        {
            finish();
        }
    }

    bool is_finished() const
    {
        return finished;
    }

    // The output is going away: never touch it again.
    void forget_output(wf::output_t *wo)
    {
        if (damage_on == wo)
        {
            damage_on = nullptr;
        }

        if (output == wo)
        {
            attach(nullptr);
        }
    }

    bool is_minimizing() const
    {
        return !finished && (kind == kind_t::MINIMIZE);
    }

    // A pop-up that comes back with its WINDOW waits for that as well.
    void wait_with(wayfire_view window)
    {
        with = window->weak_from_this();
    }

    // The pose the animation is heading for.
    pose_t target() const
    {
        return to;
    }

    wf::output_t *get_output() const
    {
        return output;
    }

  private:
    std::shared_ptr<wf::view_interface_t> view;
    std::weak_ptr<wf::view_interface_t> with;
    beats_t& beats;
    std::function<void(wayfire_view)> done;
    std::shared_ptr<wf::scene::view_2d_transformer_t> transformer;
    std::shared_ptr<snapshot_node_t> snapshot;
    wf::output_t *output = nullptr;
    // The output last animated on, and the area drawn on there.
    wf::output_t *damage_on = nullptr;
    wf::region_t touched;

    kind_t kind = kind_t::SHOW;
    pose_t from, to, drawn;
    int length = 1;
    double began  = 0;
    bool finished = false;

    static const char *name_of(kind_t kind)
    {
        return (kind == kind_t::SHOW) ? "open" : (kind == kind_t::CLOSE) ? "close" : "minimise";
    }

    void apply(const pose_t& pose)
    {
        drawn = pose;
        auto node = view->get_transformed_node();
        node->begin_transform_update();
        transformer->scale_x = pose.scale;
        transformer->scale_y = pose.scale;
        transformer->alpha   = pose.alpha;
        transformer->translation_x = pose.dx;
        transformer->translation_y = pose.dy;
        node->end_transform_update();
        touched |= node->get_bounding_box();
    }

    // Repaints everything the animation drew on, once, when it is dropped, so
    // that no stale picture of the window can stay behind.
    void damage_touched()
    {
        if (!damage_on || touched.empty())
        {
            return;
        }

        for (auto wo : wf::get_core().output_layout->get_outputs())
        {
            if (wo == damage_on)
            {
                wo->render->damage(touched);
                break;
            }
        }
    }

    // Runs before each frame of the output while the animation lasts.
    wf::effect_hook_t step = [this] ()
    {
        if (finished)
        {
            return;
        }

        auto window = with.lock();
        if ((kind == kind_t::SHOW) && (window ? window : view)->has_data(kite::away::WAKING))
        {
            // Nobody saw it, so it did not draw: not before it has (nothing is
            // shown yet, a movement begins at no opacity).
            began = beats.of(output).frame();
        }

        const double t = std::clamp((beats.of(output).frame() - began) / length, 0.0, 1.0);
        apply(mix(from, to, windows_decelerate(t)));
        if (t >= 1.0)
        {
            finish();
        }
    };

    // Stops the frame hook and asks the plug-in to drop the animation on the
    // next idle (never from inside the hook or a signal handler).
    void finish()
    {
        if (finished)
        {
            return;
        }

        finished = true;
        attach(nullptr);
        done(view.get());
    }

    void attach(wf::output_t *new_output)
    {
        if (output == new_output)
        {
            return;
        }

        if (output)
        {
            output->render->rem_effect(&step);
            beats.of(output).end();
        }

        output = new_output;
        if (output)
        {
            damage_on = output;
            beats.of(output).begin(name_of(kind));
            output->render->add_effect(&step, wf::OUTPUT_EFFECT_PRE);
            output->render->schedule_redraw();
        }
    }

    void take_snapshot()
    {
        if (snapshot)
        {
            return;
        }

        auto parent = dynamic_cast<wf::scene::floating_inner_node_t*>(
            view->get_surface_root_node()->parent());
        if (!parent)
        {
            return;
        }

        snapshot = std::make_shared<snapshot_node_t>(view.get());
        wf::scene::add_front(
            std::dynamic_pointer_cast<wf::scene::floating_inner_node_t>(parent->shared_from_this()),
            snapshot);
    }

    void drop_snapshot()
    {
        if (snapshot)
        {
            wf::scene::remove_child(snapshot);
            snapshot.reset();
        }
    }

    wf::signal::connection_t<wf::view_set_output_signal> on_set_output =
        [this] (wf::view_set_output_signal*)
    {
        if (finished)
        {
            return;
        }

        if (!view->get_output())
        {
            finish();
            return;
        }

        attach(view->get_output());
    };

    // A view that unmaps without the pre-unmap signal (or during its opening)
    // is not animated further: its surfaces are gone.
    wf::signal::connection_t<wf::view_unmapped_signal> on_unmapped =
        [this] (wf::view_unmapped_signal*)
    {
        if (kind != kind_t::CLOSE)
        {
            apply(pose_t{});
            finish();
        }
    };
};

pose_t hidden_pose(double scale)
{
    return {scale, 0.0, 0.0, 0.0};
}

// The picture of a window that kite-away takes off the screen: it closes, as
// far as one can see. The window itself is gone from the scene at once, so this
// has nothing to do with it any more.
class ghost_t : public wf::scene::node_t
{
  public:
    ghost_t(wayfire_view view, beats_t& beats, double scale, int duration_ms, std::function<void()> when_done) :
        node_t(false), beats(beats), end(hidden_pose(scale)), length(std::max(1, duration_ms)),
        output(view->get_output()), done(std::move(when_done))
    {
        view->take_snapshot(picture);
        box = view->get_surface_root_node()->get_bounding_box();
    }

    void start(wf::scene::floating_inner_ptr parent)
    {
        wf::scene::add_front(parent, shared_from_this());
        began = beats.time.now();
        beats.of(output).begin("close");
        output->render->add_effect(&step, wf::OUTPUT_EFFECT_PRE);
        output->render->schedule_redraw();
    }

    void stop()
    {
        if (output)
        {
            output->render->rem_effect(&step);
            beats.of(output).end();
            output = nullptr;
            wf::scene::remove_child(shared_from_this());
        }
    }

    ~ghost_t() override
    {
        OpenGL::render_begin();
        picture.release();
        OpenGL::render_end();
    }

    ghost_t(const ghost_t&) = delete;
    ghost_t& operator =(const ghost_t&) = delete;

    wf::output_t *get_output() const
    {
        return output;
    }

    bool finished = false;

    wf::geometry_t get_bounding_box() override
    {
        return box;
    }

    std::string stringify() const override
    {
        return "kite-animate ghost";
    }

    void gen_render_instances(std::vector<wf::scene::render_instance_uptr>& instances,
        wf::scene::damage_callback push_damage, wf::output_t *shown_on) override
    {
        instances.push_back(std::make_unique<instance_t>(this, push_damage, shown_on));
    }

  private:
    beats_t& beats;
    const pose_t end;
    const int length;
    wf::output_t *output;
    std::function<void()> done;
    wf::render_target_t picture;
    wf::geometry_t box;
    pose_t pose;
    double began = 0;

    wf::effect_hook_t step = [this] ()
    {
        const double t = std::clamp((beats.of(output).frame() - began) / length, 0.0, 1.0);
        pose = mix(pose_t{}, end, windows_decelerate(t));
        wf::scene::damage_node(shared_from_this(), box);
        if ((t >= 1.0) && !finished)
        {
            finished = true;
            done(); // (on the next idle: not from inside the hook)
        }
    };

    class instance_t : public wf::scene::simple_render_instance_t<ghost_t>
    {
      public:
        using simple_render_instance_t::simple_render_instance_t;

        void render(const wf::render_target_t& target, const wf::region_t& region) override
        {
            const auto& b = self->box;
            const auto& p = self->pose;
            const wlr_fbox at{b.x + b.width * (1 - p.scale) / 2, b.y + b.height * (1 - p.scale) / 2,
                b.width * p.scale, b.height * p.scale};
            const gl_geometry g{(float)at.x, (float)at.y, (float)(at.x + at.width), (float)(at.y + at.height)};
            OpenGL::render_begin(target);
            for (const auto& rect : region)
            {
                target.logic_scissor(wlr_box_from_pixman_box(rect));
                OpenGL::render_transformed_texture(wf::texture_t{self->picture.tex}, g, {},
                    target.get_orthographic_projection(), glm::vec4(1.0f, 1.0f, 1.0f, (float)p.alpha));
            }

            OpenGL::render_end();
        }
    };
};
}

class kite_animate_t : public wf::plugin_interface_t, private wf::per_output_tracker_mixin_t<>
{
    wf::option_wrapper_t<bool> enabled{"kite-animate/enabled"};
    wf::option_wrapper_t<bool> reduce_motion{"kite-animate/reduce_motion"};
    wf::option_wrapper_t<double> start_scale{"kite-animate/start_scale"};
    wf::option_wrapper_t<double> minimize_scale{"kite-animate/minimize_scale"};
    wf::option_wrapper_t<int> open_duration{"kite-animate/open_duration"};
    wf::option_wrapper_t<int> close_duration{"kite-animate/close_duration"};
    wf::option_wrapper_t<int> minimize_duration{"kite-animate/minimize_duration"};
    wf::option_wrapper_t<int> menu_duration{"kite-animate/menu_duration"};

    // Finished animations, dropped on the next idle.
    std::vector<std::weak_ptr<wf::view_interface_t>> finished_views;
    wf::wl_idle_call reaper;
    beats_t beats;

    std::vector<std::shared_ptr<ghost_t>> ghosts;
    wf::wl_idle_call sweeper;

    /** Those on OUTPUT, or all that have finished. */
    void drop_ghosts(wf::output_t *output, bool all = false)
    {
        for (auto it = ghosts.begin(); it != ghosts.end();)
        {
            if (all || (output ? ((*it)->get_output() == output) : (*it)->finished))
            {
                (*it)->stop();
                it = ghosts.erase(it);
            } else
            {
                ++it;
            }
        }
    }

#ifdef KITE_HAVE_IPC
    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> ipc;
    wf::ipc::method_callback on_frames = [this] (nlohmann::json data)
    {
        return beats.report(data.is_object() && data.value("clear", false));
    };
#endif

  public:
    void init() override
    {
        reaper.set_callback([this] () { reap(); });
#ifdef KITE_HAVE_IPC
        ipc->register_method("kite-animate/frames", on_frames);
#endif
        init_output_tracking();
        wf::get_core().connect(&on_back);
        wf::get_core().connect(&on_going);
    }

    void fini() override
    {
        fini_output_tracking();
        drop_all(nullptr);
        drop_ghosts(nullptr, true);
        sweeper.disconnect();
        reaper.disconnect();
        finished_views.clear();
#ifdef KITE_HAVE_IPC
        ipc->unregister_method("kite-animate/frames");
#endif
    }

    void handle_new_output(wf::output_t *output) override
    {
        output->connect(&on_view_mapped);
        output->connect(&on_view_pre_unmap);
        output->connect(&on_minimize_request);
    }

    void handle_output_removed(wf::output_t *output) override
    {
        drop_all(output);
        drop_ghosts(output);
        beats.forget(output);
    }

  private:
    enum class role_t
    {
        NONE,
        WINDOW,
        MENU,
    };

    static role_t role_of(wayfire_view view)
    {
        if (!view || !view->get_output())
        {
            return role_t::NONE;
        }

        if ((view->role == wf::VIEW_ROLE_TOPLEVEL) && wf::toplevel_cast(view))
        {
            return role_t::WINDOW;
        }

        if (view->role == wf::VIEW_ROLE_UNMANAGED)
        {
            return role_t::MENU;
        }

        // Shell surfaces (layer-shell) animate themselves.
        return role_t::NONE;
    }

    static window_animation_t *animation_of(wayfire_view view)
    {
        return view->get_data<window_animation_t>(DATA_NAME).get();
    }

    void drop(wayfire_view view)
    {
        if (view->has_data(DATA_NAME))
        {
            view->erase_data(DATA_NAME);
        }
    }

    // Drops every animation (on one output, or all of them).
    void drop_all(wf::output_t *output)
    {
        std::vector<std::shared_ptr<wf::view_interface_t>> views;
        for (auto& view : wf::get_core().get_all_views())
        {
            views.push_back(view->shared_from_this());
        }

        for (auto& view : views)
        {
            auto anim = animation_of(view.get());
            if (!anim)
            {
                continue;
            }

            if (!output || (anim->get_output() == output) || (view->get_output() == output))
            {
                if (output)
                {
                    anim->forget_output(output);
                }

                drop(view.get());
            }
        }
    }

    void reap()
    {
        auto list = std::move(finished_views);
        finished_views.clear();
        for (auto& weak : list)
        {
            auto view = weak.lock();
            if (!view)
            {
                continue;
            }

            auto anim = animation_of(view.get());
            if (anim && anim->is_finished())
            {
                drop(view.get());
            }
        }
    }

    void finished(wayfire_view view)
    {
        finished_views.push_back(view->weak_from_this());
        reaper.run_once();
    }

    // Starts (or redirects) the animation of a view. A view that is already
    // animating starts from the pose it has reached.
    void animate(wayfire_view view, kind_t kind, pose_t from, pose_t to, int duration_ms)
    {
        if (!enabled || (duration_ms <= 0) || !view->get_output())
        {
            if ((kind != kind_t::SHOW) || !view->get_output() ||
                !(view->has_data(kite::away::TOLD) || view->has_data(kite::away::WAKING)))
            {
                drop(view);
                return;
            }

            // No movement, but nothing of it either until it has drawn anew.
            drop(view);
            duration_ms = 1;
            from = hidden_pose(1.0);
        }

        if (reduce_motion)
        {
            from = {1.0, from.alpha, 0.0, 0.0};
            to   = {1.0, to.alpha, 0.0, 0.0};
        }

        auto anim = animation_of(view);
        if (anim)
        {
            from = anim->current();
            if (reduce_motion)
            {
                from = {1.0, from.alpha, 0.0, 0.0};
            }
        } else
        {
            view->store_data(std::make_unique<window_animation_t>(view, beats,
                [this] (wayfire_view v) { finished(v); }), DATA_NAME);
            anim = animation_of(view);
        }

        anim->run(kind, from, to, duration_ms);
    }

    double clamped_start_scale()
    {
        return std::clamp((double)start_scale, 0.5, 1.0);
    }

    // Where a minimised window goes: its taskbar button, or the bottom centre
    // of its screen when no panel has told us where the button is.
    pose_t minimized_pose(wayfire_toplevel_view view)
    {
        const wf::geometry_t g = view->get_geometry();
        wf::geometry_t hint    = view->get_minimize_hint();
        if ((hint.width <= 0) || (hint.height <= 0))
        {
            const auto screen = view->get_output()->get_relative_geometry();
            hint = {screen.width / 2 - 24, screen.height - 44, 48, 40};
        }

        pose_t pose{1.0, 0.0, 0.0, 0.0};
        if ((g.width > 0) && (g.height > 0))
        {
            const double fit = std::min(1.0 * hint.width / g.width, 1.0 * hint.height / g.height);
            pose.scale = std::clamp(std::max(fit, (double)minimize_scale), 0.05, 1.0);
            pose.dx    = (hint.x + hint.width / 2.0) - (g.x + g.width / 2.0);
            pose.dy    = (hint.y + hint.height / 2.0) - (g.y + g.height / 2.0);
        }

        return pose;
    }

    wf::signal::connection_t<wf::view_mapped_signal> on_view_mapped =
        [this] (wf::view_mapped_signal *ev)
    {
        switch (role_of(ev->view))
        {
          case role_t::WINDOW:
            animate(ev->view, kind_t::SHOW, hidden_pose(clamped_start_scale()), pose_t{}, open_duration);
            break;

          case role_t::MENU:
            animate(ev->view, kind_t::SHOW, hidden_pose(1.0), pose_t{}, menu_duration);
            break;

          case role_t::NONE:
            break;
        }
    };

    /** kite-away brings one back: it opens, as far as one can see. */
    wf::signal::connection_t<kite::away::back_signal> on_back = [this] (kite::away::back_signal *ev)
    {
        animate(ev->view, kind_t::SHOW, hidden_pose(clamped_start_scale()), pose_t{}, open_duration);
        for (auto& popup : kite::popups_of(ev->view, false))
        {
            animate(popup.get(), kind_t::SHOW, hidden_pose(1.0), pose_t{}, open_duration);
            if (auto anim = animation_of(popup.get()))
            {
                anim->wait_with(ev->view);
            }
        }
    };

    /** kite-away takes one off the screen. */
    wf::signal::connection_t<kite::away::going_signal> on_going = [this] (kite::away::going_signal *ev)
    {
        auto view    = ev->view;
        auto *output = view->get_output();
        const bool was_moving = animation_of(view) != nullptr;
        drop(view);
        if (was_moving || !enabled || (close_duration <= 0) || view->minimized || !view->get_wset() ||
            !view->get_wset()->view_visible_on(view, view->get_wset()->get_current_workspace()))
        {
            return;
        }

        auto ghost = std::make_shared<ghost_t>(view, beats, reduce_motion ? 1.0 : clamped_start_scale(),
            close_duration, [this] () { sweeper.run_once([this] () { drop_ghosts(nullptr); }); });
        ghost->start(output->wset()->get_node());
        ghosts.push_back(ghost);
    };

    wf::signal::connection_t<wf::view_pre_unmap_signal> on_view_pre_unmap =
        [this] (wf::view_pre_unmap_signal *ev)
    {
        switch (role_of(ev->view))
        {
          case role_t::WINDOW:
          {
            // A minimised window is not on screen: it closes unseen, or, while
            // it is still flying to its button, it vanishes on the way there.
            auto anim     = animation_of(ev->view);
            auto toplevel = wf::toplevel_cast(ev->view);
            if (anim && anim->is_minimizing())
            {
                animate(ev->view, kind_t::CLOSE, pose_t{}, anim->target(), close_duration);
            } else if (toplevel && toplevel->minimized)
            {
                drop(ev->view);
            } else
            {
                animate(ev->view, kind_t::CLOSE, pose_t{}, hidden_pose(clamped_start_scale()),
                    close_duration);
            }

            break;
          }

          case role_t::MENU:
            animate(ev->view, kind_t::CLOSE, pose_t{}, hidden_pose(1.0), menu_duration);
            break;

          case role_t::NONE:
            break;
        }
    };

    wf::signal::connection_t<wf::view_minimize_request_signal> on_minimize_request =
        [this] (wf::view_minimize_request_signal *ev)
    {
        auto view = ev->view;
        // Another plug-in does it, or core will refuse it (a dialog with a
        // parent is not minimised on its own).
        if (ev->carried_out || !view || !view->get_output() || (ev->state && view->parent))
        {
            return;
        }

        const pose_t away = minimized_pose(view);
        if (ev->state)
        {
            animate(view, kind_t::MINIMIZE, pose_t{}, away, minimize_duration);
        } else
        {
            animate(view, kind_t::SHOW, away, pose_t{}, minimize_duration);
        }

        // carried_out stays false: core minimises or restores the view and
        // moves the focus; the animation keeps it drawn meanwhile.
    };
};
}

DECLARE_WAYFIRE_PLUGIN(kite::kite_animate_t);
