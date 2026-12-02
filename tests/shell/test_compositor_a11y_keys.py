"""kite-wayfire 0.5.4: kite-a11y-keys (Sticky Keys, Slow Keys) and Task view's slide."""
import os
import re
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(REPO, "compositor", "kite-wayfire")
XML = os.path.join(SRC, "metadata", "kite-a11y-keys.xml")
CPP = os.path.join(SRC, "src", "kite-a11y-keys.cpp")
TITLES = os.path.join(SRC, "src", "kite-scale-titles.cpp")

# The contract the Settings switches use (kite-shell-config set kite-a11y-keys KEY VALUE).
CONTRACT = {"sticky": ("bool", "false"), "slow": ("bool", "false"),
            "slow_delay": ("int", "300"), "shortcut_sticky": ("bool", "true")}
IPC = {"state", "watch"}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def options():
    plugin = ET.parse(XML).getroot().find("plugin")
    return plugin, {o.get("name"): o for o in plugin.iter("option")}


def test_metadata_is_the_contract():
    plugin, opts = options()
    assert plugin.get("name") == "kite-a11y-keys"
    got = {n: (o.get("type"), o.find("default").text) for n, o in opts.items()}
    assert got == CONTRACT
    delay = opts["slow_delay"]
    assert int(delay.find("min").text) <= 300 <= int(delay.find("max").text)


def test_code_reads_exactly_the_declared_options_and_offers_state():
    names = set(re.findall(r'"kite-a11y-keys/([a-z_]+)"', read(CPP)))
    assert names - IPC == set(CONTRACT), sorted((names - IPC) ^ set(CONTRACT))
    assert IPC <= names
    code = read(CPP)
    assert '"kite-a11y-keys/state"' in code and "DECLARE_WAYFIRE_PLUGIN" in code
    # The state names the four modifiers the way the shell will show them.
    assert '{"shift", "ctrl", "alt", "super"}' in code


def test_battery_first_one_timer_only_for_slow_keys():
    code = read(CPP)
    assert code.count("wf::wl_timer") == 1 and "slow_timer" in code
    assert "wl_idle_call" not in code and "OUTPUT_EFFECT" not in code
    # Nothing is connected while all three switches are off.
    assert "disconnect_all()" in code


def test_meson_builds_and_installs_it_and_version():
    meson = read(os.path.join(SRC, "meson.build"))
    assert re.search(r"version: '0\.5\.4'", meson)
    assert "'kite-a11y-keys'" in meson
    # built with the IPC plug-ins, which install their metadata by name
    loop = re.search(r"foreach name : \[([^\]]*'kite-a11y-keys'[^\]]*)\]", meson)
    assert loop and "install_data('metadata/' + name + '.xml'" in meson[loop.end():loop.end() + 400]


def test_readme_documents_options_and_ipc():
    text = read(os.path.join(SRC, "README.md"))
    assert "## kite-a11y-keys" in text
    for name in list(CONTRACT) + ["kite-a11y-keys/state", "kite-a11y-keys/watch"]:
        assert name in text, name


def test_task_view_labels_follow_in_the_same_frame():
    code = read(TITLES)
    assert "OUTPUT_EFFECT_DAMAGE" in code
    # no idle call from inside render() any more (that was the frame of lag)
    render = code[code.index("void render(const wf::render_target_t& target, const wf::region_t& region)"):]
    render = render[:render.index("\n        }\n")]
    assert "run_once" not in render


def test_task_view_old_desktop_slides_as_it_was():
    code = read(TITLES)
    assert "hold_slides" in code and "release_slide" in code
    assert '"vswitch"' in code and 'is_plugin_active("vswitch")' in code
    for field in ("scale_x", "scale_y", "translation_x", "translation_y", "alpha"):
        assert "tr->%s = s.%s;" % (field, field) in code, field


def test_task_view_new_desktop_arrives_laid_out():
    code = read(TITLES)
    # scale's duration is 1 ms for the switch and is put back afterwards
    assert 'get_option("scale/duration")' in code
    assert 'set_value_str("1")' in code and "set_value_str(saved_duration)" in code
    assert code.count("start_fast_layout()") >= 2 and "end_fast_layout();" in code


def test_hidden_label_box_is_not_at_the_corner():
    code = read(TITLES)
    body = code[code.index("wf::geometry_t get_bounding_box() override"):]
    body = body[:body.index("\n    }\n")]
    assert "return shown ? bbox : wf::geometry_t{0, 0, 0, 0};" not in code
    assert "{b.x, b.y, 0, 0}" in body
