// The rules behind Task view (kite-overview) that are not about places: how
// things move in time, how a swipe ends, and how many desktops there are.
// Kept apart from Wayfire so that tests/overview-rules.cpp can check them
// without a compositor. Written from docs/notes/gnome-task-view.md.
#pragma once

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <deque>
#include <string>
#include <vector>

namespace kite
{
namespace overview
{
// ---------------------------------------------------------------- motion --

enum curve_t
{
    LINEAR,
    OUT_QUAD,
    OUT_CUBIC,
    OUT_SINE,
};

inline double ease(curve_t curve, double t)
{
    t = std::max(0.0, std::min(1.0, t));
    switch (curve)
    {
      case OUT_QUAD:
        return 1.0 - (1.0 - t) * (1.0 - t);

      case OUT_CUBIC:
        return 1.0 - (1.0 - t) * (1.0 - t) * (1.0 - t);

      case OUT_SINE:
        return (t >= 1.0) ? 1.0 : std::sin(t * M_PI / 2.0);

      case LINEAR:
      default:
        return t;
    }
}

constexpr int OPEN_MS   = 250;
constexpr int CLOSE_MS  = 250;
constexpr int SWITCH_MS = 250; // another desktop
constexpr int SETTLE_MS = 200; // the windows take their new places
constexpr int HOVER_MS  = 200;
constexpr int APPEAR_MS = 250;
constexpr int STRIP_MS  = 250; // the thumbnails come and go
constexpr int DRAG_MS   = 250; // a dragged picture shrinks, or goes back
constexpr int FADE_MS   = 100; // Reduce motion: everything there is of motion

constexpr int LINGER_MS = 750; // title and close button after the pointer has gone, and
                               // how long it has to be still before the windows settle
constexpr int WHEEL_MS  = 150; // one notch of the wheel, one desktop, at most this often

/** A number on its way from one value to another. Times are ms. */
struct glide_t
{
    double from = 0, to = 0;
    int64_t start = 0;
    int ms = 0;
    curve_t curve = OUT_QUAD;

    void jump(double v)
    {
        from = to = v;
        ms   = 0;
    }

    /** To V from wherever it is NOW; nothing when it is already going there. */
    void go(double v, int64_t now, int length, curve_t c = OUT_QUAD)
    {
        if ((v == to) && ((length > 0) || (ms == 0)))
        {
            return;
        }

        from  = at(now);
        to    = v;
        start = now;
        ms    = std::max(0, length);
        curve = c;
    }

    double at(int64_t now) const
    {
        if ((ms <= 0) || (now - start >= ms))
        {
            return to;
        }

        return from + (to - from) * ease(curve, (double)(now - start) / ms);
    }

    bool running(int64_t now) const
    {
        return (ms > 0) && (now - start < ms);
    }
};

// ---------------------------------------------------------------- swipes --

struct swipe_kind_t
{
    double slow;  // units per ms: below it the nearer end wins
    double glide; // deceleration per ms of a flick
};

constexpr swipe_kind_t TOUCHPAD{0.6, 0.997};
constexpr swipe_kind_t FINGER{0.3, 0.998};

constexpr double LOCK_AT  = 16;  // units before a swipe's direction is settled
constexpr double UP_DOWN  = 300; // units from shut to open on a touchpad
constexpr double SIDEWAYS = 400; // units from one desktop to the next
constexpr int HISTORY_MS  = 150;

/** Something that follows the fingers between whole numbers (0 shut and 1
 *  open; the desktops). DISTANCE is how many units of travel make one step. */
class swipe_t
{
  public:
    void begin(swipe_kind_t kind, double value, double distance, double lowest, double highest, int64_t now)
    {
        this->kind = kind;
        this->distance = std::max(1.0, distance);
        this->value    = origin = value;
        lo = lowest;
        hi = highest;
        history.clear();
        history.push_back({now, 0});
        on = true;
    }

    bool active() const
    {
        return on;
    }

    /** The fingers went UNITS further towards higher values. */
    double move(double units, int64_t now)
    {
        value = std::max(lo, std::min(hi, value + units / distance));
        history.push_back({now, units});
        trim(now);
        return value;
    }

    double at() const
    {
        return value;
    }

    /** Units per ms over the last HISTORY_MS (0 after a rest). */
    double speed(int64_t now)
    {
        trim(now);
        if (history.size() < 2)
        {
            return 0;
        }

        double sum = 0;
        for (size_t i = 1; i < history.size(); i++)
        {
            sum += history[i].units;
        }

        const double time = std::max<int64_t>(1, now - history.front().t);
        return sum / time;
    }

    struct end_t
    {
        double to;
        int ms;
    };

    /** The fingers lifted: where it goes, and how long that takes. */
    end_t end(int64_t now)
    {
        on = false;
        const double v = speed(now);
        double to = std::round(value);
        if (std::fabs(v) >= kind.slow)
        {
            const double k = kind.glide / (1.0 - kind.glide) / 1000.0; // steps of travel left per unit of speed
            const double projected = value + v * k;
            to = (v > 0) ? std::max(std::floor(value) + 1, std::round(projected)) :
                std::min(std::ceil(value) - 1, std::round(projected));
        }

        to = std::max(lo, std::min(hi, to));
        return {to, duration(to, v)};
    }

    /** It was called off: back to where it began. */
    end_t cancel(int64_t now)
    {
        on = false;
        const double to = std::max(lo, std::min(hi, std::round(origin)));
        return {to, duration(to, speed(now))};
    }

  private:
    struct moment_t
    {
        int64_t t;
        double units;
    };

    swipe_kind_t kind = TOUCHPAD;
    double distance = 1, value = 0, origin = 0, lo = 0, hi = 1;
    std::deque<moment_t> history;
    bool on = false;

    void trim(int64_t now)
    {
        while ((history.size() > 1) && (now - history.front().t > HISTORY_MS))
        {
            history.pop_front();
        }
    }

    // As long as the fingers' own speed would need (it eases out from there),
    // within what still looks like one movement.
    int duration(double to, double v) const
    {
        const double left = to - value;
        double per_ms = v / distance;
        if ((per_ms * left <= 0) || (std::fabs(per_ms) < 0.002))
        {
            per_ms = 0.002;
        }

        const double longest = 400 * std::max(1.0, std::log2(1 + std::fabs(std::ceil(std::fabs(left)))));
        return (int)std::max(100.0, std::min(longest, 3.0 * std::fabs(left / per_ms)));
    }
};

// -------------------------------------------------------- three fingers --

/** Which way a three-finger swipe goes, settled once after LOCK_AT units. */
struct swipe_lock_t
{
    enum axis_t
    {
        UNDECIDED,
        VERTICAL,
        HORIZONTAL,
    };

    double dx = 0, dy = 0;
    axis_t axis = UNDECIDED;

    void reset()
    {
        dx   = dy = 0;
        axis = UNDECIDED;
    }

    axis_t move(double x, double y)
    {
        if (axis == UNDECIDED)
        {
            dx += x;
            dy += y;
            if (std::max(std::fabs(dx), std::fabs(dy)) >= LOCK_AT)
            {
                axis = (std::fabs(dx) > std::fabs(dy)) ? HORIZONTAL : VERTICAL;
            }
        }

        return axis;
    }
};

// -------------------------------------------------------------- desktops --

constexpr int MOST_DESKTOPS = 9;  // eight in use and the empty one
constexpr int LEAST_DESKTOPS = 2;

struct desktop_t
{
    bool used = false; // a window is on it, on any screen
    bool kept = false; // it has a name of its own: never taken away for being empty
};

/** How the desktops should be: for each, which one of now it is, -1 for a new
 *  one. One empty desktop at the end, always; the other empty ones go, but
 *  for the one on screen (CURRENT; it goes once it is left) and those with a
 *  name. HOLD: nothing is taken away now (a window is being dragged). */
inline std::vector<int> tidy(const std::vector<desktop_t>& now, int current, bool hold = false)
{
    int last = -1; // the last desktop in use
    for (int i = 0; i < (int)now.size(); i++)
    {
        if (now[i].used || now[i].kept)
        {
            last = i;
        }
    }

    std::vector<int> out;
    bool spare = false; // the empty one at the end
    for (int i = 0; i < (int)now.size(); i++)
    {
        if (i <= last)
        {
            if (hold || now[i].used || now[i].kept || (i == current))
            {
                out.push_back(i);
            }
        } else if (hold)
        {
            out.push_back(i);
            spare = true;
        } else if (!spare && ((i == current) || (current <= last) || (current >= (int)now.size())))
        {
            out.push_back(i); // the one on screen, when it is one of them
            spare = true;
        }
    }

    if (!spare && ((int)out.size() < MOST_DESKTOPS))
    {
        out.push_back(-1);
    }

    while ((int)out.size() < LEAST_DESKTOPS)
    {
        // Nothing open at all: a second one, an old one if there is any.
        int other = -1;
        for (int i = 0; i < (int)now.size(); i++)
        {
            if (std::find(out.begin(), out.end(), i) == out.end())
            {
                other = i;
                break;
            }
        }

        out.push_back(other);
        if (other >= 0)
        {
            std::sort(out.begin(), out.end()); // both keep their places
        }
    }

    return out;
}

/** The desktops with a new one before desktop BEFORE. */
inline std::vector<int> insert(int count, int before)
{
    std::vector<int> out;
    for (int i = 0; i < count; i++)
    {
        if (i == before)
        {
            out.push_back(-1);
        }

        out.push_back(i);
    }

    if (before >= count)
    {
        out.push_back(-1);
    }

    return out;
}

/** Where desktop OLD is in PLAN; the nearest one before it when it is gone. */
inline int place_in(const std::vector<int>& plan, int old)
{
    int best = 0;
    for (int i = 0; i < (int)plan.size(); i++)
    {
        if (plan[i] == old)
        {
            return i;
        }

        if ((plan[i] >= 0) && (plan[i] < old))
        {
            best = i;
        }
    }

    return best;
}

/** PLAN changes nothing for COUNT desktops. */
inline bool same(const std::vector<int>& plan, int count)
{
    if ((int)plan.size() != count)
    {
        return false;
    }

    for (int i = 0; i < count; i++)
    {
        if (plan[i] != i)
        {
            return false;
        }
    }

    return true;
}

// ---------------------------------------------------------------- search --

inline std::string lower(std::string s)
{
    // ASCII only, as Wayfire's own filter: other scripts are compared as they are.
    std::transform(s.begin(), s.end(), s.begin(), [] (unsigned char c) { return std::tolower(c); });
    return s;
}

/** The part of an app id that tells one app from another: "files" of
 *  "kite-files" and of "org.kiteos.Files", "gnome.texteditor" of
 *  "org.gnome.TextEditor". What a whole family of ids begins with would match
 *  every one of them ("te" is in "kite"). */
inline std::string own_part(const std::string& app_id)
{
    auto id = lower(app_id);
    for (const std::string family : {"org.", "com.", "net.", "io.", "kiteos.", "kite-"})
    {
        if ((id.size() > family.size()) && (id.compare(0, family.size(), family) == 0))
        {
            id.erase(0, family.size());
        }
    }

    return id;
}

/** TEXT is in the title or the app's own name, any case. */
inline bool matches(const std::string& title, const std::string& app_id, const std::string& text)
{
    const auto t = lower(text);
    return t.empty() || (lower(title).find(t) != std::string::npos) ||
           (own_part(app_id).find(t) != std::string::npos);
}
}
}
