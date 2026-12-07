// The Back button kite-decor draws on a KiteOS Phone window's title bar (an
// Android app shown by scrcpy, app id "phone.<phone>.<package>"): kite-decor
// emits this signal on the core when it is clicked, and kite-phone-keys
// answers with a right click inside the window, which scrcpy turns into
// Android's Back (its default mouse binding). Either plug-in works alone.
#pragma once

#include <string>

#include <wayfire/toplevel-view.hpp>

namespace kite
{
struct phone_back_signal
{
    wayfire_toplevel_view view;
};

inline bool is_phone_view(wayfire_view view)
{
    return view && (view->get_app_id().rfind("phone.", 0) == 0);
}
}
