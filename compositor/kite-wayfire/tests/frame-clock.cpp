// The moments a movement is drawn for, and the count of late frames
// (kite-frame-clock.hpp; meson test frame-clock).
#include <cstdio>

#include "../src/kite-frame-clock.hpp"

int main()
{
    int failed = 0;
    auto check = [&] (const char *what, bool ok)
    {
        if (!ok)
        {
            std::printf("FAIL %s\n", what);
            ++failed;
        }
    };
    const double R = 1000.0 / 60;
    {
        // painted up to 4 ms early or late
        const double off[] = {0, 3, -2, 4, -4, 1, 0, 3.5, -3.9, 2};
        kite::frame_clock_t clock;
        double before = clock.frame(5000, R);
        check("the first frame stands for its own time", before == 5000);
        for (int i = 1; i < 40; i++)
        {
            const double at = clock.frame(5000 + i * R + off[i % 10], R);
            check("one refresh after the one before", std::abs(at - before - R) < 1e-6);
            check("asked again while it is made: the same", clock.frame(5000 + i * R + off[i % 10] + 2, R) == at);
            before = at;
        }

        const double late = clock.frame(5000 + 41 * R, R); // one was missed
        check("a missed refresh is made up for", std::abs(late - before - 2 * R) < 1e-6);
        const double again = clock.frame(9000, R);
        check("after a pause the time is the clock's", again == 9000);
        check("the clock went back: as well", clock.frame(100, R) == 100);
    }

    {
        kite::frame_clock_t clock; // the screen is slower than it says: never far from the real time
        double worst = 0;
        for (int i = 0; i < 2000; i++)
        {
            const double now = 1000 + i * R * 1.01;
            worst = std::max(worst, std::abs(clock.frame(now, R) - now));
        }

        check("a screen of another rate: never a refresh away", worst < R);
        check("no rate: the clock itself", kite::frame_clock_t{}.frame(1234.5, 0) == 1234.5);
    }

    {
        kite::trace_t trace;
        trace.shown(1, R);
        check("nothing is kept while nothing moves", trace.runs.empty() && !trace.running());
        trace.begin("open");
        for (int i : {0, 1, 2, 4, 5, 9})
        {
            trace.shown(i * R + ((i % 2) ? 2 : 0), R);
        }

        trace.begin("close"); // goes over into the next
        trace.shown(200, R);
        trace.end();
        trace.end();
        check("two movements", (trace.runs.size() == 2) && (trace.total_runs == 2));
        const auto& r = trace.runs.front();
        check("its frames", (r.name == "open") && (r.frames == 6));
        check("and four late ones", r.late == 4);
        check("the slowest", std::abs(r.worst_ms - 4 * R) < 0.1);
        check("in all", (trace.total_frames == 7) && (trace.total_late == 4));
        for (int i = 0; i < 100; i++)
        {
            trace.begin("x");
        }

        trace.end();
        check("only the last ones are kept", trace.runs.size() == kite::trace_t::KEEP);
    }

    return failed ? 1 : 0;
}
