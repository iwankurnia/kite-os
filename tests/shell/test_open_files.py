"""The desktop goes on while another program fills its sockets (2027-01-02): the shell and the compositor may have as
many files open as the system allows, which is also what lets them hand files on, and the apps they start get the usual
limit back (kiteshell.openfiles, patches/wayfire 46). And an Xwayland made anew cuts no app off (45)."""
import os
import re
import resource
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SHELL = os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite", "shell")
KSH = os.path.join(SHELL, "kiteshell")
PATCHES = os.path.join(ROOT, "patches", "wayfire")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def shell(code, soft=1024, hard=4096):
    """CODE in a Python of its own, started with these limits; what it prints, in words."""
    r = subprocess.run([sys.executable, "-c", "import os, resource, subprocess, sys\nsys.path.insert(0, %r)\n"
                        "from kiteshell import openfiles\n"
                        "def limit(pid=0):\n    return resource.prlimit(pid, resource.RLIMIT_NOFILE)\n%s" % (SHELL, code)],
                       capture_output=True, text=True, timeout=30,
                       preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard)))
    assert r.returncode == 0, r.stderr
    return r.stdout.split()


SLEEPER = "p = subprocess.Popen(['sleep', '20'])\n"


def test_the_shell_has_all_it_may_and_an_app_the_usual():
    assert shell("openfiles.allow_many(); print(*limit())\n" + SLEEPER +
                 "print(*limit(p.pid)); openfiles.as_before(p.pid); print(*limit(p.pid)); print(*limit()); p.kill()"
                 ) == ["4096", "4096", "4096", "4096", "1024", "4096", "4096", "4096"]


def test_a_limit_an_app_has_chosen_itself_stays():
    assert shell("openfiles.allow_many()\n" + SLEEPER +
                 "resource.prlimit(p.pid, resource.RLIMIT_NOFILE, (2048, 4096)); openfiles.as_before(p.pid)\n"
                 "print(*limit(p.pid)); p.kill()") == ["2048", "4096"]


def test_nothing_is_touched_without_allow_many_or_when_there_is_no_more_to_have():
    code = SLEEPER + "openfiles.as_before(p.pid); print(*limit(p.pid)); p.kill()"
    assert shell(code, 1024, 4096) == ["1024", "4096"]
    assert shell("openfiles.allow_many()\n" + code, 4096, 4096) == ["4096", "4096"]


def test_a_program_that_has_ended_is_no_trouble():
    assert shell("openfiles.allow_many(); p = subprocess.Popen(['true']); p.wait()\n"
                 "openfiles.as_before(p.pid); openfiles.as_before(None); openfiles.as_before('x')\n"
                 "print('on')") == ["on"]


def test_the_shell_starting_itself_again_knows_the_usual_limit():
    """os.execv keeps the limits: without this the second shell would take the high one for the usual."""
    assert shell("openfiles.allow_many(); openfiles.as_before(); print(*limit()); openfiles.allow_many(); print(*limit())\n" +
                 SLEEPER + "openfiles.as_before(p.pid); print(*limit(p.pid)); p.kill()"
                 ) == ["1024", "4096", "4096", "4096", "1024", "4096"]
    assert re.search(r"openfiles\.as_before\(\)\n\s+os\.execv\(", read(KSH, "app.py"))


def test_gio_subprocess_and_every_launch_through_appscope():
    assert shell("from gi.repository import Gio, GLib\nfrom kiteshell import appscope\nopenfiles.allow_many()\n"
                 "appscope.SYSTEMD_RUN = '/nowhere'\n"
                 "p = openfiles.started(Gio.Subprocess.new(['sleep', '20'], 0))\n"
                 "print(*limit(int(p.get_identifier()))); p.force_exit()\n"
                 "pid = GLib.spawn_async(['/bin/sleep', '20'])[0]; appscope.move(pid, 'x'); print(*limit(pid)); os.kill(pid, 9)\n"
                 "pid = GLib.spawn_async(['/bin/sleep', '20'])[0]; appscope.opened('x', pid); print(*limit(pid)); os.kill(pid, 9)"
                 ) == ["1024", "4096"] * 3


def test_windows_opened_past_appscope_get_it_too():
    for name in sorted(os.listdir(KSH)):
        if name.endswith(".py"):
            for line in read(KSH, name).splitlines():
                if re.search(r'Gio\.Subprocess\.new\((SETTINGS|\["(kite-settings|x-terminal-emulator)")', line):
                    assert "openfiles.started(" in line, (name, line)


def test_the_shell_asks_before_anything_else_of_it_runs():
    text = read(SHELL, "kite-shell")
    assert text.index("openfiles.allow_many()") < text.index("from kiteshell import app\n")


# ------------------------------------------------------------ the compositor --
def added(number):
    name = next(n for n in os.listdir(PATCHES) if n.startswith("%d-" % number))
    return "\n".join(line[1:] for line in read(PATCHES, name).splitlines() if line[:1] in "+ " and line[:3] != "+++")


def test_wayfire_raises_its_limit_and_gives_programs_the_old_one():
    text = added(46)
    assert text.index("Starting wayfire version") < text.index("wf::allow_many_open_files();\n") < text.index("wl_display_create")
    assert re.search(r"wf::allow_open_files_as_before\(\);\n\s*_exit\(execl\(", text)


def test_the_x11_view_of_the_outputs_is_hidden_before_it_is_made_and_until_it_is_gone():
    text = added(45)
    made, gone = text.split("~x11_plane_t()")
    assert made.index("wf::set_xwayland_filter([=]") < made.index("global = wl_global_create(")
    assert "wl_global_get_user_data(global) == this" in made
    assert gone.index("wl_global_destroy(global)") < gone.index("wf::set_xwayland_filter(nullptr)")
