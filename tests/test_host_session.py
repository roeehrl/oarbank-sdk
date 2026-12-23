"""Host sessions (spec/sandbox.md, "Host sessions"; spec/manifest.md, rule 27): the manifest request, its rules and the
broker client's `host_session_run`."""
import copy
import json
import os
import shutil
import socket
import sys
import threading
import time
import tomllib
from pathlib import Path

import pytest
from pydantic import ValidationError

from oarbank_sdk import broker
from oarbank_sdk import manifest as mf

TOY = Path(__file__).parents[1] / "examples" / "toy" / "oarbank-module.toml"


def toy() -> dict:
    return tomllib.loads(TOY.read_text(encoding="utf-8"))


def hosted(network="none", core=">=2.12,<3", allow=None) -> dict:
    d = toy()
    d["requires"]["core"] = core
    d["sandbox"] = {"host_session": {"pool": "macos-ci", "network": network}}
    if allow:
        d["sandbox"]["net"] = {"mode": "egress-allowlist", "allow": allow}
    d["stages"][0]["requires"]["pools"] = {"host_session": 1}
    return d


def bad(d, match):
    with pytest.raises(ValidationError, match=match):
        mf.Manifest.model_validate(d)


def test_a_host_session_is_a_grant_a_stage_reserves_and_needs_core_2_12():
    man = mf.Manifest.model_validate(hosted())
    hs = man.sandbox.host_session
    assert (hs.pool, hs.network) == ("macos-ci", "none") and man.sandbox.requests()
    assert ("sandbox.host_session", (2, 12)) in man.core_keys_used()
    assert ("a stage reserving the host_session pool", (2, 12)) in man.core_keys_used()
    bad(hosted(core=">=2.11,<3"), r"need requires.core >= 2.12")
    # the grants of bootstrap and cleanup runs never carry it
    assert man.sandbox.for_bootstrap().host_session is None and man.sandbox.for_cleanup().host_session is None


def test_the_request_and_the_stage_need_each_other():
    d = hosted()
    del d["sandbox"]
    bad(d, "reserves the host_session pool, but the module requests no")
    d = hosted()
    d["stages"][0]["requires"]["pools"] = {}
    bad(d, "no stage reserves the host_session pool")
    d = hosted()
    d["stages"][0]["requires"]["pools"] = {"host_session": 2}
    bad(d, "exactly one host session")
    d = hosted()
    d["stages"][0]["requires"]["needs_pools"] = ["host_session"]
    bad(d, "never only needed")


def test_pool_names_and_network_modes():
    for name in ("Mac", "1ci", "a" * 33, "ci_x", ""):
        d = hosted()
        d["sandbox"]["host_session"]["pool"] = name
        bad(d, "pool")
    d = hosted()
    d["sandbox"]["host_session"]["network"] = "any"
    bad(d, "network")
    bad(hosted("allowlist"), "egress-allowlist")
    man = mf.Manifest.model_validate(hosted("allowlist", allow=["github.com"]))
    assert man.sandbox.host_session.network == "allowlist"
    assert mf.Manifest.model_validate(hosted("open")).sandbox.host_session.network == "open"


def test_no_service_provides_a_core_pool():
    d = hosted()
    d.setdefault("requires", {})["service_protocol"] = [1]
    d["services"] = [{"name": "s", "exec": ["python", "{bundle}/s.py"], "provides": {"pools": ["host_session"]}}]
    bad(d, "provided by the agent itself")


def _endpoint(lines: list[dict], seen: dict):
    path = f"/tmp/hsb-{os.getpid()}.sock"
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(path)
    srv.listen(1)

    def serve():
        c, _ = srv.accept()
        seen["req"] = json.loads(c.makefile().readline())
        for x in lines:
            c.sendall(json.dumps(x).encode() + b"\n")
        c.close()
    threading.Thread(target=serve, daemon=True).start()
    return "unix:" + path, lambda: (srv.close(), os.unlink(path))


@pytest.mark.skipif(os.name == "nt", reason="the fake endpoint is a unix socket")
def test_host_session_run_streams_and_returns_the_end(monkeypatch):
    seen, got = {}, []
    uri, cleanup = _endpoint([{"event": "started", "pid": 41, "account": "obhs-macos-ci-1"},
                              {"event": "output", "stream": "stdout", "text": "== Devices ==\n"},
                              {"ok": True, "exit_code": 0, "timed_out": False, "pid": 41, "account": "obhs-macos-ci-1",
                               "stdout_path": "broker/hs-1.stdout", "shared": {"data:mirrors": "/d/mirrors"}, "new": 1}], seen)
    monkeypatch.setenv(broker.ENV, uri)
    try:
        r = broker.host_session_run(["xcrun", "simctl", "list"], cwd="src", env={"CI": "true"}, stdin="x",
                                    share=["data:mirrors"], on_output=lambda s, t: got.append((s, t)))
    finally:
        cleanup()
    assert seen["req"] == {"op": "host_session.run", "argv": ["xcrun", "simctl", "list"], "cwd": "src",
                           "env": {"CI": "true"}, "timeout_s": 3600, "stdin": "x", "share": ["data:mirrors"], "stream": True}
    assert got == [("stdout", "== Devices ==\n")]
    assert (r.exit_code, r.timed_out, r.pid, r.account) == (0, False, 41, "obhs-macos-ci-1")
    assert r.shared == {"data:mirrors": "/d/mirrors"} and r.extra == {"new": 1}


@pytest.mark.skipif(os.name == "nt", reason="the fake endpoint is a unix socket")
def test_host_session_refusals_and_timeouts(monkeypatch):
    seen = {}
    uri, cleanup = _endpoint([{"ok": False, "error": "host_session_not_granted", "detail": "no grant"}], seen)
    monkeypatch.setenv(broker.ENV, uri)
    try:
        with pytest.raises(broker.BrokerError) as e:
            broker.host_session_run(["true"])
    finally:
        cleanup()
    assert e.value.code == "host_session_not_granted" and "stream" not in seen["req"]
    uri, cleanup = _endpoint([{"ok": True, "exit_code": None, "timed_out": True}], seen)
    monkeypatch.setenv(broker.ENV, uri)
    try:
        r = broker.host_session_run(["sleep", "9"], timeout_s=1)
    finally:
        cleanup()
    assert r.timed_out and r.exit_code is None


darwin = pytest.mark.skipif(os.uname().sysname != "Darwin" if hasattr(os, "uname") else True,
                            reason="the kit plays host sessions on macOS, as nodes run them")


def _alive(pid: int) -> bool:
    import subprocess
    return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip() not in ("", "Z")


@darwin
def test_the_reference_broker_plays_a_session_and_ends_what_it_left(tmp_path, monkeypatch):
    from oarbank_sdk.hostsession_ref import RefBroker
    work, data = tmp_path / "w", tmp_path / "d"
    (work / "src").mkdir(parents=True)
    data.mkdir()
    ref = RefBroker(work, data).start()
    monkeypatch.setenv(broker.ENV, ref.endpoint)
    try:
        r = broker.host_session_run(["/bin/sh", "-c", 'echo "$HOME|$PWD|$X"; cat; (sleep 300 & echo $! > bg.pid)'],
                                    cwd="src", env={"X": "y"}, stdin="fed\n", share=["data:mirrors"])
        home, pwd, x = r.stdout_tail.splitlines()[0].split("|")
        assert r.exit_code == 0 and x == "y" and os.path.realpath(pwd) == os.path.realpath(work / "src")
        assert home != os.path.expanduser("~") and "fed" in r.stdout_tail
        assert (work / r.stdout_path).read_text().startswith(home)
        assert (data / "mirrors").is_dir() and r.shared == {"data:mirrors": str((data / "mirrors").resolve())}
        bg = int((work / "src" / "bg.pid").read_text())
        assert _alive(bg)                                    # what a command leaves running stays for the attempt
        t = broker.host_session_run(["/bin/sleep", "30"], timeout_s=0.5)
        assert t.timed_out and t.exit_code is None
        for bad, code in ((dict(cwd="../x"), "bad_cwd"), (dict(cwd="nowhere"), "bad_cwd"), (dict(share=["data:../e"]), "bad_share"),
                          (dict(share=["mirrors"]), "bad_share"), (dict(env={"A-B": "1"}), "bad_request")):
            with pytest.raises(broker.BrokerError) as e:
                broker.host_session_run(["/usr/bin/true"], **bad)
            assert e.value.code == code, bad
    finally:
        ref.close()
    deadline = __import__("time").monotonic() + 5
    while _alive(bg) and __import__("time").monotonic() < deadline:
        __import__("time").sleep(0.05)
    assert not _alive(bg)                                    # and ends with it


@darwin
def test_the_conformance_suite_runs_the_fixture_specs(tmp_path):
    from oarbank_sdk import conformance as C
    man = mf.Manifest.model_validate(hosted())
    r = C.Report()
    C.SCRATCH["dir"] = str(tmp_path)
    try:
        C.check_host_session(tmp_path, man, {"host_session_specs": [
            {"name": "echo", "argv": ["/bin/echo", "built"], "expect": {"contains": "built"}},
            {"name": "fails", "argv": ["/bin/sh", "-c", "exit 3"], "expect": {"exit": 3}},
            {"name": "outside", "argv": ["/usr/bin/true"], "cwd": "../up", "expect": {"error": "bad_cwd"}},
            {"name": "wrong", "argv": ["/bin/echo", "x"], "expect": {"contains": "nope"}}]}, r)
    finally:
        C.SCRATCH.pop("dir", None)
    got = {c["name"]: c["status"] == "pass" for c in r.as_dict()["checks"] if c["suite"] == "host_session"}
    assert got == {"status names the pool": True, "the session's environment is exactly what the runner passes": True,
                   "host_session spec echo": True, "host_session spec fails": True, "host_session spec outside": True,
                   "host_session spec wrong": False}, got


# ---- macOS guests (spec/sandbox.md, "macOS guests"; spec/manifest.md, rule 28)

def guested(core=">=2.14,<3", guests=("xcode",), **hs) -> dict:
    d = hosted(core=core)
    d["sandbox"]["host_session"].update(guests=list(guests), **hs)
    d["stages"][0]["run_to_completion"] = True
    d["stages"][0]["requires"]["pools"] = {"host_session": 1, "macos_guest": 1}
    d["stages"][0]["requires"]["resources"] = {"cpu": 4, "mem_gb": 10}
    return d


def test_guests_are_part_of_the_request_and_need_core_2_14():
    man = mf.Manifest.model_validate(guested(guest_only=True))
    hs = man.sandbox.host_session
    assert (hs.guests, hs.guest_only) == (["xcode"], True)
    for key in ("sandbox.host_session.guests", "sandbox.host_session.guest_only", "a stage reserving the macos_guest pool"):
        assert (key, (2, 14)) in man.core_keys_used()
    bad(guested(core=">=2.13,<3"), r"need requires.core >= 2.14")
    # a module without guests keeps its lower bound
    plain = mf.Manifest.model_validate(hosted())
    assert (plain.sandbox.host_session.guests, plain.sandbox.host_session.guest_only) == ([], False)
    assert not [k for k, f in plain.core_keys_used() if f == (2, 14)]
    assert man.sandbox.for_bootstrap().host_session is None and man.sandbox.for_cleanup().host_session is None


def test_guest_image_names():
    for name in ("Xcode", "1x", "a" * 33, "x_y", "", "../x"):
        bad(guested(guests=[name]), "guests")
    bad(guested(guests=["a", "b", "a"]), r"lists \['a'\] more than once")
    bad(guested(guests=["a", "b", "c", "d", "e"]), "guests")
    assert mf.Manifest.model_validate(guested(guests=["a", "b", "c", "d"])).sandbox.host_session.guests == ["a", "b", "c", "d"]
    d = hosted(core=">=2.14,<3")
    d["sandbox"]["host_session"]["guest_only"] = True
    bad(d, "guest_only needs guests")


def test_a_stage_reserves_a_guest_beside_its_host_session():
    d = guested()
    del d["sandbox"]["host_session"]["guests"]
    bad(d, "reserves the macos_guest pool, but the module names no guest image")
    d = guested()
    d["stages"][0]["requires"]["pools"]["macos_guest"] = 2
    bad(d, "exactly one macOS guest")
    d = guested()
    d["stages"][0]["run_to_completion"] = False
    bad(d, "cannot be paused")
    d = guested()
    d["stages"][0]["requires"]["pools"] = {"host_session": 1}
    d["stages"][0]["requires"]["needs_pools"] = ["macos_guest"]
    bad(d, "never only needed")
    d = guested()
    d["coordinator"].setdefault("capabilities", []).append("result.merge")
    d["stages"][0]["default"] = True
    d["stages"].append({"name": "other", "run_to_completion": True, "requires": {"pools": {"macos_guest": 1}}})
    bad(d, "also reserves host_session = 1")
    d = guested()
    d["requires"]["service_protocol"] = [1]
    d["services"] = [{"name": "s", "exec": ["python", "{bundle}/s.py"], "provides": {"pools": ["macos_guest"]}}]
    bad(d, "provided by the agent itself")


@pytest.mark.parametrize("kind", ["bootstrap", "cleanup"])
def test_the_cores_own_runs_never_hold_a_guest(kind):
    d = guested()
    d["stages"][0]["default"] = True
    d["stages"].append({"name": "own", kind: True, "determinism": "none", "requires": {"pools": {"macos_guest": 1}}})
    bad(d, "reserves and needs no pools")


def test_lint_says_what_a_guest_module_probably_forgot():
    assert not [w for w in mf.lint(mf.Manifest.model_validate(guested())) if "guest" in w]
    d = guested()
    d["stages"][0]["requires"]["resources"]["mem_gb"] = 4
    assert any("mem_gb = 4" in w for w in mf.lint(mf.Manifest.model_validate(d)))
    d = guested(guest_only=True)
    d["stages"][0]["requires"]["pools"] = {"host_session": 1}
    out = mf.lint(mf.Manifest.model_validate(d))
    assert any("no stage reserves the macos_guest pool" in w for w in out) and any("every command of it is refused" in w for w in out)


@pytest.mark.skipif(os.name == "nt", reason="the fake endpoint is a unix socket")
def test_a_run_in_a_guest_and_its_answer(monkeypatch):
    seen = {}
    image = {"image": "xcode", "build": "b1", "macos": "27.3.1", "xcode": "27.3"}
    uri, cleanup = _endpoint([{"ok": True, "exit_code": 0, "guest": image, "out": ["guest-out/r.txt"], "out_refused": ["l"]}], seen)
    monkeypatch.setenv(broker.ENV, uri)
    try:
        r = broker.host_session_run(["true"], guest="xcode")
    finally:
        cleanup()
    # no cwd: the command starts in the guest's scratch directory
    assert seen["req"] == {"op": "host_session.run", "argv": ["true"], "env": {}, "timeout_s": 3600, "guest": "xcode"}
    assert (r.guest, r.out, r.out_refused, r.extra) == (image, ["guest-out/r.txt"], ["l"], {})


@pytest.fixture
def played(tmp_path, monkeypatch):
    """A function that starts the kit's broker over a work directory with a grant file and one source file."""
    if os.name == "nt":
        pytest.skip("the kit's broker is a unix socket")
    from oarbank_sdk.hostsession_ref import RefBroker
    work, data = tmp_path / "w", tmp_path / "d"
    (work / "src").mkdir(parents=True)
    (work / "src" / "a.txt").write_text("built")
    (work / ".grants").mkdir()
    (work / ".grants" / "secrets.json").write_text("{}")
    data.mkdir()
    refs = []

    def start(**kw):
        shutil.rmtree(work / "broker", ignore_errors=True)   # a job's work directory has one broker
        refs.append(RefBroker(work, data, **kw).start())
        monkeypatch.setenv(broker.ENV, refs[-1].endpoint)
        return work
    yield start
    for r in refs:
        r.close()
        assert not r.dir.exists()


def refused(code, *a, **kw):
    with pytest.raises(broker.BrokerError) as e:
        broker.host_session_run(*a, **kw)
    assert e.value.code == code, e.value


def test_the_reference_broker_plays_a_guest(played):
    work = played(guests=["xcode"], guest_slot=True)
    hs = broker.status()["host_session"]
    assert [g["image"] for g in hs["guests"]] == ["xcode"] and hs["guest_only"] is False
    sh = lambda script, **kw: broker.host_session_run(["/bin/sh", "-c", script], **{"guest": "xcode", **kw})
    r = sh('cat "$OARBANK_WORK/src/a.txt"; ls -a "$OARBANK_WORK"; pwd -P; echo kept > here; mkdir "$OARBANK_OUT/d"; '
           'echo yes > "$OARBANK_OUT/d/r.txt"; ln -s /etc/hosts "$OARBANK_OUT/link"; mkfifo "$OARBANK_OUT/pipe"')
    assert r.exit_code == 0 and r.stdout_tail.startswith("built") and ".grants" not in r.stdout_tail
    assert r.stdout_tail.rstrip().endswith("/guest/scratch") and r.guest["image"] == "xcode"
    assert (r.out, r.out_refused) == (["guest-out/d/r.txt"], ["link", "pipe"])
    assert (work / "guest-out" / "d" / "r.txt").read_text() == "yes\n" and not (work / "guest-out" / "link").exists()
    # a command may write in its copy of the work directory: nothing comes back, and the next finds the host's state
    r = sh('cd "$OARBANK_WORK"; echo x > src/a.txt; echo x > new; rm -r src/a.txt; mkdir -m 500 locked; ls -A')
    assert r.exit_code == 0 and r.stdout_tail.split() == ["locked", "new", "src"]
    assert (work / "src" / "a.txt").read_text() == "built" and not (work / "new").exists() and not (work / "locked").exists()
    assert sh('cat "$OARBANK_WORK/src/a.txt"; ls -A "$OARBANK_WORK"').stdout_tail == "builtsrc\n"
    r = sh('cat "$OARBANK_SCRATCH/here"; pwd -P; cat a.txt', cwd="src")
    assert r.stdout_tail.startswith("kept") and "/guest/work/src" in r.stdout_tail and r.out == []
    # the host's commands and the guest's share the work directory and nothing else
    r = broker.host_session_run(["/bin/sh", "-c", 'echo "[$OARBANK_WORK]"; echo later > src/b.txt'])
    assert r.stdout_tail == "[]\n" and r.guest is None
    assert sh('cat "$OARBANK_WORK/src/b.txt"').stdout_tail == "later\n"
    assert sh("exit 3").exit_code == 3 and broker.host_session_run(["/nope"], guest="xcode").exit_code == 127
    refused("bad_share", ["true"], guest="xcode", share=["data:x"])
    refused("guest_not_granted", ["true"], guest="other")
    refused("bad_cwd", ["true"], guest="xcode", cwd="../x")
    (work / "to-grants").symlink_to(".grants")
    for cwd in (".grants", "broker", "guest-out", "to-grants"):      # not in the copy
        refused("bad_cwd", ["true"], guest="xcode", cwd=cwd)


def test_the_guests_copy_of_the_work_directory(played):
    work = played(guests=["xcode"], guest_slot=True)
    run = lambda script: broker.host_session_run(["/bin/sh", "-c", script], guest="xcode")
    tool = work / "src" / "tool"
    tool.write_text("#!/bin/sh\necho ran\n")
    tool.chmod(0o555)
    os.utime(tool, (1_600_000_000, 1_600_000_000))
    (work / "src" / "link").symlink_to("tool")
    (work / "src" / "broker").mkdir()                        # left out only at the top
    for d in (".guest-3-ab", "guest-out"):
        (work / d).mkdir()
    os.mkfifo(work / "src" / "pipe")
    seen = broker.host_session_run([sys.executable, "-c", "import os; w = os.environ['OARBANK_WORK']; t = os.lstat(w + '/src/tool'); "
                                    "print(oct(t.st_mode & 0o777), int(t.st_mtime), os.readlink(w + '/src/link'), "
                                    "sorted(os.listdir(w)), sorted(os.listdir(w + '/src')))"], guest="xcode")
    assert seen.stdout_tail.strip() == "0o555 1600000000 tool ['src'] ['a.txt', 'broker', 'link', 'tool']"
    assert run('"$OARBANK_WORK/src/link"').stdout_tail == "ran\n"
    tool.unlink()                                            # what the host removed goes from the copy too
    (work / "src" / "a.txt").write_text("again")
    assert run('cat "$OARBANK_WORK/src/a.txt"; ls "$OARBANK_WORK/src"').stdout_tail == "againa.txt\nbroker\nlink\n"
    if os.geteuid() != 0:
        secret = work / "src" / "secret"
        secret.mkdir()
        (secret / "x").write_text("x")
        secret.chmod(0)
        got = []
        try:
            r = broker.host_session_run(["/bin/sh", "-c", 'ls "$OARBANK_WORK/src"; echo own >&2'], guest="xcode",
                                        on_output=lambda s, t: got.append((s, t)))
        finally:
            secret.chmod(0o700)
        assert r.exit_code == 0 and "secret" not in r.stdout_tail
        assert r.stderr_tail == "not copied to the guest: src/secret\nown\n" and ("stderr", "not copied to the guest: src/secret\n") in got


def test_only_a_host_command_that_times_out_ends_the_guest(played):
    work = played(guests=["xcode"], guest_slot=True)
    left = broker.host_session_run(["/bin/sh", "-c", 'sleep 300 >/dev/null 2>&1 & echo $!; echo kept > here'], guest="xcode")
    pid = int(left.stdout_tail)
    assert broker.host_session_run(["/bin/sleep", "30"], timeout_s=0.3, guest="xcode").timed_out
    assert _alive(pid) and broker.host_session_run(["/bin/cat", "here"], guest="xcode").stdout_tail == "kept\n"
    assert broker.host_session_run(["/bin/sleep", "30"], timeout_s=0.3).timed_out
    deadline = time.monotonic() + 5
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _alive(pid)
    refused("guest_unavailable", ["true"], guest="xcode")
    assert broker.host_session_run(["true"]).exit_code == 0 and work.is_dir()    # the slot is still the job's


def test_the_reference_broker_never_copies_out_through_a_link(played, tmp_path):
    work = played(guests=["xcode"], guest_slot=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (work / "guest-out").symlink_to(outside)
    leave = lambda: broker.host_session_run(["/bin/sh", "-c", 'echo 1 > "$OARBANK_OUT/r"'], guest="xcode")
    r = leave()
    assert (r.out, r.out_refused) == ([], ["r"]) and not list(outside.iterdir())
    (work / "guest-out").unlink()
    (work / "guest-out").mkdir()
    (work / "guest-out" / "r").symlink_to(outside / "r")     # a link at the name itself is replaced
    assert leave().out == ["guest-out/r"] and not list(outside.iterdir()) and not (work / "guest-out" / "r").is_symlink()
    (work / "guest-out" / "sub").symlink_to(outside)
    r = broker.host_session_run(["/bin/sh", "-c", 'mkdir "$OARBANK_OUT/sub"; echo 1 > "$OARBANK_OUT/sub/r"'], guest="xcode")
    assert (r.out, r.out_refused) == ([], ["sub/r"]) and not list(outside.iterdir())


def test_guest_only_and_the_stages_reservation(played):
    played(guests=["xcode"], guest_only=True, guest_slot=True)
    refused("guest_required", ["true"])
    assert broker.host_session_run(["true"], guest="xcode").exit_code == 0
    played(guests=["xcode"], guest_slot=False)
    refused("guest_not_granted", ["true"], guest="xcode")
    assert broker.status()["host_session"]["guests"] == []
    assert broker.host_session_run(["true"]).exit_code == 0


def test_an_attempt_has_one_guest(played):
    played(guests=["old", "xcode"], guest_slot=True)
    assert broker.host_session_run(["true"], guest="old").guest["image"] == "old"
    refused("guest_unavailable", ["true"], guest="xcode")
    assert broker.host_session_run(["true"], guest="old").exit_code == 0


def test_the_kit_gives_a_stage_the_broker_its_manifest_asks_for(tmp_path):
    if os.name == "nt":
        pytest.skip("the kit's broker is a unix socket")
    from oarbank_sdk.hostsession_ref import RefBroker
    d = guested(guest_only=True)
    ref = RefBroker.for_stage(mf.Manifest.model_validate(d), None, tmp_path, tmp_path)
    assert (ref.pool, ref.guests, ref.guest_only, ref.guest_slot) == ("macos-ci", ["xcode"], True, True)
    ref.close()
    d["stages"][0]["requires"]["pools"] = {"host_session": 1}
    ref = RefBroker.for_stage(mf.Manifest.model_validate(d), None, tmp_path, tmp_path)
    assert not ref.guest_slot
    ref.close()


@darwin
@pytest.mark.parametrize("guest_only", [False, True])
def test_the_conformance_suite_runs_guest_specs(tmp_path, guest_only):
    from oarbank_sdk import conformance as C
    r = C.Report()
    C.SCRATCH["dir"] = str(tmp_path)
    try:
        C.check_host_session(tmp_path, mf.Manifest.model_validate(guested(guest_only=guest_only)), {"host_session_specs": [
            {"name": "in", "argv": ["/bin/sh", "-c", 'cp "$OARBANK_WORK/in.txt" "$OARBANK_OUT/"'], "guest": "xcode",
             "files": {"in.txt": "x"}, "expect": {"out": ["guest-out/in.txt"]}},
            {"name": "lost", "argv": ["/usr/bin/true"], "guest": "xcode", "expect": {"out": ["guest-out/x"]}},
            {"name": "host", "argv": ["/usr/bin/true"], "expect": {"error": "guest_required"} if guest_only else {}}]}, r)
    finally:
        C.SCRATCH.pop("dir", None)
    got = {c["name"]: c["status"] == "pass" for c in r.as_dict()["checks"] if c["suite"] == "host_session"}
    assert got == {"status names the pool": True, "status names the guest images": True,
                   "the session's environment is exactly what the runner passes": True, "host_session spec in": True,
                   "host_session spec lost": False, "host_session spec host": True}, got
