// The rules behind a pen on what the compositor draws itself (title bars,
// Alt+Tab's card, the taskbar's previews; kite-pen.hpp has the Wayfire part),
// kept apart from Wayfire so that tests/pen-rules.cpp can check them without
// a compositor.
#pragma once

#include <cmath>

namespace kite
{
namespace pen
{
/** Whose the pen's tip is, from landing to lifting. One tip at a time: with
 *  two drawing tablets, or a pen whose lift never came, the newest tip counts. */
class hold_t
{
  public:
    enum class end_t
    {
        NONE, // not ours
        LIFT, // the tip was lifted: a tap may count
        LOST, // the pen went out of reach with the tip down, or another tip
              // took its place: nothing is pressed, a drag ends where it is
    };

    /** TOOL's tip lands, before anyone is asked whether it is theirs. LOST:
     *  one that never lifted is to be given up first. */
    end_t lands()
    {
        return drop() ? end_t::LOST : end_t::NONE;
    }

    /** The tip that just landed at X, Y is ours. */
    void take(const void *tool, double x, double y)
    {
        held   = tool;
        last_x = x;
        last_y = y;
    }

    /** An event of TOOL with the cursor at X, Y: whether it moved a tip that
     *  is ours (pressure and tilt alone are no movement). */
    bool moves(const void *tool, double x, double y)
    {
        if (!held || (tool != held) || ((x == last_x) && (y == last_y)))
        {
            return false;
        }

        last_x = x;
        last_y = y;
        return true;
    }

    end_t lifts(const void *tool)
    {
        return ((tool == held) && drop()) ? end_t::LIFT : end_t::NONE;
    }

    end_t leaves(const void *tool)
    {
        return ((tool == held) && drop()) ? end_t::LOST : end_t::NONE;
    }

    bool holding() const
    {
        return held != nullptr;
    }

    bool drop()
    {
        const bool was = held != nullptr;
        held = nullptr;
        return was;
    }

  private:
    const void *held = nullptr; // compared only, never read through
    double last_x = 0, last_y = 0;
};
}
}
