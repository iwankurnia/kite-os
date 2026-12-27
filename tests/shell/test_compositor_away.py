"""kite-away: windows that are open and on no screen, and windows nobody sees are told so (docs/WEBAPPS-SHARED.md).
The rules are in tests/away-rules.cpp, what is seen of it in tests/film/away.py."""
import glob
import importlib.machinery
import importlib.util
import os
import re
import xml.etree.ElementTree as ET

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "compositor", "kite-wayfire")
STOCK = "animate autostart decoration grid ipc ipc-rules move place preserve-output resize scale"
METHODS = ("expect", "put", "bring", "keep", "close", "list", "watch")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def test_every_account_gets_it(tmp_path, monkeypatch):
    """Also one whose list of plug-ins was written before there was this one, and not without the plug-in's file."""
    loader = importlib.machinery.SourceFileLoader("ksc_away", os.path.join(ROOT, "packages", "kite-shell", "usr", "bin", "kite-shell-config"))
    config = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    monkeypatch.setenv("KITE_WAYFIRE_PLUGINS", str(tmp_path))
    loader.exec_module(config)

    def names(chosen):
        return config.own_plugins({"core": {"plugins": chosen}})["core"]["plugins"].split()
    assert "kite-away" not in names(STOCK) and "kite-away" not in names(STOCK + " kite-away")
    (tmp_path / "libkite-away.so").write_text("")
    for chosen in (STOCK, "ipc move", STOCK + " kite-away"):
        assert names(chosen).count("kite-away") == 1


def test_it_is_built_and_described():
    meson = read(SRC, "meson.build")
    assert "'kite-away'" in meson and "test('away-rules'" in meson
    plugin = ET.parse(os.path.join(SRC, "metadata", "kite-away.xml")).getroot().find("plugin")
    assert plugin.get("name") == "kite-away"
    # No options: a session begun before the update has not read the XML, and an option Wayfire never read ends it.
    assert plugin.find("option") is None
    assert "option_wrapper_t" not in read(SRC, "src", "kite-away.cpp") + read(SRC, "src", "kite-rest.hpp")


def test_what_the_shell_may_ask_is_what_the_document_says():
    code, text = read(SRC, "src", "kite-away.cpp"), read(ROOT, "docs", "WEBAPPS-SHARED.md")
    assert set(re.findall(r'register_method\("kite-away/(\w+)"', code)) == set(METHODS)
    gone = re.search(r"for \(auto m : \{([^}]*)\}\)", code).group(1)
    assert set(re.findall(r'"(\w+)"', gone)) == set(METHODS)            # and all of it goes with the plug-in
    for method in METHODS:
        assert "kite-away/" + method in text
    assert '"kite-away/changed"' in code and "kite-away/changed" in text


def test_the_two_sides_of_the_patch_know_each_other():
    """Signals and marks are found by their names: the compositor's own copies have to be the plug-ins'."""
    mark = read(SRC, "src", "kite-away-mark.hpp")
    patch = "".join(read(p) for p in glob.glob(os.path.join(ROOT, "patches", "wayfire", "39-*.patch")))
    added = "\n".join(line[1:] for line in patch.splitlines() if line.startswith("+"))

    def struct(name, text):
        return re.sub(r"\s+", " ", re.search(r"struct %s\s*\{.*?\};" % name, text, re.S).group(0))
    for name in ("close_request_signal", "attention_signal"):
        assert struct(name, mark) == struct(name, added)
    assert re.search(r"namespace kite\s*\{\s*namespace away", added)
    knows = re.search(r'CORE_KNOWS = "([^"]+)"', mark).group(1)
    assert '"%s"' % knows in added
    assert 'description["away"]' in added


def test_the_build_carries_both():
    assert re.search(r'"wayfire\|0\.9\.0-5\|(\d+)\|', read(ROOT, "scripts", "build-patched.sh")).group(1) >= "5"
    version = re.search(r"version: '([\d.]+)'", read(SRC, "meson.build")).group(1)
    assert tuple(map(int, version.split("."))) >= (0, 5, 48)
