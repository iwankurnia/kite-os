// The rules of kite-away: which new window is expected away, which windows are
// kept when they are closed, when a request for the focus brings one back. No
// Wayfire in here (tests/away-rules.cpp).
#pragma once

#include <algorithm>
#include <cstdint>
#include <iterator>
#include <map>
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

// A window nobody sees is told so after REST_MS.
constexpr int REST_MS = 1000;

/** Seen again: which of the pictures it hands in is the first new one? (ms)
 *
 *  Not simply the first. Brave has up to three finished ones waiting from the
 *  moment it was minimised, and hands them in one by one, each as soon as it is
 *  given a turn: within two or three milliseconds then, while a new one takes
 *  it ten at least (measured, 27 December 2026). A page or an app where
 *  nothing moves hands in none at all. */
class fresh_t
{
    double until; // shown then, whatever it has done
    double last = 0;
    bool heard  = false; // it knows that it is seen
    int pictures = 0;

  public:
    static constexpr double AT_MOST = 100; // it does not answer, or slowly
    static constexpr double NOTHING = 60;  // it has answered, and draws nothing: what it had is right
    static constexpr double QUIET   = 40;  // no more pictures: the last one was the new one
    static constexpr double GAP     = 8;   // a picture that was not ready and waiting
    static constexpr int WAITING    = 3;   // so many may have been

    explicit fresh_t(double now) : until(now + AT_MOST), end(until)
    {}

    /** Something has been handed in, a new PICTURE or only the news that it
     *  HAS HEARD. True: this is it. */
    bool handed_in(double now, bool has_heard, bool picture)
    {
        if (has_heard && !heard)
        {
            heard = true;
            until = std::min(end, now + NOTHING);
        }

        if (!picture)
        {
            return false;
        }

        pictures++;
        if (heard && ((pictures > WAITING) || ((pictures > 1) && (now - last >= GAP))))
        {
            return true;
        }

        last = now;
        if (heard)
        {
            until = std::min(end, now + QUIET);
        }

        return false;
    }

    /** When it is shown at the latest. */
    double deadline() const
    {
        return until;
    }

  private:
    const double end;
};

/** Which window is an app's own, and which one a page of it has opened
 *  (window.open(): a call, a message being written, a sign-in). A browser
 *  gives both the same app id. The app's own is there first: the one that was
 *  expected, or named, or else the one that came while there was none. */
class own_t
{
    std::map<std::string, uint32_t> ids;

  public:
    void is(const std::string& app_id, uint32_t id)
    {
        ids[app_id] = id;
    }

    /** A window with ID; THERE(id): whether a window is there still. */
    template<class F>
    void comes(const std::string& app_id, uint32_t id, F&& there)
    {
        auto it = ids.find(app_id);
        if ((it == ids.end()) || !there(it->second))
        {
            ids[app_id] = id;
        }
    }

    void ends(uint32_t id)
    {
        for (auto it = ids.begin(); it != ids.end();)
        {
            it = (it->second == id) ? ids.erase(it) : std::next(it);
        }
    }

    bool owns(const std::string& app_id, uint32_t id) const
    {
        auto it = ids.find(app_id);
        return (it != ids.end()) && (it->second == id);
    }

    /** 0: none now. */
    uint32_t of(const std::string& app_id) const
    {
        auto it = ids.find(app_id);
        return it == ids.end() ? 0 : it->second;
    }
};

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

/** Its program wants to be looked at (a page's alert()): does somebody have to
 *  hear of it? Of one that was put away at once. One that was EXPECTED asks as
 *  every new window does, as it is made (Brave twice, before its first
 *  picture): that is not meant. */
inline bool asks_for_somebody(bool expected, int64_t away_ms)
{
    return !expected || (away_ms >= 500);
}
}
}
