"""Host sessions (spec/sandbox.md, "Host sessions"; spec/manifest.md, rule 27): the manifest request, its rules and the
broker client's `host_session_run`."""
import copy
import json
import os
import socket
import threading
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
