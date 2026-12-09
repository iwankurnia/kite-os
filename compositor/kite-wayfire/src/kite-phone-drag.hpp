// kite-phone-drag.hpp: two-finger touchpad scrolling in a KiteOS Phone window
// as a finger on the phone (owner, 2026-12-10: "whatever the direction should
// like when i touch the screen directly"). kite-phone-keys feeds it the
// touchpad's scroll amounts and does what it answers with its virtual
// pointer's left button, which scrcpy passes on as a finger.
//
// - The finger follows the scrolling 1:1 in the window's pixels, both ways at
//   once: content moves the way it would on the touchpad's own scrolling
//   (natural or not, as set in Settings, since the amounts come already
//   turned by it).
// - It touches only once the scrolling has gone START_PX, and then moves the
//   whole way at once: a light brush of the touchpad never taps anything, and
//   Android sees a drag from the first movement, never a tap.
// - It starts where the pointer is, kept out of the window's outer quarters
//   (so a long scroll has room before the edge, and no stroke starts at an
//   edge where Android's Back swipe lives).
// - Near the window's edge (EDGE_PX) it is lifted; the scrolling goes on with
//   a new touch from the start point once it has gone START_PX again.
// - It is lifted when the fingers leave the touchpad (the scroll's stop) and
//   when they rest for IDLE_MS (never Android's long press). Lifted while
//   moving, Android flings, as with a real finger.
#pragma once

#include <cmath>
#include <vector>

namespace kite::phone_drag
{
constexpr double START_PX = 24.0;   // scrolling before the finger touches
constexpr double EDGE_PX  = 12.0;   // this close to the window's edge: lifted
constexpr int    IDLE_MS  = 150;    // fingers resting this long: lifted

struct box_t
{
    double x = 0, y = 0, w = 0, h = 0;
};

struct point_t
{
    double x = 0, y = 0;
};

enum class op_kind_t
{
    PRESS,     // the finger touches at (x, y): the pointer there, then the button
    MOVE,      // the finger moves to (x, y)
    RELEASE,   // the finger is lifted where it is
};

struct op_t
{
    op_kind_t kind;
    point_t at;
};

// A point inside BOX kept out of its outer quarters.
inline point_t start_point(box_t box, point_t pointer)
{
    auto keep = [] (double v, double from, double size)
    {
        const double lo = from + size * 0.25, hi = from + size * 0.75;
        return (v < lo) ? lo : (v > hi) ? hi : v;
    };
    return {keep(pointer.x, box.x, box.w), keep(pointer.y, box.y, box.h)};
}

inline bool inside(box_t box, point_t p, double margin)
{
    return (p.x >= box.x + margin) && (p.x <= box.x + box.w - margin) &&
           (p.y >= box.y + margin) && (p.y <= box.y + box.h - margin);
}

// One scroll gesture over one window's picture (BOX, layout pixels).
class drag_t
{
  public:
    drag_t(box_t box, point_t pointer) : box(box), from(start_point(box, pointer)), finger(from) {}

    // The touchpad scrolled DX across and DY down (as it reports it: positive
    // DY = the content goes up, so the finger goes up).
    std::vector<op_t> scroll(double dx, double dy)
    {
        std::vector<op_t> ops;
        if (!down)
        {
            pending.x -= dx;
            pending.y -= dy;
            if (std::hypot(pending.x, pending.y) < START_PX)
            {
                return ops;
            }

            const point_t to{from.x + pending.x, from.y + pending.y};
            pending = {};
            down = true;
            finger = from;
            ops.push_back({op_kind_t::PRESS, from});
            ops.push_back({op_kind_t::MOVE, clamp(to)});
            finger = clamp(to);
            if (!inside(box, to, EDGE_PX))
            {
                ops.push_back({op_kind_t::RELEASE, finger});
                down = false;
            }

            return ops;
        }

        const point_t to{finger.x - dx, finger.y - dy};
        if (!inside(box, to, EDGE_PX))
        {
            // to the edge, lifted there; the rest waits for a new touch
            finger = clamp(to);
            ops.push_back({op_kind_t::MOVE, finger});
            ops.push_back({op_kind_t::RELEASE, finger});
            down = false;
            return ops;
        }

        finger = to;
        ops.push_back({op_kind_t::MOVE, finger});
        return ops;
    }

    // The fingers left the touchpad, or rested for IDLE_MS.
    std::vector<op_t> stop()
    {
        std::vector<op_t> ops;
        if (down)
        {
            ops.push_back({op_kind_t::RELEASE, finger});
        }

        down = false;
        pending = {};
        return ops;
    }

    bool touching() const
    {
        return down;
    }

    box_t area() const
    {
        return box;
    }

  private:
    point_t clamp(point_t p) const
    {
        const double x0 = box.x + EDGE_PX, x1 = box.x + box.w - EDGE_PX;
        const double y0 = box.y + EDGE_PX, y1 = box.y + box.h - EDGE_PX;
        return {(p.x < x0) ? x0 : (p.x > x1) ? x1 : p.x, (p.y < y0) ? y0 : (p.y > y1) ? y1 : p.y};
    }

    box_t box;
    point_t from;              // where each touch starts
    point_t finger;            // where it is
    point_t pending;           // scrolled since the last touch, not yet sent
    bool down = false;
};
}
