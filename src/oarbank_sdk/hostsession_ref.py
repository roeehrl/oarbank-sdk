"""The conformance kit's host-session broker (spec/sandbox.md, "Host sessions"): what a node's agent answers to
`status` and `host_session.run`, played on the developer's machine so a module's host-session stages run end to end
before it ships.

An agent runs each command as a pooled local account, in that account's launchd user domain, through its root helper.
The kit cannot switch accounts, so it runs the command as the developer, outside the sandbox, with everything else as a
node does it: a fresh home of its own (removed with the broker), exactly the environment the request names plus the
session's `HOME`, `USER`, `LOGNAME`, `TMPDIR`, `PATH` and `LANG`, `cwd` inside the work directory, `share`d `data:`
paths inside the data directory, the output in `broker/hs-<n>.stdout|.stderr`, a timeout that kills the command's
process group, `stream` events, and every process group a command started killed when the broker closes. It never
signals anything but the process groups of the commands it started.

macOS guests (spec/sandbox.md, "macOS guests") are played too, on any machine with unix sockets and with no virtual
machine: a run with `guest` gets another home, `$OARBANK_WORK` (a read-only copy of the work directory without
`.grants/`, taken as the command starts), `$OARBANK_SCRATCH` (kept for the attempt) and `$OARBANK_OUT` (empty for each
command, its files then copied to `guest-out/`), and every refusal a node gives for the request. What it cannot show is
macOS itself: the command runs on the developer's system, in the developer's own login session.

    ref = RefBroker(workdir, datadir).start()
    env["OARBANK_BROKER"] = ref.endpoint
    ...
    ref.close()
"""
import json
import os
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ENV_NAME = r"^[A-Za-z_][A-Za-z0-9_]*$"
SESSION_ENV = ("HOME", "USER", "LOGNAME", "TMPDIR", "PATH", "LANG")
GUEST_ENV = ("OARBANK_WORK", "OARBANK_SCRATCH", "OARBANK_OUT")
DEFAULT_PATH = "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin"
TAIL = 4096
MAX_STDIN = 1 << 20


def image_facts(name: str) -> dict:
    """What the kit says of a guest image it plays: the developer's system stands in for it."""
    import platform
    return {"image": name, "build": "conformance", "macos": platform.mac_ver()[0], "xcode": ""}


def _refuse(code: str, detail: str) -> dict:
    return {"ok": False, "error": code, "detail": detail}


def _portable(rel: str) -> bool:
    from . import portable
    return portable.is_portable_path(rel, allow_dotfiles=True)


def _inside(base: Path, rel: str) -> Path | None:
    """`base/rel` with its existing part resolved, or None when it leads out of `base`."""
    full = base if rel == "." else base.joinpath(*rel.split("/"))
    probe = full
    while not probe.exists() and probe != base:
        probe = probe.parent
    real = Path(os.path.realpath(probe)) / full.relative_to(probe)
    return real if real == base or base in real.parents else None


def _writable(top: Path, on: bool):
    """Give (or take) the owner's write permission on everything under `top`, links aside."""
    for base, dirs, files in os.walk(top):
        for p in [base, *(os.path.join(base, f) for f in [*files, *dirs])]:
            mode = os.lstat(p).st_mode
            if stat.S_ISREG(mode) or stat.S_ISDIR(mode):
                os.chmod(p, mode | stat.S_IWUSR if on else mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def _remove(top: Path):
    if top.is_dir():
        _writable(top, True)
    shutil.rmtree(top, ignore_errors=True)


class RefBroker:
    """`guests` and `guest_only` are the module's request, `guest_slot` whether the job's stage reserves `macos_guest`."""

    def __init__(self, work, data, pool: str = "conformance", guests=(), guest_only: bool = False,
                 guest_slot: bool = False):
        self.work, self.data = Path(os.path.realpath(work)), Path(os.path.realpath(data))
        self.pool = pool
        self.guests, self.guest_only, self.guest_slot = list(guests), guest_only, guest_slot
        self.running: str | None = None                  # the image of the attempt's guest, once a command started it
        self.dir = Path(tempfile.mkdtemp(prefix="conform-hs-"))
        self.home = self.dir / "home"
        self.home.mkdir(mode=0o700)
        (self.home / "tmp").mkdir(mode=0o700)
        self.sock = self.dir / "b.sock"
        self.sock_dir = None
        if len(str(self.sock)) > 100:                    # a unix socket's path holds 104 bytes on macOS
            self.sock_dir = Path(tempfile.mkdtemp(prefix="obhs-", dir="/tmp"))
            self.sock = self.sock_dir / "b.sock"
        self.groups: set[int] = set()
        self.runs = 0
        self.shared: dict[str, str] = {}
        self.gate = threading.Lock()
        self.closed = False
        self.srv: socket.socket | None = None

    @classmethod
    def for_stage(cls, man, stage: str | None, work, data) -> "RefBroker":
        """The broker a job of `stage` (None: the default stage) of the manifest `man` gets."""
        st, hs = man.stage(stage or man.default_stage() or ""), man.sandbox.host_session
        return cls(work, data, pool=hs.pool, guests=hs.guests, guest_only=hs.guest_only,
                   guest_slot=bool(st and "macos_guest" in st.requires.pools))

    @property
    def endpoint(self) -> str:
        return f"unix:{self.sock}"

    def start(self) -> "RefBroker":
        try:
            self.srv = socket.socket(socket.AF_UNIX)
            self.srv.bind(str(self.sock))
            os.chmod(self.sock, 0o600)
            self.srv.listen(8)
        except OSError:
            self.close()
            raise
        threading.Thread(target=self._accept, daemon=True).start()
        return self

    def close(self):
        self.closed = True
        if self.srv:
            self.srv.close()
        for g in list(self.groups):                      # what the session left running ends with it
            try:
                os.killpg(g, signal.SIGKILL)
            except OSError:
                pass
        self.groups.clear()
        _remove(self.dir)
        if self.sock_dir:
            shutil.rmtree(self.sock_dir, ignore_errors=True)

    # -- serving

    def _accept(self):
        while not self.closed:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c: socket.socket):
        try:
            f = c.makefile("rb")
            line = f.readline(MAX_STDIN * 2)
            try:
                req = json.loads(line or b"{}")
            except ValueError:
                req = None
            send = lambda o: c.sendall(json.dumps(o).encode() + b"\n")
            if not isinstance(req, dict):
                send(_refuse("bad_request", "one JSON object per line"))
            elif req.get("op") == "status":
                send({"ok": True, "running": False, "images": [], "gpus": "none",
                      "host_session": {"available": True, "pool": self.pool, "accounts": 1, "free": 0,
                                       "network": "none", "account": os.environ.get("USER", ""),
                                       "guests": [image_facts(g) for g in self.guests if self.guest_slot],
                                       "guest_only": self.guest_only}})
            elif req.get("op") == "host_session.run":
                send(self.run(req, send if req.get("stream") is True else None))
            else:
                send(_refuse("bad_request", f"unknown op {req.get('op')!r}"))
        except OSError:
            pass
        finally:
            c.close()

    def guest_refusal(self, req: dict) -> dict | None:
        """Why the request's `guest`, or its absence, is refused."""
        g = req.get("guest")
        if g is None:
            return _refuse("guest_required", "the module is approved for guests only (guest_only): name a guest") \
                if self.guest_only else None
        if not isinstance(g, str):
            return _refuse("bad_request", "guest must be an image name")
        if g not in self.guests:
            return _refuse("guest_not_granted", f"image {g!r} is not in [sandbox].host_session.guests {self.guests}")
        if not self.guest_slot:
            return _refuse("guest_not_granted", "the job's stage reserves no macos_guest")
        if self.running not in (None, g):
            return _refuse("guest_unavailable", f"this attempt's guest runs image {self.running!r}; an attempt has one guest")
        if req.get("share"):
            return _refuse("bad_share", "a guest sees the work directory only: share is for commands on the account")
        return None

    def plan(self, req: dict):
        """Validate a request as the agent does: (argv, cwd, env, timeout, stdin, shares) or a refusal. `cwd` is None for
        a command that starts in the guest's scratch directory."""
        import re
        argv = req.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and "\0" not in a for a in argv):
            return _refuse("bad_request", "argv must be a non-empty list of strings")
        refused = self.guest_refusal(req)
        if refused:
            return refused
        cwd_rel = "." if req.get("cwd") is None else req["cwd"]
        if not isinstance(cwd_rel, str) or (cwd_rel != "." and not _portable(cwd_rel)):
            return _refuse("bad_cwd", "cwd must be a PortablePath inside the work directory")
        cwd = _inside(self.work, cwd_rel)
        if cwd is None or not cwd.is_dir():
            return _refuse("bad_cwd", f"cwd {cwd_rel!r} is not a directory inside the work directory")
        if req.get("guest") is not None:
            if cwd_rel.split("/")[0] == ".grants":
                return _refuse("bad_cwd", "a guest does not see .grants")
            cwd = None if req.get("cwd") is None else cwd.relative_to(self.work)
        env = req.get("env") or {}
        if not isinstance(env, dict) or not all(isinstance(k, str) and re.match(ENV_NAME, k) and isinstance(v, str)
                                                and "\0" not in v for k, v in env.items()):
            return _refuse("bad_request", "env must be an object of strings with names like PATH or my_var")
        t = req.get("timeout_s", 3600)
        if isinstance(t, bool) or not isinstance(t, (int, float)) or t <= 0:
            return _refuse("bad_request", "timeout_s must be a positive number")
        stdin = req.get("stdin")
        if stdin is not None and (not isinstance(stdin, str) or len(stdin.encode()) > MAX_STDIN):
            return _refuse("bad_request", "stdin must be a string of at most 1 MiB")
        shares = {}
        for s in req.get("share") or []:
            rel = s[len("data:"):] if isinstance(s, str) and s.startswith("data:") else None
            if rel is None or not _portable(rel):
                return _refuse("bad_share", f"share entries are data:<PortablePath>, got {s!r}")
            p = _inside(self.data, rel)
            if p is None:
                return _refuse("bad_share", f"share {s!r} resolves outside the data directory")
            p.mkdir(parents=True, exist_ok=True)
            shares[s] = str(p)
        return argv, cwd, env, float(t), stdin, shares

    def guest_enter(self, cwd: Path | None) -> tuple[Path, dict]:
        """Lay out the played guest for one command: (its directory, the session's environment)."""
        top = self.dir / "guest"
        work, scratch, out, home = (top / n for n in ("work", "scratch", "out", "home"))
        for d in (scratch, home / "tmp"):
            d.mkdir(parents=True, exist_ok=True)
        _remove(out)
        out.mkdir()
        _remove(work)
        work.mkdir()
        entries = [str(p) for p in self.work.iterdir() if p.name != ".grants"]
        if entries:                                      # clones where the file system can
            how = ["-Rc"] if sys.platform == "darwin" else ["-R", "--reflink=auto"]
            subprocess.run(["/bin/cp", *how, *entries, str(work)], capture_output=True)
        _writable(work, False)
        env = {"HOME": str(home), "TMPDIR": str(home / "tmp") + "/", "OARBANK_WORK": str(work),
               "OARBANK_SCRATCH": str(scratch), "OARBANK_OUT": str(out)}
        return scratch if cwd is None else work / cwd, env

    def guest_leave(self) -> tuple[list[str], list[str]]:
        """Copy the command's `$OARBANK_OUT` to `guest-out/`: (paths copied, relative to the work directory; refused)."""
        src, dst = self.dir / "guest" / "out", self.work / "guest-out"
        copied, refused = [], []
        for base, dirs, files in os.walk(src):
            for name in sorted([*files, *dirs]):
                p = Path(base) / name
                rel = p.relative_to(src)
                mode = os.lstat(p).st_mode
                if stat.S_ISDIR(mode):
                    continue
                target = dst / rel
                # never through a link the job left in guest-out; a link (or file) at the name itself is replaced
                if not stat.S_ISREG(mode) or os.path.realpath(target.parent) != str(target.parent) \
                        or (target.is_dir() and not target.is_symlink()):
                    refused.append(rel.as_posix())
                    continue
                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.unlink(missing_ok=True)
                    shutil.copyfile(p, target)
                except OSError:                          # a file where a directory goes
                    refused.append(rel.as_posix())
                    continue
                os.chmod(target, 0o755 if mode & 0o100 else 0o644)
                copied.append(f"guest-out/{rel.as_posix()}")
        return sorted(copied), sorted(refused)

    def run(self, req: dict, stream=None) -> dict:
        p = self.plan(req)
        if isinstance(p, dict):
            return p
        argv, cwd, env, timeout, stdin, shares = p
        guest = req.get("guest")
        with self.gate:
            if self.closed:
                return _refuse("cancelled", "the attempt has ended")
            self.shared.update(shares)
            self.runs += 1
            n = self.runs
            out_dir = self.work / "broker"
            out_dir.mkdir(exist_ok=True)
            user = os.environ.get("USER") or "conformance"
            full = {**env, "HOME": str(self.home), "USER": user, "LOGNAME": user, "TMPDIR": str(self.home / "tmp") + "/",
                    "PATH": env.get("PATH", DEFAULT_PATH), "LANG": env.get("LANG", "en_US.UTF-8")}
            if guest:
                self.running = guest
                cwd, session = self.guest_enter(cwd)
                full.update(session)

            def ended(answer: dict) -> dict:
                if guest:
                    copied, refused = self.guest_leave()
                    answer.update(guest=image_facts(guest), out=copied, out_refused=refused)
                return answer
            paths = {s: out_dir / f"hs-{n}.{s}" for s in ("stdout", "stderr")}
            files = {s: open(p, "xb") for s, p in paths.items()}
            t0 = time.monotonic()
            try:
                proc = subprocess.Popen(argv, cwd=cwd, env=full, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, start_new_session=True)
            except OSError as e:
                for f in files.values():
                    f.close()
                return ended({
                    "ok": True, "exit_code": 127, "signal": None, "timed_out": False, "pid": None, "account": user,
                    "duration_s": 0.0, "stdout_path": f"broker/hs-{n}.stdout", "stderr_path": f"broker/hs-{n}.stderr",
                    "stdout_tail": "", "stderr_tail": f"{argv[0]}: {e}", "shared": dict(self.shared)})
            self.groups.add(proc.pid)
            if stream:
                stream({"event": "started", "pid": proc.pid, "account": user})
            lock = threading.Lock()

            def pump(name, pipe):
                for chunk in iter(lambda: pipe.read1(65536), b""):
                    try:
                        files[name].write(chunk)
                        files[name].flush()
                    except ValueError:                   # the run ended; a process it left behind still writes
                        return
                    if stream:
                        with lock:
                            try:
                                stream({"event": "output", "stream": name, "text": chunk.decode(errors="replace")})
                            except OSError:
                                pass
            pumps = [threading.Thread(target=pump, args=(s, getattr(proc, s)), daemon=True) for s in ("stdout", "stderr")]
            for t in pumps:
                t.start()
            try:
                if stdin:
                    proc.stdin.write(stdin.encode())
                proc.stdin.close()
            except OSError:
                pass
            timed_out = False
            try:
                proc.wait(timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                proc.wait()
            for t in pumps:                              # a background process may hold the pipe: no EOF to wait for
                t.join(0.5)
            for f in files.values():
                f.close()
            rc = proc.returncode
            tail = lambda s: paths[s].read_bytes()[-TAIL:].decode(errors="replace")
            return ended({
                "ok": True, "exit_code": None if timed_out or rc < 0 else rc, "signal": -rc if rc < 0 and not timed_out else None,
                "timed_out": timed_out, "pid": proc.pid, "account": user,
                "duration_s": round(time.monotonic() - t0, 3), "stdout_path": f"broker/hs-{n}.stdout",
                "stderr_path": f"broker/hs-{n}.stderr", "stdout_tail": tail("stdout"), "stderr_tail": tail("stderr"),
                "shared": dict(self.shared)})
