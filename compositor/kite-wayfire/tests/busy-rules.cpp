// kite-busy-rules.hpp: when the pointer says that an app is being opened.
#include "kite-busy-rules.hpp"

#include <cstdio>

using namespace kite::busy;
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
    check("names", plain("/usr/share/applications/Org.Kite.Files.desktop") == "org.kite.files" && plain("Code") == "code" && plain("").empty() &&
        plain(".desktop") == ".desktop");
    starts_t s;
    check("nothing is being opened", !s.busy(0) && !s.next(0));

    s.begin("a", {"kite-files.desktop", ""}, 10, 1000);
    check("not at once", !s.busy(1000) && !s.busy(1149));
    check("asked again when it is time", s.next(1000) == 1150);
    check("then", s.busy(1150) && (s.next(1150) == 11000));
    check("another app's window", !s.window("kite-text", {7}) && s.busy(1200));
    check("a window without a name", !s.window("", {}) && s.busy(1200));
    check("its window", s.window("Kite-Files", {}) && !s.busy(1200) && !s.next(1200));
    s.begin("a", {"x"}, 10, 1000);
    check("quick: never", s.window("x", {}) && !s.busy(1150));
    s.begin("a", {"x"}, 10, 1000);
    check("too long", s.busy(10999) && !s.busy(11000) && s.all.empty());

    s.begin("a", {"x"}, 10, 0);
    s.begin("b", {"x"}, 10, 100);
    check("two of one app: one window", s.window("x", {}) && s.busy(1000) && (s.all[0].token == "b"));
    check("and the other", s.window("x", {}) && !s.busy(1000));
    s.begin("a", {"x"}, 10, 0);
    s.begin("b", {"y"}, 10, 0);
    check("two apps: until the last one is there", s.window("y", {}) && s.busy(1000) && s.window("x", {}) && !s.busy(1000));
    s.begin("a", {"x"}, 10, 0);
    s.begin("b", {"x"}, 10, 0);
    check("one that was there comes to the front: nothing more will come", s.activated("x", {}) && s.all.empty() && !s.activated("x", {}));

    s.begin("a", {"wrapper"}, 10, 0);
    check("its process", s.process("a", 42) && !s.process("b", 43));
    check("a window of a process it has begun", !s.window("Real.Name", {50, 1}) && s.window("Real.Name", {50, 42, 1}));
    s.begin("a", {"x"}, 10, 0);
    s.process("a", 42);
    s.ended(41, 2000);
    check("another process ends", s.busy(9000));
    s.ended(42, 2000);
    check("its own ends: a little longer", s.busy(3499) && !s.busy(3500));
    s.begin("a", {"x"}, 10, 0);
    s.process("a", 42);
    s.ended(42, 2000, "y", {7});
    check("with another app in front the same", s.busy(3499) && !s.busy(3500));
    s.begin("a", {"x"}, 10, 0);
    s.process("a", 42);
    s.ended(42, 2000, "X", {7});
    check("with its own in front at once", !s.busy(2000));
    s.begin("a", {"x"}, 10, 1000);
    s.process("a", 42);
    s.begin("b", {"y"}, 10, 1000);
    s.tray({50, 42, 1});
    check("an icon in the tray: five seconds in all", s.busy(5999) && (s.all.size() == 2) && s.busy(6000) && (s.all.size() == 1) && s.busy(10999) && !s.busy(11000));
    s.begin("a", {"x"}, 1, 0);
    s.process("a", 42);
    s.ended(42, 900);
    check("never longer than was said", !s.busy(1000));

    s.begin("a", {"x"}, 10, 0);
    check("called off", s.end("a") && !s.end("a") && !s.busy(500));
    s.begin("a", {"x"}, 10, 0);
    s.begin("a", {"y"}, 10, 5000);
    check("the same word again: a new start", (s.all.size() == 1) && !s.busy(5000) && !s.window("x", {}) && s.window("y", {}));
    s.begin("a", {}, 1e9, 0);
    check("a minute at the most", s.busy(59999) && !s.busy(60000));
    s.begin("a", {}, -3, 0);
    check("a second at the least", s.busy(999) && !s.busy(1000));
    for (int i = 0; i < 200; i++)
    {
        s.begin("t" + std::to_string(i), {"x"}, 10, 0);
    }

    check("fifty at the most, the newest", (s.all.size() == MOST_STARTS) && (s.all.back().token == "t199"));
    s.end_all();
    check("locked, signed out", !s.busy(500));
    return failed ? 1 : 0;
}
