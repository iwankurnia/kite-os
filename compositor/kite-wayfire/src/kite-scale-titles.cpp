// kite-scale-titles: KiteOS's window labels in Task view (Wayfire's scale).
//
// The stock scale plug-in draws its title overlay with a small fixed rounding,
// bold text and no shadow. With `[scale] title_overlay = never`, this plug-in
// draws its own labels instead, through the signals scale emits for plug-ins
// that extend it (scale_transformer_added / removed): a white pill (radius =
// half its height), the title in Inter 10 regular, #1B1B1B, with a soft shadow
// (2 px down, about 8 px blur, black at 18 %), straddling the bottom edge of
// the window's picture.
//
// A label may be wider than its picture, up to the gap before the next
// picture in its row (at most MAX_LABEL): with many windows the pictures are
// small but scale leaves wide gaps, so titles stay readable instead of being
// cut to a letter or two. Cut titles lose their middle, not their end.
//
// The window under the pointer gets a second label on top of everything with
// its whole title (up to MAX_FULL), so any title can be read in full. The
// pointer is listened to only while Task view is open.
//
// Each label is drawn with cairo into a texture once when Task view opens,
// again when the title changes or the picture's width changes by more than a
// tenth (so not on every frame of scale's own animation). Its position follows
// the picture after each frame scale draws anyway; damage is pushed only when
// the label actually moved. Nothing runs while Task view is closed.
#include <wayfire/core.hpp>
#include <wayfire/opengl.hpp>
#include <wayfire/output-layout.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/option-wrapper.hpp>
#include <wayfire/output.hpp>
#include <wayfire/per-output-plugin.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/common/cairo-util.hpp>
#include <wayfire/plugins/common/simple-texture.hpp>
#include <wayfire/plugins/scale-signal.hpp>
#include <wayfire/scene-operations.hpp>
#include <wayfire/scene-render.hpp>
#include <wayfire/scene.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>
#include <wayfire/view-transform.hpp>

#include <cairo.h>
#include <pango/pangocairo.h>

#include <algorithm>
#include <climits>
#include <cmath>
#include <memory>
#include <set>
#include <string>

namespace kite
{
namespace
{
constexpr int PAD_X  = 16;  // 6 px plus 10 px, each side
constexpr int PAD_Y  = 5;
constexpr int SHADOW = 10;  // room around the pill for its shadow
constexpr double SHADOW_DY    = 2.0;
constexpr double SHADOW_ALPHA = 0.18;
constexpr int MAX_LABEL = 280;  // a label's widest, however much room there is
constexpr int LABEL_GAP = 12;   // kept between a label and the next picture's centre line
constexpr int MAX_FULL  = 560;  // the whole-title label under the pointer
constexpr int EDGE = 8;         // the whole-title label keeps this far from the screen's edges

void rounded_pill(cairo_t *cr, double x, double y, double w, double h)
{
    const double r = h / 2.0;
    cairo_new_sub_path(cr);
    cairo_arc(cr, x + w - r, y + r, r, -M_PI / 2, M_PI / 2);
    cairo_arc(cr, x + r, y + r, r, M_PI / 2, 3 * M_PI / 2);
    cairo_close_path(cr);
}
}

class label_node_t;

struct label_style_t
{
    wf::option_wrapper_t<std::string> font{"kite-scale-titles/font"};
    wf::option_wrapper_t<wf::color_t> bg_color{"kite-scale-titles/bg_color"};
    wf::option_wrapper_t<wf::color_t> text_color{"kite-scale-titles/text_color"};
    // Every window's label (not the whole-title one), so each can see how
    // much room its neighbours leave it.
    std::set<label_node_t*> labels;
};

// One label, a scene node beside the scale transformer of its view (so it is
// not scaled itself).
class label_node_t : public wf::scene::node_t
{
  public:
    // FULL: the whole-title label of the window under the pointer.
    label_node_t(wayfire_toplevel_view view, std::shared_ptr<label_style_t> style, bool full = false) :
        node_t(false), view(view), full(full), style(std::move(style))
    {
        if (!full)
        {
            this->style->labels.insert(this);
        }

        view->connect(&on_title);
        follow.set_callback([this] () { update_geometry(); });
        follow.run_once();
    }

    ~label_node_t() override
    {
        style->labels.erase(this);
        texture.release();
    }

    wayfire_toplevel_view view;
    const bool full;
    wf::geometry_t last_pic{0, 0, 0, 0}; // the picture, as last seen
    bool is_shown() const
    {
        return shown;
    }

    wf::geometry_t label_geometry() const
    {
        return geometry;
    }

    label_node_t(const label_node_t&) = delete;
    label_node_t& operator =(const label_node_t&) = delete;

    std::string stringify() const override
    {
        return "kite-scale-titles label";
    }

    wf::geometry_t get_bounding_box() override
    {
        return shown ? geometry : wf::geometry_t{0, 0, 0, 0};
    }

    void gen_render_instances(std::vector<wf::scene::render_instance_uptr>& instances,
        wf::scene::damage_callback push_damage, wf::output_t*) override
    {
        instances.push_back(std::make_unique<instance_t>(this, push_damage));
    }

  private:
    std::shared_ptr<label_style_t> style;
    wf::simple_texture_t texture;
    bool dirty = true;
    bool shown = false;
    int drawn_for_width = -1;   // the room the label was fitted to
    float drawn_scale   = 0;
    wf::dimensions_t label_size{0, 0}; // the texture's size in logical pixels
    wf::geometry_t geometry{0, 0, 0, 0};
    wf::wl_idle_call follow;

    wf::signal::connection_t<wf::view_title_changed_signal> on_title = [this] (auto)
    {
        dirty = true;
        follow.run_once();
    };

    void push_damage(const wf::region_t& region)
    {
        wf::scene::node_damage_signal ev;
        ev.region = region;
        this->emit(&ev);
    }

    std::shared_ptr<wf::scene::view_2d_transformer_t> scale_transformer() const
    {
        return view->get_transformed_node()->get_transformer<wf::scene::view_2d_transformer_t>("scale");
    }

    wf::geometry_t picture() const
    {
        if (auto tr = scale_transformer())
        {
            return wf::get_bbox_for_node(tr, view->get_geometry());
        }

        return view->get_bounding_box();
    }

    // How wide this label may be: its picture's width, or up to the centre
    // line of the next picture in its row less a gap, at most MAX_LABEL.
    int room_for(const wf::geometry_t& pic) const
    {
        if (full)
        {
            auto out = view->get_output();
            const int screen = out ? out->get_relative_geometry().width : MAX_FULL;
            return std::max(pic.width, std::min(MAX_FULL, screen - 2 * EDGE));
        }

        int pitch = INT_MAX;
        for (auto other : style->labels)
        {
            if ((other == this) || !other->shown || (other->view->get_output() != view->get_output()))
            {
                continue;
            }

            const auto& o = other->last_pic;
            if ((o.y >= pic.y + pic.height) || (pic.y >= o.y + o.height))
            {
                continue; // not in this row
            }

            const int d = std::abs((o.x + o.width / 2) - (pic.x + pic.width / 2));
            if (d > 0)
            {
                pitch = std::min(pitch, d);
            }
        }

        const int room = (pitch == INT_MAX) ? MAX_LABEL : std::min(MAX_LABEL, pitch - LABEL_GAP);
        return std::max(pic.width, room);
    }

    // Measures (and, at render time, draws) the label for ROOM px.
    void measure(int room)
    {
        const int max_text = std::max(24, room - 2 * PAD_X);
        auto surface = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, 1, 1);
        auto cr = cairo_create(surface);
        auto layout = make_layout(cr, max_text);
        int tw, th;
        pango_layout_get_pixel_size(layout, &tw, &th);
        g_object_unref(layout);
        cairo_destroy(cr);
        cairo_surface_destroy(surface);
        label_size = {tw + 2 * PAD_X + 2 * SHADOW, th + 2 * PAD_Y + 2 * SHADOW};
        drawn_for_width = room;
        dirty = true;
    }

    PangoLayout *make_layout(cairo_t *cr, int max_text) const
    {
        auto layout = pango_cairo_create_layout(cr);
        auto desc   = pango_font_description_from_string(((std::string)style->font).c_str());
        pango_layout_set_font_description(layout, desc);
        pango_font_description_free(desc);
        pango_layout_set_text(layout, view->get_title().c_str(), -1);
        pango_layout_set_single_paragraph_mode(layout, TRUE);
        pango_layout_set_ellipsize(layout, PANGO_ELLIPSIZE_MIDDLE);
        pango_layout_set_width(layout, max_text * PANGO_SCALE);
        return layout;
    }

    void draw(float scale)
    {
        const int w = label_size.width, h = label_size.height;
        auto surface = cairo_image_surface_create(CAIRO_FORMAT_ARGB32,
            std::max(1, (int)std::ceil(w * scale)), std::max(1, (int)std::ceil(h * scale)));
        auto cr = cairo_create(surface);
        cairo_scale(cr, scale, scale);

        const double px = SHADOW, py = SHADOW;
        const double pw = w - 2 * SHADOW, ph = h - 2 * SHADOW;

        // A soft shadow: stacked pills, widest and faintest first.
        const int steps = 8;
        for (int i = steps; i >= 1; i--)
        {
            const double grow = i * 1.0;
            const double a    = SHADOW_ALPHA * (1.0 - (double)i / (steps + 1)) / 3.0;
            cairo_set_source_rgba(cr, 0, 0, 0, a);
            rounded_pill(cr, px - grow / 2, py + SHADOW_DY - grow / 2, pw + grow, ph + grow);
            cairo_fill(cr);
        }

        const wf::color_t bg = style->bg_color;
        cairo_set_source_rgba(cr, bg.r, bg.g, bg.b, bg.a);
        rounded_pill(cr, px, py, pw, ph);
        cairo_fill(cr);

        auto layout = make_layout(cr, std::max(24, drawn_for_width - 2 * PAD_X));
        int tw, th;
        pango_layout_get_pixel_size(layout, &tw, &th);
        const wf::color_t fg = style->text_color;
        cairo_set_source_rgba(cr, fg.r, fg.g, fg.b, fg.a);
        cairo_move_to(cr, px + (pw - tw) / 2.0, py + (ph - th) / 2.0);
        pango_cairo_show_layout(cr, layout);
        g_object_unref(layout);

        cairo_destroy(cr);
        cairo_surface_flush(surface);
        cairo_surface_upload_to_texture(surface, texture);
        cairo_surface_destroy(surface);
        drawn_scale = scale;
        dirty = false;
    }

    // Follows the picture; runs on idle after a frame scale drew.
    void update_geometry()
    {
        if (!scale_transformer() || !view->get_transformed_node()->is_enabled())
        {
            if (shown)
            {
                push_damage(geometry);
            }

            shown = false;
            return;
        }

        const auto pic = picture();
        last_pic = pic;
        const int room = room_for(pic);
        if (dirty || (drawn_for_width < 0) ||
            (std::abs(room - drawn_for_width) > std::max(8, drawn_for_width / 10)))
        {
            measure(room);
        }

        wf::geometry_t g;
        g.width  = label_size.width;
        g.height = label_size.height;
        g.x = pic.x + pic.width / 2 - g.width / 2;
        g.y = pic.y + pic.height - (g.height - 2 * SHADOW) / 2 - SHADOW;
        if (full && view->get_output())
        {
            // Whole on the screen, even for a picture at its edge.
            const auto og = view->get_output()->get_relative_geometry();
            g.x = std::clamp(g.x, og.x + EDGE - SHADOW,
                std::max(og.x + EDGE - SHADOW, og.x + og.width - EDGE + SHADOW - g.width));
        }
        if (!shown || (g != geometry) || dirty)
        {
            if (shown)
            {
                push_damage(geometry);
            }

            geometry = g;
            shown    = true;
            push_damage(geometry);
        }
    }

    class instance_t : public wf::scene::render_instance_t
    {
        std::shared_ptr<label_node_t> self;
        wf::scene::damage_callback push_to_parent;
        wf::signal::connection_t<wf::scene::node_damage_signal> on_damage =
            [this] (wf::scene::node_damage_signal *ev) { push_to_parent(ev->region); };

      public:
        instance_t(label_node_t *self, wf::scene::damage_callback push)
        {
            this->self = std::dynamic_pointer_cast<label_node_t>(self->shared_from_this());
            this->push_to_parent = push;
            self->connect(&on_damage);
        }

        void schedule_instructions(std::vector<wf::scene::render_instruction_t>& instructions,
            const wf::render_target_t& target, wf::region_t& damage) override
        {
            if (!self->shown)
            {
                return;
            }

            wf::region_t ours = damage & self->geometry;
            if (!ours.empty())
            {
                instructions.push_back(wf::scene::render_instruction_t{
                    .instance = this,
                    .target   = target,
                    .damage   = std::move(ours),
                });
            }
        }

        void render(const wf::render_target_t& target, const wf::region_t& region) override
        {
            if (self->dirty || (self->drawn_scale != target.scale))
            {
                OpenGL::render_begin();
                self->draw(target.scale);
                OpenGL::render_end();
            }

            float alpha = 1.0f;
            if (auto tr = self->scale_transformer())
            {
                alpha = tr->alpha;
            }

            OpenGL::render_begin(target);
            for (const auto& box : region)
            {
                target.logic_scissor(wlr_box_from_pixman_box(box));
                OpenGL::render_texture(wf::texture_t{self->texture.tex}, target, self->geometry,
                    glm::vec4(alpha), OpenGL::TEXTURE_TRANSFORM_INVERT_Y);
            }

            OpenGL::render_end();
            // The picture may still be moving (scale's animation).
            self->follow.run_once();
        }
    };
};

class kite_scale_titles_t : public wf::plugin_interface_t, private wf::per_output_tracker_mixin_t<>
{
    std::shared_ptr<label_style_t> style;

  public:
    void init() override
    {
        style = std::make_shared<label_style_t>();
        init_output_tracking();
        wf::get_core().connect(&on_plugin_activation);
    }

    void fini() override
    {
        on_plugin_activation.disconnect();
        stop_hover();
        fini_output_tracking();
        for (auto& view : wf::get_core().get_all_views())
        {
            if (auto toplevel = wf::toplevel_cast(view))
            {
                remove_label(toplevel);
            }
        }
    }

    void handle_new_output(wf::output_t *output) override
    {
        output->connect(&on_added);
        output->connect(&on_removed);
    }

    void handle_output_removed(wf::output_t *output) override
    {
        scaling.erase(output);
        if (hover_output == output)
        {
            set_hover(nullptr, nullptr);
        }
    }

  private:
    static void remove_label(wayfire_toplevel_view view)
    {
        auto tr = view->get_transformed_node()->get_transformer("scale");
        for (wf::scene::node_t *node = tr.get(); node; node = node->parent())
        {
            for (auto& child : node->get_children())
            {
                if (dynamic_cast<label_node_t*>(child.get()))
                {
                    wf::scene::remove_child(child);
                    return;
                }
            }
        }
    }

    wf::signal::connection_t<scale_transformer_added_signal> on_added =
        [this] (scale_transformer_added_signal *ev)
    {
        // Dialogs share their parent's picture: one label per window family.
        if (!ev->view || ev->view->parent)
        {
            return;
        }

        auto tr = ev->view->get_transformed_node()->get_transformer("scale");
        if (!tr || !tr->parent())
        {
            return;
        }

        auto parent = std::dynamic_pointer_cast<wf::scene::floating_inner_node_t>(
            tr->parent()->shared_from_this());
        if (!parent)
        {
            return;
        }

        wf::scene::add_front(parent, std::make_shared<label_node_t>(ev->view, style));
    };

    wf::signal::connection_t<scale_transformer_removed_signal> on_removed =
        [this] (scale_transformer_removed_signal *ev)
    {
        if (ev->view)
        {
            if (ev->view == hover_view)
            {
                set_hover(nullptr, nullptr);
            }

            remove_label(ev->view);
        }
    };

    // ------------------------------------------- the whole title on hover --
    //
    // Only while scale runs on some output: the pointer is followed through
    // the seat's post-input signals, on the next idle after a motion.

    std::set<wf::output_t*> scaling;
    std::shared_ptr<label_node_t> hover_node;
    wayfire_toplevel_view hover_view = nullptr;
    wf::output_t *hover_output = nullptr;
    wf::wl_idle_call idle_hover;

    wf::signal::connection_t<wf::output_plugin_activated_changed_signal> on_plugin_activation =
        [this] (wf::output_plugin_activated_changed_signal *ev)
    {
        if (!ev->output || (ev->plugin_name != "scale"))
        {
            return;
        }

        if (ev->activated)
        {
            if (scaling.empty())
            {
                wf::get_core().connect(&on_motion);
                wf::get_core().connect(&on_motion_absolute);
            }

            scaling.insert(ev->output);
            idle_hover.run_once([this] () { update_hover(); });
        } else
        {
            scaling.erase(ev->output);
            if (hover_output == ev->output)
            {
                set_hover(nullptr, nullptr);
            }

            if (scaling.empty())
            {
                stop_hover();
            }
        }
    };

    wf::signal::connection_t<wf::post_input_event_signal<wlr_pointer_motion_event>> on_motion =
        [this] (auto) { idle_hover.run_once([this] () { update_hover(); }); };
    wf::signal::connection_t<wf::post_input_event_signal<wlr_pointer_motion_absolute_event>> on_motion_absolute =
        [this] (auto) { idle_hover.run_once([this] () { update_hover(); }); };

    void stop_hover()
    {
        on_motion.disconnect();
        on_motion_absolute.disconnect();
        idle_hover.disconnect();
        set_hover(nullptr, nullptr);
    }

    void update_hover()
    {
        const auto c = wf::get_core().get_cursor_position();
        auto out = wf::get_core().output_layout->get_output_at(c.x, c.y);
        if (!out || !scaling.count(out))
        {
            set_hover(nullptr, nullptr);
            return;
        }

        const auto og = out->get_layout_geometry();
        const wf::point_t p{(int)std::floor(c.x) - og.x, (int)std::floor(c.y) - og.y};
        wayfire_toplevel_view found = nullptr;
        for (auto label : style->labels)
        {
            if (label->is_shown() && (label->view->get_output() == out) &&
                ((label->last_pic & p) || (label->label_geometry() & p)))
            {
                found = label->view;
            }
        }

        set_hover(found, found ? out : nullptr);
    }

    void set_hover(wayfire_toplevel_view view, wf::output_t *out)
    {
        if ((view == hover_view) && (out == hover_output))
        {
            return;
        }

        if (hover_node)
        {
            wf::scene::damage_node(hover_node, hover_node->get_bounding_box());
            wf::scene::remove_child(hover_node);
            hover_node = nullptr;
        }

        hover_view   = view;
        hover_output = out;
        if (view && out)
        {
            // Over everything, so it is never under a neighbour's picture.
            hover_node = std::make_shared<label_node_t>(view, style, true);
            wf::scene::add_front(out->node_for_layer(wf::scene::layer::OVERLAY), hover_node);
        }
    }
};
}

DECLARE_WAYFIRE_PLUGIN(kite::kite_scale_titles_t);
