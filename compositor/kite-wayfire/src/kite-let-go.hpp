// Taking a thing out of the list or the map it is kept in, and only then letting it go. For what is called by the thing
// itself: a listener that hears that what it listens to has ended lives in the entry it takes away. erase() frees the
// entry, and with it the words the listener is made of, in the middle of a search that still reads them (found by the
// phone project, 28 December 2026: kite-place's pop-ups).
#pragma once

#include <algorithm>
#include <utility>

namespace kite
{
/** Out of LIST (of owners), the first one IS_IT; it is freed when the search is over. Whether there was one. */
template<class List, class Test>
bool let_go(List& list, Test is_it)
{
    auto it = std::find_if(list.begin(), list.end(), is_it);
    if (it == list.end())
    {
        return false;
    }

    auto gone = std::move(*it);
    list.erase(it);
    return true;
}

/** Out of MAP, what is there for KEY (a copy: the caller's may be a part of it). */
template<class Map>
bool let_go_of(Map& map, typename Map::key_type key)
{
    auto gone = map.extract(key);
    return !gone.empty();
}
}
