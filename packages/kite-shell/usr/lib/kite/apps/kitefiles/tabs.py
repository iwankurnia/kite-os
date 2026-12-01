"""The tabs of a Files window, without GTK: their order, the chosen one, and
each tab's own history (Back and Forward). The window keeps a page (a folder
view with its own selection and scroll position) for each tab beside this
model, in `Tab.page`.

Behaviour follows Windows 11's File Explorer and the browsers people know:
Ctrl+T adds a tab at the end; a folder opened "in a new tab" (middle click,
the menu) lands right after the current tab, a second one after that, and so
on, without taking the focus; closing the chosen tab chooses its right-hand
neighbour (the left one when it was the last); Ctrl+1..8 choose the first to
eighth tab and Ctrl+9 the last one."""
import itertools
import os

HISTORY_LIMIT = 100
_ids = itertools.count(1)


class History:
    """Where one tab has been. `location` is where it is now."""

    def __init__(self, location=None):
        self.location = location
        self.back = []
        self.forward = []

    def visit(self, location):
        """Go to LOCATION as a new step: the old place goes on the back list
        and the forward list is dropped. False when LOCATION is where we are."""
        if location == self.location:
            return False
        if self.location is not None:
            self.back.append(self.location)
            del self.back[:-HISTORY_LIMIT]
        self.forward = []
        self.location = location
        return True

    def go_back(self):
        if not self.back:
            return None
        self.forward.append(self.location)
        self.location = self.back.pop()
        return self.location

    def go_forward(self):
        if not self.forward:
            return None
        self.back.append(self.location)
        self.location = self.forward.pop()
        return self.location

    @property
    def can_go_back(self):
        return bool(self.back)

    @property
    def can_go_forward(self):
        return bool(self.forward)


class Tab:
    def __init__(self, location):
        self.id = next(_ids)
        self.history = History(location)
        self.page = None              # the window's widgets for this tab

    @property
    def location(self):
        return self.history.location

    def __repr__(self):
        return "Tab(%d, %r)" % (self.id, self.location)


class Tabs:
    """An ordered list of tabs and the chosen one (`current`, an index, -1
    when there are none)."""

    def __init__(self):
        self.tabs = []
        self.current = -1
        self._insert_at = None        # where the next background tab goes

    def __len__(self):
        return len(self.tabs)

    def __iter__(self):
        return iter(self.tabs)

    def __getitem__(self, i):
        return self.tabs[i]

    @property
    def active(self):
        return self.tabs[self.current] if 0 <= self.current < len(self.tabs) else None

    def index(self, tab):
        return self.tabs.index(tab)

    def new(self, location, select=True):
        """A new tab at the end (Ctrl+T, the + button, a new window)."""
        tab = Tab(location)
        self.tabs.append(tab)
        if select or self.current < 0:
            self.select(len(self.tabs) - 1)
        return tab

    def open_beside(self, location, select=False):
        """A folder opened in a new tab from the current one: after the
        current tab, and after the tabs opened from it just before."""
        tab = Tab(location)
        if self.current < 0:
            return self.new(location)
        at = self._insert_at if self._insert_at is not None else self.current + 1
        at = max(0, min(at, len(self.tabs)))
        self.tabs.insert(at, tab)
        if at <= self.current:
            self.current += 1
        if select:
            self.select(at)
        else:
            self._insert_at = at + 1
        return tab

    def select(self, index):
        if not self.tabs:
            self.current = -1
            return None
        index = max(0, min(index, len(self.tabs) - 1))
        if index != self.current:
            self._insert_at = None
        self.current = index
        return self.tabs[index]

    def select_next(self, step=1):
        if self.tabs:
            self.select((self.current + step) % len(self.tabs))
        return self.active

    def select_number(self, n):
        """Ctrl+N: N = 1..8 is that tab (if there is one), 9 the last tab."""
        if not self.tabs or n < 1:
            return None
        if n == 9:
            return self.select(len(self.tabs) - 1)
        if n > len(self.tabs):
            return None
        return self.select(n - 1)

    def close(self, index):
        """Remove the tab at INDEX; returns it. The chosen tab moves to the
        right-hand neighbour when the chosen one closes."""
        tab = self.tabs.pop(index)
        if self._insert_at is not None and index < self._insert_at:
            self._insert_at -= 1
        if not self.tabs:
            self.current = -1
            self._insert_at = None
        elif index < self.current:
            self.current -= 1
        elif index == self.current:
            self.current = min(index, len(self.tabs) - 1)
            self._insert_at = None
        return tab

    def move(self, old, new):
        """Drag a tab from OLD to NEW (indices); the chosen tab stays chosen."""
        new = max(0, min(new, len(self.tabs) - 1))
        if old == new:
            return
        chosen = self.active
        tab = self.tabs.pop(old)
        self.tabs.insert(new, tab)
        self.current = self.tabs.index(chosen)
        self._insert_at = None


def title_for(location, home=None, places=None):
    """The name a tab (and the window) shows for LOCATION."""
    home = (home or os.path.expanduser("~")).rstrip("/") or "/"
    if location == "trash:":
        return "Trash"
    if location == "recent:":
        return "Recent"
    if location == "computer:":
        return "Computer"
    if not location:
        return "Files"
    if location.rstrip("/") == home:
        return "Home"
    if places and location in places:
        return places[location]
    if location == "/":
        return "File system"
    return os.path.basename(location.rstrip("/")) or location


def icon_for(location, home=None, special=None):
    """The 16 px symbolic icon of a tab: the place's own one where it has one
    (SPECIAL maps the XDG folders' paths to their icons), a folder otherwise."""
    home = (home or os.path.expanduser("~")).rstrip("/") or "/"
    if location == "trash:":
        return "user-trash-symbolic"
    if location == "recent:":
        return "document-open-recent-symbolic"
    if location == "computer:":
        return "computer-symbolic"
    if location and location.rstrip("/") == home:
        return "user-home-symbolic"
    if location == "/":
        return "drive-harddisk-symbolic"
    if special and location in special:
        return special[location]
    return "folder-symbolic"
