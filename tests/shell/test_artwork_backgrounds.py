"""The wallpapers and login backgrounds: every SVG source is rendered and
shipped, every login choice (Settings, kite-login-theme) has its picture, and
the newer pictures come as light and dark pairs."""
import ast
import os
import re

REPO = os.path.join(os.path.dirname(__file__), "..", "..")
ART = os.path.join(REPO, "artwork")
BG = os.path.join(REPO, "packages", "kite-shell", "usr", "share", "backgrounds", "kite")
USERS = os.path.join(REPO, "packages", "kite-shell", "usr", "lib", "kite", "shell", "kitesettings", "pages", "users.py")
LOGIN_THEME = os.path.join(REPO, "packages", "kite-shell", "usr", "bin", "kite-login-theme")
PAIRS = ("ripple", "pebbles", "peaks", "glass", "orbit", "folds", "kites", "contour",
         "login-haze", "login-tide", "login-ember", "login-prism")
MAX_BYTES = 200 * 1024          # keep the ISO light: about the size of the existing ones


def render_names():
    tree = ast.parse(open(os.path.join(ART, "render-wallpapers.py")).read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "NAMES":
            return ast.literal_eval(node.value)
    raise AssertionError("NAMES not found")


def sources():
    out = []
    for f in os.listdir(ART):
        if f.endswith(".svg") and f.startswith(("wallpaper-", "login-")):
            stem = f[:-4]
            out.append(stem[len("wallpaper-"):] if stem.startswith("wallpaper-") else stem)
    return sorted(out)


def test_every_source_is_rendered_and_shipped():
    names = render_names()
    assert sorted(names) == sources()
    for n in names:
        path = os.path.join(BG, n + ".jpg")
        assert os.path.getsize(path) > 10000, n


def test_new_pictures_come_in_light_and_dark_pairs_and_stay_small():
    names = render_names()
    for n in PAIRS:
        for v in (n, n + "-dark"):
            assert v in names, v
            assert os.path.getsize(os.path.join(BG, v + ".jpg")) < MAX_BYTES, v


def test_every_login_choice_has_its_picture_and_is_accepted():
    tree = ast.parse(open(USERS).read())
    choices = next(ast.literal_eval(n.value) for n in tree.body
                   if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "CHOICES")
    keys = [k for k, _ in choices]
    shipped = sorted(f[len("login-"):-4] for f in os.listdir(BG) if f.startswith("login-") and f.endswith(".jpg"))
    assert sorted(keys) == shipped
    script = open(LOGIN_THEME).read()
    case = re.search(r"^    (frosted\|[a-z|-]+)\)$", script, re.M).group(1).split("|")
    assert sorted(case) == shipped
