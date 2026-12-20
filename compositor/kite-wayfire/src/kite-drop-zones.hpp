// The places where a window tile dropped in Task view moves the window to a
// desktop: the thumbnails in the shell's strip. Kept apart from Wayfire so
// that tests/drop-zones.cpp can check it without a compositor.
//
// The shell (kiteshell/taskview.py) publishes the rectangles over IPC
// (kite-scale-titles/drop-zones) while Task view is open, in the OUTPUT's own
// coordinates (0,0 = the output's top-left corner), because the shell's
// layer-shell surface knows nothing of the layout. The plug-in turns a drop
// position in layout coordinates into output coordinates and asks `hit`.
//
// A rectangle holds its top and left edges and not its bottom and right ones,
// so two thumbnails side by side never both claim a point. The first of
// two overlapping rectangles wins.
#pragma once

#include <cstddef>
#include <string>
#include <vector>

#ifdef KITE_HAVE_IPC
#include <nlohmann/json.hpp>
#endif

namespace kite
{
struct drop_zone_t
{
    int x = 0, y = 0, width = 0, height = 0;
    int desktop = 0; // the desktop's number, from 0 (the workspace's x)
};

class drop_zones_t
{
  public:
    static constexpr size_t MAX_ZONES = 64;

    /** The zones of the output OUTPUT_ID (-1: the one the pointer is on). */
    void set(int output_id, std::vector<drop_zone_t> zones)
    {
        output = output_id;
        list   = std::move(zones);
    }

    void clear()
    {
        output = -1;
        list.clear();
    }

    bool empty() const
    {
        return list.empty();
    }

    /** The output the zones are for (-1: any). */
    int output_id() const
    {
        return output;
    }

    /** The desktop whose zone holds the point (X, Y), or -1. */
    int hit(int px, int py) const
    {
        const auto *z = zone_at(px, py);
        return z ? z->desktop : -1;
    }

    /** The zone that holds the point (X, Y), or nullptr. */
    const drop_zone_t *zone_at(int px, int py) const
    {
        for (const auto& z : list)
        {
            if ((px >= z.x) && (px < z.x + z.width) && (py >= z.y) && (py < z.y + z.height))
            {
                return &z;
            }
        }

        return nullptr;
    }

    const std::vector<drop_zone_t>& zones() const
    {
        return list;
    }

#ifdef KITE_HAVE_IPC
    /** Reads {"output-id": n, "zones": [{"x","y","width","height","desktop"}]}.
     *  An empty list is "no zones" (what the shell sends when Task view
     *  closes). Returns "" when it is right, else what is wrong; nothing is
     *  changed then. */
    std::string parse(const nlohmann::json& data)
    {
        if (!data.is_object() || !data.contains("zones") || !data["zones"].is_array())
        {
            return "zones: a list of {x, y, width, height, desktop}";
        }

        const auto& in = data["zones"];
        if (in.size() > MAX_ZONES)
        {
            return "zones: at most 64";
        }

        int id = -1;
        if (data.contains("output-id"))
        {
            if (!data["output-id"].is_number_integer())
            {
                return "output-id: a whole number";
            }

            id = data["output-id"].get<int>();
        }

        std::vector<drop_zone_t> out;
        for (const auto& j : in)
        {
            drop_zone_t z;
            const char *keys[] = {"x", "y", "width", "height", "desktop"};
            int *vals[] = {&z.x, &z.y, &z.width, &z.height, &z.desktop};
            for (size_t i = 0; i < 5; i++)
            {
                if (!j.is_object() || !j.contains(keys[i]) || !j[keys[i]].is_number_integer())
                {
                    return std::string("zones: ") + keys[i] + " must be a whole number";
                }

                *vals[i] = j[keys[i]].get<int>();
            }

            if ((z.width <= 0) || (z.height <= 0) || (z.desktop < 0))
            {
                return "zones: width and height above 0, desktop from 0";
            }

            out.push_back(z);
        }

        set(id, std::move(out));
        return "";
    }
#endif

  private:
    int output = -1;
    std::vector<drop_zone_t> list;
};
}
