// When a cover is how opaque, and which file it is (src/kite-cover-state.hpp).
#include "kite-cover-state.hpp"

#include <cstdio>

static int failed = 0;
#define CHECK(what) do { if (!(what)) { printf("FAIL line %d: %s\n", __LINE__, #what); ++failed; } } while (0)

int main()
{
    kite::cover_state_t s;
    s.begun = 1000;
    s.limit = 5000;
    CHECK(s.opaque(1000) && !s.moving(1000) && !s.gone(4999));      // no fade-in: opaque from the first frame

    s.release(2000, 120, 200);
    CHECK(s.opaque(2100) && !s.moving(2100));                       // the delay
    CHECK(s.moving(2150) && (s.alpha(2220) > 0.49) && (s.alpha(2220) < 0.51));
    CHECK(s.gone(2320) && (s.alpha(2320) == 0) && !s.moving(2320));
    s.release(2130, 1000, 200);                                     // later than it is going already: no change
    CHECK(s.gone(2320));
    s.release(2130, 0, 50);                                         // sooner
    CHECK(s.gone(2180));

    kite::cover_state_t in;
    in.begun = 0;
    in.fade_in = 200;
    in.limit = 1000;
    CHECK((in.alpha(0) == 0) && in.moving(0) && !in.opaque(199) && in.opaque(200) && !in.moving(200));
    double before = -1;
    for (int t = 0; t <= 200; t += 10)
    {
        CHECK(in.alpha(t) >= before);
        before = in.alpha(t);
    }

    in.tick(999);
    CHECK(in.leave < 0);
    in.tick(1000);                                                  // nobody released it
    CHECK((in.leave == 1000) && in.gone(1250) && !in.gone(1249));

    kite::cover_state_t early;                                      // released while it still fades in: no jump
    early.fade_in = 200;
    early.limit   = 1000;
    early.release(100, 0, 200);
    CHECK((early.alpha(100) > 0.49) && (early.alpha(100) < 0.51) && early.gone(300));

    CHECK(kite::cover_path("/a/w-%ux%u.cover", 1920, 1080) == "/a/w-1920x1080.cover");
    CHECK(kite::cover_path("/a/%s-%ux%u", 1, 1).empty() && kite::cover_path("/a/%ux%u%ux%u", 1, 1).empty());
    CHECK(kite::cover_path("a/%ux%u", 1, 1).empty() && kite::cover_path("", 1, 1).empty());
    CHECK(kite::cover_path("plain", 1, 1).empty());
    if (!failed)
    {
        printf("cover-state: ok\n");
    }

    return failed ? 1 : 0;
}
