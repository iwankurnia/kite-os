// Checks kite-phone-keymap.hpp, what kite-phone-keys does with each key in a
// phone window. Exit status 0 when every case holds; each failure is printed.
#include <cstdio>
#include <cstring>
#include <sstream>

#include "kite-phone-keymap.hpp"

namespace
{
namespace k = kite::phone_keymap;
using a = k::action_t;
int failures = 0;

void expect(bool ok, const char *what)
{
    if (!ok)
    {
        std::fprintf(stderr, "FAIL: %s\n", what);
        failures++;
    }
}

bool is(k::decision_t d, a action, const char *media = nullptr, bool repeats = false)
{
    if (d.action != action || d.repeats != repeats)
    {
        return false;
    }

    return media ? (d.media && !std::strcmp(d.media, media)) : !d.media;
}

k::app_state_t state(bool known, bool typing, bool player, bool video)
{
    k::app_state_t s;
    s.known  = known;
    s.typing = typing;
    s.player = player;
    s.video  = video;
    return s;
}
}

int main()
{
    const auto youtube = state(true, false, true, true);    // a player and a video view
    const auto tiktok  = state(true, false, false, true);   // a video view, no player
    const auto music   = state(true, false, true, false);   // a player, no video view
    const auto chat    = state(true, false, false, false);  // nothing going on
    const auto unknown = state(false, false, false, false); // older companion, mirror

    // A player: everything goes to the phone.
    expect(is(k::decide(KEY_DOWN, false, false, youtube), a::SWIPE, nullptr, true), "Down swipes");
    expect(is(k::decide(KEY_UP, false, false, youtube), a::SWIPE, nullptr, true), "Up swipes");
    expect(is(k::decide(KEY_SPACE, false, false, youtube), a::MEDIA, "play-pause"), "Space plays and pauses");
    expect(is(k::decide(KEY_LEFT, false, false, youtube), a::MEDIA, "rewind", true), "Left rewinds");
    expect(is(k::decide(KEY_RIGHT, false, false, youtube), a::MEDIA, "fast-forward", true), "Right goes forward");
    expect(is(k::decide(KEY_SPACE, false, false, music), a::MEDIA, "play-pause"), "a player alone counts");

    // A video view with no player: swipes, Space taps, the sides are the app's.
    expect(is(k::decide(KEY_DOWN, false, false, tiktok), a::SWIPE, nullptr, true), "no player: Down swipes");
    expect(is(k::decide(KEY_SPACE, false, false, tiktok), a::TAP), "no player: Space taps the middle");
    expect(is(k::decide(KEY_LEFT, false, false, tiktok), a::PASS), "no player: Left is the app's");
    expect(is(k::decide(KEY_RIGHT, false, false, tiktok), a::PASS), "no player: Right is the app's");

    // No video, or the phone does not say: the keys are the app's, Ctrl+Up/Down the wheel.
    for (const auto& s : {chat, unknown})
    {
        for (uint32_t key : {KEY_UP, KEY_DOWN, KEY_SPACE, KEY_LEFT, KEY_RIGHT})
        {
            expect(is(k::decide(key, false, false, s), a::PASS), "no video: the key is the app's");
        }

        expect(is(k::decide(KEY_DOWN, true, false, s), a::WHEEL, nullptr, true), "no video: Ctrl+Down, the wheel");
        expect(is(k::decide(KEY_UP, true, false, s), a::WHEEL, nullptr, true), "no video: Ctrl+Up, the wheel");
    }

    expect(is(k::decide(KEY_DOWN, true, false, youtube), a::WHEEL, nullptr, true), "video: Ctrl+Down, the wheel");

    // Typing: every key is the app's, with or without a video.
    const auto typing = state(true, true, true, true);
    for (uint32_t key : {KEY_UP, KEY_DOWN, KEY_SPACE, KEY_LEFT, KEY_RIGHT})
    {
        expect(is(k::decide(key, false, false, typing), a::PASS), "typing: the key is the app's");
        expect(is(k::decide(key, true, false, typing), a::PASS), "typing: Ctrl too");
    }

    // Shift, Alt or Super, and Ctrl with the others: nothing taken.
    expect(is(k::decide(KEY_DOWN, false, true, youtube), a::PASS), "Shift+Down is the app's");
    expect(is(k::decide(KEY_SPACE, true, false, youtube), a::PASS), "Ctrl+Space is the app's");
    expect(is(k::decide(KEY_RIGHT, true, false, youtube), a::PASS), "Ctrl+Right is the app's");
    expect(is(k::decide(KEY_A, false, false, youtube), a::PASS), "letters are the app's");

    // App ids.
    expect(k::phone_id("phone.aq1serial.com.google.android.youtube") == "aq1serial", "phone id");
    expect(k::package_of("phone.aq1serial.com.google.android.youtube") == "com.google.android.youtube", "package");
    expect(k::package_of("phone.aq1serial.screen") == "screen", "the mirror's package");
    expect(k::phone_id("foot").empty() && k::phone_id("phone..x").empty(), "not a phone window");
    expect(k::phone_id("phone.../x.y").empty(), "an id with other characters is refused");

    // The phone-apps file.
    std::istringstream file("typing com.whatsapp\nplayer com.google.android.youtube\r\n"
                            "video com.google.android.youtube\nvideo com.zhiliaoapp.musically\n");
    const auto yt = k::state_of(file, "com.google.android.youtube");
    expect(yt.known && yt.player && yt.video && !yt.typing, "a player with a video");
    std::istringstream file2("video com.zhiliaoapp.musically.lite\ntyping com.whatsapp\n");
    const auto tt = k::state_of(file2, "com.zhiliaoapp.musically");
    expect(tt.known && !tt.player && !tt.video && !tt.typing, "a longer package name is another app");

    if (failures == 0)
    {
        std::puts("phone-keymap: all cases hold");
    }

    return failures ? 1 : 0;
}
