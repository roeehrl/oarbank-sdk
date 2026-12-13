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
import subprocess
import tempfile
import threading
import time
from pathlib import Path

ENV_NAME = r"^[A-Za-z_][A-Za-z0-9_]*$"
SESSION_ENV = ("HOME", "USER", "LOGNAME", "TMPDIR", "PATH", "LANG")
DEFAULT_PATH = "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin"
TAIL = 4096
MAX_STDIN = 1 << 20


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


class RefBroker:
    def __init__(self, work, data, pool: str = "conformance"):
        self.work, self.data = Path(os.path.realpath(work)), Path(os.path.realpath(data))
        self.pool = pool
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
        shutil.rmtree(self.dir, ignore_errors=True)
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
                                       "network": "none", "account": os.environ.get("USER", "")}})
            elif req.get("op") == "host_session.run":
                send(self.run(req, send if req.get("stream") is True else None))
            else:
                send(_refuse("bad_request", f"unknown op {req.get('op')!r}"))
        except OSError:
            pass
        finally:
            c.close()

    def plan(self, req: dict):
        """Validate a request as the agent does: (argv, cwd, env, timeout, stdin, shares) or a refusal."""
        import re
        argv = req.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and "\0" not in a for a in argv):
            return _refuse("bad_request", "argv must be a non-empty list of strings")
        cwd_rel = req.get("cwd", ".")
        if not isinstance(cwd_rel, str) or (cwd_rel != "." and not _portable(cwd_rel)):
            return _refuse("bad_cwd", "cwd must be a PortablePath inside the work directory")
        cwd = _inside(self.work, cwd_rel)
        if cwd is None or not cwd.is_dir():
            return _refuse("bad_cwd", f"cwd {cwd_rel!r} is not a directory inside the work directory")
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

    def run(self, req: dict, stream=None) -> dict:
        p = self.plan(req)
        if isinstance(p, dict):
            return p
        argv, cwd, env, timeout, stdin, shares = p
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
            paths = {s: out_dir / f"hs-{n}.{s}" for s in ("stdout", "stderr")}
            files = {s: open(p, "xb") for s, p in paths.items()}
            t0 = time.monotonic()
            try:
                proc = subprocess.Popen(argv, cwd=cwd, env=full, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, start_new_session=True)
            except OSError as e:
                for f in files.values():
                    f.close()
                return {"ok": True, "exit_code": 127, "signal": None, "timed_out": False, "pid": None, "account": user,
                        "duration_s": 0.0, "stdout_path": f"broker/hs-{n}.stdout", "stderr_path": f"broker/hs-{n}.stderr",
                        "stdout_tail": "", "stderr_tail": f"{argv[0]}: {e}", "shared": dict(self.shared)}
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
            return {"ok": True, "exit_code": None if timed_out or rc < 0 else rc, "signal": -rc if rc < 0 and not timed_out else None,
                    "timed_out": timed_out, "pid": proc.pid, "account": user,
                    "duration_s": round(time.monotonic() - t0, 3), "stdout_path": f"broker/hs-{n}.stdout",
                    "stderr_path": f"broker/hs-{n}.stderr", "stdout_tail": tail("stdout"), "stderr_tail": tail("stderr"),
                    "shared": dict(self.shared)}
