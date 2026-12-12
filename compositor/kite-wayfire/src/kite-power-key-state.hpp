// The rules behind kite-power-key, kept apart from Wayfire so that
// tests/power-key-state.cpp can check them without a compositor:
//
// - how long the power key was held: from its press to its release, by the
//   key events' own times (the kernel's), so a button whose driver sends
//   both at once (ACPI's Power Button, intel-hid) reads 0 ms;
// - the screen this plug-in switched off comes back on with the next input
//   (a key, the pointer, a touch), except the power key's own release
//   (the press that asked for it, let go afterwards) and anything within
//   GRACE_MS of switching off (a finger coming off the touchpad).
//
// Times are milliseconds on one clock (CLOCK_MONOTONIC, as wlroots' key
// events and wf::get_current_time()).
#pragma once

#include <cstdint>

namespace kite
{
class power_key_state_t
{
  public:
    static constexpr uint32_t GRACE_MS = 300;

    // The power key went down at T.
    void press(uint32_t t)
    {
        down    = true;
        down_at = t;
    }

    // The power key came up at T: how long it was held, or -1 when no press
    // was seen (the plug-in was loaded with the key down). Its activity does
    // not wake a screen switched off meanwhile.
    int release(uint32_t t)
    {
        skip_activity = off;
        if (!down)
        {
            return -1;
        }

        down = false;
        return (t >= down_at) ? (int)(t - down_at) : 0;
    }

    // This plug-in switched the screen off at NOW.
    void switched_off(uint32_t now)
    {
        off    = true;
        off_at = now;
        skip_activity = false;
    }

    // Input came at NOW: does the screen come back on?
    bool wakes(uint32_t now)
    {
        if (!off)
        {
            return false;
        }

        if (skip_activity)
        {
            skip_activity = false;
            return false;
        }

        if ((now >= off_at) && (now - off_at < GRACE_MS))
        {
            return false;
        }

        off = false;
        return true;
    }

    // The screen is on again, for whatever reason.
    void woke()
    {
        off = false;
        skip_activity = false;
    }

    bool is_off() const
    {
        return off;
    }

    bool is_down() const
    {
        return down;
    }

  private:
    bool down = false;
    uint32_t down_at = 0;
    bool off = false;
    uint32_t off_at = 0;
    bool skip_activity = false;
};
}
