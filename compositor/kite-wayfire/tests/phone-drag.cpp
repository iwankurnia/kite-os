// Checks kite-phone-drag.hpp: two-finger touchpad scrolling as a finger in a
// phone window. Exit status 0 when every case holds; each failure is printed.
#include <cmath>
#include <cstdio>

#include "kite-phone-drag.hpp"

namespace
{
namespace d = kite::phone_drag;
using k = d::op_kind_t;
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
    return std::fabs(a - b) < 0.001;
}

bool is(const d::op_t& op, k kind, double x, double y)
{
    return op.kind == kind && near(op.at.x, x) && near(op.at.y, y);
}
}

int main()
{
    const d::box_t win{100, 100, 400, 800};     // x 100..500, y 100..900

    // The start point: the pointer, kept out of the outer quarters.
    auto s = d::start_point(win, {300, 500});
    expect(near(s.x, 300) && near(s.y, 500), "the pointer in the middle is the start");
    s = d::start_point(win, {110, 120});
    expect(near(s.x, 200) && near(s.y, 300), "near a corner: moved in to the quarters");

    // A light brush: nothing at all, and nothing when the fingers lift.
    {
        d::drag_t g(win, {300, 500});
        expect(g.scroll(0, 10).empty() && g.scroll(0, 10).empty(), "under 24 px: no touch");
        expect(g.stop().empty() && !g.touching(), "lifted before touching: nothing sent");
    }

    // Scrolling down (content up): the finger touches, then moves up the whole way.
    {
        d::drag_t g(win, {300, 500});
        expect(g.scroll(0, 10).empty(), "10 px: waiting");
        auto ops = g.scroll(0, 20);
        expect(ops.size() == 2 && is(ops[0], k::PRESS, 300, 500) && is(ops[1], k::MOVE, 300, 470),
            "30 px: touch at the start, move up all 30");
        ops = g.scroll(5, -10);
        expect(ops.size() == 1 && is(ops[0], k::MOVE, 295, 480), "both ways at once, back down");
        ops = g.stop();
        expect(ops.size() == 1 && is(ops[0], k::RELEASE, 295, 480) && !g.touching(), "fingers off: lifted");
    }

    // A long scroll: lifted at the edge, a new touch from the start once it has gone 24 px again.
    {
        d::drag_t g(win, {300, 500});
        g.scroll(0, 30);                                    // touching, finger at y 470
        auto ops = g.scroll(0, 400);                        // would go to y 70
        expect(ops.size() == 2 && is(ops[0], k::MOVE, 300, 112) && is(ops[1], k::RELEASE, 300, 112),
            "at the edge: moved to it and lifted");
        expect(!g.touching(), "not touching after the edge");
        expect(g.scroll(0, 20).empty(), "the rest: waiting for 24 px again");
        ops = g.scroll(0, 10);
        expect(ops.size() == 2 && is(ops[0], k::PRESS, 300, 500) && is(ops[1], k::MOVE, 300, 470),
            "a new touch from the start");
    }

    // Sideways, the other way: the finger goes right.
    {
        d::drag_t g(win, {300, 500});
        auto ops = g.scroll(-30, 0);
        expect(ops.size() == 2 && is(ops[1], k::MOVE, 330, 500), "scrolling left: the finger goes right");
    }

    // One big first scroll past the edge: touched, moved, lifted at once.
    {
        d::drag_t g(win, {300, 500});
        auto ops = g.scroll(0, 900);
        expect(ops.size() == 3 && ops[0].kind == k::PRESS && is(ops[1], k::MOVE, 300, 112) &&
            is(ops[2], k::RELEASE, 300, 112), "a fling past the edge: one stroke to it");
    }

    if (failures == 0)
    {
        std::puts("phone-drag: all cases hold");
    }

    return failures ? 1 : 0;
}
