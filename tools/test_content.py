#!/usr/bin/env python3
"""Prove the content checks reject what they must reject — and accept the real core.

`roles/`, `templates/`, `gates/` and the decision points in `policies/human-decisions.yaml`
are the content `lifecycle/stages.yaml` declares. Before they existed, all seven stages
named a role prompt that was not there and `tools/validate.py` exited 0: the document was
internally consistent and described nothing.

`content_problems` closes that. This file is the evidence that it closes it, because a check
that has only ever been seen green is not known to be a check — the same argument
tools/test_negative.py makes for the release gate, applied to the layer underneath it.

Every case mutates a copy of the **real** documents rather than a hand-built fixture. A
fixture drifts away from what it was meant to stand in for; a mutated copy of the real thing
cannot.

Run: python tools/test_content.py
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any, Callable

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validate import (  # noqa: E402
    ROOT,
    config_problems,
    content_problems,
    gate_spec_problems,
    gate_tunables_by_stage,
    human_decision_problems,
    load_schema,
    stages_problems,
)

DECISIONS_REL = "policies/human-decisions.yaml"

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def must_reject(problems: list[str], label: str, needle: str) -> None:
    """A rejection is only useful if it says which thing is wrong."""
    record(bool(problems), label, "accepted it")
    if problems:
        record(
            any(needle.lower() in p.lower() for p in problems),
            f"{label} — message must mention {needle!r}",
            f"got {problems}",
        )


def load(rel: str) -> Any:
    return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))


def core_stages() -> list[dict[str, Any]]:
    return copy.deepcopy(load("lifecycle/stages.yaml")["stages"])


def stage_named(stages: list[dict[str, Any]], sid: str) -> dict[str, Any]:
    return next(s for s in stages if s["id"] == sid)


# ---------------------------------------------------------------------------------------
# Declared content exists
# ---------------------------------------------------------------------------------------


def run_declared_content_cases() -> None:
    record(
        not content_problems(core_stages()),
        "core: the real lifecycle's declared content all exists",
        f"got {content_problems(core_stages())}",
    )

    def mutated(fn: Callable[[list[dict[str, Any]]], None]) -> list[str]:
        stages = core_stages()
        fn(stages)
        return content_problems(stages)

    def unknown_role(stages: list[dict[str, Any]]) -> None:
        stage_named(stages, "implementation")["role"] = "no-such-role"

    def unbacked_output(stages: list[dict[str, Any]]) -> None:
        stage_named(stages, "discovery")["outputs"] = ["problem-brief", "a-thing-with-no-template"]

    def missing_gate_spec(stages: list[dict[str, Any]]) -> None:
        stage_named(stages, "release")["gate"]["spec"] = "gates/not-a-gate.yaml"

    def spec_filename_mismatch(stages: list[dict[str, Any]]) -> None:
        # A real gate file, pointed at from the wrong stage's gate. Both exist, so only the
        # cross-check between id and filename catches this one.
        stage_named(stages, "release")["gate"]["spec"] = "gates/verification.yaml"

    for label, mutate, needle in [
        ("content: a stage naming a role with no prompt must be rejected", unknown_role, "roles/no-such-role.md"),
        ("content: an output with no template must be rejected", unbacked_output, "templates/a-thing-with-no-template.md"),
        ("content: a gate spec that does not exist must be rejected", missing_gate_spec, "does not exist"),
        ("content: a gate spec whose filename is not its gate id must be rejected", spec_filename_mismatch, "filename"),
    ]:
        must_reject(mutated(mutate), label, needle)


# ---------------------------------------------------------------------------------------
# Gate files agree with the lifecycle, and declare falsifiable criteria
# ---------------------------------------------------------------------------------------


def run_gate_spec_cases() -> None:
    stages = core_stages()
    release = stage_named(stages, "release")
    gate = release["gate"]
    rel = str(gate["spec"])
    real_spec = load(rel)

    record(
        not gate_spec_problems("release", gate, copy.deepcopy(real_spec), rel),
        "gate: the real release-readiness spec must pass",
        f"got {gate_spec_problems('release', gate, copy.deepcopy(real_spec), rel)}",
    )

    def mutated(fn: Callable[[dict[str, Any]], None]) -> list[str]:
        spec = copy.deepcopy(real_spec)
        fn(spec)
        return gate_spec_problems("release", gate, spec, rel)

    def disagree_on_blocking(spec: dict[str, Any]) -> None:
        # The ADR-0005 bypass, moved one file sideways: stages.yaml still says blocking,
        # the file the criteria live in says otherwise.
        spec["blocking"] = False

    def disagree_on_kind(spec: dict[str, Any]) -> None:
        spec["kind"] = "automated"

    def wrong_stage(spec: dict[str, Any]) -> None:
        spec["stage"] = "discovery"

    def no_criteria(spec: dict[str, Any]) -> None:
        spec["criteria"] = []

    def duplicate_criterion_ids(spec: dict[str, Any]) -> None:
        spec["criteria"][1]["id"] = spec["criteria"][0]["id"]

    def unknown_method(spec: dict[str, Any]) -> None:
        spec["criteria"][0]["method"] = "vibes"

    def no_fails_when(spec: dict[str, Any]) -> None:
        del spec["criteria"][0]["fails_when"]

    def tunable_without_default(spec: dict[str, Any]) -> None:
        del spec["tunable"][0]["default"]

    for label, mutate, needle in [
        ("gate: a spec disagreeing with stages.yaml on blocking must be rejected", disagree_on_blocking, "blocking"),
        ("gate: a spec disagreeing on kind must be rejected", disagree_on_kind, "kind"),
        ("gate: a spec claiming the wrong stage must be rejected", wrong_stage, "stage"),
        ("gate: a spec with no criteria must be rejected", no_criteria, "unfalsifiable"),
        ("gate: duplicate criterion ids must be rejected", duplicate_criterion_ids, "duplicate"),
        ("gate: an unknown criterion method must be rejected", unknown_method, "method"),
        ("gate: a criterion with no fails_when must be rejected", no_fails_when, "fails_when"),
        ("gate: a tunable with no default must be rejected", tunable_without_default, "default"),
    ]:
        must_reject(mutated(mutate), label, needle)

    # One layer up: the lifecycle document itself may not drop the pointer.
    doc = load("lifecycle/stages.yaml")
    del stage_named(doc["stages"], "architecture")["gate"]["spec"]
    must_reject(stages_problems(doc), "lifecycle: a gate with no spec must be rejected", "unfalsifiable")


# ---------------------------------------------------------------------------------------
# The two lists of human decisions cannot drift apart (ADR-0006)
# ---------------------------------------------------------------------------------------


def run_human_decision_cases() -> None:
    stages = core_stages()
    real_decisions = load(DECISIONS_REL)

    record(
        not human_decision_problems(stages, copy.deepcopy(real_decisions), DECISIONS_REL),
        "decisions: the real lifecycle and policy file must agree",
        f"got {human_decision_problems(stages, copy.deepcopy(real_decisions), DECISIONS_REL)}",
    )

    def mutated_policy(fn: Callable[[dict[str, Any]], None]) -> list[str]:
        decisions = copy.deepcopy(real_decisions)
        fn(decisions)
        return human_decision_problems(core_stages(), decisions, DECISIONS_REL)

    def drop_approve_release(decisions: dict[str, Any]) -> None:
        decisions["stage_decisions"] = [
            d for d in decisions["stage_decisions"] if d["id"] != "approve-release"
        ]

    def invent_a_decision(decisions: dict[str, Any]) -> None:
        decisions["stage_decisions"].append(
            {"id": "approve-vibes", "stage": "architecture", "required": True, "evidence_pack": ["x"]}
        )

    def demote_to_optional(decisions: dict[str, Any]) -> None:
        next(d for d in decisions["stage_decisions"] if d["id"] == "approve-release")["required"] = False

    def empty_the_pack(decisions: dict[str, Any]) -> None:
        next(d for d in decisions["stage_decisions"] if d["id"] == "approve-release")["evidence_pack"] = []

    def drop_the_taxonomy(decisions: dict[str, Any]) -> None:
        decisions["intervention_reason"]["unplanned_categories"] = []

    for label, mutate, needle in [
        (
            "decisions: a required decision with no policy entry must be rejected",
            drop_approve_release,
            "nobody tracks",
        ),
        (
            "decisions: a policy entry no stage asks for must be rejected",
            invent_a_decision,
            "never asked for",
        ),
        (
            "decisions: a required decision recorded as optional must be rejected",
            demote_to_optional,
            "required",
        ),
        (
            "decisions: a decision handing the human no evidence must be rejected",
            empty_the_pack,
            "evidence_pack",
        ),
        (
            "decisions: removing the unplanned taxonomy must be rejected",
            drop_the_taxonomy,
            "unplanned_categories",
        ),
    ]:
        must_reject(mutated_policy(mutate), label, needle)


# ---------------------------------------------------------------------------------------
# Thresholds are connected to something
# ---------------------------------------------------------------------------------------


def run_threshold_cases() -> None:
    stages = core_stages()
    tunables = gate_tunables_by_stage(stages, ROOT)
    stage_ids = [s["id"] for s in stages]
    validator = load_schema("config/config.schema.json")

    base: dict[str, Any] = {
        "schema_version": 1,
        "core_version": "0.1.0",
        "project": {"key": "case", "name": "Threshold case"},
        "repository": {
            "forge": "github",
            "owner": "example-owner",
            "name": "example-repo",
            "default_branch": "main",
        },
    }

    def check(stages_cfg: dict[str, Any]) -> list[str]:
        doc = dict(base)
        doc["stages"] = stages_cfg
        return config_problems(doc, stage_ids, "case.yaml", validator, tunables)

    # Accept first. A check that rejects everything would prove the thresholds unusable
    # rather than connected — and these are the exact keys
    # tests/release-gate/accept-release-thresholds-tuned.yaml has configured since M0.
    accepted = check(
        {"release": {"gate": {"thresholds": {"require_rollback_plan": True, "max_open_security_findings": 0}}}}
    )
    record(not accepted, "thresholds: a key the release gate declares must be accepted", f"got {accepted}")

    accepted = check({"verification": {"gate": {"thresholds": {"acceptance_condition_coverage": 0.9}}}})
    record(not accepted, "thresholds: a key the verification gate declares must be accepted", f"got {accepted}")

    accepted = check({"discovery": {"enabled": True}})
    record(not accepted, "thresholds: a stage tuning nothing must be accepted", f"got {accepted}")

    must_reject(
        check({"release": {"gate": {"thresholds": {"max_open_sekurity_findings": 0}}}}),
        "thresholds: a key no gate declares must be rejected",
        "does nothing",
    )
    must_reject(
        check({"discovery": {"gate": {"thresholds": {"acceptance_condition_coverage": 0.9}}}}),
        "thresholds: a real key on the wrong stage's gate must be rejected",
        "does nothing",
    )


def main() -> int:
    run_declared_content_cases()
    run_gate_spec_cases()
    run_human_decision_cases()
    run_threshold_cases()

    if failures:
        print(f"test_content: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        print(
            "\nA failure here means the lifecycle can declare content the core does not have, "
            "or a gate can say one thing in two places."
        )
        return 1

    print(f"test_content: clean — {passes} assertion(s); declared content exists and agrees with itself")
    return 0


if __name__ == "__main__":
    sys.exit(main())
