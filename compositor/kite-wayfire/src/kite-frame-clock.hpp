// The moments KiteOS's own movements (kite-animate, kite-overview) are drawn
// for, and how evenly they came. Free of Wayfire (tests/frame-clock.cpp);
// from the phone project (kite-os-phone).
//
// frame_clock_t: a frame is painted some milliseconds earlier or later than the
// one before it, for the work that came first; what moves must not show it. While
// frames follow each other, the moments they stand for are whole refreshes apart.
//
// trace_t: how many frames a movement had, how many came late and how long the
// slowest took. Nothing is measured, and nothing kept, while nothing moves.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <deque>
#include <string>

namespace kite
{
class frame_clock_t
{
  public:
    /** The moment of the frame that is painted at NOW (real time, ms) on a
     *  screen with a frame every REFRESH (0: nobody knows; then NOW itself).
     *  Asked again while the same frame is made, it says the same. */
    double frame(double now, double refresh)
    {
        const double since = now - asked;
        if ((refresh <= 0) || (since < 0) || (since > 3 * refresh))
        {
            at = now; // the first frame of a movement, or the clocks have parted
        } else if (since < 0.5 * refresh)
        {
            return at;
        } else
        {
            at += std::max(1.0, std::floor((now - at) / refresh + 0.5)) * refresh;
            if (std::abs(at - now) > 0.75 * refresh)
            {
                at = now;
            }
        }

        asked = now;
        return at;
    }

  private:
    double at = 0, asked = -1e12;
};

struct run_t
{
    std::string name;
    int frames = 0;
    int late   = 0;      // refreshes missed
    double worst_ms = 0; // the longest from one frame to the next
};

/** A frame is late when it is on the screen more than half a refresh after the
 *  moment it should have been: a movement of 20 frames that took 22 refreshes has
 *  two late ones. */
class trace_t
{
  public:
    static constexpr size_t KEEP = 64;

    void begin(const std::string& name)
    {
        end(); // one movement may go over into the next without standing still
        on  = true;
        now = {};
        now.name = name;
        last     = -1;
    }

    bool running() const
    {
        return on;
    }

    /** A frame reached the screen at AT; the screen shows one every REFRESH. */
    void shown(double at, double refresh)
    {
        if (!on)
        {
            return;
        }

        now.frames++;
        if ((last >= 0) && (refresh > 0))
        {
            const double gap = at - last;
            now.worst_ms = std::max(now.worst_ms, gap);
            now.late    += std::max(0, (int)std::floor(gap / refresh + 0.5) - 1);
        }

        last = at;
    }

    void end()
    {
        if (!on)
        {
            return;
        }

        on = false;
        total_runs++;
        total_frames += now.frames;
        total_late   += now.late;
        runs.push_back(now);
        if (runs.size() > KEEP)
        {
            runs.pop_front();
        }
    }

    void clear()
    {
        runs.clear();
        total_runs = total_frames = total_late = 0;
    }

    std::deque<run_t> runs;
    int64_t total_runs = 0, total_frames = 0, total_late = 0;

  private:
    run_t now;
    bool on = false;
    double last = -1;
};

// What the test plug-in (tests/film) says on core, and nothing else does: the
// time, from then on one refresh later for each frame that is painted (0: the
// real clock again), and which process is as if it came from a sandbox.
struct test_clock_signal
{
    double now_ms = 0;
};

struct test_sandbox_signal
{
    int pid = 0;
};
}
