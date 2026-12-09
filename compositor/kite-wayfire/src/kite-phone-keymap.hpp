// kite-phone-keymap.hpp: what kite-phone-keys does with a key pressed in a
// KiteOS Phone window (owner, 2026-12-09). With a video in the window (the
// app has a media player, or a video view covers half of it):
//
//   Up / Down             a swipe (kite-phone-swipe.hpp): the next video
//   Space                 play / pause: the phone's media key, or a tap in
//                         the middle where the app has no media player
//   Left / Right          rewind / fast-forward (media keys: the player seeks)
//
// and in every phone window Ctrl+Up / Ctrl+Down is one mouse-wheel step.
// Everywhere else the keys are the app's, and so is every key while the
// app's focus is a text field. The phone's companion (1.0.29+) says what
// its apps are doing; kite-phone writes it to
// $XDG_RUNTIME_DIR/kite/phone-apps/<phone>, lines of "typing <package>",
// "player <package>" or "video <package>". With no such file (an older
// companion, the phone's own screen mirrored, the stream gone) only Ctrl+Up
// and Ctrl+Down are taken. Shift, Alt or Super held: nothing is taken.
#pragma once

#include <cstdint>
#include <istream>
#include <string>

#include <linux/input-event-codes.h>

namespace kite::phone_keymap
{
enum class action_t
{
    PASS,   // the key goes to the app
    SWIPE,
    WHEEL,
    MEDIA,
    TAP,    // a tap in the middle of the window
};

struct decision_t
{
    action_t action = action_t::PASS;
    const char *media = nullptr;   // for MEDIA: the key's name for phonectl/MediaKey
    bool repeats = false;          // held: again and again
};

// What the phone says about one app (its phone-apps file).
struct app_state_t
{
    bool known = false;    // the phone says it at all
    bool typing = false;   // its focus is a text field
    bool player = false;   // it has a media player, playing or paused
    bool video = false;    // a video view covers half its window
};

// KEY pressed with CTRL (and OTHER: Shift, Alt or Super) in a window whose
// app is in STATE.
inline decision_t decide(uint32_t key, bool ctrl, bool other, app_state_t state)
{
    if (other || state.typing)
    {
        return {};
    }

    const bool media = state.known && (state.player || state.video);
    switch (key)
    {
      case KEY_UP:
      case KEY_DOWN:
        if (ctrl)
        {
            return {action_t::WHEEL, nullptr, true};
        }

        return media ? decision_t{action_t::SWIPE, nullptr, true} : decision_t{};

      case KEY_SPACE:
        if (ctrl || !media)
        {
            return {};
        }

        return state.player ? decision_t{action_t::MEDIA, "play-pause", false} : decision_t{action_t::TAP};

      case KEY_LEFT:
        return (ctrl || !media || !state.player) ? decision_t{} : decision_t{action_t::MEDIA, "rewind", true};

      case KEY_RIGHT:
        return (ctrl || !media || !state.player) ? decision_t{} :
               decision_t{action_t::MEDIA, "fast-forward", true};

      default:
        return {};
    }
}

// "phone.<phone>.<package>" -> <phone> ("" when it is not one); the phone's
// id has letters and digits only.
inline std::string phone_id(const std::string& app_id)
{
    if (app_id.rfind("phone.", 0) != 0)
    {
        return "";
    }

    const auto dot = app_id.find('.', 6);
    if ((dot == std::string::npos) || (dot == 6))
    {
        return "";
    }

    const std::string id = app_id.substr(6, dot - 6);
    for (char c : id)
    {
        if (!(((c >= 'a') && (c <= 'z')) || ((c >= '0') && (c <= '9'))))
        {
            return "";
        }
    }

    return id;
}

// The package in "phone.<phone>.<package>" ("" when it is not one).
inline std::string package_of(const std::string& app_id)
{
    const std::string id = phone_id(app_id);
    return id.empty() ? "" : app_id.substr(6 + id.size() + 1);
}

// PACKAGE's state in a phone-apps file (known: the file was read).
inline app_state_t state_of(std::istream& in, const std::string& package)
{
    app_state_t state;
    state.known = true;
    std::string line;
    while (std::getline(in, line))
    {
        if (!line.empty() && (line.back() == '\r'))
        {
            line.pop_back();
        }

        const auto space = line.find(' ');
        if ((space == std::string::npos) || (line.compare(space + 1, std::string::npos, package) != 0))
        {
            continue;
        }

        const std::string kind = line.substr(0, space);
        state.typing |= (kind == "typing");
        state.player |= (kind == "player");
        state.video  |= (kind == "video");
    }

    return state;
}
}
