// kite-away-rules.hpp: who is expected, who is kept, who comes back.
#include "kite-away-rules.hpp"

#include <cstdio>
#include <set>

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

    // A page's own pop-outs have the app's id
    own_t own;
    std::set<uint32_t> there{5};
    auto is_there = [&] (uint32_t id) { return there.count(id) > 0; };
    check("nobody's", !own.owns("a", 5) && (own.of("a") == 0));
    own.comes("a", 5, is_there);
    there.insert(6);
    own.comes("a", 6, is_there);
    own.comes("b", 7, is_there);
    check("the first is the app's own, a later one is not", own.owns("a", 5) && !own.owns("a", 6) && own.owns("b", 7));
    own.ends(6);
    check("a pop-out ends", own.owns("a", 5));
    own.ends(5);
    check("the app's own ends: a pop-out that is left does not become it", !own.owns("a", 6) && (own.of("a") == 0));
    own.comes("a", 8, is_there);
    check("the next that comes does", own.owns("a", 8));
    there = {6, 8};
    own.is("a", 9);
    check("one that is expected, or named, takes its place", own.owns("a", 9) && !own.owns("a", 8));

    check("its first request is its own", !focus_brings_back(0) && !focus_brings_back(2999));
    check("a click on its notification", focus_brings_back(3000));
    // Seen again. Brave: three old pictures at once, then a new one
    fresh_t brave(1000);
    check("an old one", !brave.handed_in(1002, false, true));
    check("the news that it has heard", !brave.handed_in(1003, true, false));
    check("a second old one, a third", !brave.handed_in(1004, true, true) && !brave.handed_in(1007, true, true));
    check("and the new one", brave.handed_in(1027, true, true));
    fresh_t busy(1000);
    busy.handed_in(1001, true, true), busy.handed_in(1002, true, true), busy.handed_in(1003, true, true);
    check("more were never waiting", busy.handed_in(1004, true, true));
    fresh_t gtk(1000); // one picture, and that is it
    check("the only one is not known to be new", !gtk.handed_in(1010, true, true));
    check("until nothing more comes", gtk.deadline() == 1050);
    fresh_t still(1000); // nothing moves on it
    check("(it need not answer)", still.deadline() == 1100);
    still.handed_in(1005, true, false);
    check("it has heard, and draws nothing", still.deadline() == 1065);
    still.handed_in(1030, true, false);
    check("more news of the same", still.deadline() == 1065);
    fresh_t slow(1000);
    check("before it has heard nothing counts", !slow.handed_in(1010, false, true) && !slow.handed_in(1050, false, true));
    slow.handed_in(1090, true, false);
    check("never later than that", slow.deadline() == 1100);
    check("put away a moment ago, it asks", asks_for_somebody(false, 0));
    check("a new window that was expected does not mean it", !asks_for_somebody(true, 0) && !asks_for_somebody(true, 499));
    check("and then it does", asks_for_somebody(true, 500));
    return failed ? 1 : 0;
}
