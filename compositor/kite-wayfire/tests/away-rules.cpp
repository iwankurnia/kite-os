// kite-away-rules.hpp: who is expected, who is kept, who comes back.
#include "kite-away-rules.hpp"

#include <cstdio>

using namespace kite::away;
static int failed = 0;

static void check(const char *what, bool ok)
{
    if (!ok)
    {
        failed++;
        std::printf("FAILED %s\n", what);
    }
}

int main()
{
    expected_t e;
    check("nobody is expected", e.empty() && !e.take("brave-a__-Default", 0));
    e.add("brave-a__-Default", 20, 1000);
    check("another app", !e.take("brave-b__-Default", 2000));
    check("in time", e.take("brave-a__-Default", 21000));
    check("only once", !e.take("brave-a__-Default", 21000));
    e.add("a", 20, 1000);
    check("too late", !e.take("a", 21001) && e.empty());
    e.add("a", 20, 1000);
    e.add("a", 5, 2000);
    check("asked twice: the longer time", e.take("a", 20000));
    check("asked twice: one window", !e.take("a", 20000));
    e.add("a", 5, 1000);
    e.add("a", 20, 1000);
    check("asked again for longer", e.take("a", 20000));
    e.add("a", 20, 1000);
    e.add("a", 0, 1000);
    check("called off", e.empty());
    e.add("a", 1e30, 0);
    check("no longer than ten minutes", !e.take("a", 600001));
    e.add("a", -5, 0);
    check("less than nothing", e.empty());
    e.add("a", 20, 0);
    e.add("b", 20, 0);
    check("two at once", e.take("b", 1) && e.take("a", 1));

    check("an ordinary window closes", closing(false, false, false) == close_t::CLOSE);
    check("a kept one is put away", closing(false, true, false) == close_t::PUT_AWAY);
    check("its question closes", closing(true, true, false) == close_t::CLOSE);
    check("away, and not kept any more", closing(false, false, true) == close_t::CLOSE);
    check("away already", closing(false, true, true) == close_t::NOTHING);

    check("its first request is its own", !focus_brings_back(0) && !focus_brings_back(2999));
    check("a click on its notification", focus_brings_back(3000));
    return failed ? 1 : 0;
}
