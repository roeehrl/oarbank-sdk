"""Open network grants (spec/sandbox.md, "Open network") and run-to-completion stages (spec/manifest.md,
"Run-to-completion stages"): SDK 1.9, core 2.12."""
import copy
import json

import jsonschema
import pytest
from pydantic import ValidationError

from oarbank_sdk import manifest as m
from oarbank_sdk.schemas import render_all

from test_manifest import doc

SHA = "ab" * 32
IMAGE = "docker.io/x/y@sha256:" + SHA


def toy(core=">=2.12,<3"):
    d = copy.deepcopy(doc("toy"))
    d["requires"]["core"] = core
    return d


def containered(d, **net):
    d["sandbox"] = {"net": {"mode": "egress-allowlist", "allow": ["api.example.com"], **net},
                    "containers": [{"image": IMAGE, "platform": "linux/amd64"}]}
    d["stages"][0].setdefault("requires", {})["needs_pools"] = ["containers"]
    return d


def invalid(d, match):
    with pytest.raises(ValidationError, match=match):
        m.Manifest.model_validate(d)


# ---------------------------------------------------------------- open network

def test_open_containers_is_a_grant_that_needs_core_2_12():
    man = m.Manifest.model_validate(containered(toy(), open=["containers"]))
    assert man.sandbox.net.open == ["containers"] and man.sandbox.net.opens("containers")
    assert ("sandbox.net.open", (2, 12)) in man.core_keys_used()
    assert man.sandbox.requests()
    invalid(containered(toy(">=2.11,<3"), open=["containers"]), r"sandbox\.net\.open need requires.core >= 2.12")


def test_open_scopes_are_closed_unique_and_need_containers():
    invalid(containered(toy(), open=["host"]), "open")
    invalid(containered(toy(), open=["containers", "containers"]), "more than once")
    d = toy()
    d["sandbox"] = {"net": {"mode": "egress-any", "open": ["containers"]}}
    invalid(d, "declares no containers")


def test_open_is_independent_of_the_mode():
    for mode in ("none", "egress-any"):
        d = containered(toy(), open=["containers"])
        d["sandbox"]["net"] = {"mode": mode, "open": ["containers"]}
        assert m.Manifest.model_validate(d).sandbox.net.opens("containers")
    # a grant of its own: open alone is a request
    sb = m.SandboxSection.model_validate({"net": {"open": ["containers"]}, "containers": [{"image": IMAGE}]})
    assert sb.requests() and sb.net.mode == "none"


def test_bootstrap_and_cleanup_runs_never_get_open_network():
    sb = m.SandboxSection.model_validate({"net": {"mode": "egress-allowlist", "allow": ["example.org"], "open": ["containers"]},
                                          "containers": [{"image": IMAGE}]})
    assert sb.for_bootstrap().net.open == [] and sb.for_cleanup().net.open == []
    assert sb.for_bootstrap().net.allow == ["example.org"]


def test_lint_says_containers_have_no_network_without_the_grant_and_flags_the_grant():
    plain = m.lint(m.Manifest.model_validate(containered(toy())))
    assert any("its containers run with no network" in w and "network_not_granted" in w for w in plain)
    granted = m.lint(m.Manifest.model_validate(containered(toy(), open=["containers"])))
    assert not any("run with no network" in w for w in granted)
    assert any("full trust" in w for w in granted)
    # a module with no network at all is not told anything
    d = containered(toy())
    d["sandbox"]["net"] = {"mode": "none"}
    assert not any("no network" in w for w in m.lint(m.Manifest.model_validate(d)))


@pytest.mark.parametrize("variant", ["manifest-1.schema.json", "manifest-1.strict.schema.json"])
def test_schema_knows_the_scopes(variant):
    schema = json.loads(render_all()[variant])
    good = containered(toy(), open=["containers"])
    jsonschema.validate(good, schema, cls=jsonschema.Draft202012Validator)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(containered(toy(), open=["anything"]), schema, cls=jsonschema.Draft202012Validator)


# ---------------------------------------------------------------- run-to-completion stages

def rtc(d, **stage):
    d["stages"][0].update(run_to_completion=True, **stage)
    return d


def test_run_to_completion_and_exclusive_need_core_2_12():
    man = m.Manifest.model_validate(rtc(toy(), exclusive="timing"))
    st = man.stages[0]
    assert st.run_to_completion and st.exclusive == "timing"
    assert {("stages[].run_to_completion", (2, 12)), ("stages[].exclusive", (2, 12))} <= set(man.core_keys_used())
    invalid(rtc(toy(">=2.11,<3")), r"stages\[\]\.run_to_completion need requires.core >= 2.12")


def test_exclusive_needs_run_to_completion_and_a_name():
    d = toy()
    d["stages"][0]["exclusive"] = "timing"
    invalid(d, "exclusive needs run_to_completion")
    invalid(rtc(toy(), exclusive="Timing!"), "exclusive")


def test_bootstrap_and_cleanup_stages_are_never_run_to_completion():
    d = toy()
    d["stages"].append({"name": "release", "cleanup": True, "timeout_s": 60, "run_to_completion": True})
    invalid(d, "a cleanup stage is never run_to_completion")


def test_lint_guides_run_to_completion_authors():
    d = rtc(toy(), timeout_s=7200)
    d["runner"]["capabilities"] = [c for c in d["runner"].get("capabilities", []) if c != "cancellable"]
    w = m.lint(m.Manifest.model_validate(d))
    assert any("keep them short" in x for x in w)
    assert any("not `cancellable`" in x for x in w)
    d = rtc(toy())
    d["runner"]["capabilities"] = sorted({*d["runner"].get("capabilities", []), "cancellable"})
    assert not any("run_to_completion" in x for x in m.lint(m.Manifest.model_validate(d)))
