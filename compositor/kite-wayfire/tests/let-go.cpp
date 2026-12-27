// kite-let-go.hpp: what is taken away is out of its list before it is freed.
#include "kite-let-go.hpp"

#include <cstdio>
#include <functional>
#include <map>
#include <memory>
#include <vector>

static int failed = 0;

static void check(const char *what, bool ok)
{
    if (!ok)
    {
        failed++;
        std::printf("FAILED %s\n", what);
    }
}

struct thing_t
{
    int number;
    std::function<void()> ended; // as a listener's
    std::function<void()> freed;
    ~thing_t()
    {
        if (freed)
        {
            freed();
        }
    }
};

int main()
{
    std::vector<std::unique_ptr<thing_t>> list;
    size_t left = 99;
    bool searching = false, during = false;
    for (int i = 0; i < 4; i++)
    {
        list.push_back(std::make_unique<thing_t>());
        auto *raw = list.back().get();
        raw->number = i;
        raw->freed  = [&] () { left = list.size(); during = during || searching; };
        raw->ended  = [&, raw] ()
        {
            kite::let_go(list, [&, raw] (const auto& t)
            {
                searching = true;
                const bool is = t.get() == raw;
                searching = false;
                return is;
            });
        };
    }

    list[1]->ended(); // by itself, in the middle
    check("it is gone, the others are there, in their order",
        (list.size() == 3) && (list[0]->number == 0) && (list[1]->number == 2) && (list[2]->number == 3));
    check("freed when it was out of the list, and once", left == 3);
    check("not in the middle of the search", !during);
    check("one that is not there", !kite::let_go(list, [] (const auto& t) { return t->number == 7; }) && (list.size() == 3));

    std::map<int, std::unique_ptr<thing_t>> map;
    for (int i = 0; i < 3; i++)
    {
        map[i] = std::make_unique<thing_t>();
        map[i]->freed = [&] () { left = map.size(); };
        map[i]->ended = [&, i] () { kite::let_go_of(map, i); };
    }

    map[1]->ended();
    check("out of a map the same", (map.size() == 2) && !map.count(1) && (left == 2) && !kite::let_go_of(map, 1));
    for (auto& [_, one] : map)
    {
        one->freed = {};
    }

    for (auto& one : list)
    {
        one->freed = {};
    }

    return failed ? 1 : 0;
}
