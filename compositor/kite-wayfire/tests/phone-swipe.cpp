// Checks kite-phone-swipe.hpp, the swipe kite-phone-keys makes for Up and Down
// in a phone window. Exit status 0 when every case holds; each failure is
// printed.
#include <cmath>
#include <cstdio>

#include "kite-phone-swipe.hpp"

namespace
{
namespace s = kite::phone_swipe;
int failures = 0;

void expect(bool ok, const char *what)
{
    if (!ok)
    {
        std::fprintf(stderr, "FAIL: %s\n", what);
        failures++;
    }
}

bool near(double a, double b)
{
    return std::fabs(a - b) < 1e-9;
}
}

int main()
{
    // 40 % of the height, from the middle: a 700 px window goes 280 px.
    expect(near(s::offset(700, 0, true), 0.0), "starts where the finger touches");
    expect(near(s::offset(700, s::DURATION_MS, true), -280.0), "Down: the finger goes up 40 %");
    expect(near(s::offset(700, s::DURATION_MS, false), 280.0), "Up: the finger goes down 40 %");
    expect(near(s::offset(700, s::DURATION_MS / 2, true), -140.0), "an even speed: half way at half time");
    expect(near(s::offset(700, 5000, true), -280.0), "never further than 40 %");
    expect(near(s::offset(700, -3, false), 0.0), "never before the start");

    // From the middle, 40 % stays inside the window (10 % of it is left).
    expect(0.5 - s::FRACTION > 0.0, "the end is still inside the window");

    // Let go when the time has run, not before.
    expect(!s::done(0) && !s::done(s::DURATION_MS - 1), "still moving before 200 ms");
    expect(s::done(s::DURATION_MS) && s::done(s::DURATION_MS + 9), "let go at 200 ms");

    // A held key: each swipe is over before the next starts.
    expect(s::REPEAT_MS > s::DURATION_MS, "repeat slower than one swipe");
    expect(s::FIRST_REPEAT_MS >= s::REPEAT_MS, "first repeat no sooner than the rest");
    expect(s::TICK_MS > 0 && s::DURATION_MS / s::TICK_MS >= 10, "at least ten movements a swipe");

    if (failures == 0)
    {
        std::puts("phone-swipe: all cases hold");
    }

    return failures ? 1 : 0;
}
