"""The gate roll-up, computed rather than described.

A gate evaluation produces one verdict per criterion. The roll-up turns those verdicts into
the single `outcome` that goes on the `gate.evaluated` event, and it is the point where a
gate either means something or does not.

The rule this module implements, and the one correction it exists to make:

| Criterion verdicts         | Blocking gate | Advisory gate |
|----------------------------|---------------|---------------|
| any `fail`                 | `fail`        | `fail`        |
| else any `blocked`         | `blocked`     | `blocked`     |
| else any `skipped`         | **`blocked`** | **`skipped`** |
| else every criterion `pass`| `pass`        | `pass`        |

The third row used to read `pass` for both columns. That made every blocking gate in the
system optional: a criterion could be skipped with a note and the gate still reported `pass`
to the trail, including `release-readiness`, whose criteria are the evidence ADR-0005's human
release decision is handed. "All prior gates passed on the commit being released" would have
been satisfiable by a gate that evaluated nothing.

A skip is not a failure — nothing was found wrong — so `fail` would be a lie in the other
direction, and would feed the defect-escape and rework measures a defect that does not exist
(ADR-0003). `blocked` is the word already in the schema for "not evaluated, do not retry
silently, fix the input or the tooling", and it does not exit the stage. An advisory gate
rolls up to `skipped` for the same reason: it blocks nothing either way, and recording `pass`
for a criterion nobody checked destroys the only measure of whether that gate was worth
having.

Skips stay legal and stay visible. The schema requires a `note` on every verdict other than
`pass`, so the trail carries what was not checked and why — which is the input to the
"what should we automate next" question (ADR-0006) rather than a hole in it.
"""

from __future__ import annotations

from typing import Any, Iterable

VERDICTS = ("pass", "fail", "skipped", "blocked")


def roll_up(verdicts: Iterable[str], blocking: bool) -> str:
    """The gate outcome for a set of criterion verdicts. Mechanical, not a judgement call.

    An unrecognized verdict rolls up to `blocked` rather than being ignored: a result this
    module cannot read is a result it cannot vouch for, and silently dropping it is how an
    unevaluated gate reports `pass`.
    """
    seen = list(verdicts)
    if not seen:
        return "blocked"  # a gate declares at least one criterion; zero verdicts is not a pass
    if any(v not in VERDICTS for v in seen):
        return "blocked"
    if any(v == "fail" for v in seen):
        return "fail"
    if any(v == "blocked" for v in seen):
        return "blocked"
    if any(v == "skipped" for v in seen):
        return "blocked" if blocking else "skipped"
    return "pass"


def gate_result_problems(result: Any, spec: Any, rel: str) -> list[str]:
    """Problems with one gate-result artifact, judged against the gate file it claims to be.

    Shape is the schema's job (`gates/gate-result.schema.json`). This is everything the
    schema cannot see: that the result covers exactly the criteria the gate declares, and
    that its `outcome` is the roll-up of its own verdicts rather than a value somebody
    chose. A result whose outcome does not follow from its criteria is the failure this
    module exists to prevent, so it is checked here rather than trusted.
    """
    problems: list[str] = []

    if not isinstance(result, dict):
        return [f"{rel}: not a mapping"]
    if not isinstance(spec, dict):
        return [f"{rel}: no gate file to judge it against"]

    # The gate file names itself `id`; the result names the same thing `gate`.
    for field, declared in (("gate", spec.get("id")), ("stage", spec.get("stage"))):
        if result.get(field) != declared:
            problems.append(
                f"{rel}: {field} is {result.get(field)!r} but the gate file declares "
                f"{declared!r}"
            )

    blocking = spec.get("blocking")
    if "blocking" in result and result.get("blocking") != blocking:
        problems.append(
            f"{rel}: blocking is {result.get('blocking')!r} but the gate file declares "
            f"{blocking!r} — the roll-up differs between the two, so this is not cosmetic"
        )

    declared = [c.get("id") for c in (spec.get("criteria") or []) if isinstance(c, dict)]
    entries = result.get("criteria")
    if not isinstance(entries, list) or not entries:
        return problems + [f"{rel}: no criteria — omitting a criterion is not a way to pass it"]

    verdicts: list[str] = []
    seen: set[str] = set()
    for n, entry in enumerate(entries, 1):
        where = f"{rel}: criteria[{n}]"
        if not isinstance(entry, dict):
            problems.append(f"{where}: not a mapping")
            continue
        cid = entry.get("id")
        if cid not in declared:
            problems.append(
                f"{where}: criterion {cid!r} is not declared by {spec.get('gate')!r} — a "
                "verdict on a criterion the gate does not have proves nothing"
            )
        elif cid in seen:
            problems.append(f"{where}: duplicate verdict for criterion {cid!r}")
        else:
            seen.add(cid)
        verdict = entry.get("verdict")
        if verdict not in VERDICTS:
            problems.append(f"{where}: verdict is {verdict!r}, expected one of {list(VERDICTS)}")
        else:
            verdicts.append(verdict)
            if verdict != "pass" and not entry.get("note"):
                problems.append(
                    f"{where}: {verdict!r} with no note — an unexplained skip cannot be "
                    "reviewed and an unexplained fail cannot be acted on"
                )

    missing = [cid for cid in declared if cid not in seen]
    if missing:
        problems.append(
            f"{rel}: no verdict for {missing} — the gate declares them and omitting a "
            "criterion is not a way to pass it"
        )

    # Only meaningful once every criterion is accounted for; otherwise the computed value is
    # itself built on an incomplete result and the message would mislead.
    if not missing and isinstance(blocking, bool):
        expected = roll_up(verdicts, blocking)
        if result.get("outcome") != expected:
            problems.append(
                f"{rel}: outcome is {result.get('outcome')!r} but its criteria roll up to "
                f"{expected!r} on a {'blocking' if blocking else 'non-blocking'} gate"
            )

    return problems
