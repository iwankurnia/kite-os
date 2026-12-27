// The rules of kite-busy: which apps are being opened, whose window is there,
// and when the pointer says so. No Wayfire in here (tests/busy-rules.cpp).
#pragma once

#include <algorithm>
#include <cctype>
#include <cstdint>
#include <string>
#include <vector>

namespace kite
{
namespace busy
{
constexpr int64_t AFTER_MS = 150;  // a quick app shows none
constexpr int64_t GRACE_MS = 1500; // its process has ended: it may have asked one that runs to open a window
constexpr int64_t TRAY_MS  = 5000; // it has an icon in the tray: that may be all of it, or its window comes soon
constexpr double MOST_SECONDS = 60;
constexpr size_t MOST_STARTS  = 50;

/** "org.kiteos.Files.desktop" -> "org.kiteos.files" */
inline std::string plain(std::string id)
{
    const auto slash = id.rfind('/');
    id = slash == std::string::npos ? id : id.substr(slash + 1);
    const std::string end = ".desktop";
    if ((id.size() > end.size()) && (id.compare(id.size() - end.size(), end.size(), end) == 0))
    {
        id.resize(id.size() - end.size());
    }

    std::transform(id.begin(), id.end(), id.begin(), [] (unsigned char c) { return std::tolower(c); });
    return id;
}

class starts_t
{
  public:
    struct one_t
    {
        std::string token;
        std::vector<std::string> ids; // plain()
        int64_t begun, until;
        int pid = 0;
    };

    std::vector<one_t> all;

    void begin(const std::string& token, const std::vector<std::string>& ids, double seconds, int64_t now)
    {
        end(token);
        if (all.size() >= MOST_STARTS)
        {
            all.erase(all.begin());
        }

        one_t one{token, {}, now, now + (int64_t)(std::clamp(seconds, 1.0, MOST_SECONDS) * 1000)};
        for (auto& id : ids)
        {
            if (!plain(id).empty())
            {
                one.ids.push_back(plain(id));
            }
        }

        all.push_back(one);
    }

    /** Its process, once it is known. False: there is no such start (any more). */
    bool process(const std::string& token, int pid)
    {
        auto it = find(token);
        if (it != all.end())
        {
            it->pid = pid;
        }

        return it != all.end();
    }

    bool end(const std::string& token)
    {
        auto it = find(token);
        const bool was = it != all.end();
        if (was)
        {
            all.erase(it);
        }

        return was;
    }

    void end_all()
    {
        all.clear();
    }

    /** A window has come up, of the app APP_ID and of the process that is
     *  FAMILY[0], whose parents are the rest: of the starts it can be from, the
     *  oldest is done. Of two of one app the other one waits for its own. */
    bool window(const std::string& app_id, const std::vector<int>& family)
    {
        auto it = std::find_if(all.begin(), all.end(), [&] (auto& one) { return is_of(one, app_id, family); });
        const bool any = it != all.end();
        if (any)
        {
            all.erase(it);
        }

        return any;
    }

    /** A window that was there comes to the front, or wants to: nothing more
     *  will come of the starts of its app. */
    bool activated(const std::string& app_id, const std::vector<int>& family)
    {
        const auto before = all.size();
        all.erase(std::remove_if(all.begin(), all.end(), [&] (auto& one) { return is_of(one, app_id, family); }), all.end());
        return all.size() != before;
    }

    /** The process of a start has ended, and left none of its own behind. The window in front is of the app
     *  IN_FRONT and of FAMILY: of that app nothing more will come, and it need not have asked for the focus. */
    void ended(int pid, int64_t now, const std::string& in_front = "", const std::vector<int>& family = {})
    {
        for (auto& one : all)
        {
            if (one.pid == pid)
            {
                one.until = std::min(one.until, is_of(one, in_front, family) ? now : now + GRACE_MS);
            }
        }
    }

    /** The process that is FAMILY[0] has put an icon in the tray. */
    void tray(const std::vector<int>& family)
    {
        for (auto& one : all)
        {
            if (is_of(one, "", family))
            {
                one.until = std::min(one.until, one.begun + TRAY_MS);
            }
        }
    }

    /** Whether the pointer is busy at NOW; forgets what has taken too long. */
    bool busy(int64_t now)
    {
        all.erase(std::remove_if(all.begin(), all.end(), [&] (auto& one) { return one.until <= now; }), all.end());
        return std::any_of(all.begin(), all.end(), [&] (auto& one) { return one.begun + AFTER_MS <= now; });
    }

    /** When that has to be asked again (0: not by itself). After busy(NOW). */
    int64_t next(int64_t now) const
    {
        int64_t when = 0;
        for (auto& one : all)
        {
            const int64_t mine = (one.begun + AFTER_MS > now) ? std::min(one.begun + AFTER_MS, one.until) : one.until;
            when = when ? std::min(when, mine) : mine;
        }

        return when;
    }

  private:
    std::vector<one_t>::iterator find(const std::string& token)
    {
        return std::find_if(all.begin(), all.end(), [&] (auto& one) { return one.token == token; });
    }

    static bool is_of(const one_t& one, const std::string& app_id, const std::vector<int>& family)
    {
        const auto id = plain(app_id);
        return (!id.empty() && (std::find(one.ids.begin(), one.ids.end(), id) != one.ids.end())) ||
               (one.pid && (std::find(family.begin(), family.end(), one.pid) != family.end()));
    }
};
}
}
