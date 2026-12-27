// What kite-away tells the other KiteOS plug-ins, and Wayfire's own parts
// (patches/wayfire/39 and later), about windows nobody sees: names and plain
// structs only, matched by type name as kite-hang-mark.hpp's.
//
// A window that is away is mapped and on no screen: get_output() is null, it is
// in no set of windows and nowhere in the scene graph. Most plug-ins need
// nothing more than that; what is here is for the rest.
#pragma once

#include <wayfire/core.hpp>
#include <wayfire/object.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/view.hpp>

#include <string>

namespace kite
{
namespace away
{
// Stored on a window while it is away (never on its dialogs).
inline const std::string MARK = "kite-away/away";

// Stored on a window that was told that nobody sees it (kite-rest.hpp), and then,
// seen again, until it has drawn anew: kite-animate waits for that.
inline const std::string TOLD   = "kite-away/told";
inline const std::string WAKING = "kite-away/waking";

// Stored on core by a Wayfire that has patch 39. Without it (a session that was
// begun before the update) windows that are away would be in the taskbar, and
// closing one could not be kept: kite-away then offers nothing over IPC.
inline const std::string CORE_KNOWS = "kite-away/core";

/** Is VIEW, or the window it is a dialog of, put away? */
inline bool is_away(wayfire_toplevel_view view)
{
    while (view && view->parent)
    {
        view = view->parent;
    }

    return view && view->has_data(MARK);
}

/** Emitted on core whenever anybody but kite-away asks a window to close
 *  (Wayfire's patch 39): carried out, the program hears nothing of it. */
struct close_request_signal
{
    wayfire_view view;
    bool carried_out = false;
};

/** Emitted on core when a program asks for its window to come to the front and
 *  nobody has clicked for that (patch 39 again): it wants to be looked at.
 *  Brave does so for a page's alert(), which stops the page. */
struct attention_signal
{
    wayfire_view view;
};

/** Emitted on core right before a window is put away, while it is still on its
 *  screen, and right after it is back on one, before anything is drawn. */
struct going_signal
{
    wayfire_toplevel_view view;
};

struct back_signal
{
    wayfire_toplevel_view view;
    bool first = false; // it was never on a screen: it has no place of its own yet
};
}
}
