"""What the taskbar's Machines pop-up is told (kitemachines/status.py), against engines of ours."""
import io
import json
import os
import subprocess
import sys

from kitemachines import engine, status

LIB = os.path.dirname(os.path.dirname(engine.__file__))
UI = os.path.abspath(os.path.join(LIB, *[".."] * 5, "kite-shell", "usr", "lib", "kite", "ui"))


def box(ident, state="running", name=None):
    return {"Id": ident, "State": state, "Names": ["/" + (name or ident)], "Image": "nginx", "Status": "Up 2 hours"}


class Client:
    def __init__(self, *boxes):
        self.boxes, self.streams, self.closed, self.down = list(boxes), [], 0, False

    def info(self):
        return {"NCPU": 8, "MemTotal": 8 << 30}

    def containers(self):
        if self.down:
            raise engine.EngineError("gone")
        return self.boxes

    def stats_all(self, take, ended, _interval):
        self.streams.append(take)
        return self

    def close(self):
        self.closed += 1


class Machines:
    def __init__(self, *states):
        self.states = states

    def list(self, start_service=True):
        assert start_service is False                       # looking starts no virtual machine service
        return [{"name": "vm%d" % i, "title": "VM %d" % i, "state": s, "state_text": s.capitalize()} for i, s in enumerate(self.states)]


def test_the_hungriest_first_then_the_machines():
    client = Client(box("a"), box("b"), box("c", "exited"), box("d", "paused"))
    st = status.Status(lambda: client, lambda: Machines("running", "shutoff", "paused"))
    first = st.look()
    assert first["containers"] == {"running": 2, "paused": 1, "stopped": 1} and first["vms"] == {"running": 2, "total": 3}
    assert first["use"] is None and [r["id"] for r in first["rows"]] == ["a", "b", "d", "vm0", "vm2"]
    client.streams[0]({"a": {"cpu": 1.0, "mem": 10}, "b": {"cpu": 5.0, "mem": 20}, "old": {"cpu": 90.0, "mem": 1}})
    second = st.look()
    assert second["use"] == {"cpu": 6.0, "mem": 30, "cpus": 8, "mem_total": 8 << 30}
    assert [(r["id"], r["cpu"]) for r in second["rows"]][:3] == [("b", 5.0), ("a", 1.0), ("d", None)]
    assert len(client.streams) == 1


def test_nothing_is_measured_when_nothing_runs():
    client = Client(box("a"))
    st = status.Status(lambda: client, lambda: Machines())
    st.look()
    client.boxes = [box("a", "exited")]
    assert st.look()["containers"]["stopped"] == 1 and client.closed == 1
    assert Client(box("a", "exited")).streams == []


def test_an_engine_that_goes_away_and_comes_back():
    client, asked = Client(box("a")), []

    def connect():
        asked.append(1)
        if len(asked) == 2:
            raise engine.Unavailable("no", "not-running")
        return client

    def no_service():
        raise RuntimeError("no libvirt")
    st = status.Status(connect, no_service)
    assert st.look()["containers"]["running"] == 1
    client.down = True
    assert st.look() == {"containers": None, "vms": None, "use": None, "rows": []}
    client.down = False
    assert st.look()["containers"] is None
    assert st.look()["containers"]["running"] == 1


def test_lines_of_json():
    out = io.StringIO()
    status.Status(lambda: Client(box("a")), lambda: Machines()).run(out, times=1)
    assert json.loads(out.getvalue())["rows"][0]["name"] == "a"


def test_the_program_ends_when_nobody_reads():
    env = dict(os.environ, KITE_MACHINES_NO_ENGINES="1", KITE_UI_DIR=UI)
    program = os.path.join(LIB, "kite-machines-status")
    assert subprocess.run([sys.executable, program, "nonsense"], capture_output=True, env=env, timeout=20).returncode == 2
    process = subprocess.Popen([sys.executable, program], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    assert json.loads(process.stdout.readline())["containers"] is None
    process.stdout.close()
    assert process.wait(timeout=20) == 0
