// kite-phone-swipe.hpp: the swipe kite-phone-keys makes for Up and Down in a
// KiteOS Phone window (owner, 2026-12-09): a finger from the middle of the
// window through 40 % of its height, straight up for Down (what is further
// down comes up, as a page scrolls; TikTok, Reels and Shorts go to the next
// video) and straight down for Up. It takes 200 ms at an even speed and is let
// go while still moving, so Android sees a swipe (a fling), as a thumb makes.
// The same numbers are in kite-phone-windows (KitePhone.Core.Swipe).
#pragma once

namespace kite::phone_swipe
{
constexpr double FRACTION = 0.4;     // of the window's height
constexpr int DURATION_MS = 200;     // from touching to letting go
constexpr int TICK_MS = 8;           // one movement every 8 ms (about 25 on the way)
constexpr int FIRST_REPEAT_MS = 400; // a key held: the next swipe after 400 ms,
constexpr int REPEAT_MS = 350;       // then every 350 ms (each one is over first)

// Where the finger is ELAPSED_MS into a swipe, in pixels from where it
// started: negative is up. DOWN_KEY: the Down key (the finger goes up).
inline double offset(double height, int elapsed_ms, bool down_key)
{
    double part = (elapsed_ms <= 0) ? 0.0 :
        (elapsed_ms >= DURATION_MS) ? 1.0 : (double)elapsed_ms / DURATION_MS;
    return (down_key ? -1.0 : 1.0) * FRACTION * height * part;
}

// The swipe is over (let go) once its time has run.
inline bool done(int elapsed_ms)
{
    return elapsed_ms >= DURATION_MS;
}
}
