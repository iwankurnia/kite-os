// The icon names to try for an app whose desktop file points at a picture
// (".../icons/hicolor/512x512/apps/brave-<id>-Default.png"), in order: the
// window switcher, Task view and title bars find KiteOS's own drawing the way
// the shell does (kiteshell/appicon.py).
//
// A web app installed from Brave or Chrome is asked by its own name first,
// because one address can be two apps: WhatsApp Business is web.whatsapp.com
// again, told apart only by the name the owner gave it (2026-12-20). Then the
// picture's file name, then the same web app in the Default profile, so one in
// "...-Profile 1" or "...-Default_2" finds the drawing of its Default twin.
// Any other picture is asked by its file name only.
#pragma once

#include <cctype>
#include <string>
#include <vector>

namespace kite_web_icon
{
// The app id of a window of one page, "brave-chat.example.org__room_7-Default": browser and host up to the "__", the
// path after its first "_", the profile. A profile of KiteOS's Web Apps is "kite-<id>" ("kite-webapp-<id>" from
// 2026.12.24), Brave's own are "Default" and "Profile_1". False for any other window.
struct page_t
{
    std::string host, path, profile;
};

inline bool read_page(const std::string& app_id, page_t& page)
{
    const size_t gap = app_id.find("__");
    if (gap == std::string::npos)
    {
        return false;
    }

    size_t end = std::string::npos;
    for (auto mark : {"-kite-webapp-", "-kite-", "-"})
    {
        end = app_id.rfind(mark);
        if (end != std::string::npos && end > gap)
        {
            break;
        }
    }

    if (end == std::string::npos || end <= gap)
    {
        return false;
    }

    page = {app_id.substr(0, gap), app_id.substr(gap + 1, end - gap - 1), app_id.substr(end)};
    return true;
}

// Which of CLASSES (the StartupWMClass of each web app's launcher) a window belongs to, by its app id: the same host and
// profile, and the longest path that the window's begins with; else the first of that host. -1: none. As store.find() in
// kitewebapps.
inline int whose(const std::string& app_id, const std::vector<std::string>& classes)
{
    page_t window, app;
    int best  = -1;
    long most = -1;
    if (!read_page(app_id, window))
    {
        return -1;
    }

    for (size_t i = 0; i < classes.size(); i++)
    {
        if (!read_page(classes[i], app) || app.host != window.host || app.profile != window.profile)
        {
            continue;
        }

        const bool within = window.path.compare(0, app.path.size(), app.path) == 0 &&
            (window.path.size() == app.path.size() || app.path.back() == '_' || window.path[app.path.size()] == '_');
        const long length = within ? (long)app.path.size() : 0;
        if (length > most)
        {
            best = (int)i;
            most = length;
        }
    }

    return best;
}

// Whether a window is one page as an app of its own, begun with "--app=ADDRESS": "brave-chat.example.org__room_7-Default",
// the browser, the host, "__", the path, the profile. A browser's ordinary windows are "brave-browser", and what it has
// installed itself ("brave-<32 letters>-Default") has a bar with Back and Reload of its own.
inline bool page_window(const std::string& app_id)
{
    for (auto b : {"brave-", "chrome-", "chromium-", "msedge-", "vivaldi-"})
    {
        const std::string head = b;
        const size_t gap = app_id.find("__", head.size());
        if ((app_id.compare(0, head.size(), head) == 0) && (gap != std::string::npos) && (gap > head.size()) &&
            (app_id.find('-', gap) != std::string::npos) && (app_id.back() != '-'))
        {
            return true;
        }
    }

    return false;
}

// "WhatsApp Business" -> "whatsapp-business", as the theme names brands.
inline std::string slug(const std::string& label)
{
    std::string out;
    bool gap = false;
    for (unsigned char c : label)
    {
        if (std::isalnum(c) && c < 128)
        {
            if (gap && !out.empty())
            {
                out += '-';
            }

            out += (char)std::tolower(c);
            gap = false;
        } else
        {
            gap = true;
        }
    }

    return out;
}

// "brave-<32 letters a-p>-<profile>": true, with BROWSER and ID filled in.
inline bool web_app(const std::string& name, std::string& browser, std::string& id)
{
    static const char *browsers[] = {"brave", "chrome", "chromium", "msedge", "vivaldi"};
    for (auto b : browsers)
    {
        const std::string head = std::string(b) + "-";
        if (name.compare(0, head.size(), head) != 0)
        {
            continue;
        }

        const size_t at = head.size();
        if (name.size() < at + 32 + 2 || name[at + 32] != '-')
        {
            return false;
        }

        for (size_t i = at; i < at + 32; i++)
        {
            if (name[i] < 'a' || name[i] > 'p')
            {
                return false;
            }
        }

        browser = b;
        id = name.substr(at, 32);
        return true;
    }

    return false;
}

// The names to try for the picture whose file name (no folder, no extension)
// is FILE_NAME, of the app called LABEL; none repeated, none empty.
inline std::vector<std::string> names(const std::string& file_name, const std::string& label)
{
    std::vector<std::string> tries;
    std::string browser, id;
    const bool web = web_app(file_name, browser, id);
    if (web)
    {
        tries.push_back(slug(label));
    }

    tries.push_back(file_name);
    if (web)
    {
        tries.push_back(browser + "-" + id + "-Default");
    }

    std::vector<std::string> out;
    for (auto& t : tries)
    {
        bool seen = t.empty();
        for (auto& o : out)
        {
            seen = seen || o == t;
        }

        if (!seen)
        {
            out.push_back(t);
        }
    }

    return out;
}
}
