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
import json
import sys
from pathlib import Path
from typing import Any, Callable

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validate import (  # noqa: E402
    ROOT,
    config_problems,
    content_problems,
    effective_blocking_by_gate,
    gate_results_problems,
    gate_spec_problems,
    gate_specs_by_id,
    gate_tunables_by_stage,
    human_decision_problems,
    load_schema,
    stages_problems,
)

sys.path.insert(0, str(ROOT))

from delivery.gates import gate_result_problems, roll_up  # noqa: E402
from delivery.stages import effective_gate  # noqa: E402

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

    def duplicate_stage(decisions: dict[str, Any]) -> None:
        # Same stage as the real `approve-measures` entry, a different id (PRO-15):
        # `delivery/ledger.py` classifies a `human.decision_answered` event by resolving its
        # stage to the one `stage_decisions` entry declared for it, so two entries claiming
        # the same stage make that resolution ambiguous.
        decisions["stage_decisions"].append(
            {
                "id": "approve-measures-again",
                "stage": "requirements",
                "required": True,
                "evidence_pack": ["x"],
            }
        )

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
        (
            "decisions: two stage_decisions entries claiming the same stage must be rejected",
            duplicate_stage,
            "at most one",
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


# ---------------------------------------------------------------------------------------
# The roll-up, and gate results that follow from their own verdicts
# ---------------------------------------------------------------------------------------


def run_roll_up_cases() -> None:
    """The rule itself, including the one row that used to be wrong.

    The first version of this document rolled `skipped` up to `pass`, which made every
    blocking gate optional. These cases exist so that cannot come back silently.
    """
    for verdicts, blocking, expected, label in [
        (["pass", "pass"], True, "pass", "all pass, blocking"),
        (["pass", "pass"], False, "pass", "all pass, advisory"),
        (["pass", "fail"], True, "fail", "any fail, blocking"),
        (["pass", "fail"], False, "fail", "any fail, advisory"),
        (["fail", "blocked", "skipped"], True, "fail", "fail outranks blocked and skipped"),
        (["pass", "blocked"], True, "blocked", "any blocked, blocking"),
        (["pass", "blocked"], False, "blocked", "any blocked, advisory — it still did not run"),
        (["blocked", "skipped"], True, "blocked", "blocked outranks skipped"),
        (["pass", "skipped"], True, "blocked", "a skip on a BLOCKING gate"),
        (["pass", "skipped"], False, "skipped", "a skip on an ADVISORY gate"),
        (["skipped", "skipped"], True, "blocked", "every criterion skipped, blocking"),
        ([], True, "blocked", "no verdicts at all"),
        ([], False, "blocked", "no verdicts at all, advisory"),
        (["pass", "probably-fine"], True, "blocked", "an unreadable verdict"),
    ]:
        got = roll_up(verdicts, blocking)
        record(got == expected, f"roll-up: {label} -> {expected}", f"got {got!r}")

    # Said separately from the table because it is the regression, not a case: no set of
    # verdicts containing a skip may ever produce `pass`, on either kind of gate.
    for blocking in (True, False):
        kind = "blocking" if blocking else "advisory"
        record(
            roll_up(["pass", "pass", "skipped"], blocking) != "pass",
            f"roll-up: a skipped criterion must never pass a {kind} gate",
            "it did",
        )


def run_gate_result_cases() -> None:
    specs = gate_specs_by_id(core_stages())
    results_dir = ROOT / "fixtures/minimal-project/artifacts/gates"
    validator = load_schema("gates/gate-result.schema.json")

    fixtures = sorted(results_dir.glob("*.json"))
    record(len(fixtures) >= 3, "gate results: the fixture exercises the roll-up", f"got {len(fixtures)}")

    found, seen = gate_results_problems(results_dir, specs, validator, "fixture")
    record(not found, "gate results: the real fixture results are accepted", f"got {found}")
    record(seen == len(fixtures), "gate results: every fixture result was read", f"read {seen}")

    def real(name: str) -> dict[str, Any]:
        return json.loads((results_dir / f"{name}.json").read_text(encoding="utf-8"))

    def check(result: dict[str, Any], name: str = "verification-verification") -> list[str]:
        spec = specs[real(name)["gate"]]
        return gate_result_problems(result, spec, "mutated.json")

    # The skipped criterion on a blocking gate: the fixture records `blocked`. Claiming
    # `pass` for the same verdicts is exactly the bug, so it must be refused.
    claimed_pass = real("verification-verification")
    claimed_pass["outcome"] = "pass"
    must_reject(
        check(claimed_pass),
        "gate result: a blocking gate claiming pass with a skipped criterion must be rejected",
        "roll up",
    )

    dropped = real("verification-verification")
    dropped["criteria"] = [c for c in dropped["criteria"] if c["verdict"] != "skipped"]
    dropped["outcome"] = "pass"
    must_reject(
        dropped_problems := check(dropped),
        "gate result: dropping the criterion that would not pass must be rejected",
        "security-checklist-complete",
    )
    record(
        any("not a way to pass it" in p for p in dropped_problems),
        "gate result: the message must say omission is not a pass",
        f"got {dropped_problems}",
    )

    duplicated = real("verification-verification")
    duplicated["criteria"].append(dict(duplicated["criteria"][0]))
    must_reject(
        check(duplicated),
        "gate result: two verdicts for one criterion must be rejected",
        "duplicate",
    )

    invented = real("verification-verification")
    invented["criteria"][0]["id"] = "a-criterion-nobody-declared"
    must_reject(
        check(invented),
        "gate result: a verdict on a criterion the gate does not declare must be rejected",
        "not declared",
    )

    unexplained = real("verification-verification")
    for criterion in unexplained["criteria"]:
        criterion.pop("note", None)
    must_reject(
        check(unexplained),
        "gate result: a skip with no note must be rejected",
        "note",
    )

    mislabelled = real("verification-verification")
    mislabelled["blocking"] = False  # would turn `blocked` into `skipped`
    must_reject(
        check(mislabelled),
        "gate result: a result disagreeing with its gate on blocking must be rejected",
        "blocking",
    )

    wrong_stage = real("verification-verification")
    wrong_stage["stage"] = "release"
    must_reject(
        check(wrong_stage),
        "gate result: a result naming the wrong stage must be rejected",
        "stage",
    )

    # The advisory gate rolls up to `skipped`, not `pass` — the same correction, other column.
    advisory_pass = real("outcomes-outcome-reported")
    advisory_pass["outcome"] = "pass"
    must_reject(
        gate_result_problems(advisory_pass, specs["outcome-reported"], "mutated.json"),
        "gate result: an advisory gate claiming pass with a skipped criterion must be rejected",
        "roll up",
    )

    # Same results, no gate specs to judge them against — a result for a gate no stage
    # declares records an evaluation that never happened.
    orphaned, _ = gate_results_problems(results_dir, {}, validator, "fixture")
    must_reject(
        orphaned,
        "gate result: a result for a gate no stage declares must be rejected",
        "not declared by any stage",
    )

    # Shape is the schema's job, and it has to actually do it: a non-pass verdict with no
    # note has to fail before the roll-up ever reads it.
    bare_skip = {
        "schema_version": 1,
        "gate": "verification",
        "stage": "verification",
        "at": "2026-03-04T08:41:02Z",
        "outcome": "blocked",
        "criteria": [{"id": "ci-green-on-head", "verdict": "skipped"}],
    }
    record(
        bool(list(validator.iter_errors(bare_skip))),
        "gate result schema: a skip with no note must not validate",
        "it validated",
    )


# ---------------------------------------------------------------------------------------
# Whose policy a gate result is judged under
# ---------------------------------------------------------------------------------------


ADVISORY_FIXTURE = ROOT / "fixtures/advisory-gates-project"


def run_effective_policy_cases() -> None:
    """A project may make a gate advisory, and the result it records is judged under that.

    The regression: validation read the gate's `blocking` from the **core** file while
    `.delivery/generated/stages.resolved.yaml` showed the project's. A project that set
    `discovery.gate.blocking: false` and honestly recorded a skipped criterion as `skipped`
    was told its outcome should have been `blocked` — the check rejected the truthful
    result and the config that produced it was accepted. Both directions are pinned here,
    because a fix that merely stopped rejecting would also stop checking.
    """
    stages = core_stages()
    specs = gate_specs_by_id(stages)
    validator = load_schema("gates/gate-result.schema.json")

    advisory_cfg = yaml.safe_load((ADVISORY_FIXTURE / "config.yaml").read_text(encoding="utf-8"))
    effective = effective_blocking_by_gate(stages, advisory_cfg.get("stages"))

    # The resolution itself, before any result is read.
    record(
        effective.get("evidence-sufficiency") is False,
        "effective policy: an overridden gate resolves advisory",
        f"got {effective.get('evidence-sufficiency')!r}",
    )
    record(
        effective.get("definition-of-ready") is True,
        "effective policy: a gate the project left alone keeps the core's blocking",
        f"got {effective.get('definition-of-ready')!r}",
    )
    record(
        effective_blocking_by_gate(stages, None).get("evidence-sufficiency") is True,
        "effective policy: no project config means the core's value",
        "it did not",
    )

    # ADR-0005. `release_config_problems` and config/config.schema.json both refuse a config
    # that asks for this; the clamp has to hold even when neither of them ran.
    bypassing = {"release": {"gate": {"blocking": False}}, "discovery": {"gate": {"blocking": False}}}
    record(
        effective_blocking_by_gate(stages, bypassing).get("release-readiness") is True,
        "effective policy: the release gate resolves blocking even when a config says otherwise",
        "the clamp did not hold",
    )
    record(
        effective_gate(stage_named(stages, "release"), {"gate": {"blocking": False}})["blocking"] is True,
        "effective policy: effective_gate clamps the release gate on its own",
        "the clamp did not hold",
    )

    # End to end: the fixture's real results under the fixture's real config.
    results_dir = ADVISORY_FIXTURE / "artifacts" / "gates"
    found, seen = gate_results_problems(results_dir, specs, validator, "advisory", effective)
    record(not found, "advisory fixture: its real results are accepted", f"got {found}")
    record(seen >= 2, "advisory fixture: covers an advisory gate and a blocking one", f"read {seen}")

    # The same results under the core's policy — what the code used to do. If this ever
    # stops producing problems, the fixture has stopped standing for anything.
    stale, _ = gate_results_problems(results_dir, specs, validator, "advisory", None)
    must_reject(
        stale,
        "advisory fixture: judging it under the core's policy must disagree",
        "roll up",
    )

    def advisory(name: str) -> dict[str, Any]:
        return json.loads((results_dir / f"{name}.json").read_text(encoding="utf-8"))

    def check(result: dict[str, Any], gate: str, blocking: bool | None) -> list[str]:
        return gate_result_problems(result, specs[gate], "mutated.json", blocking)

    # Making a gate advisory lowers the consequence of a skip. It does not turn a skip into
    # a pass — that is the correction this whole module exists for, and an override is not
    # a way back around it.
    claimed_pass = advisory("discovery-evidence-sufficiency")
    claimed_pass["outcome"] = "pass"
    must_reject(
        check(claimed_pass, "evidence-sufficiency", False),
        "advisory override: a skipped criterion still cannot produce pass",
        "roll up",
    )

    # And it is not a way to launder the result's own `blocking` either: the field says
    # what this project ran, so a result claiming the core's value under an override is
    # wrong in the direction that makes the trail unreadable without the config.
    mislabelled = advisory("discovery-evidence-sufficiency")
    mislabelled["blocking"] = True
    must_reject(
        check(mislabelled, "evidence-sufficiency", False),
        "advisory override: a result disagreeing with the project's resolved blocking is rejected",
        "this project resolves it to",
    )

    # The blocking direction, in the same fixture: the gate the project left alone must
    # still roll a skip up to `blocked`, and claiming the advisory outcome must fail.
    softened = advisory("requirements-definition-of-ready")
    softened["outcome"] = "skipped"
    softened["blocking"] = False
    must_reject(
        check(softened, "definition-of-ready", True),
        "blocking config: a result cannot declare itself advisory to soften its own outcome",
        "blocking",
    )
    record(
        any("roll up" in p for p in check(softened, "definition-of-ready", True)),
        "blocking config: and its outcome must still be rejected as not following",
        "it was not",
    )

    # The reported case, stated once as itself: advisory config + skipped criterion +
    # `outcome: skipped` is a valid result and must simply be accepted.
    honest = advisory("discovery-evidence-sufficiency")
    accepted = check(honest, "evidence-sufficiency", False)
    record(
        not accepted,
        "regression: blocking=false with outcome=skipped is accepted under the project's policy",
        f"got {accepted}",
    )


def main() -> int:
    run_declared_content_cases()
    run_gate_spec_cases()
    run_human_decision_cases()
    run_threshold_cases()
    run_roll_up_cases()
    run_gate_result_cases()
    run_effective_policy_cases()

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
