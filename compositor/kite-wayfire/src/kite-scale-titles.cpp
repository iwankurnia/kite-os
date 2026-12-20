// kite-scale-titles: KiteOS's window labels in Task view (Wayfire's scale),
// its keyboard selection ring, and two helpers the shell's Task view needs.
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
// Keyboard (A3-7), as in Windows 11: the shell's search field holds the
// keyboard while Task view is open and forwards arrows, Tab, Enter and Delete
// here. The chosen window gets an accent ring (3 px, 8 px radius, a 1 px light
// line inside it so it shows on dark windows too) 3 px outside its picture,
// drawn with its label so it follows scale's own moves, and the whole-title
// label. The first key shows the ring on the window Enter would open; later
// keys move it: Left/Right through the windows in reading order, Up/Down to
// the nearest window in the row above or below, Tab/Shift+Tab round all of
// them. Only windows scale shows count (the search's filter hides the others).
// Last input wins: moving the pointer hides the ring and the pointer's window
// is where the next key starts. scale-title-filter hears every key and adds
// whatever text it makes, Tab, Delete and Ctrl+W included: control characters
// no title holds, after which nothing matches and Task view would empty. Those
// keys are Task view's own, so their character is taken off the filter again
// (a BackSpace given to the filter alone, once its handler has run).
//
// IPC (each answers {"selected": id|null, "keyboard": bool, "views": [ids in
// reading order]}; "selected" is null unless the ring is shown):
//   kite-scale-titles/select   {"direction": left|right|up|down|next|prev,
//                               "start": id}  show the ring or move it
//   kite-scale-titles/state
//   kite-scale-titles/close-selected   close the chosen window (Delete); the
//                               ring then goes to its neighbour
//   kite-scale-titles/workspace {"x", "y", "output-id"}   switch desktops
//                               with Task view open: scale stays on and lays
//                               out the new desktop's windows (vswitch's own
//                               IPC refuses while scale holds the screen)
//   kite-scale-titles/desktop-picture {"x", "y", "width", "height",
//                               "output-id"}   a miniature of that desktop as
//                               Task view shows it (its windows' pictures laid
//                               out the way scale lays them out, on a clear
//                               background for the shell's wallpaper), written
//                               to $XDG_RUNTIME_DIR/kite-taskview/; answers
//                               {"path", "windows"}
//   kite-scale-titles/drop-zones {"output-id", "zones": [{"x", "y", "width",
//                               "height", "desktop"}]}   where a window tile
//                               dropped in Task view moves its window to a
//                               desktop: the strip's thumbnails, in the
//                               output's own coordinates. The shell sends them
//                               when Task view opens or the strip changes and
//                               an empty list when it closes. Wayfire's scale
//                               drags a tile with wf::move_drag::core_drag_t,
//                               shared by every plug-in that asks for it
//                               (wf::shared_data::ref_ptr_t): its drag_done
//                               signal says where the pointer was when the
//                               tile was let go. A drop in a zone (other than
//                               the desktop the window is on, and only once the
//                               tile has come away from its place) moves the
//                               window there and hides its tile; anywhere else
//                               scale does what it did before. Over a zone
//                               the dragged window shrinks to fit it and grows
//                               back off the strip, the same for a mouse, a
//                               touchpad and a finger (drag_shrink,
//                               kite::tile_shrink_t; owner, 2026-12-07).
//   kite-scale-titles/drop-watch   this connection then receives
//                               {"event": "drop-target", "desktop": n|-1}
//                               while a tile is held over a zone (-1: none),
//                               for the shell to mark that thumbnail, and
//                               {"event": "swipe", "step": 1|-1} for a finger's
//                               sideways swipe over a window (below), which the
//                               shell turns into its own desktop step.
//
// A finger on a window (0.5.13, owner 2026-12-07; the rules are in
// kite-taskview-touch.hpp, checked by tests/taskview-touch.cpp): a touch that
// lands on scale's input grab (the windows; empty space is the shell's
// backdrop, which has its own swipe) is taken from scale (its events
// IGNOREd, flagged with kite-touch-mark.hpp's taken() so kite-touchpad's long
// press stays out) and decided here:
//   - a tap is handed to scale's own grab node as finger 0's down and up, so
//     scale picks the window exactly as for a click;
//   - a sideways swipe goes to the next or previous desktop (the shell's step
//     when it watches, else this plug-in's own switch);
//   - touch and hold (500 ms within 14 px, kite-touchpad's long press) grabs
//     the window: core_drag_t (scale's drag, shared) starts at once without
//     scale's snap-off, the window flashes (an accent glow and ring pulse
//     twice in 350 ms, grab_flash_node_t; not with Reduce motion), lifts a
//     little (4 %, its grabbed look) and follows the
//     finger; over a desktop tile of the shell's strip it shrinks to that
//     tile (smoothly, core_drag_t's own scale animation) and grows back off
//     it; lifting drops it through the drag's own done signal, so a tile
//     moves it to that desktop as a mouse drop does. Held and lifted without
//     moving, it simply goes back (no menu: Task view has none).
// A finger that starts moving at once is the swipe, never a drag. The mouse
// is not touched by any of this. Battery: per touch event in Task view a few
// comparisons (one scene lookup per touch-down); one 500 ms one-shot timer
// per touch on a window; for the 350 ms after a grab the flash's node, stepped
// by the frame hook in frames the lift's own animation draws anyway (no
// timer); nothing while Task view is closed but one comparison per touch
// event.
//
// Each label is drawn with cairo into a texture once when Task view opens,
// again when the title changes or the picture's width changes by more than a
// tenth (so not on every frame of scale's own animation). Its position follows
// the picture in the same frame (a damage hook, run after scale has moved
// its pictures for that frame, while Task view is open, and only when the
// screen draws one); damage is pushed only when the label actually moved.
// Nothing runs while Task view is closed; the IPC calls do their work only
// when called (the shell calls them only while Task view is open).
//
// Dark mode (0.5.9): bg_color and text_color are written by the shell's theme
// engine (dark pills #2C2C2C with white text) and apply live, as does the
// accent; the pills' shadow, the ring's inner line and the tile close button
// (#3A3A3A with a white X at rest) follow the pill colour.
#include "kite-preview.hpp"
#include "kite-touch-mark.hpp"

#include <wayfire/core.hpp>
#include <wayfire/opengl.hpp>
#include <wayfire/output-layout.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/option-wrapper.hpp>
#include <wayfire/output.hpp>
#include <wayfire/per-output-plugin.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/render-manager.hpp>
#include <wayfire/plugins/common/cairo-util.hpp>
#include <wayfire/plugins/common/simple-texture.hpp>
#include <wayfire/plugins/common/util.hpp>
#include <wayfire/plugins/scale-signal.hpp>
#include <wayfire/scene-operations.hpp>
#include <wayfire/scene-render.hpp>
#include <wayfire/scene.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>
#include <wayfire/util/duration.hpp>
#include <wayfire/view-transform.hpp>
#include <wayfire/workarea.hpp>
#include <wayfire/workspace-set.hpp>

#ifdef KITE_HAVE_IPC
#include <wayfire/plugins/common/move-drag-interface.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/ipc/ipc-helpers.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#include "kite-drop-zones.hpp"
#include "kite-taskview-touch.hpp"
#endif

#include <wayfire/nonstd/wlroots-full.hpp>

#include <cairo.h>
#include <linux/input-event-codes.h>
#include <pango/pangocairo.h>
#include <sys/stat.h>
#include <xkbcommon/xkbcommon.h>

#include <algorithm>
#include <climits>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <vector>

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
constexpr int RING_W   = 3;     // the selection ring: its width,
constexpr int RING_GAP = 3;     // its distance from the picture,
constexpr int RING_R   = 8;     // and its outer radius (frames are 8 px)
constexpr int CLOSE_D     = 30; // the close button: a circle this wide,
constexpr int CLOSE_INSET = 6;  // this far inside the picture's top right corner,
constexpr int CLOSE_SHADOW = 6; // with a soft shadow round it
constexpr int MAX_PICTURE = 1024; // a desktop picture's largest side, in pixels

void rounded_pill(cairo_t *cr, double x, double y, double w, double h)
{
    const double r = h / 2.0;
    cairo_new_sub_path(cr);
    cairo_arc(cr, x + w - r, y + r, r, -M_PI / 2, M_PI / 2);
    cairo_arc(cr, x + r, y + r, r, M_PI / 2, 3 * M_PI / 2);
    cairo_close_path(cr);
}

bool empty_box(const wf::geometry_t& g)
{
    return (g.width <= 0) || (g.height <= 0);
}

wf::geometry_t join(const wf::geometry_t& a, const wf::geometry_t& b)
{
    if (empty_box(a))
    {
        return b;
    }

    if (empty_box(b))
    {
        return a;
    }

    const int x1 = std::min(a.x, b.x), y1 = std::min(a.y, b.y);
    const int x2 = std::max(a.x + a.width, b.x + b.width), y2 = std::max(a.y + a.height, b.y + b.height);
    return {x1, y1, x2 - x1, y2 - y1};
}

// The accent: the one the shell gives the compositor's cards (kite-switcher's
// option, written by kite-shell-config look), or KiteOS's default blue (the
// same as that option's default).
wf::color_t accent_colour()
{
    auto opt = wf::get_core().config.get_option<wf::color_t>("kite-switcher/accent_color");
    return opt ? opt->get_value() : wf::color_t{0x1A / 255.0, 0x73 / 255.0, 0xE8 / 255.0, 1.0};
}

template<class T>
T scale_option(const std::string& name, T fallback)
{
    auto opt = wf::get_core().config.get_option<T>("scale/" + name);
    return opt ? opt->get_value() : fallback;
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
    // The windows of a desktop Task view is sliding away from: their labels
    // stay on and slide out with them.
    std::set<const wf::toplevel_view_interface_t*> sliding;
};

// One label, a scene node beside the scale transformer of its view (so it is
// not scaled itself). The label of the chosen window also draws the
// selection ring round the picture, so the ring follows the picture exactly
// as the label does and lies under the label's pill.
class label_node_t : public wf::scene::node_t
{
  public:
    // FULL: the whole-title label of the window under the pointer.
    // CLOSE_ONLY: just the close button, on every window while a finger is in
    // use (touch_closes).
    label_node_t(wayfire_toplevel_view view, std::shared_ptr<label_style_t> style, bool full = false,
        bool close_only = false) :
        node_t(false), view(view), full(full || close_only), close_only(close_only), style(std::move(style))
    {
        if (!full)
        {
            this->style->labels.insert(this);
        }

        view->connect(&on_title);
        view->connect(&on_moved);
        view->get_transformed_node()->connect(&on_transformed);
        follow.set_callback([this] () { update_geometry(); });
        follow.run_once();
    }

    ~label_node_t() override
    {
        style->labels.erase(this);
        texture.release();
        ring_tex.release();
        close_tex.release();
    }

    wayfire_toplevel_view view;
    const bool full;
    const bool close_only;
    wf::geometry_t last_pic{0, 0, 0, 0}; // the picture, as last seen
    bool is_shown() const
    {
        return shown;
    }

    wf::geometry_t label_geometry() const
    {
        return geometry;
    }

    // Where the picture is now (last_pic lags a frame behind scale's
    // moves), and whether scale shows it (not hidden by the search).
    wf::geometry_t picture_now() const
    {
        return picture();
    }

    bool scaled_now() const
    {
        return scale_transformer() && view->get_transformed_node()->is_enabled();
    }

    // The picture's centre where it is laid out now.
    wf::point_t centre() const
    {
        const auto p = picture();
        return {p.x + p.width / 2, p.y + p.height / 2};
    }

    // Follows the picture now: called before each frame is drawn while
    // Task view is open (after scale has moved its pictures for that frame).
    void sync()
    {
        update_geometry();
    }

    // The colours, the font or the accent changed (light/dark): drawn
    // again once, at the next frame this label is on.
    void restyle()
    {
        dirty = true;
        ring_dirty  = true;
        close_dirty = true;
        follow.run_once();
    }

    void set_ring(bool on)
    {
        if (on != ring)
        {
            ring = on;
            ring_dirty = true;
            follow.run_once();
        }
    }

    // The close button (the whole-title label only): 0 resting, 1 under the
    // pointer (red), 2 pressed.
    enum close_state_t
    {
        CLOSE_REST    = 0,
        CLOSE_HOT     = 1,
        CLOSE_PRESSED = 2,
    };

    void set_close_state(int state)
    {
        if (full && (state != close_state))
        {
            close_state = state;
            close_dirty = true;
            push_damage(close_box);
        }
    }

    // The button's circle, output-local; empty when not shown.
    wf::geometry_t close_geometry() const
    {
        return (shown && full) ? close_hit : wf::geometry_t{0, 0, 0, 0};
    }

    bool on_close(wf::pointf_t p) const
    {
        const auto c = close_geometry();
        if (empty_box(c))
        {
            return false;
        }

        const double r  = c.width / 2.0;
        const double dx = p.x - (c.x + r), dy = p.y - (c.y + r);
        return dx * dx + dy * dy <= (r + 1) * (r + 1);
    }

    label_node_t(const label_node_t&) = delete;
    label_node_t& operator =(const label_node_t&) = delete;

    std::string stringify() const override
    {
        return "kite-scale-titles label";
    }

    wf::geometry_t get_bounding_box() override
    {
        if (shown)
        {
            return bbox;
        }

        // Hidden: an empty box where the picture is. Wayfire joins the boxes
        // of a node's children by their corners, empty ones too, so an empty
        // box at (0, 0) stretched the window's box from wherever its picture
        // was to the screen's corner (after a switch to the left, the old
        // desktop's windows then covered the whole screen, and the shell's
        // click catcher let every click through: Task view did not close).
        if (full || !view->get_transformed_node())
        {
            return {0, 0, 0, 0}; // the whole-title label is a layer's child, not the window's
        }

        if (auto tr = scale_transformer())
        {
            const auto b = tr->get_bounding_box();
            return {b.x, b.y, 0, 0};
        }

        const auto g = view->get_geometry();
        return {g.x, g.y, 0, 0};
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
    wf::geometry_t bbox{0, 0, 0, 0}; // the label and, when chosen, the ring
    wf::wl_idle_call follow;

    bool ring = false;
    int close_state  = 0;
    bool close_dirty = true;
    float close_scale = 0;
    wf::geometry_t close_box{0, 0, 0, 0}; // the texture: the circle and its shadow
    wf::geometry_t close_hit{0, 0, 0, 0}; // the circle
    wf::simple_texture_t close_tex;
    bool ring_dirty = true;
    wf::geometry_t ring_box{0, 0, 0, 0};
    wf::dimensions_t ring_drawn{0, 0};
    float ring_scale = 0;
    wf::simple_texture_t ring_tex;

    wf::signal::connection_t<wf::view_title_changed_signal> on_title = [this] (auto)
    {
        dirty = true;
        follow.run_once();
    };

    // The picture moved: scale's animation (its transform updates) or the
    // window itself (a desktop switch moves windows off and on the screen).
    // Following only after a frame drawn the label is not enough: a label
    // left off the screen is never drawn again and would never come back.
    wf::signal::connection_t<wf::view_geometry_changed_signal> on_moved = [this] (auto)
    {
        follow.run_once();
    };
    wf::signal::connection_t<wf::scene::node_damage_signal> on_transformed = [this] (auto)
    {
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

        // A soft shadow: stacked pills, widest and faintest first (stronger
        // under a dark pill).
        const wf::color_t bg = style->bg_color;
        const double strength = preview::shadow_strength(preview::is_dark(bg));
        const int steps = 8;
        for (int i = steps; i >= 1; i--)
        {
            const double grow = i * 1.0;
            const double a    = strength * SHADOW_ALPHA * (1.0 - (double)i / (steps + 1)) / 3.0;
            cairo_set_source_rgba(cr, 0, 0, 0, a);
            rounded_pill(cr, px - grow / 2, py + SHADOW_DY - grow / 2, pw + grow, ph + grow);
            cairo_fill(cr);
        }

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

    // The ring: the accent, with a thin line of the label's colour on its
    // inside (white, or #2C2C2C in dark mode) so it reads on any window.
    void draw_ring(float scale)
    {
        const int w = ring_box.width, h = ring_box.height;
        preview::canvas_t cv(w, h, scale);
        auto cr = cv.cr;
        const double half = RING_W / 2.0;
        preview::set_source(cr, accent_colour());
        cairo_set_line_width(cr, RING_W);
        preview::rounded_rect(cr, half, half, w - RING_W, h - RING_W, RING_R - half);
        cairo_stroke(cr);
        const wf::color_t inner = style->bg_color;
        cairo_set_source_rgba(cr, inner.r, inner.g, inner.b, 0.9);
        cairo_set_line_width(cr, 1.0);
        preview::rounded_rect(cr, RING_W + 0.5, RING_W + 0.5, w - 2 * RING_W - 1, h - 2 * RING_W - 1,
            std::max(1.0, RING_R - RING_W - 0.5));
        cairo_stroke(cr);
        cv.upload(ring_tex);
        ring_drawn = {w, h};
        ring_scale = scale;
        ring_dirty = false;
    }

    // The close button: a light circle (#F3F3F3) with a soft shadow and a
    // dark X, in dark mode a dark grey one (#3A3A3A) with a white X; red with
    // a white X under the pointer (the title bar's close red), darker while
    // pressed. Dark mode is the label's colour (bg_color) being dark.
    void draw_close(float scale)
    {
        preview::canvas_t cv(close_box.width, close_box.height, scale);
        auto cr = cv.cr;
        const double r = CLOSE_D / 2.0, cx = CLOSE_SHADOW + r, cy = CLOSE_SHADOW + r;
        const wf::color_t surface = style->bg_color;
        const bool dark = preview::is_dark(surface);
        const double strength = preview::shadow_strength(dark);
        for (int i = CLOSE_SHADOW; i >= 1; i--)
        {
            cairo_set_source_rgba(cr, 0, 0, 0,
                strength * 0.16 * (1.0 - (double)i / (CLOSE_SHADOW + 1)) / 2.5);
            cairo_arc(cr, cx, cy + 1.5, r + i * 0.8, 0, 2 * M_PI);
            cairo_fill(cr);
        }

        if (close_state != CLOSE_REST)
        {
            preview::set_close_red(cr, close_state == CLOSE_PRESSED);
        } else if (dark)
        {
            cairo_set_source_rgba(cr, 0x3a / 255.0, 0x3a / 255.0, 0x3a / 255.0, 1.0);
        } else
        {
            cairo_set_source_rgba(cr, 0xf3 / 255.0, 0xf3 / 255.0, 0xf3 / 255.0, 1.0);
        }

        cairo_arc(cr, cx, cy, r, 0, 2 * M_PI);
        cairo_fill(cr);
        if (close_state == CLOSE_REST)
        {
            preview::set_ink(cr, surface, 0.10, 0.08);
            cairo_set_line_width(cr, 1.0);
            cairo_arc(cr, cx, cy, r - 0.5, 0, 2 * M_PI);
            cairo_stroke(cr);
            if (dark)
            {
                cairo_set_source_rgba(cr, 1, 1, 1, 1);
            } else
            {
                cairo_set_source_rgba(cr, 0x1b / 255.0, 0x1b / 255.0, 0x1b / 255.0, 1.0);
            }
        } else
        {
            cairo_set_source_rgba(cr, 1, 1, 1, 1);
        }

        const double a = 5.0; // half the X
        cairo_set_line_width(cr, 1.25);
        cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
        cairo_move_to(cr, cx - a, cy - a);
        cairo_line_to(cr, cx + a, cy + a);
        cairo_move_to(cr, cx + a, cy - a);
        cairo_line_to(cr, cx - a, cy + a);
        cairo_stroke(cr);
        cv.upload(close_tex);
        close_scale = scale;
        close_dirty = false;
    }

    // Follows the picture: before each frame while Task view is open (the
    // plug-in's frame hook), else on idle after a change. On the desktop on screen (or on all of them): a desktop switch with
    // Task view open leaves the last desktop's pictures transformed.
    bool on_current_desktop() const
    {
        auto out = view->get_output();
        return view->sticky || style->sliding.count(view.get()) ||
               (out && (out->wset()->get_view_main_workspace(view) == out->wset()->get_current_workspace()));
    }

    void update_geometry()
    {
        if (!scale_transformer() || !view->get_transformed_node()->is_enabled() || !on_current_desktop())
        {
            if (shown)
            {
                push_damage(bbox);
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

        const int out = RING_GAP + RING_W;
        const wf::geometry_t rb = ring ?
            wf::geometry_t{pic.x - out, pic.y - out, pic.width + 2 * out, pic.height + 2 * out} :
            wf::geometry_t{0, 0, 0, 0};
        wf::geometry_t hit{0, 0, 0, 0}, cb{0, 0, 0, 0};
        if (full)
        {
            // As Windows 11: at the picture's top right corner, inside it.
            hit = {pic.x + pic.width - CLOSE_INSET - CLOSE_D, pic.y + CLOSE_INSET, CLOSE_D, CLOSE_D};
            cb  = {hit.x - CLOSE_SHADOW, hit.y - CLOSE_SHADOW, CLOSE_D + 2 * CLOSE_SHADOW,
                CLOSE_D + 2 * CLOSE_SHADOW};
        }

        const wf::geometry_t b = close_only ? cb : join(join(g, rb), cb);
        if (!shown || (g != geometry) || (b != bbox) || dirty || ring_dirty)
        {
            if (shown)
            {
                push_damage(bbox);
            }

            geometry  = g;
            ring_box  = rb;
            close_box = cb;
            close_hit = hit;
            bbox = b;
            shown    = true;
            push_damage(bbox);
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

            wf::region_t ours = damage & self->bbox;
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

            if (self->ring && !empty_box(self->ring_box))
            {
                if (self->ring_dirty || (self->ring_scale != target.scale) ||
                    (self->ring_drawn != wf::dimensions_t{self->ring_box.width, self->ring_box.height}))
                {
                    self->draw_ring(target.scale);
                }

                preview::draw_texture(self->ring_tex, target, self->ring_box, region, alpha);
            }

            if (!self->close_only)
            {
                OpenGL::render_begin(target);
                for (const auto& box : region)
                {
                    target.logic_scissor(wlr_box_from_pixman_box(box));
                    OpenGL::render_texture(wf::texture_t{self->texture.tex}, target, self->geometry,
                        glm::vec4(alpha), OpenGL::TEXTURE_TRANSFORM_INVERT_Y);
                }

                OpenGL::render_end();
            }

            if (self->full && !empty_box(self->close_box))
            {
                if (self->close_dirty || (self->close_scale != target.scale))
                {
                    self->draw_close(target.scale);
                }

                preview::draw_texture(self->close_tex, target, self->close_box, region, alpha);
            }
        }
    };
};

// ------------------------------------------------------ desktop pictures --
//
// Where scale would put each window of a desktop: the same rows, slots and
// fitting as scale's layout_slots() (Wayfire 0.9), in output coordinates.
struct slot_t
{
    wayfire_toplevel_view view;
    wf::geometry_t rect;
};

std::vector<slot_t> scale_layout(std::vector<wayfire_toplevel_view> views, wf::geometry_t workarea)
{
    std::vector<slot_t> out;
    if (views.empty())
    {
        return out;
    }

    const int outer   = scale_option<int>("outer_margin", 0);
    const int spacing = scale_option<int>("spacing", 50);
    workarea.x += outer;
    workarea.y += outer;
    workarea.width  -= 2 * outer;
    workarea.height -= 2 * outer;

    const auto by_y = [] (const wayfire_toplevel_view& a, const wayfire_toplevel_view& b)
    {
        auto ga = a->get_geometry(), gb = b->get_geometry();
        return std::vector<int>{ga.y, ga.height, ga.x, ga.width} <
               std::vector<int>{gb.y, gb.height, gb.x, gb.width};
    };
    const auto by_x = [] (const wayfire_toplevel_view& a, const wayfire_toplevel_view& b)
    {
        auto ga = a->get_geometry(), gb = b->get_geometry();
        return std::vector<int>{ga.x, ga.width, ga.y, ga.height} <
               std::vector<int>{gb.x, gb.width, gb.y, gb.height};
    };
    std::sort(views.begin(), views.end(), [] (auto a, auto b) { return a.get() < b.get(); });
    std::stable_sort(views.begin(), views.end(), by_y);
    const int rows = std::max(1, (int)std::sqrt(views.size() + 1));
    const int per_row = std::max(1, (int)std::ceil((double)views.size() / rows));
    std::vector<std::vector<wayfire_toplevel_view>> grid;
    for (size_t i = 0; i < views.size(); i += per_row)
    {
        grid.emplace_back(views.begin() + i, views.begin() + std::min(views.size(), i + per_row));
        std::stable_sort(grid.back().begin(), grid.back().end(), by_x);
    }

    const double sh = std::max(1.0, (double)(workarea.height - ((int)grid.size() + 1) * spacing) / grid.size());
    for (size_t i = 0; i < grid.size(); i++)
    {
        const int cols  = grid[i].size();
        const double sw = std::max(1.0, (double)(workarea.width - (cols + 1) * spacing) / cols);
        for (int j = 0; j < cols; j++)
        {
            const double x = workarea.x + spacing + (spacing + sw) * j;
            const double y = workarea.y + spacing + (spacing + sh) * i;
            auto g = grid[i][j]->get_geometry();
            const double s = std::min({sw / std::max(1, g.width), sh / std::max(1, g.height), 1.0});
            const double w = g.width * s, h = g.height * s;
            out.push_back({grid[i][j], wf::geometry_t{
                (int)std::round(x + (sw - w) / 2), (int)std::round(y + (sh - h) / 2),
                std::max(1, (int)std::round(w)), std::max(1, (int)std::round(h))}});
        }
    }

    return out;
}

// The window kept on screen (sticky, hidden) while Task view slides to a
// desktop without windows (see switch_desktop): on no desktop's picture.
const wf::view_interface_t *parked_window = nullptr;

// The windows Task view shows on desktop WS of OUTPUT, bottom first.
std::vector<wayfire_toplevel_view> desktop_views(wf::output_t *output, wf::point_t ws)
{
    const bool minimised = scale_option<bool>("include_minimized", false);
    std::vector<wayfire_toplevel_view> views;
    auto all = output->wset()->get_views(wf::WSET_MAPPED_ONLY | wf::WSET_SORT_STACKING);
    for (auto it = all.rbegin(); it != all.rend(); ++it)
    {
        auto v = *it;
        if (v->parent || (v->minimized && !minimised) || (v.get() == parked_window))
        {
            continue;
        }

        if (v->sticky || (output->wset()->get_view_main_workspace(v) == ws))
        {
            views.push_back(v);
        }
    }

    return views;
}

// Renders the miniature into an image file; returns its path (empty on
// failure) and the number of windows in N.
std::string render_desktop(wf::output_t *output, wf::point_t ws, int width, int height, int& n)
{
    const auto og = output->get_relative_geometry();
    auto views    = desktop_views(output, ws);
    n = views.size();
    const double f = std::min((double)width / std::max(1, og.width), (double)height / std::max(1, og.height));
    const double alpha_min = scale_option<double>("minimized_alpha", 0.45);

    wf::render_target_t fb;
    OpenGL::render_begin();
    fb.allocate(width, height);
    OpenGL::render_end();
    fb.geometry = {0, 0, width, height};
    fb.scale    = 1.0f;
    OpenGL::render_begin(fb);
    OpenGL::clear({0, 0, 0, 0});
    OpenGL::render_end();

    // Stacking order is kept for overlapping slots (there are none in
    // scale's layout, but a window and its own picture never fight).
    auto slots = scale_layout(views, output->workarea->get_workarea());
    std::vector<std::unique_ptr<preview::view_preview_t>> previews;
    for (auto& v : views)
    {
        for (auto& s : slots)
        {
            if (s.view != v)
            {
                continue;
            }

            const wf::geometry_t r{(int)std::round(s.rect.x * f), (int)std::round(s.rect.y * f),
                std::max(1, (int)std::round(s.rect.width * f)), std::max(1, (int)std::round(s.rect.height * f))};
            previews.push_back(std::make_unique<preview::view_preview_t>(v, nullptr));
            previews.back()->draw(fb, r, wf::region_t{r}, v->minimized ? alpha_min : 1.0f);
        }
    }

    std::vector<uint8_t> pixels((size_t)width * height * 4);
    OpenGL::render_begin(fb);
    GL_CALL(glBindFramebuffer(GL_READ_FRAMEBUFFER, fb.fb)); // render_begin binds it for drawing only
    GL_CALL(glPixelStorei(GL_PACK_ALIGNMENT, 1));
    GL_CALL(glReadPixels(0, 0, width, height, GL_RGBA, GL_UNSIGNED_BYTE, pixels.data()));
    OpenGL::render_end();
    previews.clear();
    OpenGL::render_begin();
    fb.release();
    OpenGL::render_end();

    // GL rows run bottom up; cairo wants premultiplied ARGB in native order
    // (GL's output is premultiplied already).
    auto img = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, width, height);
    const int stride = cairo_image_surface_get_stride(img);
    uint8_t *data    = cairo_image_surface_get_data(img);
    for (int y = 0; y < height; y++)
    {
        const uint8_t *src = pixels.data() + (size_t)(height - 1 - y) * width * 4;
        auto dst = reinterpret_cast<uint32_t*>(data + (size_t)y * stride);
        for (int x = 0; x < width; x++)
        {
            const uint8_t *p = src + x * 4;
            dst[x] = ((uint32_t)p[3] << 24) | ((uint32_t)p[0] << 16) | ((uint32_t)p[1] << 8) | p[2];
        }
    }

    cairo_surface_mark_dirty(img);
    const char *run = getenv("XDG_RUNTIME_DIR");
    std::string dir = std::string(run && *run ? run : "/tmp") + "/kite-taskview";
    mkdir(dir.c_str(), 0700);
    const std::string path = dir + "/desktop-" + std::to_string(output->get_id()) + "-" +
        std::to_string(ws.x) + "-" + std::to_string(ws.y) + ".png";
    const std::string tmp = path + ".part";
    const bool ok = (cairo_surface_write_to_png(img, tmp.c_str()) == CAIRO_STATUS_SUCCESS) &&
        (std::rename(tmp.c_str(), path.c_str()) == 0);
    cairo_surface_destroy(img);
    return ok ? path : std::string();
}

#ifdef KITE_HAVE_IPC
// The grabbed flash in Task view (owner, 2026-12-07: wherever a touch hold
// grabs something it flashes, as in Files and on the desktop): the moment a
// finger's hold grabs a window, an accent glow over its picture and an accent
// ring round it (the keyboard ring's shape and colours) pulse twice within
// GRAB_FLASH_MS (kite::grab_flash_alpha), then go; the window's lift (4 %)
// stays as its grabbed look until it is dropped. A child of the scene's root
// put in front after scale's drag (core_drag_t's node is the root's front
// child), so it is drawn over the held window, in layout coordinates as that
// node is. It follows the window's picture each frame through the plug-in's
// frame hook (step()), and pushes damage only while it flashes, which is what
// asks for the next frame: no timer. Reduce motion ([kite-animate]
// reduce_motion): never made.
constexpr uint32_t GRAB_FLASH_MS = 350;
constexpr double GRAB_GLOW = 0.30; // the glow over the picture at a pulse's peak

class grab_flash_node_t : public wf::scene::node_t
{
  public:
    grab_flash_node_t(wayfire_toplevel_view view, uint32_t start, std::shared_ptr<label_style_t> style) :
        node_t(false), view(view), start(start), style(std::move(style))
    {}

    ~grab_flash_node_t() override
    {
        tex.release();
    }

    grab_flash_node_t(const grab_flash_node_t&) = delete;
    grab_flash_node_t& operator =(const grab_flash_node_t&) = delete;

    wayfire_toplevel_view view;

    std::string stringify() const override
    {
        return "kite-scale-titles grab flash";
    }

    wf::geometry_t get_bounding_box() override
    {
        return shown ? box : wf::geometry_t{0, 0, 0, 0};
    }

    // Follows the held window and steps the flash to NOW (ms); false once
    // the flash is over (the caller then takes the node away).
    bool step(uint32_t now)
    {
        const uint32_t elapsed = now - start;
        const bool more = elapsed < GRAB_FLASH_MS;
        alpha = more ? (float)kite::grab_flash_alpha(elapsed, GRAB_FLASH_MS) : 0.0f;
        wf::geometry_t b{0, 0, 0, 0};
        if (more && view && view->is_mapped() && view->get_output())
        {
            // the picture as scale and the drag show it (output-local), in
            // layout coordinates, the ring RING_GAP outside it
            const auto pic = view->get_transformed_node()->get_bounding_box();
            const auto og  = view->get_output()->get_layout_geometry();
            const int out  = RING_GAP + RING_W;
            b = {pic.x + og.x - out, pic.y + og.y - out, pic.width + 2 * out, pic.height + 2 * out};
        }

        if (shown)
        {
            push_damage(box);
        }

        box   = b;
        shown = more && !empty_box(b);
        if (shown)
        {
            push_damage(box);
        }

        return more;
    }

    void gen_render_instances(std::vector<wf::scene::render_instance_uptr>& instances,
        wf::scene::damage_callback push_damage, wf::output_t*) override
    {
        instances.push_back(std::make_unique<instance_t>(this, push_damage));
    }

  private:
    uint32_t start;
    std::shared_ptr<label_style_t> style;
    bool shown  = false;
    float alpha = 0.0f;
    wf::geometry_t box{0, 0, 0, 0};
    wf::simple_texture_t tex;
    wf::dimensions_t drawn{0, 0};
    float drawn_scale = 0;

    void push_damage(const wf::region_t& region)
    {
        wf::scene::node_damage_signal ev;
        ev.region = region;
        this->emit(&ev);
    }

    // The glow and the ring at full strength; drawn at the pulse's alpha.
    // Redrawn only when the box changes size (the lift's own animation).
    void draw(float scale)
    {
        const int w = box.width, h = box.height;
        preview::canvas_t cv(w, h, scale);
        auto cr = cv.cr;
        const auto accent = accent_colour();
        const int out = RING_GAP + RING_W;
        cairo_set_source_rgba(cr, accent.r, accent.g, accent.b, GRAB_GLOW);
        preview::rounded_rect(cr, out, out, w - 2 * out, h - 2 * out, std::max(1, RING_R - out));
        cairo_fill(cr);
        const double half = RING_W / 2.0;
        preview::set_source(cr, accent);
        cairo_set_line_width(cr, RING_W);
        preview::rounded_rect(cr, half, half, w - RING_W, h - RING_W, RING_R - half);
        cairo_stroke(cr);
        const wf::color_t inner = style->bg_color; // white, or #2C2C2C in dark mode: reads on any window
        cairo_set_source_rgba(cr, inner.r, inner.g, inner.b, 0.9);
        cairo_set_line_width(cr, 1.0);
        preview::rounded_rect(cr, RING_W + 0.5, RING_W + 0.5, w - 2 * RING_W - 1, h - 2 * RING_W - 1,
            std::max(1.0, RING_R - RING_W - 0.5));
        cairo_stroke(cr);
        cv.upload(tex);
        drawn = {w, h};
        drawn_scale = scale;
    }

    class instance_t : public wf::scene::render_instance_t
    {
        std::shared_ptr<grab_flash_node_t> self;
        wf::scene::damage_callback push_to_parent;
        wf::signal::connection_t<wf::scene::node_damage_signal> on_damage =
            [this] (wf::scene::node_damage_signal *ev) { push_to_parent(ev->region); };

      public:
        instance_t(grab_flash_node_t *self, wf::scene::damage_callback push)
        {
            this->self = std::dynamic_pointer_cast<grab_flash_node_t>(self->shared_from_this());
            this->push_to_parent = push;
            self->connect(&on_damage);
        }

        void schedule_instructions(std::vector<wf::scene::render_instruction_t>& instructions,
            const wf::render_target_t& target, wf::region_t& damage) override
        {
            if (!self->shown || (self->alpha <= 0.0f))
            {
                return;
            }

            wf::region_t ours = damage & self->box;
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
            if ((self->drawn != wf::dimensions_t{self->box.width, self->box.height}) ||
                (self->drawn_scale != target.scale))
            {
                self->draw(target.scale);
            }

            preview::draw_texture(self->tex, target, self->box, region, self->alpha);
        }
    };
};
#endif

class kite_scale_titles_t : public wf::plugin_interface_t, private wf::per_output_tracker_mixin_t<>
{
    std::shared_ptr<label_style_t> style;

  public:
    void init() override
    {
        style = std::make_shared<label_style_t>();
        // Light/dark (the shell's theme engine writes these) and the accent:
        // every label on screen is drawn again once, at the next frame.
        style->bg_color.set_callback(restyle);
        style->text_color.set_callback(restyle);
        style->font.set_callback(restyle);
        if (auto accent = wf::get_core().config.get_option("kite-switcher/accent_color"))
        {
            accent_option = accent;
            accent->add_updated_handler(&restyle);
        }

        init_output_tracking();
        wf::get_core().connect(&on_plugin_activation);
#ifdef KITE_HAVE_IPC
        register_ipc();
        drag_helper->connect(&on_drag_motion);
        drag_helper->connect(&on_drag_done);
        // Connected once, here: before kite-touchpad's (its long press must
        // see the IGNORE) and costing one comparison per touch outside Task view.
        wf::get_core().connect(&on_tv_down);
        wf::get_core().connect(&on_tv_motion);
        wf::get_core().connect(&on_tv_up);
#endif
    }

    void fini() override
    {
#ifdef KITE_HAVE_IPC
        for (auto m : {"select", "state", "close-selected", "workspace", "switch", "desktop-picture",
                       "drop-zones", "drop-watch"})
        {
            ipc->unregister_method(IPC + m);
        }

        on_tv_down.disconnect();
        on_tv_motion.disconnect();
        on_tv_up.disconnect();
        tv_abandon();
        tv.reset();
        kite::touch::set_taken(false);
        on_drag_motion.disconnect();
        on_drag_done.disconnect();
        on_client_gone.disconnect();
        drop_watchers.clear();
        zones.clear();

#endif
        on_plugin_activation.disconnect();
        if (accent_option)
        {
            accent_option->rem_updated_handler(&restyle);
            accent_option.reset();
        }

        stop_hover();
        for (auto& [out, fh] : frame_hooks)
        {
            if (fh->on)
            {
                out->render->rem_effect(&fh->hook);
            }
        }

        frame_hooks.clear();
        end_fast_layout();
        unpark();
        while (!slides.empty())
        {
            release_slide(slides.front().output);
        }

        slides.clear();
        style->sliding.clear();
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
        output->connect(&on_filter);
    }

    void handle_output_removed(wf::output_t *output) override
    {
        stop_frames(output);
        frame_hooks.erase(output);
        release_slide(output);
        if (parked_output == output)
        {
            unpark();
        }

        scaling.erase(output);
        if (hover_output == output)
        {
            set_hover(nullptr, nullptr);
        }

        if (sel_output == output)
        {
            clear_selection();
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
        if (!ev->view)
        {
            return;
        }

        if (ev->view == hover_view)
        {
            set_hover(nullptr, nullptr);
        }

        if (ev->view == pointer_view)
        {
            pointer_view = nullptr;
        }

        if (ev->view == close_pressed)
        {
            close_pressed = nullptr;
        }

        if (auto it = touch_closes.find(ev->view.get()); it != touch_closes.end())
        {
            drop_close(it->second);
            touch_closes.erase(it);
        }

        // The tiles flow again: what lies under the pointer may change.
        if (!scaling.empty())
        {
            idle_hover.run_once([this] () { update_hover(false); });
        }

        if (ev->view == after_close)
        {
            after_close = nullptr;
        }

        remove_label(ev->view);
        if (ev->view == selected)
        {
            // Closed (Delete) or gone: the ring goes to its neighbour.
            selected    = after_close;
            after_close = nullptr;
            if (!selected)
            {
                keyboard = false;
            }

            show_selection();
        }
    };

    // ------------------------------------------- the whole title on hover --
    //
    // Only while scale runs on some output: the pointer is followed through
    // the seat's post-input signals, on the next idle after a motion.

    std::set<wf::output_t*> scaling;
    std::shared_ptr<label_node_t> hover_node;
    // Every window's close button while a finger is in use (kite-touch's
    // shield is up), as a phone's or a tablet's task switcher shows them; gone
    // as the mouse moves again, when only the window under the pointer has
    // one (owner, 2026-12-13). sync_touch_closes keeps the set.
    std::map<const wf::toplevel_view_interface_t*, std::shared_ptr<label_node_t>> touch_closes;

    std::shared_ptr<wf::config::option_base_t> accent_option;
    wf::config::option_base_t::updated_callback_t restyle = [this] ()
    {
        for (auto label : style->labels)
        {
            label->restyle();
        }

        if (hover_node)
        {
            hover_node->restyle();
        }

        for (auto& [key, node] : touch_closes)
        {
            node->restyle();
        }
    };
    wayfire_toplevel_view hover_view = nullptr;
    wf::output_t *hover_output = nullptr;
    wf::wl_idle_call idle_hover;

    // ------------------------------------------------ the keyboard's choice --
    wayfire_toplevel_view selected    = nullptr; // the ring's window
    wayfire_toplevel_view after_close = nullptr; // where the ring goes when it closes
    wayfire_toplevel_view pointer_view = nullptr; // under the pointer after a real motion
    wayfire_toplevel_view pointer_found = nullptr; // under the pointer, however found
    wf::output_t *sel_output = nullptr;
    bool keyboard = false;                         // the ring is shown (keys were last)

    wf::signal::connection_t<wf::output_plugin_activated_changed_signal> on_plugin_activation =
        [this] (wf::output_plugin_activated_changed_signal *ev)
    {
        if (!ev->output)
        {
            return;
        }

        if ((ev->plugin_name == "vswitch") && !ev->activated)
        {
            release_slide(ev->output); // the slide is over
            if (parked_output == ev->output)
            {
                unpark(); // scale ends now, with the old desktop off the screen
            }

            return;
        }

        if (ev->plugin_name != "scale")
        {
            return;
        }

        if (ev->activated)
        {
            start_frames(ev->output);
            if (scaling.empty())
            {
                wf::get_core().connect(&on_motion);
                wf::get_core().connect(&on_motion_absolute);
                wf::get_core().connect(&on_key);
                wf::get_core().connect(&on_button);
                wf::get_core().connect(&on_shield);
            }

            scaling.insert(ev->output);
            if (sel_output == ev->output)
            {
                clear_selection();
            }

            idle_hover.run_once([this] () { update_hover(false); });
        } else
        {
            scaling.erase(ev->output);
#ifdef KITE_HAVE_IPC
            if (tv_out == ev->output)
            {
                tv_abandon(); // Task view closed under a finger
            }

#endif
            release_slide(ev->output);
            if (parked_output == ev->output)
            {
                // Task view closed during the slide: the window goes home
                // before scale shows it where it is.
                unpark();
            }

            if (hover_output == ev->output)
            {
                set_hover(nullptr, nullptr);
            }

            if (sel_output == ev->output)
            {
                clear_selection();
            }

            if (scaling.empty())
            {
                stop_hover();
            }
        }
    };

    wf::signal::connection_t<wf::post_input_event_signal<wlr_pointer_motion_event>> on_motion =
        [this] (auto) { idle_hover.run_once([this] () { update_hover(true); }); };
    wf::signal::connection_t<wf::post_input_event_signal<wlr_pointer_motion_absolute_event>> on_motion_absolute =
        [this] (auto) { idle_hover.run_once([this] () { update_hover(true); }); };

    // kite-touch's shield went up (a finger: the hidden cursor is where the
    // mouse was left, so no tile is under the pointer) or down.
    wf::signal::connection_t<kite::touch::shield_signal> on_shield =
        [this] (kite::touch::shield_signal*) { idle_hover.run_once([this] () { update_hover(false); }); };

    // ------------------------------------------------------ the frame hook --
    //
    // Labels follow their pictures in the same frame: scale moves the
    // pictures in its pre-render hook, so the labels are placed in a damage
    // hook (run after every pre-render hook, before the frame is drawn) of
    // each output Task view is open on, for as long as it has labels. An
    // idle call after the frame would draw them a frame behind. Effects run
    // only when the output draws a frame: nothing runs while it is still.

    struct frame_hook_t
    {
        wf::effect_hook_t hook;
        bool on = false;
    };
    std::map<wf::output_t*, std::unique_ptr<frame_hook_t>> frame_hooks;

    void start_frames(wf::output_t *out)
    {
        auto& fh = frame_hooks[out];
        if (!fh)
        {
            fh = std::make_unique<frame_hook_t>();
            fh->hook = [this, out] () { on_frame(out); };
        }

        if (!fh->on)
        {
            out->render->add_effect(&fh->hook, wf::OUTPUT_EFFECT_DAMAGE);
            fh->on = true;
        }
    }

    void stop_frames(wf::output_t *out)
    {
        auto it = frame_hooks.find(out);
        if ((it != frame_hooks.end()) && it->second->on)
        {
            out->render->rem_effect(&it->second->hook);
            it->second->on = false;
        }
    }

    void on_frame(wf::output_t *out)
    {
        hold_slides(out);
#ifdef KITE_HAVE_IPC
        tv_flash_frame();
#endif
        bool labels = false;
        bool missing = false; // a shown window without its finger's close button
        const bool finger = kite::touch::shield_up() && scaling.count(out);
        for (auto l : style->labels)
        {
            if (l->view->get_output() == out)
            {
                l->sync();
                labels = true;
                missing = missing || (finger && l->is_shown() && !touch_closes.count(l->view.get()));
            }
        }

        if (missing)
        {
            // made outside the frame: the scene is not changed while it is drawn
            idle_hover.run_once([this] () { update_hover(false); });
        }

        if (hover_node && (hover_output == out))
        {
            hover_node->sync();
        }

        for (auto& [key, node] : touch_closes)
        {
            if (node->view->get_output() == out)
            {
                node->sync();
            }
        }

        // Task view has closed and its pictures are back in place.
        if (!labels && !scaling.count(out))
        {
            stop_frames(out);
        }
    }

    // ----------------------------------- the desktop Task view slides from --
    //
    // When Task view switches desktops, scale lets go of the old desktop's
    // windows (our filter hides them, see switch_desktop), and scale sends a
    // window it hides back to full size while fading it out: the pictures
    // would grow and fade as their desktop slides away. Instead each keeps
    // the picture it had (size, place, opacity) and slides out with its
    // desktop: before each frame, after scale's own update, its transform is
    // put back (and shown again if scale already hid it). Held until vswitch's
    // slide ends (or Task view closes); by then the desktop is off the screen.
    //
    // The new desktop's windows arrive already laid out: for the switch,
    // scale's duration is 1 ms, so the pictures it lays out for that desktop
    // are in their places before the first frame of the slide (instead of
    // shrinking from the windows' own places as the desktop slides in). The
    // duration goes back once scale's own duration has passed: by then every
    // move started for the switch has run its course at either length.

    std::string saved_duration;  // scale/duration as the user set it, during a switch
    bool fast_layout = false;
    wf::wl_timer<false> fast_timer;

    void start_fast_layout()
    {
        auto opt = wf::get_core().config.get_option("scale/duration");
        if (!opt)
        {
            return;
        }

        int length = 300;
        if (auto typed = std::dynamic_pointer_cast<wf::config::option_t<wf::animation_description_t>>(opt))
        {
            length = typed->get_value().length_ms;
        }

        if (!fast_layout)
        {
            saved_duration = opt->get_value_str();
            fast_layout    = true;
            fast_ms = length;
            opt->set_value_str("1");
        }

        fast_timer.set_timeout(std::max(1, fast_ms) + 40, [this] () { end_fast_layout(); });
    }

    int fast_ms = 0;

    void end_fast_layout()
    {
        fast_timer.disconnect();
        if (!fast_layout)
        {
            return;
        }

        fast_layout = false;
        if (auto opt = wf::get_core().config.get_option("scale/duration"))
        {
            opt->set_value_str(saved_duration);
        }
    }

    struct slide_t
    {
        std::weak_ptr<wf::view_interface_t> view;
        wf::output_t *output;
        double scale_x, scale_y, translation_x, translation_y, alpha;
        bool shown_again = false; // scale hid it (its fade ran out): shown until the slide ends
    };
    std::vector<slide_t> slides;

    void hold_slides(wf::output_t *out)
    {
        for (auto& s : slides)
        {
            auto v = s.view.lock();
            auto view = v ? wf::toplevel_cast(v.get()) : nullptr;
            if (!view || (s.output != out))
            {
                continue;
            }

            auto tr = view->get_transformed_node()->get_transformer<wf::scene::view_2d_transformer_t>("scale");
            if (tr && !s.shown_again && !view->get_transformed_node()->is_enabled())
            {
                wf::scene::set_node_enabled(view->get_transformed_node(), true);
                s.shown_again = true;
            }

            // The parked window stays on the screen (sticky): its picture is
            // moved by the distance to its own desktop, so it slides with it.
            double tx = s.translation_x, ty = s.translation_y;
            if (view.get() == parked_view().get())
            {
                const auto cur = out->wset()->get_current_workspace();
                const auto og  = out->get_relative_geometry();
                tx += (parked_home.x - cur.x) * og.width;
                ty += (parked_home.y - cur.y) * og.height;
            }

            if (!tr || ((tr->scale_x == s.scale_x) && (tr->scale_y == s.scale_y) &&
                        (tr->translation_x == tx) && (tr->translation_y == ty) && (tr->alpha == s.alpha)))
            {
                continue;
            }

            view->get_transformed_node()->begin_transform_update();
            tr->scale_x = s.scale_x;
            tr->scale_y = s.scale_y;
            tr->translation_x = tx;
            tr->translation_y = ty;
            tr->alpha = s.alpha;
            view->get_transformed_node()->end_transform_update();
        }
    }

    void release_slide(wf::output_t *out)
    {
        bool any = false;
        for (auto it = slides.begin(); it != slides.end();)
        {
            if (it->output != out)
            {
                ++it;
                continue;
            }

            if (auto v = it->view.lock())
            {
                auto view = wf::toplevel_cast(v.get());
                style->sliding.erase(view.get());
                if (it->shown_again)
                {
                    // Hidden again, as scale left it (balances our enable).
                    wf::scene::set_node_enabled(view->get_transformed_node(), false);
                }
            }

            it  = slides.erase(it);
            any = true;
        }

        if (any)
        {
            // Their labels go (the next frame would do it too, if one comes).
            for (auto l : style->labels)
            {
                if (l->view->get_output() == out)
                {
                    l->sync();
                }
            }
        }
    }

    // ------------------------------- keys the search's filter must not keep --
    int unfilter = 0;   // control characters the filter took since the last idle
    bool faking  = false;
    wf::wl_idle_call idle_unfilter;

    wf::signal::connection_t<wf::input_event_signal<wlr_keyboard_key_event>> on_key =
        [this] (wf::input_event_signal<wlr_keyboard_key_event> *ev)
    {
        if (faking || !ev->event || (ev->event->state != WL_KEYBOARD_KEY_STATE_PRESSED))
        {
            return;
        }

        const uint32_t code = ev->event->keycode;
        auto out = wf::get_core().seat->get_active_output();
        if ((code == KEY_ESC) || (code == KEY_ENTER) || (code == KEY_BACKSPACE) || !out || !scaling.count(out))
        {
            return; // the filter ignores the first two itself
        }

        auto kb = wlr_seat_get_keyboard(wf::get_core().get_current_seat());
        if (!kb || !kb->xkb_state)
        {
            return;
        }

        char text[8] = {0};
        const int n = xkb_state_key_get_utf8(kb->xkb_state, code + 8, text, sizeof(text));
        if ((n == 1) && (((unsigned char)text[0] < 0x20) || (text[0] == 0x7f)))
        {
            unfilter++;
            idle_unfilter.run_once([this] () { take_back(); });
        }
    };

    void take_back()
    {
        const int n = unfilter;
        unfilter = 0;
        auto kb  = wlr_seat_get_keyboard(wf::get_core().get_current_seat());
        if (!kb)
        {
            return;
        }

        faking = true;
        for (int i = 0; i < n; i++)
        {
            for (auto state : {WL_KEYBOARD_KEY_STATE_PRESSED, WL_KEYBOARD_KEY_STATE_RELEASED})
            {
                wlr_keyboard_key_event key{};
                key.time_msec = wf::get_current_time();
                key.keycode   = KEY_BACKSPACE;
                key.update_state = false;
                key.state = state;
                wf::input_event_signal<wlr_keyboard_key_event> sig;
                sig.event  = &key;
                sig.device = &kb->base;
                wf::get_core().emit(&sig);
            }
        }

        faking = false;
    }

    void stop_hover()
    {
        on_motion.disconnect();
        on_motion_absolute.disconnect();
        on_key.disconnect();
        on_button.disconnect();
        on_shield.disconnect();
        close_pressed = nullptr;
        idle_unfilter.disconnect();
        unfilter = 0;
        idle_hover.disconnect();
        set_hover(nullptr, nullptr);
        clear_touch_closes();
    }

    // MOVED: after a real pointer motion (the pointer then wins over the
    // keys); otherwise only the label follows what lies under it. While
    // kite-touch's shield is up (Task view used by touch) the cursor is
    // hidden where the mouse was left: nothing is under the pointer then.
    void update_hover(bool moved)
    {
        const auto c = wf::get_core().get_cursor_position();
        auto out = wf::get_core().output_layout->get_output_at(c.x, c.y);
        wayfire_toplevel_view found = nullptr;
        if (out && scaling.count(out) && !kite::touch::shield_up())
        {
            const auto og = out->get_layout_geometry();
            const wf::point_t p{(int)std::floor(c.x) - og.x, (int)std::floor(c.y) - og.y};
            for (auto label : style->labels)
            {
                if (label->is_shown() && (label->view->get_output() == out) &&
                    ((label->last_pic & p) || (label->label_geometry() & p)))
                {
                    found = label->view;
                }
            }
        }

        pointer_found = found;
        if (moved)
        {
            pointer_view = found;
            if (keyboard)
            {
                keyboard = false;
                show_selection();
                return;
            }
        }

        if (!keyboard)
        {
            set_hover(found, found ? out : nullptr);
        }

        update_close_state();
        sync_touch_closes();
    }

    // Every shown window of Task view gets its close button while the shield
    // is up (a finger), none once it is down (the mouse moved).
    void sync_touch_closes()
    {
        if (!kite::touch::shield_up() || scaling.empty())
        {
            clear_touch_closes();
            return;
        }

        std::map<const wf::toplevel_view_interface_t*, wayfire_toplevel_view> want;
        for (auto label : style->labels)
        {
            auto out = label->view->get_output();
            if (out && scaling.count(out) && label->is_shown())
            {
                want[label->view.get()] = label->view;
            }
        }

        for (auto it = touch_closes.begin(); it != touch_closes.end();)
        {
            if (want.count(it->first))
            {
                ++it;
            } else
            {
                drop_close(it->second);
                it = touch_closes.erase(it);
            }
        }

        for (auto& [key, view] : want)
        {
            if (!touch_closes.count(key))
            {
                auto node = std::make_shared<label_node_t>(view, style, true, true);
                wf::scene::add_front(view->get_output()->node_for_layer(wf::scene::layer::OVERLAY), node);
                node->sync();
                touch_closes[key] = node;
            }
        }
    }

    static void drop_close(std::shared_ptr<label_node_t> node)
    {
        wf::scene::damage_node(node, node->get_bounding_box());
        wf::scene::remove_child(node);
    }

    void clear_touch_closes()
    {
        for (auto& [key, node] : touch_closes)
        {
            drop_close(node);
        }

        touch_closes.clear();
    }

    // The window whose touch close button is at P (layout coordinates).
    wayfire_toplevel_view touch_close_at(wf::pointf_t p)
    {
        for (auto& [key, node] : touch_closes)
        {
            auto out = node->view->get_output();
            if (!out)
            {
                continue;
            }

            const auto og = out->get_layout_geometry();
            if (node->on_close(wf::pointf_t{p.x - og.x, p.y - og.y}))
            {
                return node->view;
            }
        }

        return nullptr;
    }

    // ---------------------------------------------- the tile's close button --
    //
    // Drawn by the whole-title label (on the window under the pointer, or the
    // one the keyboard chose). A left click on it closes that window, as
    // Delete and a middle click do; scale never sees that click, so it does
    // not open the window. Pointer buttons are heard only while scale runs.

    wayfire_toplevel_view close_pressed = nullptr; // pressed on its button, not let go yet

    // The pointer, output-local, if it is on OUT (never while kite-touch's
    // shield holds it: the cursor is then hidden where the mouse was left).
    static bool pointer_on(wf::output_t *out, wf::pointf_t& p)
    {
        const auto c = wf::get_core().get_cursor_position();
        if (!out || kite::touch::shield_up() || (wf::get_core().output_layout->get_output_at(c.x, c.y) != out))
        {
            return false;
        }

        const auto og = out->get_layout_geometry();
        p = {c.x - og.x, c.y - og.y};
        return true;
    }

    bool pointer_on_close()
    {
        wf::pointf_t p;
        return hover_node && pointer_on(hover_output, p) && hover_node->on_close(p);
    }

    void update_close_state()
    {
        if (!hover_node)
        {
            return;
        }

        if (!hover_node->is_shown())
        {
            hover_node->sync(); // just made: place it now, not on the next idle
        }

        const bool on = pointer_on_close();
        hover_node->set_close_state(!on ? label_node_t::CLOSE_REST :
            ((close_pressed == hover_view) ? label_node_t::CLOSE_PRESSED : label_node_t::CLOSE_HOT));
    }

    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_button_event>> on_button =
        [this] (wf::input_event_signal<wlr_pointer_button_event> *ev)
    {
        if (!ev->event || (ev->event->button != BTN_LEFT))
        {
            return;
        }

        if (ev->event->state == WL_POINTER_BUTTON_STATE_PRESSED)
        {
            if (pointer_on_close())
            {
                ev->mode = wf::input_event_processing_mode_t::IGNORE;
                close_pressed = hover_view;
                update_close_state();
            }

            return;
        }

        if (!close_pressed)
        {
            return;
        }

        // The release of a press on a button: never scale's.
        ev->mode = wf::input_event_processing_mode_t::IGNORE;
        auto view = close_pressed;
        close_pressed = nullptr;
        if (pointer_on_close() && (hover_view == view))
        {
            close_window(view);
        }

        update_close_state();
    };

    // Closes VIEW from Task view; when it is the keyboard's choice, the ring
    // goes to its neighbour (Delete does the same through close-selected).
    void close_window(wayfire_toplevel_view view)
    {
        auto flat   = flatten(rows_on(view->get_output()));
        const int i = index_of(flat, view);
        if (keyboard && (view == selected) && (i >= 0))
        {
            const int n = flat.size();
            after_close = (n > 1) ? flat[(i + 1 < n) ? i + 1 : i - 1]->view : nullptr;
        }

        view->close();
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

    // ------------------------------------------------ keyboard selection --

    label_node_t *label_of(wayfire_toplevel_view view) const
    {
        for (auto l : style->labels)
        {
            if (l->view == view)
            {
                return l;
            }
        }

        return nullptr;
    }

    // The windows scale shows on OUT (on screen, not hidden by the search),
    // in rows top to bottom, each left to right.
    std::vector<std::vector<label_node_t*>> rows_on(wf::output_t *out) const
    {
        std::vector<label_node_t*> shown;
        if (!out || !scaling.count(out))
        {
            return {};
        }

        // Only this desktop's windows: after a switch the last desktop's
        // pictures keep their transformers, off the screen.
        const auto og = out->get_relative_geometry();
        const auto ws = out->wset()->get_current_workspace();
        for (auto l : style->labels)
        {
            const auto pic = l->picture_now();
            if (l->scaled_now() && (l->view->get_output() == out) && l->view->is_mapped() &&
                (l->view->sticky || (out->wset()->get_view_main_workspace(l->view) == ws)) &&
                !empty_box(pic) && (og & pic))
            {
                shown.push_back(l);
            }
        }

        std::sort(shown.begin(), shown.end(), [] (label_node_t *a, label_node_t *b)
        {
            return a->centre().y < b->centre().y;
        });
        std::vector<std::vector<label_node_t*>> rows;
        for (auto l : shown)
        {
            // scale centres each picture in its slot: one row, one centre line
            if (!rows.empty())
            {
                auto first = rows.back().front();
                const int tol = std::max(4, std::min(first->picture_now().height, l->picture_now().height) / 2);
                if (std::abs(l->centre().y - first->centre().y) <= tol)
                {
                    rows.back().push_back(l);
                    continue;
                }
            }

            rows.push_back({l});
        }

        for (auto& row : rows)
        {
            std::sort(row.begin(), row.end(), [] (label_node_t *a, label_node_t *b)
            {
                return a->centre().x < b->centre().x;
            });
        }

        return rows;
    }

    static std::vector<label_node_t*> flatten(const std::vector<std::vector<label_node_t*>>& rows)
    {
        std::vector<label_node_t*> flat;
        for (auto& row : rows)
        {
            flat.insert(flat.end(), row.begin(), row.end());
        }

        return flat;
    }

    static int index_of(const std::vector<label_node_t*>& flat, wayfire_toplevel_view view)
    {
        for (size_t i = 0; i < flat.size(); i++)
        {
            if (flat[i]->view == view)
            {
                return i;
            }
        }

        return -1;
    }

    // Where DIR goes from FROM.
    static label_node_t *step(const std::vector<std::vector<label_node_t*>>& rows, label_node_t *from,
        const std::string& dir)
    {
        const auto flat = flatten(rows);
        const int i     = index_of(flat, from->view);
        const int n     = flat.size();
        if ((dir == "next") || (dir == "prev"))
        {
            return flat[((i + ((dir == "next") ? 1 : -1)) % n + n) % n];
        }

        if ((dir == "right") || (dir == "left"))
        {
            return flat[std::clamp(i + ((dir == "right") ? 1 : -1), 0, n - 1)];
        }

        int r = 0;
        for (size_t k = 0; k < rows.size(); k++)
        {
            if (std::find(rows[k].begin(), rows[k].end(), from) != rows[k].end())
            {
                r = k;
            }
        }

        const int target = r + ((dir == "down") ? 1 : -1);
        if ((target < 0) || (target >= (int)rows.size()))
        {
            return from;
        }

        label_node_t *best = rows[target].front();
        for (auto l : rows[target])
        {
            if (std::abs(l->centre().x - from->centre().x) < std::abs(best->centre().x - from->centre().x))
            {
                best = l;
            }
        }

        return best;
    }

    void clear_selection()
    {
        selected = after_close = pointer_view = pointer_found = nullptr;
        keyboard = false;
        for (auto l : style->labels)
        {
            l->set_ring(false);
        }

        sel_output = nullptr;
    }

    // Puts the ring and the whole-title label where they belong now.
    void show_selection()
    {
        for (auto l : style->labels)
        {
            l->set_ring(keyboard && (l->view == selected));
        }

        if (keyboard && selected)
        {
            set_hover(selected, selected->get_output());
            update_close_state();
        } else
        {
            set_hover(pointer_found, pointer_found ? pointer_found->get_output() : nullptr);
        }
    }

    void select(const std::string& dir, uint32_t start)
    {
        auto out  = wf::get_core().seat->get_active_output();
        auto rows = rows_on(out);
        auto flat = flatten(rows);
        if (flat.empty())
        {
            return;
        }

        sel_output = out;
        label_node_t *base = nullptr;
        bool move = true;
        if (!keyboard && pointer_view && (index_of(flat, pointer_view) >= 0))
        {
            base = flat[index_of(flat, pointer_view)];  // the pointer was last: start there
        } else if (selected && (index_of(flat, selected) >= 0))
        {
            base = flat[index_of(flat, selected)];
        }

        if (!base)
        {
            // The first key shows the ring on the window Enter would open.
            move = false;
            for (auto l : flat)
            {
                if (l->view->get_id() == start)
                {
                    base = l;
                }
            }

            base = base ? base : flat.front();
        }

        selected = (move ? step(rows, base, dir) : base)->view;
        keyboard = true;
        pointer_view = nullptr;
        show_selection();
    }

    // To desktop WS of OUT with vswitch's slide, Task view staying open and its
    // windows shown only as Task view's tiles from the first frame to the last.
    //
    // * Both desktops with windows: scale would end half way (Wayfire moves
    //   the windows one by one, and scale gives up the moment none is left on
    //   the desktop it shows), so one window it shows (the anchor) stays put
    //   (sticky) while the others move, and goes back to its own desktop
    //   straight after, before anything is drawn. The old desktop's tiles
    //   slide out as they were (hold_slides); the new desktop's windows are
    //   laid out before the first frame (start_fast_layout).
    // * To a desktop without windows: the anchor stays sticky and hidden
    //   ("parked") for as long as the slide lasts, its picture moved with its
    //   own desktop, so scale stays on and the old tiles slide out as tiles;
    //   when the slide is over (the old desktop off the screen) it goes home
    //   and scale ends there, unseen. The shell then shows the empty desktop.
    // * From a desktop without windows (Task view open, scale off): the slide
    //   starts and scale is switched on for the new desktop in the same call,
    //   its windows laid out before the first frame.
    // Answers how many windows the new desktop has.
    int switch_desktop(wf::output_t *out, wf::point_t ws)
    {
        auto wset = out->wset();
        const auto old = wset->get_current_workspace();
        const int windows = desktop_views(out, ws).size();
        if (ws == old)
        {
            return windows;
        }

        if (!scaling.count(out))
        {
            wset->request_workspace(ws);
#ifdef KITE_HAVE_IPC
            if (windows > 0)
            {
                start_fast_layout();
                nlohmann::json data;
                data["output-id"] = out->get_id();
                ipc->call_method("scale/toggle", data);
            }
#endif
            return windows;
        }

        if (sel_output == out)
        {
            clear_selection();
        }

        // The anchor: a window scale shows here (one not minimised if any),
        // else the one already parked (a slide on from an empty desktop).
        const auto shown = flatten(rows_on(out));
        wayfire_toplevel_view anchor = nullptr;
        for (auto l : shown)
        {
            if (!l->view->sticky && (!anchor || (anchor->minimized && !l->view->minimized)))
            {
                anchor = l->view;
            }
        }

        const bool was_parked = (anchor == nullptr) && (parked_view() != nullptr);
        if (was_parked)
        {
            anchor = parked_view();
        }

        // scale keeps a window as its own choice, and when it ends it goes
        // to that window's desktop: back to the one just left. Hidden by our
        // filter once the new desktop is current, the old desktop's windows
        // stop being scale's choice and scale takes the new desktop's last
        // used window instead.
        std::vector<slide_t> leaving;
        for (auto& l : shown)
        {
            hide_views.push_back(l->view);
            for (auto v : l->view->enumerate_views(false))
            {
                auto tr = v->get_transformed_node()->get_transformer<wf::scene::view_2d_transformer_t>("scale");
                if (tr)
                {
                    leaving.push_back({v->weak_from_this(), out, tr->scale_x, tr->scale_y,
                        tr->translation_x, tr->translation_y, tr->alpha});
                }
            }
        }

        if (anchor)
        {
            anchor->set_sticky(true);
            start_fast_layout();
        }

        hide_output = out;
        hide_after  = ws;
        if (anchor && (windows == 0) && !was_parked)
        {
            park(anchor, out, old); // hidden by our filter from now on
        }

        wset->request_workspace(ws);
        if (anchor && (windows > 0))
        {
            if (was_parked)
            {
                unpark();
            } else
            {
                anchor->set_sticky(false);
                wset->move_to_workspace(anchor, old);
            }
        }

        hide_views.clear();
        hide_output = nullptr;

        // Only while vswitch slides (with it, the old desktop is drawn as it
        // leaves the screen; without it, it is gone at once).
        const bool sliding = out->is_plugin_active("vswitch") && scaling.count(out);
        if (!leaving.empty() && sliding)
        {
            for (auto& sl : leaving)
            {
                if (auto v = sl.view.lock())
                {
                    style->sliding.insert(wf::toplevel_cast(v.get()).get());
                }

                slides.push_back(std::move(sl));
            }

            start_frames(out);
            hold_slides(out);
        }

        if (!sliding && parked_view())
        {
            unpark(); // no slide to wait for
        }

        return windows;
    }

    // The parked window (see switch_desktop): sticky and hidden by our
    // filter until the slide to a desktop without windows is over.
    std::weak_ptr<wf::view_interface_t> parked;
    wf::output_t *parked_output = nullptr;
    wf::point_t parked_home{0, 0};

    wayfire_toplevel_view parked_view() const
    {
        auto v = parked.lock();
        return v ? wf::toplevel_cast(v.get()) : nullptr;
    }

    void park(wayfire_toplevel_view view, wf::output_t *out, wf::point_t home)
    {
        parked = view->weak_from_this();
        parked_output = out;
        parked_home   = home;
        parked_window = view.get();
    }

    // Home again: scale then ends by itself (no window is left on the desktop
    // it shows) and puts the old desktop's windows back, off the screen.
    void unpark()
    {
        auto view = parked_view();
        auto out  = parked_output;
        parked.reset();
        parked_output = nullptr;
        parked_window = nullptr;
        if (!view || !out)
        {
            return;
        }

        view->set_sticky(false);
        if (view->is_mapped() && (view->get_output() == out))
        {
            out->wset()->move_to_workspace(view, parked_home);
        }
    }

    // Only while switch_desktop() runs.
    std::vector<wayfire_toplevel_view> hide_views;
    wf::output_t *hide_output = nullptr;
    wf::point_t hide_after{0, 0};

    wf::signal::connection_t<scale_filter_signal> on_filter = [this] (scale_filter_signal *ev)
    {
        auto hide = [ev] (wayfire_toplevel_view v)
        {
            auto& shown = ev->views_shown;
            shown.erase(std::remove(shown.begin(), shown.end(), v), shown.end());
            if (std::find(ev->views_hidden.begin(), ev->views_hidden.end(), v) == ev->views_hidden.end())
            {
                ev->views_hidden.push_back(v);
            }
        };
        if (auto p = parked_view())
        {
            hide(p);
        }

        // Not while the windows are still moving: scale would only pick
        // another window of the old desktop.
        if (hide_views.empty() || !hide_output || (hide_output->wset()->get_current_workspace() != hide_after))
        {
            return;
        }

        for (auto v : hide_views)
        {
            hide(v);
        }
    };

#ifdef KITE_HAVE_IPC
    const std::string IPC = "kite-scale-titles/";
    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> ipc;

    nlohmann::json state_json()
    {
        auto out  = wf::get_core().seat->get_active_output();
        auto flat = flatten(rows_on(out));
        nlohmann::json ids = nlohmann::json::array();
        for (auto l : flat)
        {
            ids.push_back(l->view->get_id());
        }

        auto res = wf::ipc::json_ok();
        const bool shown = keyboard && selected && (index_of(flat, selected) >= 0);
        res["selected"] = shown ? nlohmann::json(selected->get_id()) : nlohmann::json(nullptr);
        res["keyboard"] = shown;
        res["views"]    = ids;
        return res;
    }

    static wf::output_t *output_from(const nlohmann::json& data)
    {
        if (data.contains("output-id") && data["output-id"].is_number_integer())
        {
            return wf::ipc::find_output_by_id(data["output-id"].get<int>());
        }

        return wf::get_core().seat->get_active_output();
    }

    static int int_from(const nlohmann::json& data, const char *key, int fallback)
    {
        return (data.contains(key) && data[key].is_number_integer()) ? data[key].get<int>() : fallback;
    }

    void register_ipc()
    {
        ipc->register_method(IPC + "select", [this] (const nlohmann::json& data)
        {
            static const std::set<std::string> dirs{"left", "right", "up", "down", "next", "prev"};
            if (!data.contains("direction") || !data["direction"].is_string() ||
                !dirs.count(data["direction"].get<std::string>()))
            {
                return wf::ipc::json_error("direction: left, right, up, down, next or prev");
            }

            const uint32_t start = (data.contains("start") && data["start"].is_number_unsigned()) ?
                data["start"].get<uint32_t>() : 0;
            select(data["direction"].get<std::string>(), start);
            return state_json();
        });
        ipc->register_method(IPC + "state", [this] (auto) { return state_json(); });
        ipc->register_method(IPC + "close-selected", [this] (auto)
        {
            auto flat = flatten(rows_on(wf::get_core().seat->get_active_output()));
            const int i = selected ? index_of(flat, selected) : -1;
            if (keyboard && (i >= 0))
            {
                close_window(selected);
            }

            return state_json();
        });
        ipc->register_method(IPC + "workspace", on_switch);
        ipc->register_method(IPC + "switch", on_switch);
        ipc->register_method(IPC + "desktop-picture", on_picture);
        ipc->register_method(IPC + "drop-zones", on_zones);
        ipc->register_method(IPC + "drop-watch", on_watch);
        ipc->connect(&on_client_gone);
    }

    // ------------------------------------------------- a finger on a window --
    //
    // See the top and kite-taskview-touch.hpp. Every finger of a touch that
    // began on scale's grab is IGNOREd (scale and the apps never see it);
    // the lift too, as Wayfire never registered the finger.

    static constexpr double TV_LIFT = 1.0 / 1.04; // core_drag_t's scale: 4 % larger

    kite::taskview_touch_t tv;
    wf::wl_timer<false> tv_timer;
    wf::output_t *tv_out = nullptr;
    int tv_id = -1;               // the finger that decides
    wf::pointf_t tv_point;        // where it is now (layout)
    bool tv_dead      = false;    // Task view closed under it: no action
    bool tv_dragging  = false;    // a held window follows the finger
    std::shared_ptr<grab_flash_node_t> tv_flash; // the grabbed flash, while it runs (350 ms)

    static bool reduce_motion()
    {
        auto opt = wf::get_core().config.get_option<bool>("kite-animate/reduce_motion");
        return opt && opt->get_value();
    }

    // The hold grabbed VIEW: its flash begins (not with Reduce motion).
    void tv_flash_start(wayfire_toplevel_view view)
    {
        tv_flash_stop();
        if (reduce_motion())
        {
            return; // the lift alone: no blinking
        }

        tv_flash = std::make_shared<grab_flash_node_t>(view, wf::get_current_time(), style);
        wf::scene::add_front(wf::get_core().scene(), tv_flash); // over the drag's own node
        tv_flash->step(wf::get_current_time());
        if (tv_out)
        {
            start_frames(tv_out); // the frame hook steps it (on already while Task view is open)
        }
    }

    void tv_flash_stop()
    {
        if (tv_flash)
        {
            wf::scene::damage_node(tv_flash, tv_flash->get_bounding_box());
            wf::scene::remove_child(tv_flash);
            tv_flash = nullptr;
        }
    }

    // Each frame of an output Task view is open on: the flash follows the
    // held window and goes once it is over (or the window went away).
    void tv_flash_frame()
    {
        if (tv_flash && (!tv_flash->step(wf::get_current_time()) || !tv_dragging))
        {
            tv_flash_stop();
        }
    }

    static bool touchpad_mode()
    {
        auto mode = wf::get_core().config.get_option<std::string>("kite-touchpad/mode");
        return mode && (mode->get_value() == "touchpad");
    }

    static bool is_scale_grab(wf::scene::node_t *node)
    {
        return node && (node->stringify().rfind("scale-input-grab", 0) == 0);
    }

    static wf::pointf_t touch_layout_point(wlr_touch *touch, double x, double y)
    {
        double lx = 0, ly = 0;
        wlr_cursor_absolute_to_layout_coords(wf::get_core().get_wlr_cursor(), &touch->base, x, y, &lx, &ly);
        return {lx, ly};
    }

    // The window whose picture (or label) holds P, layout coordinates, on OUT.
    wayfire_toplevel_view tv_view_at(wf::output_t *out, wf::pointf_t p) const
    {
        if (!out)
        {
            return nullptr;
        }

        const auto og = out->get_layout_geometry();
        const wf::point_t q{(int)std::floor(p.x) - og.x, (int)std::floor(p.y) - og.y};
        wayfire_toplevel_view found = nullptr;
        for (auto label : style->labels)
        {
            if (label->is_shown() && (label->view->get_output() == out) &&
                ((label->last_pic & q) || (label->label_geometry() & q)))
            {
                found = label->view;
            }
        }

        return found;
    }

    void tv_done_if_idle()
    {
        if (!tv.busy())
        {
            tv_timer.disconnect();
            tv_out = nullptr;
            tv_id  = -1;
            tv_dead = false;
            kite::touch::set_taken(false);
        }
    }

    // Task view closed (or the plug-in unloads) while a finger is down: a
    // held window is let go where it is; the rest of the touch does nothing.
    void tv_abandon()
    {
        tv_timer.disconnect();
        tv_flash_stop();
        if (tv_dragging)
        {
            tv_dragging = false;
            drag_helper->handle_input_released();
        }

        if (tv.busy())
        {
            tv_dead = true;
        }
    }

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_down_event>> on_tv_down =
        [this] (wf::input_event_signal<wlr_touch_down_event> *ev)
    {
        if (!ev->event || !ev->event->touch)
        {
            return;
        }

        const int id = ev->event->touch_id;
        if (tv.busy())
        {
            // another finger of a touch that is Task view's
            ev->mode = wf::input_event_processing_mode_t::IGNORE;
            tv.down(id, ev->event->time_msec, 0, 0, false);
            if (!tv.deadline())
            {
                tv_timer.disconnect();
            }

            return;
        }

        if (scaling.empty() || (ev->mode == wf::input_event_processing_mode_t::IGNORE) ||
            touchpad_mode() || drag_helper->view)
        {
            return;
        }

        const auto p = touch_layout_point(ev->event->touch, ev->event->x, ev->event->y);
        auto out     = wf::get_core().output_layout->get_output_at(p.x, p.y);
        if (!out || !scaling.count(out))
        {
            return;
        }

        auto hit = kite::touch::find_node_under(p);
        if (!hit || !hit->node || !is_scale_grab(hit->node.get()))
        {
            return; // the shell's surfaces (search, strip, backdrop) keep their touches
        }

        ev->mode = wf::input_event_processing_mode_t::IGNORE;
        kite::touch::set_taken(true);
        tv_out   = out;
        tv_id    = id;
        tv_point = p;
        tv_dead  = false;
        tv.down(id, ev->event->time_msec, p.x, p.y, tv_view_at(out, p) != nullptr);
        if (tv.deadline())
        {
            tv_timer.set_timeout(tv.config.hold_ms, [this] () { tv_hold(); });
        }
    };

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_motion_event>> on_tv_motion =
        [this] (wf::input_event_signal<wlr_touch_motion_event> *ev)
    {
        if (!tv.busy() || !ev->event || !ev->event->touch)
        {
            return;
        }

        ev->mode = wf::input_event_processing_mode_t::IGNORE;
        const int id = ev->event->touch_id;
        if (id != tv_id)
        {
            return;
        }

        tv_point = touch_layout_point(ev->event->touch, ev->event->x, ev->event->y);
        tv.motion(id, ev->event->time_msec, tv_point.x, tv_point.y);
        if (!tv.deadline())
        {
            tv_timer.disconnect();
        }

        if (tv_dragging && drag_helper->view)
        {
            // the drag's motion signal shrinks it over a tile (drag_shrink)
            drag_helper->handle_motion({(int)std::round(tv_point.x), (int)std::round(tv_point.y)});
        }
    };

    wf::signal::connection_t<wf::input_event_signal<wlr_touch_up_event>> on_tv_up =
        [this] (wf::input_event_signal<wlr_touch_up_event> *ev)
    {
        if (!tv.busy() || !ev->event)
        {
            return;
        }

        ev->mode = wf::input_event_processing_mode_t::IGNORE;
        const auto outcome = tv.up(ev->event->touch_id, ev->event->time_msec, tv_point.x, tv_point.y);
        const bool dead    = tv_dead;
        if (outcome == kite::taskview_touch_t::DROP || (tv_dragging && !tv.busy()))
        {
            tv_timer.disconnect();
            tv_flash_stop();
            if (tv_dragging)
            {
                tv_dragging = false;
                // scale's and this plug-in's drag_done do the rest (a tile: that desktop)
                drag_helper->handle_input_released();
            }
        } else if (!dead && (outcome == kite::taskview_touch_t::TAP))
        {
            tv_tap(wf::pointf_t{tv.down_x(), tv.down_y()});
        } else if (!dead && ((outcome == kite::taskview_touch_t::NEXT) ||
                             (outcome == kite::taskview_touch_t::PREVIOUS)))
        {
            tv_swipe((outcome == kite::taskview_touch_t::NEXT) ? 1 : -1);
        }

        tv_done_if_idle();
    };

    // The hold time is up with the finger still: the window is grabbed.
    void tv_hold()
    {
        if (tv_dead || !tv.fire(tv.deadline()))
        {
            return;
        }

        auto out  = tv_out;
        auto view = tv_view_at(out, wf::pointf_t{tv.down_x(), tv.down_y()});
        if (!out || !scaling.count(out) || !view || !view->is_mapped() || drag_helper->view)
        {
            return; // held on nothing: the lift does nothing
        }

        const auto box = view->get_transformed_node()->get_bounding_box();
        drag_helper->set_pending_drag(wf::point_t{(int)tv.down_x(), (int)tv.down_y()});
        wf::move_drag::drag_options_t opts;
        opts.join_views      = true;
        opts.enable_snap_off = false; // it follows the finger at once: it was grabbed
        opts.initial_scale   = 1.0;
        drag_helper->start_drag(view, opts);
        tv_dragging = true;
        shrink.begin(box.width, box.height, TV_LIFT); // a finger's window rests lifted
        shrink_view = view;
        drag_helper->handle_motion({(int)std::round(tv_point.x), (int)std::round(tv_point.y)});
        // After the first motion: scale sets the drag's scale to 1 when the
        // drag enters its output (on_drag_output_focus).
        drag_helper->set_scale(TV_LIFT);
        tv_flash_start(view); // grabbed: it flashes (the grabbed flash, as everywhere in KiteOS)
    }

    // A tap: scale's own grab gets finger 0's down and up there, as Wayfire
    // would have handed them on, so scale picks the window as for a click.
    void tv_tap(wf::pointf_t p)
    {
        // a finger's close button: that window closes, scale never sees it
        if (auto view = touch_close_at(p))
        {
            close_window(view);
            return;
        }

        auto hit = kite::touch::find_node_under(p);
        if (!hit || !hit->node || !is_scale_grab(hit->node.get()))
        {
            return;
        }

        const uint32_t now = wf::get_current_time();
        auto& touch = hit->node->touch_interaction();
        touch.handle_touch_down(now, 0, hit->local_coords);
        touch.handle_touch_up(now, 0, hit->local_coords);
    }

    // A sideways swipe: the shell takes its own desktop step (so its strip,
    // its slide and its drop zones follow); without it, this plug-in switches.
    void tv_swipe(int step)
    {
        auto out = tv_out;
        if (!out || !scaling.count(out))
        {
            return;
        }

        if (!drop_watchers.empty())
        {
            nlohmann::json event;
            event["event"] = "swipe";
            event["step"]  = step;
            for (auto c : drop_watchers)
            {
                c->send_json(event);
            }

            return;
        }

        const auto ws   = out->wset()->get_current_workspace();
        const auto grid = out->wset()->get_workspace_grid_size();
        const int x     = ws.x + step;
        if ((x >= 0) && (x < grid.width))
        {
            switch_desktop(out, {x, ws.y});
        }
    }

    // ---------------------------------------- a tile dropped on a desktop --
    //
    // Nothing here runs unless a tile is being dragged in Task view (the
    // drag's own signals) or the shell calls it: no timer, no polling.

    kite::drop_zones_t zones;
    std::set<wf::ipc::client_interface_t*> drop_watchers;
    wf::shared_data::ref_ptr_t<wf::move_drag::core_drag_t> drag_helper; // scale's own
    int drop_hover = -1;
    kite::tile_shrink_t shrink;                  // the dragged window over the strip (any input)
    decltype(wf::move_drag::core_drag_t::view) shrink_view = nullptr; // ... and which window that is

    // A window dragged in Task view, by any input (owner, 2026-12-07: the
    // mouse and the touchpad as the finger): over a desktop's tile of the
    // shell's strip it shrinks to fit that tile (kite::shrink_factor(), through
    // kite::tile_shrink_t; smoothly, core_drag_t's own scale animation) and
    // grows back off the strip; the drop on a tile
    // (on_drag_done) moves it there. A finger's drag begins in tv_hold (it
    // rests lifted, TV_LIFT); a mouse or touchpad drag is scale's own and
    // begins at its first motion here (it rests at 1, scale's drag scale).
    // Over a tile only once it has come away from its place (FREE: scale's
    // snap-off). Called from the drag's motion signal: nothing else runs.
    void drag_shrink(bool free, wf::point_t p)
    {
        auto view = drag_helper->view;
        auto out  = drag_helper->current_output;
        if (!view)
        {
            return;
        }

        if (view != shrink_view)
        {
            shrink.end();
            shrink_view = nullptr;
            if (!out || !scaling.count(out))
            {
                return; // not a drag in Task view
            }

            const auto box = view->get_transformed_node()->get_bounding_box();
            shrink.begin(box.width, box.height, 1.0);
            shrink_view = view;
        }

        const kite::drop_zone_t *zone = nullptr;
        if (free && out && !zones.empty() && scaling.count(out) &&
            ((zones.output_id() < 0) || ((uint32_t)zones.output_id() == out->get_id())))
        {
            const auto og = out->get_layout_geometry();
            zone = zones.zone_at(p.x - og.x, p.y - og.y);
        }

        const double scale = zone ? shrink.over(zone->desktop, zone->width, zone->height) : shrink.over(-1);
        if (scale > 0)
        {
            drag_helper->set_scale(scale);
        }
    }

    wf::ipc::method_callback on_zones = [this] (const nlohmann::json& data)
    {
        const auto error = zones.parse(data);
        if (!error.empty())
        {
            return wf::ipc::json_error(error);
        }

        set_drop_hover(-1);
        return wf::ipc::json_ok();
    };

    wf::ipc::method_callback_full on_watch = [this] (nlohmann::json, wf::ipc::client_interface_t *client)
    {
        if (client)
        {
            drop_watchers.insert(client);
        }

        return wf::ipc::json_ok();
    };

    wf::signal::connection_t<wf::ipc::client_disconnected_signal> on_client_gone =
        [this] (wf::ipc::client_disconnected_signal *ev) { drop_watchers.erase(ev->client); };

    // The desktop whose thumbnail is under P (layout coordinates) on OUT:
    // -1 when none, when scale is not on there, or when it is the desktop the
    // windows are on now (a drop there changes nothing).
    int drop_target(wf::output_t *out, wf::point_t p) const
    {
        if (!out || zones.empty() || !scaling.count(out) ||
            ((zones.output_id() >= 0) && ((uint32_t)zones.output_id() != out->get_id())))
        {
            return -1;
        }

        const auto origin = wf::origin(out->get_layout_geometry());
        const int d = zones.hit(p.x - origin.x, p.y - origin.y);
        const auto ws = out->wset()->get_current_workspace();
        return ((d >= 0) && (d < out->wset()->get_workspace_grid_size().width) && (d != ws.x)) ? d : -1;
    }

    void set_drop_hover(int desktop)
    {
        if (desktop == drop_hover)
        {
            return;
        }

        drop_hover = desktop;
        nlohmann::json event;
        event["event"]   = "drop-target";
        event["desktop"] = desktop;
        for (auto c : drop_watchers)
        {
            c->send_json(event);
        }
    }

    wf::signal::connection_t<wf::move_drag::drag_motion_signal> on_drag_motion =
        [this] (wf::move_drag::drag_motion_signal *ev)
    {
        // Only once the tile has come away from its place (scale's snap-off).
        const bool free = !drag_helper->is_view_held_in_place();
        set_drop_hover(free ? drop_target(drag_helper->current_output, ev->current_position) : -1);
        drag_shrink(free, ev->current_position);
    };

    wf::signal::connection_t<wf::move_drag::drag_done_signal> on_drag_done =
        [this] (wf::move_drag::drag_done_signal *ev)
    {
        set_drop_hover(-1);
        shrink.end();
        shrink_view = nullptr;
        const bool free = !drag_helper->is_view_held_in_place();
        const int d     = free ? drop_target(ev->focused_output, ev->grab_position) : -1;
        wayfire_toplevel_view view = ev->main_view ? wf::find_topmost_parent(ev->main_view) : nullptr;
        if ((d >= 0) && view && view->is_mapped() && (view->get_output() == ev->focused_output))
        {
            move_to_desktop(ev->focused_output, view, d);
        }
    };

    // Moves VIEW to desktop D of OUT and lays Task view out again without it:
    // the same hiding a switch of desktop uses, so the tile fades out and the
    // others settle (the shell's strip redraws from the compositor's view
    // events).
    void move_to_desktop(wf::output_t *out, wayfire_toplevel_view view, int d)
    {
        auto wset = out->wset();
        const auto here = wset->get_current_workspace();
        if (hover_view == view)
        {
            stop_hover();
        }

        if (selected == view)
        {
            clear_selection();
        }

        hide_views  = {view};
        hide_output = out;
        hide_after  = here;
        wset->move_to_workspace(view, {d, here.y});
        scale_update_signal update;
        out->emit(&update);
        hide_views.clear();
        hide_output = nullptr;
    }

    // {"x", "y", "output-id"}: answers {"scale": on after the switch,
    // "windows": how many the new desktop has, "parked": the id of the window
    // kept hidden on the screen until the slide is over, or null}.
    wf::ipc::method_callback on_switch = [this] (const nlohmann::json& data)
        {
            auto out = output_from(data);
            if (!out)
            {
                return wf::ipc::json_error("no such output");
            }

            const auto grid = out->wset()->get_workspace_grid_size();
            const wf::point_t ws{int_from(data, "x", -1), int_from(data, "y", 0)};
            if ((ws.x < 0) || (ws.y < 0) || (ws.x >= grid.width) || (ws.y >= grid.height))
            {
                return wf::ipc::json_error("no such desktop");
            }

            const int windows = switch_desktop(out, ws);
            auto res = wf::ipc::json_ok();
            res["scale"]   = (bool)scaling.count(out);
            res["windows"] = windows;
            auto p = parked_view();
            res["parked"] = p ? nlohmann::json(p->get_id()) : nlohmann::json(nullptr);
            return res;
        };

    wf::ipc::method_callback on_picture = [this] (const nlohmann::json& data)
        {
            auto out = output_from(data);
            if (!out)
            {
                return wf::ipc::json_error("no such output");
            }

            const auto grid = out->wset()->get_workspace_grid_size();
            const wf::point_t ws{int_from(data, "x", -1), int_from(data, "y", 0)};
            const int w = int_from(data, "width", 0), h = int_from(data, "height", 0);
            if ((ws.x < 0) || (ws.y < 0) || (ws.x >= grid.width) || (ws.y >= grid.height))
            {
                return wf::ipc::json_error("no such desktop");
            }

            if ((w < 8) || (h < 8) || (w > MAX_PICTURE) || (h > MAX_PICTURE))
            {
                return wf::ipc::json_error("width and height: 8 to 1024");
            }

            int n = 0;
            const auto path = render_desktop(out, ws, w, h, n);
            if (path.empty())
            {
                return wf::ipc::json_error("could not write the picture");
            }

            auto res = wf::ipc::json_ok();
            res["path"]    = path;
            res["windows"] = n;
            return res;
        };

#endif
};
}

DECLARE_WAYFIRE_PLUGIN(kite::kite_scale_titles_t);
