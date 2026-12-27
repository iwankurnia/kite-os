// The rules of kite-away: which new window is expected away, which windows are
// kept when they are closed, when a request for the focus brings one back. No
// Wayfire in here (tests/away-rules.cpp).
#pragma once

#include <algorithm>
#include <cstdint>
#include <set>
#include <string>
#include <vector>

namespace kite
{
namespace away
{
/** The app ids whose next window is to be away from its first frame. */
class expected_t
{
    struct one_t
    {
        std::string app_id;
        int64_t until;
    };
    std::vector<one_t> all;

  public:
    static constexpr int MOST_SECONDS = 600;

    /** SECONDS from NOW (ms); asked again for the same app: one window, the
     *  longer of both times. Nothing, or less: not expected any more. */
    void add(const std::string& app_id, double seconds, int64_t now)
    {
        const auto until = now + (int64_t)(std::clamp(seconds, 0.0, (double)MOST_SECONDS) * 1000);
        auto same = std::find_if(all.begin(), all.end(), [&] (auto& e) { return e.app_id == app_id; });
        if (seconds <= 0)
        {
            if (same != all.end())
            {
                all.erase(same);
            }
        } else if (same != all.end())
        {
            same->until = std::max(same->until, until);
        } else
        {
            all.push_back({app_id, until});
        }
    }

    /** A window of APP_ID comes: was it expected? Only once. */
    bool take(const std::string& app_id, int64_t now)
    {
        all.erase(std::remove_if(all.begin(), all.end(), [&] (auto& e) { return e.until < now; }), all.end());
        auto it = std::find_if(all.begin(), all.end(), [&] (auto& e) { return e.app_id == app_id; });
        if (it == all.end())
        {
            return false;
        }

        all.erase(it);
        return true;
    }

    bool empty() const
    {
        return all.empty();
    }
};

// A window nobody sees is told so after REST_MS; seen again it gets WAKE_MS to
// draw anew before it is shown with what it has.
constexpr int REST_MS = 1000;
constexpr int WAKE_MS = 200;

/** What a request to close a window comes to. */
enum class close_t
{
    CLOSE,    // the program is asked, as ever
    PUT_AWAY,
    NOTHING,  // it is away already, and stays
};

inline close_t closing(bool dialog, bool kept, bool away)
{
    return (dialog || !kept) ? close_t::CLOSE : away ? close_t::NOTHING : close_t::PUT_AWAY;
}

/** A program asks for the focus for its window, away for AWAY_MS. With its
 *  first frames it always does (it was begun with a token, or Wayfire asks for
 *  it): that is not somebody who wants to see it. Later it is: a click on its
 *  notification, a second start of the same app. */
inline bool focus_brings_back(int64_t away_ms)
{
    return away_ms >= 3000;
}
}
}
