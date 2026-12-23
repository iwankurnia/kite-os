"""How two screens are used, for Settings > Display and for Super+P
(kiteshell/project.py). No GTK here; everything that asks the compositor
takes a moment, so it is called off the main loop.

    pair(outputs)               (first, second): the built-in screen and the
                                one beside it, or None with one screen
    plan(first, second, where, settings)
                                (changes, follow) for apply(); WHERE is one of
                                randr's choices: left, right, mirror,
                                first-only, second-only
    apply(changes, follow)      writes them; returns what was there before
    side()                      where "Extend" puts the second screen: the
                                side it was on last ("right" to begin with)

A change is written with `kite-shell-config set output:NAME ...` (Wayfire's
[output:NAME] section, applied at once).
"""
import time

from . import randr, util

SETTLE = 0.7                    # seconds the compositor gets to apply a change
SIDE = ("kite-shell", "screen_side")        # shell.ini: left or right
KEPT = "display-off.json"       # beside the settings' sections: util.read_display_off()'s contents
CHOSEN = "chosen"               # beside them too: this is about how the screens are used (not a scale, say)


def pair(outputs, skip=()):
    """The two screens that are arranged; SKIP: names left out (a cast's)."""
    found = randr.in_order([o for o in outputs if o["name"] not in skip and not o.get("cast")])
    return tuple(found[:2]) if len(found) > 1 else None


def modes_of(outputs):
    """{name: its `mode` setting in force}."""
    return {out["name"]: util.wf_get("output:%s" % out["name"], "mode") for out in outputs}


def side():
    return "left" if util.wf_get(*SIDE) == "left" else "right"


def plan(first, second, where, settings):
    """The settings for WHERE, and what to ask for once they are in force.
    With them the side, and what a screen that is switched off had."""
    now = randr.arrangement_choice(first, second, settings)
    keep = where if where in ("left", "right") else now
    old = util.read_display_off()
    found, kept = randr.arrange_with_off(first, second, where, settings, old)
    changes = {"output:%s" % name: dict(keys) for name, keys in found.items()}
    changes[CHOSEN] = {}
    if keep in ("left", "right") and keep != side():
        changes[SIDE[0]] = {SIDE[1]: keep}
    if kept != old:
        changes[KEPT] = kept
    follow = None
    if where in ("left", "right") and now not in ("left", "right"):
        names = (first["name"], second["name"])
        follow = lambda: placed_again(names[0], names[1], where)       # noqa: E731
    return changes, follow


def rank(key, value):
    """What is written first: screens that get their own picture, then the
    copies, then those that go off, so that one is always on."""
    if key != "mode" or not value:
        return 0
    return 2 if value.strip() == "off" else 1 if value.startswith("mirror") else 0


def apply(changes, follow=None):
    """Write {section: {key: value or None}}; returns what was there before
    in the same shape, for going back. FOLLOW, when given, is asked once
    the compositor has applied them for more changes made the same way (a
    screen switched back on: only now is its size known, so where the
    other one sits can be worked out)."""
    before = {}
    if CHOSEN in changes:
        before[CHOSEN] = {}
        forget_only()

    def write(found):
        found = {section: keys for section, keys in found.items() if section != CHOSEN}
        kept = found.pop(KEPT, None)
        rows = [(section, key, value) for section, keys in found.items() for key, value in keys.items()]
        for section, key, _value in rows:
            if key not in before.get(section, {}):
                before.setdefault(section, {})[key] = util.wf_get(section, key)
        if kept is not None:
            before.setdefault(KEPT, util.read_display_off())
            try:
                util.write_display_off(kept)
            except OSError:
                pass
        for section, key, value in sorted(rows, key=lambda row: rank(row[1], row[2])):
            if value is None:
                util.wf_unset(section, key)
            else:
                util.wf_set(section, key, value)
        time.sleep(SETTLE)

    write(changes)
    more = follow() if follow is not None else None
    if more:
        write(more)
    return before


def forget_only():
    """Something is chosen now: what kiteshell/lid.py keeps to put back when
    a screen returns no longer counts."""
    try:
        from kiteshell import lid
        lid.write_state(None, lid.ONLY)
    except (ImportError, ValueError, OSError):
        pass


def placed_again(first_name, second_name, where):
    """After a screen came back on: the positions for WHERE, from the sizes
    the compositor reports now ({} if a screen is missing)."""
    outputs = {out["name"]: out for out in randr.read_outputs()}
    first, second = outputs.get(first_name), outputs.get(second_name)
    if first is None or second is None or not (first["enabled"] and second["enabled"]):
        return {}
    return {"output:%s" % name: dict(keys) for name, keys in randr.arrange(first, second, where).items()}
