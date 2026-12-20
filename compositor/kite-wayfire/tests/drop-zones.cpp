// Checks kite-drop-zones.hpp, the hit-testing and parsing behind dropping a
// window tile on a desktop thumbnail in Task view. Exit status 0 when every
// case holds; each failure is printed.
#include <cstdio>

#include "kite-drop-zones.hpp"

namespace
{
int failures = 0;

void expect(bool ok, const char *what)
{
    if (!ok)
    {
        std::fprintf(stderr, "FAIL: %s\n", what);
        failures++;
    }
}
}

int main()
{
    kite::drop_zones_t z;
    expect(z.empty(), "starts empty");
    expect(z.hit(10, 10) == -1, "no zone, no hit");

    // Two thumbnails side by side, 100 wide with a 12 px gap.
    z.set(3, {{100, 600, 100, 60, 0}, {212, 600, 100, 60, 1}});
    expect(!z.empty() && z.output_id() == 3, "set keeps the zones and the output");
    expect(z.hit(150, 630) == 0, "inside the first");
    expect(z.hit(250, 630) == 1, "inside the second");
    expect(z.hit(100, 600) == 0, "the top-left corner is inside");
    expect(z.hit(199, 659) == 0, "the last pixel is inside");
    expect(z.hit(200, 630) == -1, "the right edge is outside");
    expect(z.hit(150, 660) == -1, "the bottom edge is outside");
    expect(z.hit(205, 630) == -1, "the gap between is nobody's");
    expect(z.hit(99, 630) == -1, "left of the first");
    expect(z.hit(150, 599) == -1, "above the first");
    // The zone itself (its size: a dragged window shrinks to it).
    expect(z.zone_at(250, 630) && z.zone_at(250, 630)->width == 100 && z.zone_at(250, 630)->desktop == 1,
        "zone_at gives the second thumbnail");
    expect(z.zone_at(205, 630) == nullptr, "and nothing in the gap");

    // Overlap: the first wins.
    z.set(-1, {{0, 0, 50, 50, 4}, {25, 25, 50, 50, 5}});
    expect(z.hit(30, 30) == 4, "the first of two overlapping zones wins");
    expect(z.hit(60, 60) == 5, "the second where the first is not");

    z.clear();
    expect(z.empty() && z.output_id() == -1, "clear empties");
    expect(z.hit(30, 30) == -1, "no hit after clear");

#ifdef KITE_HAVE_IPC
    using nlohmann::json;
    kite::drop_zones_t p;
    auto ok = json::parse(R"({"output-id": 2, "zones": [
        {"x": 5, "y": 6, "width": 7, "height": 8, "desktop": 1},
        {"x": 20, "y": 6, "width": 7, "height": 8, "desktop": 2}]})");
    expect(p.parse(ok).empty(), "a good message parses");
    expect(p.output_id() == 2, "the output id is read");
    expect(p.hit(6, 7) == 1 && p.hit(21, 7) == 2 && p.hit(15, 7) == -1, "parsed zones hit");

    expect(p.parse(json::parse(R"({"zones": []})")).empty(), "an empty list parses");
    expect(p.empty() && p.output_id() == -1, "an empty list clears, any output");

    p.set(9, {{0, 0, 10, 10, 0}});
    const char *bad[] = {
        R"([])",
        R"({})",
        R"({"zones": 3})",
        R"({"zones": [3]})",
        R"({"zones": [{"x":0,"y":0,"width":5,"height":5}]})",
        R"({"zones": [{"x":0,"y":0,"width":5,"height":5,"desktop":"a"}]})",
        R"({"zones": [{"x":0,"y":0,"width":0,"height":5,"desktop":0}]})",
        R"({"zones": [{"x":0,"y":0,"width":5,"height":-1,"desktop":0}]})",
        R"({"zones": [{"x":0,"y":0,"width":5,"height":5,"desktop":-1}]})",
        R"({"zones": [{"x":0.5,"y":0,"width":5,"height":5,"desktop":0}]})",
        R"({"output-id": "x", "zones": []})",
    };
    for (auto s : bad)
    {
        expect(!p.parse(json::parse(s)).empty(), s);
    }

    expect(p.output_id() == 9 && p.hit(1, 1) == 0, "a bad message changes nothing");

    json many = {{"zones", json::array()}};
    for (int i = 0; i < 65; i++)
    {
        many["zones"].push_back({{"x", i}, {"y", 0}, {"width", 1}, {"height", 1}, {"desktop", i}});
    }

    expect(!p.parse(many).empty(), "more than 64 zones are refused");
#endif

    return failures ? 1 : 0;
}
