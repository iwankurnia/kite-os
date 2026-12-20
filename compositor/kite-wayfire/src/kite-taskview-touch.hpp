// The rules behind a finger on a window in Task view (owner, 2026-12-07),
// kept apart from Wayfire so that tests/taskview-touch.cpp can check them
// without a compositor. kite-scale-titles takes such a touch from scale and
// does what these rules decide:
//
//   a TAP (lifted within `slop`, before `hold_ms`)   picks the window, as a
//                                                    click does (scale's own)
//   a sideways SWIPE (past `slop`, mostly sideways)  the next (leftwards) or
//                                                    previous (rightwards)
//                                                    desktop, when it went
//                                                    `swipe_px`, or `flick_px`
//                                                    within `flick_ms`
//   touch and HOLD still for `hold_ms`               grabs the window (it
//                                                    flashes, grab_flash_alpha,
//                                                    and lifts); it then follows
//                                                    the finger, and lifting
//                                                    drops it (a desktop tile
//                                                    moves it there)
//   anything else (an up-and-down move, a second     nothing
//   finger before the hold)
//
// So a window is never dragged by a finger that starts moving at once: that
// is the desktop swipe. Held and lifted without moving, the window simply
// goes back to its place (no menu: Task view has none). The hold time and the
// slop are kite-touchpad's long press (500 ms, 14 px), the rule every touch in
// KiteOS follows: hold to grab, move to drag.
//
// shrink_factor() is how much a dragged window is made smaller over a desktop
// tile: to fit the tile (with a margin), never larger than it is.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace kite
{
struct taskview_touch_config_t
{
    double slop      = 14.0; // px a tap or a hold stays within
    uint32_t hold_ms = 500;  // kite-touchpad's long press
    double swipe_px  = 60.0; // sideways travel that changes the desktop
    double flick_px  = 30.0; // ... or this much, quickly
    uint32_t flick_ms = 250;
    double ratio = 1.2;      // sideways at least this many times the vertical
};

class taskview_touch_t
{
  public:
    enum state_t
    {
        IDLE,
        PENDING, // down, still within the slop, before the hold time
        SWIPE,   // moved sideways: a desktop swipe
        OTHER,   // moved some other way: nothing
        HELD,    // held still for hold_ms on a window: it is grabbed
        DEAD,    // a second finger came before anything was decided
    };

    enum outcome_t
    {
        NOTHING,
        TAP,
        NEXT,     // the desktop to the right
        PREVIOUS, // the desktop to the left
        DROP,     // a held window is let go
    };

    taskview_touch_config_t config;

    void down(int id, uint32_t t, double x, double y, bool on_window)
    {
        fingers++;
        if (fingers > 1)
        {
            if (state != HELD)
            {
                state = DEAD;
            }

            return;
        }

        state = PENDING;
        this->id = id;
        window   = on_window;
        x0 = lx = x;
        y0 = ly = y;
        t0 = t;
    }

    state_t motion(int id, uint32_t t, double x, double y)
    {
        (void)t;
        if (id != this->id)
        {
            return state;
        }

        lx = x;
        ly = y;
        if ((state == PENDING) && (std::hypot(x - x0, y - y0) > config.slop))
        {
            const double dx = std::fabs(x - x0), dy = std::fabs(y - y0);
            state = (dx >= config.ratio * dy) ? SWIPE : OTHER;
        }

        return state;
    }

    /** When fire() is due (ms); 0 when no hold is pending. */
    uint32_t deadline() const
    {
        return ((state == PENDING) && window) ? t0 + config.hold_ms : 0;
    }

    /** Time T has been reached: true once, when the window is grabbed. */
    bool fire(uint32_t t)
    {
        if ((state == PENDING) && window && (t >= t0 + config.hold_ms))
        {
            state = HELD;
            return true;
        }

        return false;
    }

    outcome_t up(int id, uint32_t t, double x, double y)
    {
        if (fingers > 0)
        {
            fingers--;
        }

        outcome_t result = NOTHING;
        if (id == this->id)
        {
            lx = x;
            ly = y;
            const double dx = x - x0, dy = std::fabs(y - y0);
            switch (state)
            {
              case PENDING:
                result = (std::hypot(dx, dy) <= config.slop) ? TAP : NOTHING;
                break;

              case SWIPE:
                if ((std::fabs(dx) >= config.ratio * dy) &&
                    ((std::fabs(dx) >= config.swipe_px) ||
                     ((std::fabs(dx) >= config.flick_px) && (t - t0 <= config.flick_ms))))
                {
                    result = (dx < 0) ? NEXT : PREVIOUS;
                }

                break;

              case HELD:
                result = DROP;
                break;

              default:
                break;
            }

            state    = (fingers > 0) ? DEAD : IDLE;
            this->id = -1;
        } else if (fingers == 0)
        {
            state = IDLE;
        }

        return result;
    }

    state_t get_state() const
    {
        return state;
    }

    /** A touch is in progress (every finger of it belongs to Task view). */
    bool busy() const
    {
        return fingers > 0;
    }

    bool held() const
    {
        return state == HELD;
    }

    /** Where the touch went down. */
    double down_x() const
    {
        return x0;
    }

    double down_y() const
    {
        return y0;
    }

    void reset()
    {
        state   = IDLE;
        fingers = 0;
        id = -1;
    }

  private:
    state_t state = IDLE;
    int fingers   = 0;
    int id = -1;
    bool window = false;
    double x0 = 0, y0 = 0, lx = 0, ly = 0;
    uint32_t t0 = 0;
};

/** The grabbed flash (owner, 2026-12-07: the item flashes the moment a hold
 *  grabs it, as everywhere in KiteOS): how strong the accent pulse over a
 *  window just grabbed in Task view is, ELAPSED ms after the hold, 0 to 1:
 *  PULSES pulses (sin squared) within DURATION ms, from nothing and back to
 *  nothing, after which the window's lift (4 %) stays as its grabbed look.
 *  Reduce motion: not shown at all (the lift alone). */
inline double grab_flash_alpha(uint32_t elapsed, uint32_t duration = 350, int pulses = 2)
{
    if ((duration == 0) || (pulses <= 0) || (elapsed >= duration))
    {
        return 0.0;
    }

    const double s = std::sin(M_PI * pulses * (double)elapsed / duration);
    return s * s;
}

/** The drag scale (core_drag_t's: 2.0 = half the size) that makes a window
 *  shown VW x VH fit a tile TW x TH, FILL of it; never below 1 (it only
 *  shrinks). */
inline double shrink_factor(double vw, double vh, double tw, double th, double fill = 0.9)
{
    if ((vw <= 0) || (vh <= 0) || (tw <= 0) || (th <= 0) || (fill <= 0))
    {
        return 1.0;
    }

    return std::max(1.0, std::max(vw / (tw * fill), vh / (th * fill)));
}

/** The size of a window dragged in Task view over the shell's desktop strip,
 *  one rule for every input (owner, 2026-12-07: the mouse and the touchpad
 *  as the finger): over a desktop's tile it shrinks to fit that tile
 *  (shrink_factor), off the strip it grows back to its REST scale (1 for a
 *  mouse or touchpad drag, a finger's 4 % lift for a held window), and the
 *  drop on a tile moves it to that desktop (the drag's done signal, the same
 *  for both). Over a tile only once the window has come away from its place
 *  (a mouse drag's snap-off); the caller says so by passing -1 until then.
 *  over() answers the drag scale to animate to, 0 when it stays as it is,
 *  so the drag's own scale animation runs once per change, not per motion. */
class tile_shrink_t
{
  public:
    /** A drag of a window shown BASE_W x BASE_H began. */
    void begin(double base_w, double base_h, double rest)
    {
        w = base_w;
        h = base_h;
        this->rest = rest;
        zone = -1;
        on   = true;
    }

    void end()
    {
        on   = false;
        zone = -1;
    }

    bool active() const
    {
        return on;
    }

    /** Desktop D's tile (TW x TH) is under the pointer or finger, or none (D = -1). */
    double over(int d, double tw = 0, double th = 0)
    {
        if (!on || (d == zone))
        {
            return 0.0;
        }

        zone = d;
        return (d >= 0) ? shrink_factor(w, h, tw, th) : rest;
    }

    /** The desktop whose tile the window is shrunk to (-1: none). */
    int shrunk_to() const
    {
        return zone;
    }

    double rest_scale() const
    {
        return rest;
    }

  private:
    bool on = false;
    double w = 0, h = 0, rest = 1.0;
    int zone = -1;
};
}
