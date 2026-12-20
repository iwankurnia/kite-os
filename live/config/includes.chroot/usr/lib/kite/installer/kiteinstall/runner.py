"""Runs the planned steps and tells the installer app how it goes, one
line each on stdout (flushed):

  STEP <id> <words>     a step begins
  PROGRESS <0.000-1.000>
  LOG <text>            a command, a note, a line a tool printed
  DONE                  at the end, exit status 0
  FAILED <id> <message> at the end, exit status 1

Everything also goes to the log file (/var/log/kite-installer.log), which
is copied into the new system before it is unmounted. The passphrase is
handed to a command's stdin and nowhere else; should a tool ever print
it, it is blanked out of every line."""
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import time

from .actions import ActionError, Run, Unmount

STD_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
PERCENT = re.compile(r"^\s*(\d{1,3})(?:\s*%)?\s*$|(\d{1,3})%")


class StepFailed(Exception):
    def __init__(self, ident, message):
        super().__init__(message)
        self.id = ident


class Stopped(Exception):
    pass


class Runner:
    def __init__(self, steps, ctx, summary=None, out=None, log_path=None, dry_run=False, passphrase=None,
                 dev_root="", sys_root="", extra_path="", path_only=False):
        self.steps = steps
        self.ctx = ctx
        self.target = ctx.target
        self.summary = summary or {}
        self.out = out or sys.stdout
        self.dry_run = dry_run
        self._secret = passphrase
        self.dev_root = dev_root.rstrip("/")
        self.sys_root = sys_root.rstrip("/")
        self.env = dict(os.environ, LANG="C.UTF-8", LC_ALL="C.UTF-8", DEBIAN_FRONTEND="noninteractive",
                        PATH=extra_path if path_only else (extra_path + ":" if extra_path else "") + STD_PATH)
        self.log_path = log_path
        self.logf = None
        if log_path:
            os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
            fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            self.logf = os.fdopen(fd, "a", encoding="utf-8")
        self.total = sum(s.weight for s in steps) or 1
        self.done_weight = 0
        self.last_progress = None

    # ---------------------------------------------------------- output --
    def _clean(self, text):
        text = text.replace("\r", "").replace("\x00", "")
        if self._secret and len(self._secret) >= 3:
            text = text.replace(self._secret, "(passphrase)")
        return text

    def emit(self, line, log_only=False):
        line = self._clean(line)
        if not log_only:
            self.out.write(line + "\n")
            self.out.flush()
        if self.logf:
            self.logf.write("%s %s\n" % (time.strftime("%H:%M:%S"), line))
            self.logf.flush()

    def log(self, text, full=None):
        """A LOG line per line of TEXT; FULL (more lines) goes to the log file only."""
        lines = (text or "").splitlines() or [""]
        for line in lines:
            self.emit("LOG " + line)
        for line in (full or "").splitlines()[len(lines):]:
            self.emit("LOG " + line, log_only=True)

    def progress(self, step, fraction):
        value = (self.done_weight + step.weight * max(0.0, min(1.0, fraction))) / self.total
        text = "%.3f" % min(1.0, value)
        if text != self.last_progress:
            self.last_progress = text
            self.emit("PROGRESS " + text)

    # ------------------------------------------------- for the actions --
    def secret(self):
        if self._secret is None:
            raise ActionError("no passphrase was given")
        return self._secret.encode("utf-8")

    def in_target(self, path):
        return self.ctx.t(path)

    def dev_path(self, path):
        return self.dev_root + path

    def sys_path(self, path):
        return self.sys_root + path

    def check_inside(self, path):
        root = os.path.realpath(self.target)
        real = os.path.realpath(os.path.dirname(path))
        if real != root and not real.startswith(root.rstrip("/") + "/"):
            raise ActionError("%s is outside the new system" % path)

    def run_process(self, argv, data, timeout, progress=None, on_percent=None):
        """Run ARGV, its output as LOG lines; returns the exit status."""
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.env,
                                    start_new_session=True)
        except OSError as e:
            self.log("%s could not start: %s" % (argv[0], e.strerror or e))
            return 127
        if data is not None:
            try:
                proc.stdin.write(data)
            except BrokenPipeError:
                pass
            finally:
                proc.stdin.close()
        end = time.monotonic() + (timeout or 3600)
        buf = b""
        fd = proc.stdout.fileno()
        try:
            while True:
                left = end - time.monotonic()
                if left <= 0:
                    self.log("%s took longer than %d s: stopped" % (argv[0], timeout))
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                    return 124
                ready, _, _ = select.select([fd], [], [], min(left, 1.0))
                if not ready:
                    continue
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                buf += chunk
                parts = re.split(rb"[\r\n]", buf)
                buf = parts.pop()
                for raw in parts:
                    self._output(raw.decode("utf-8", "replace"), progress, on_percent)
            if buf:
                self._output(buf.decode("utf-8", "replace"), progress, on_percent)
            return proc.wait()
        except BaseException:
            # Stopped (SIGTERM) while it ran: it does not go on by itself.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            proc.wait()
            raise
        finally:
            proc.stdout.close()

    def _output(self, line, progress, on_percent):
        if not line.strip():
            return
        if progress == "percent":
            m = PERCENT.search(line)
            if m:
                value = int(m.group(1) or m.group(2))
                if 0 <= value <= 100 and on_percent:
                    on_percent(value / 100.0)
                return
        self.log(line)

    def copy_log(self, dest):
        if not self.logf:
            return
        self.logf.flush()
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(self.log_path, dest)
        os.chmod(dest, 0o600)

    # ------------------------------------------------------------- run --
    def execute(self):
        """True when every step went through."""
        def stop(_sig, _frame):
            raise Stopped()
        old = signal.signal(signal.SIGTERM, stop)
        current = "plan"
        try:
            self.emit("LOG KiteOS installer back end%s: %s" % (
                " (dry run: nothing is changed)" if self.dry_run else "",
                ", ".join("%s=%s" % kv for kv in self.summary.items() if kv[1] not in (None, [], ""))))
            if not self.dry_run and os.path.ismount(self.target):
                self.log("%s is still mounted from an earlier try: unmounting it" % self.target)
                Unmount(self.target).run(self)
            for step in self.steps:
                current = step.id
                self.emit("STEP %s %s" % (step.id, step.words))
                weights = [20 if getattr(a, "progress", None) else 1 for a in step.actions]
                total, done = sum(weights) or 1, 0
                for action, w in zip(step.actions, weights):
                    full = action.describe(self)
                    self.log(full if self.dry_run else full.splitlines()[0], full=full)
                    if not self.dry_run:
                        self._do(step, action, lambda f, d=done, w=w: self.progress(step, (d + w * f) / total))
                    done += w
                    self.progress(step, done / total)
                self.done_weight += step.weight
            self.emit("PROGRESS 1.000")
            self.emit("DONE")
            return True
        except (StepFailed, Stopped, ActionError, OSError) as e:
            if isinstance(e, Stopped):
                message = "The installer was stopped."
            else:
                message = str(e)
            ident = getattr(e, "id", current)
            if not self.dry_run:
                self._teardown()
            if self.log_path:
                message += " (the log: %s)" % self.log_path
            self.emit("FAILED %s %s" % (ident, message.replace("\n", " ")))
            return False
        finally:
            signal.signal(signal.SIGTERM, old)
            if self.logf:
                self.logf.close()
                self.logf = None

    def _do(self, step, action, on_percent):
        try:
            if isinstance(action, Run) and action.progress:
                self._run_with_progress(action, on_percent)
            else:
                action.run(self)
        except (ActionError, OSError) as e:
            text = getattr(e, "strerror", None) or str(e)
            if action.ignore:
                self.log("note: that did not work (%s); the install goes on" % text)
                return
            raise StepFailed(step.id, "%s: %s" % (step.words, text))

    def _run_with_progress(self, action, on_percent):
        rc = self.run_process(action.full_argv(self), None, action.timeout, action.progress, on_percent)
        if rc not in action.ok:
            raise ActionError("%s stopped with status %s" % (action.argv[0], rc))

    def _teardown(self):
        """After a failure: leave nothing mounted or open, so the installer
        can be tried again."""
        self.log("cleaning up after the failure")
        try:
            unsafe = self.ctx.t("/etc/dpkg/dpkg.cfg.d/kite-installer-unsafe-io")
            if os.path.lexists(unsafe):
                os.unlink(unsafe)
        except OSError:
            pass
        if os.path.ismount(self.target):
            try:
                if self.logf:
                    self.copy_log(self.ctx.t("/var/log/kite-installer.log"))
            except OSError:
                pass
            try:
                Unmount(self.target).run(self)
            except ActionError as e:
                self.log(str(e))
        mapper = self.summary.get("mapper")
        if mapper and os.path.exists(self.dev_path("/dev/mapper/" + mapper)):
            self.run_process(["cryptsetup", "close", mapper], None, 120)

