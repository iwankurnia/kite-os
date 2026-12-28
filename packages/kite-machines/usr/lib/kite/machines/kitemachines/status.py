"""What runs now, for the pop-up of the taskbar's Machines sign (kiteshell/machinestray.py): the numbers
of Machines > Overview as one line of JSON every 2 s (5 s in Battery saver), as long as somebody reads.

    {"containers": {"running": 2, "paused": 0, "stopped": 3} or null (its engine does not answer),
     "vms": {"running": 1, "total": 4} or null,
     "use": {"cpu": 3.1, "cpus": 8, "mem": 1048576, "mem_total": 8229437440} or null (not measured yet, or none runs),
     "rows": [{"kind": "container" or "vm", "id", "name", "words": "Up 3 minutes", "cpu", "mem" (null: not known)}]}

The containers that take the most processor come first, then the machines. No GTK.
"""
import json
import threading

from . import containers, details

POWER = "/run/kite/power"
ON = ("running", "paused")


def interval():
    try:
        with open(POWER, encoding="ascii") as f:
            return 5 if f.read().strip() == "saving" else 2
    except OSError:
        return 2


def picture(rows, vms, numbers, host):
    """One answer. ROWS: containers.container_row's; VMS: virt.Manager.list()'s; None for what did not answer."""
    out = {"containers": None, "vms": None, "use": None, "rows": []}
    if rows is not None:
        on = [r for r in rows if r["running"]]
        paused = [r for r in rows if r["paused"]]
        out["containers"] = {"running": len(on), "paused": len(paused), "stopped": len(rows) - len(on) - len(paused)}
        numbers = {r["id"]: numbers[r["id"]] for r in on if r["id"] in numbers}
        if numbers:
            out["use"] = dict(details.totals(numbers), cpus=host.get("NCPU") or 0, mem_total=host.get("MemTotal") or 0)
        for row in sorted(on, key=lambda r: (-numbers.get(r["id"], {"cpu": -1})["cpu"], r["name"].lower())) + paused:
            n = numbers.get(row["id"]) or {}
            out["rows"].append({"kind": "container", "id": row["id"], "name": row["name"], "words": row["status"],
                                "cpu": n.get("cpu"), "mem": n.get("mem")})
    if vms is not None:
        on = [v for v in vms if v["state"] in ON]
        out["vms"] = {"running": len(on), "total": len(vms)}
        out["rows"] += [{"kind": "vm", "id": v["name"], "name": v["title"], "words": v["state_text"], "cpu": None, "mem": None}
                        for v in on]
    return out


class Status:
    """Asks both engines; an engine that does not answer is asked again at the next look."""

    def __init__(self, connect, manager):
        self.connect, self.manager = connect, manager
        self.client = self.machines = self.stream = None
        self.host, self.numbers = {}, {}
        self.news = threading.Event()           # the first numbers are shown at once, not at the next look

    def containers(self):
        try:
            if self.client is None:
                self.client = self.connect()
                self.host = self.client.info()
            rows = [containers.container_row(c) for c in self.client.containers()]
        except Exception as e:                  # noqa: BLE001 (EngineError, OSError: said by the dash in the pop-up)
            self.lost(e)
            return None
        on = any(r["running"] for r in rows)
        if on and self.stream is None:
            try:
                self.stream = self.client.stats_all(self.take, self.ended, interval())
            except Exception:                   # noqa: BLE001 (numbers only)
                self.stream = None
        elif not on:
            self.close_stream()
        return rows

    def lost(self, _error):
        self.close_stream()
        self.client = None

    def close_stream(self):
        stream, self.stream = self.stream, None
        self.numbers = {}
        if stream is not None:
            stream.close()

    def take(self, numbers):                    # (on the stream's thread)
        first = not self.numbers
        self.numbers = numbers
        if first:
            self.news.set()

    def ended(self, _error):
        self.stream = None

    def vms(self):
        try:
            if self.machines is None:
                self.machines = self.manager()
            return self.machines.list(start_service=False)
        except Exception:                       # noqa: BLE001
            return None

    def look(self):
        rows = self.containers()
        return picture(rows, self.vms(), self.numbers, self.host)

    def run(self, out, times=None):
        """Lines to OUT until nobody reads them (BrokenPipeError ends it)."""
        while times is None or times > 0:
            self.news.clear()
            out.write(json.dumps(self.look()) + "\n")
            out.flush()
            times = None if times is None else times - 1
            self.news.wait(interval())
