// Checks kite-web-icon.hpp: the icon names the plug-ins try for an app whose
// desktop file points at a picture, the same order as kiteshell/appicon.py.
// Exit status 0 when every case holds; each failure is printed.
#include <cstdio>
#include <string>
#include <vector>

#include "kite-web-icon.hpp"

namespace
{
int failures = 0;

void expect(const std::vector<std::string>& got, const std::vector<std::string>& want, const char *what)
{
    if (got != want)
    {
        std::string text;
        for (auto& g : got)
        {
            text += " [" + g + "]";
        }

        std::fprintf(stderr, "FAIL: %s:%s\n", what, text.c_str());
        failures++;
    }
}

void expect(const std::string& got, const std::string& want, const char *what)
{
    if (got != want)
    {
        std::fprintf(stderr, "FAIL: %s: [%s], not [%s]\n", what, got.c_str(), want.c_str());
        failures++;
    }
}
}

int main()
{
    for (auto yes : {"brave-chat.example.org__room_7-kite-webapp-chat3f2a", "brave-web.whatsapp.com__-Default",
        "chromium-localhost__a.html-Profile 1", "brave-a-b.example.org__x-y-Default"})
    {
        expect(kite_web_icon::page_window(yes) ? "yes" : "no", "yes", yes);
    }

    for (auto no : {"brave-browser", "brave-abcdefghijklmnopabcdefghijklmnop-Default", "org.kiteos.Files", "", "brave-",
        "brave-__x-Default", "brave-chat.example.org__x-", "firefox-a.example__b-Default", "phone.p1.com.example__x-y"})
    {
        expect(kite_web_icon::page_window(no) ? "yes" : "no", "no", no);
    }

    using kite_web_icon::names;
    const std::vector<std::string> classes = {"brave-a.example.org__-Default", "brave-a.example.org__room-Default",
        "brave-a.example.org__-kite-work1a2b", "brave-a.example.org__-kite-webapp-chat3f2a", "brave-b.example.org__x-y-Profile_1"};
    auto whose = [&] (const std::string& app_id) { return std::to_string(kite_web_icon::whose(app_id, classes)); };
    expect(whose("brave-a.example.org__-Default"), "0", "a web app's window");
    expect(whose("brave-a.example.org__room_7-Default"), "1", "the longest path");
    expect(whose("brave-a.example.org__roommate-Default"), "0", "a longer word is another path");
    expect(whose("brave-a.example.org__room-kite-work1a2b"), "2", "the same site in another profile");
    expect(whose("brave-a.example.org__room-kite-webapp-chat3f2a"), "3", "in one from 2026.12.24");
    expect(whose("brave-a.example.org__-kite-webapp-other1"), "-1", "in nobody's");
    expect(whose("brave-b.example.org__x-y_z-Profile_1"), "4", "a path with a hyphen");
    expect(whose("brave-b.example.org__login-Profile_1"), "4", "another page of the only app of that host");
    expect(whose("brave-kite-webapp-evil.example__-Default"), "-1", "a site with our word in its name");
    expect(whose("brave-browser"), "-1", "the browser itself");
    expect(whose("brave-abcdefghijklmnopabcdefghijklmnop-Default"), "-1", "Brave's own web app");
    using kite_web_icon::slug;
    const std::string wa = "hnpfjngllnobngcgfapefoaidbinmjnm";

    expect(slug("WhatsApp Business"), "whatsapp-business", "slug of two words");
    expect(slug("  YouTube   Music! "), "youtube-music", "slug drops the gaps at the ends");
    expect(slug("Outlook (PWA)"), "outlook-pwa", "slug of brackets");
    expect(slug(""), "", "slug of nothing");

    expect(names("brave-" + wa + "-Default_2", "WhatsApp Business"),
        {"whatsapp-business", "brave-" + wa + "-Default_2", "brave-" + wa + "-Default"},
        "WhatsApp Business in a second profile: its name first, then the Default twin");
    expect(names("brave-" + wa + "-Default", "WhatsApp"),
        {"whatsapp", "brave-" + wa + "-Default"}, "WhatsApp in the Default profile: nothing twice");
    expect(names("chrome-" + wa + "-Profile 1", ""),
        {"chrome-" + wa + "-Profile 1", "chrome-" + wa + "-Default"}, "no name: the file, then the twin");
    expect(names("foo", "WhatsApp"), {"foo"}, "not a web app: the file name only");
    expect(names("brave-browser", "Brave"), {"brave-browser"}, "the browser itself is no web app");
    expect(names("brave-" + wa.substr(0, 31) + "z-Default", "WhatsApp"),
        {"brave-" + wa.substr(0, 31) + "z-Default"}, "an ID with a letter past p is no web app");

    if (failures == 0)
    {
        std::printf("web-icon: every case holds\n");
    }

    return failures == 0 ? 0 : 1;
}
