"""The agent's container broker, from inside a sandboxed runner (spec/sandbox.md, "Containers").

A runner cannot reach Docker itself (the sandbox denies all local IPC but this job's broker endpoint). It asks the
agent instead, which checks the request against the module's approved images and runs the container on the agent's
own container runtime (a VM that mounts only oarbank's job and module-data directories):

    from oarbank_sdk import broker
    r = broker.run("docker.io/org/tool:1.2@sha256:...", ["tool", "--in", "/w/frame.exr"],
                   mounts=[broker.Mount("inputs", "/w", ro=True), broker.Mount("out", "/out")], platform="linux/amd64")
    if r.exit_code != 0: ...

Mount sources are paths relative to the job's work directory, or `data:<path>` for the module's data directory.
The container gets no network unless the module was approved for open container networking (`[sandbox.net] open =
["containers"]`, core 2.12; `net.mode` covers the module's own processes only) and asks for it, and no GPU unless the job's
stage reserves the agent's `gpu` pool and asks for `gpus="all"` (CDI on Linux, GPU-PV through WSL containers on
Windows; macOS runtimes cannot pass one through).
Images are digest-pinned: one of the module's `containers`, or an image of one of its `container_sets` that the job
listed (jobs.enqueue `images`), whose cosign signature the agent verifies before pulling.

The same endpoint runs commands in a **host session** (spec/sandbox.md, "Host sessions"; core 2.12) for a job whose
stage reserves the `host_session` pool: as a pooled local account on the node, outside the sandbox, in that account's
own launchd user domain, sharing the work directory and the `data:` paths the runner names:

    r = broker.host_session_run(["xcrun", "simctl", "list"], cwd="src", env={"CI": "true"},
                                share=["data:mirrors"], timeout_s=600)
    if r.timed_out or r.exit_code != 0: ...

A stage that also reserves the `macos_guest` pool (core 2.14) may run a command in a fresh macOS virtual machine with a
graphical session, from an image of `[sandbox].host_session.guests` (spec/sandbox.md, "macOS guests"):

    r = broker.host_session_run(["sh", "-c", 'xcodebuild test-without-building -xctestrun "$OARBANK_WORK/build/App.xctestrun" '
                                             '-destination platform=macOS -resultBundlePath "$OARBANK_OUT/App.xcresult"'],
                                guest="xcode")
    r.guest                      # {"image": "xcode", "build": ..., "macos": ..., "xcode": ...}
    r.out                        # files copied to guest-out/ in the work directory
"""
import json
import os
import socket
import time
from dataclasses import dataclass, field

ENV = "OARBANK_BROKER"            # an endpoint URI: unix:/abs/path or npipe://./pipe/<name>


class BrokerError(RuntimeError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


@dataclass
class Mount:
    src: str                  # relative to the work dir, or "data:<relative path>"
    dst: str                  # absolute path inside the container
    ro: bool = False


@dataclass
class Result:
    exit_code: int
    stdout_tail: str = ""
    stderr_tail: str = ""
    stdout_path: str = ""     # relative to the work dir: the full output the agent captured
    stderr_path: str = ""
    duration_s: float = 0.0
    extra: dict = field(default_factory=dict)


def available() -> bool:
    return bool(os.environ.get(ENV))


def _connect(uri: str, timeout: float):
    """A byte stream to the broker endpoint (spec/sandbox.md, "Containers")."""
    if uri.startswith("unix:"):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(uri[len("unix:"):])
        return s
    if uri.startswith("npipe:"):
        return _Pipe(_open_pipe("\\\\.\\pipe\\" + uri.rsplit("/", 1)[-1], timeout))
    raise BrokerError("bad_endpoint", f"unknown broker endpoint {uri!r}")


def _open_pipe(name: str, timeout: float):
    """Open a named pipe for reading and writing, waiting while every instance is busy (the agent makes the next instance
    as soon as one is taken, so a wait is short)."""
    import _winapi
    import msvcrt
    deadline = time.monotonic() + timeout
    while True:
        try:
            h = _winapi.CreateFile(name, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, _winapi.NULL, _winapi.OPEN_EXISTING, 0,
                                   _winapi.NULL)
            return open(msvcrt.open_osfhandle(h, 0), "r+b", buffering=0)
        except OSError as e:
            if e.winerror != _winapi.ERROR_PIPE_BUSY or time.monotonic() > deadline:
                raise
            try:
                _winapi.WaitNamedPipe(name, 1000)
            except OSError:
                pass


class _Pipe:
    """A Windows named pipe opened as a file, with the two socket methods _call uses."""

    def __init__(self, f):
        self.f = f

    def sendall(self, b):
        self.f.write(b)

    def recv(self, n):
        return self.f.read(n)

    def close(self):
        self.f.close()


def _call(req: dict, timeout: float, on_event=None) -> dict:
    """One request, one answer line. With `on_event`, lines carrying an `event` (host_session.run's `stream`) are handed
    to it before the answer arrives."""
    uri = os.environ.get(ENV)
    if not uri:
        raise BrokerError("no_broker", "this job has no broker (declare [sandbox].containers and a `containers` pool, or "
                                       "[sandbox].host_session and a `host_session` pool)")
    s = _connect(uri, timeout)
    resp = None
    try:
        s.sendall(json.dumps(req).encode() + b"\n")
        buf = b""
        while resp is None:
            while b"\n" not in buf:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
            if b"\n" not in buf:
                resp = json.loads(buf or b"{}")
                break
            line, buf = buf.split(b"\n", 1)
            msg = json.loads(line or b"{}")
            if "event" in msg and "ok" not in msg:
                if on_event:
                    on_event(msg)
                continue
            resp = msg
    finally:
        s.close()
    if not resp.get("ok"):
        raise BrokerError(resp.get("error") or "broker_error", resp.get("detail") or "no answer")
    return resp


def run(image: str, args: list[str], mounts: list[Mount] | None = None, platform: str = "linux/arm64",
        entrypoint: str | None = None, env: dict | None = None, workdir: str | None = None, network: bool = False,
        timeout_s: float = 3600, cpus: float | None = None, mem_gb: float | None = None, gpus: str = "none") -> Result:
    """Run one container to completion through the agent (`docker run --rm`, validated). Raises BrokerError when
    the agent refuses the request; a container that runs and fails returns its exit code. `gpus`: "none" or "all"."""
    req = {"op": "container.run", "image": image, "args": list(args), "platform": platform, "entrypoint": entrypoint,
           "mounts": [{"src": m.src, "dst": m.dst, "ro": m.ro} for m in (mounts or [])], "env": dict(env or {}),
           "workdir": workdir, "network": network, "timeout_s": timeout_s, "cpus": cpus, "mem_gb": mem_gb,
           "gpus": gpus}
    r = _call(req, timeout_s + 120)
    known = {"exit_code", "stdout_tail", "stderr_tail", "stdout_path", "stderr_path", "duration_s"}
    return Result(**{k: r[k] for k in known if k in r}, extra={k: v for k, v in r.items() if k not in known | {"ok"}})


def pull(image: str, platform: str = "linux/arm64", timeout_s: float = 1800) -> dict:
    """Make sure an approved image is present on the agent's runtime (the agent pulls it once)."""
    return _call({"op": "container.pull", "image": image, "platform": platform}, timeout_s + 60)


def status(timeout_s: float = 30) -> dict:
    """The runtime's state: {running, images[], gpus}; `gpus` is "all" where this node's runtime passes GPUs through to
    containers, else "none". With a host session (core 2.12) also `host_session: {available, pool, accounts, free,
    network, account?, reason?}`, and in it from core 2.14 `guests: [{image, build, macos, xcode}]` and `guest_only`."""
    return _call({"op": "status"}, timeout_s)


@dataclass
class SessionResult:
    """A host-session command's end: `exit_code` (None when it was killed by a signal or ran out of time),
    `timed_out`, the output's tails and paths (relative to the work directory) and the absolute paths of the `share`d
    data paths. A command that ran in a macOS guest also has `guest` ({image, build, macos, xcode}: what it ran on),
    `out` (the files of $OARBANK_OUT copied to `guest-out/`, relative to the work directory) and `out_refused` (what was
    not copied: links, special files and names that lead out)."""
    exit_code: int | None
    timed_out: bool = False
    signal: int | None = None
    pid: int | None = None
    account: str = ""
    stdout_tail: str = ""
    stderr_tail: str = ""
    stdout_path: str = ""
    stderr_path: str = ""
    duration_s: float = 0.0
    shared: dict = field(default_factory=dict)
    guest: dict | None = None
    out: list = field(default_factory=list)
    out_refused: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)


def host_session_run(argv: list[str], cwd: str | None = None, env: dict | None = None, timeout_s: float = 3600,
                     stdin: str | None = None, share: list[str] | None = None, on_output=None,
                     guest: str | None = None) -> SessionResult:
    """Run one command in this job's host session (spec/sandbox.md, "Host sessions"): as the node's pooled account,
    outside the sandbox. `cwd` is a path inside the work directory (default: the work directory itself); `env` is the whole environment the command gets
    besides the session's own HOME, USER, LOGNAME, TMPDIR, PATH and LANG (nothing of the runner's is passed on);
    `share` lists `data:<path>` directories of the module's data directory the session may read and write from now on
    (caches kept across jobs). `on_output(stream, text)` receives the output as it arrives. A command that runs out of
    time returns `timed_out=True`; BrokerError is a refusal (`host_session_not_granted`, `host_session_unsupported`,
    `host_session_unavailable`, `bad_request`, `bad_cwd`, `bad_share`, `cancelled`).

    `guest` runs the command in the attempt's macOS guest instead (spec/sandbox.md, "macOS guests"; core 2.14): an image
    name from `[sandbox].host_session.guests`. The first such command starts the guest, which stays for the attempt.
    There $OARBANK_WORK is a copy of the work directory, made the same as the host's before each command: a command may
    write in it, and nothing comes back from there. The command starts in $OARBANK_SCRATCH, a directory that lasts for the
    attempt, or with `cwd` in that directory of $OARBANK_WORK; files it leaves in $OARBANK_OUT are copied to
    `guest-out/` in the work directory. `share` is refused with a guest. More refusals: `guest_not_granted`,
    `guest_required` (`guest_only`, and no `guest` given), `guest_image_missing` and `guest_unavailable`. An attempt has
    one guest, of one image, and a guest that ended is not started again; a command *without* `guest` that runs out of
    time ends it too."""
    req = {"op": "host_session.run", "argv": [str(a) for a in argv], "env": dict(env or {}), "timeout_s": timeout_s}
    if cwd is not None:
        req["cwd"] = cwd
    if guest is not None:
        req["guest"] = guest
    if stdin is not None:
        req["stdin"] = stdin
    if share:
        req["share"] = list(share)
    if on_output:
        req["stream"] = True
    ev = (lambda m: on_output(m.get("stream", "stdout"), m.get("text", "")) if m.get("event") == "output" else None) \
        if on_output else None
    r = _call(req, timeout_s + 120, on_event=ev)
    known = {f for f in SessionResult.__dataclass_fields__ if f != "extra"}
    return SessionResult(**{k: r[k] for k in known if k in r}, extra={k: v for k, v in r.items() if k not in known | {"ok"}})
