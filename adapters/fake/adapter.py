"""An in-memory orchestration adapter. No platform, no network, no filesystem beyond the
evidence trail every adapter writes (ADR-0002/0003), and one small sidecar file next to that
trail for decision answers (see `_answers_path` below).

This is what everything else in the system tests against. If a contract only passes against
the Paperclip adapter, the port is a description of Paperclip, not a port — this adapter is
what makes that failure visible instead of assumed.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Callable, Sequence

from delivery import evidence as evidence_mod
from delivery.orchestration.port import DecisionHandle, DecisionOption, HumanDecision, OrchestrationPort


class FakeAdapter(OrchestrationPort):
    name = "fake"

    #: The one adapter that may honestly claim this: there is no platform and no later run,
    #: so an answer that exists at all exists now. Everything that depends on an adapter
    #: *not* being able to block has to be tested against something else (ADR-0002).
    _supports_blocking = True

    #: False, deliberately, and for the same reason `_do_open_human_decision` below mints a
    #: fresh id on every call: this adapter stands in for a platform with no idempotency
    #: mechanism of its own, so it must not declare a guarantee it does not back with
    #: behaviour. Declaring True here would hide the crash-window gap (PRO-19 finding 3) that
    #: `OrchestrationPort.idempotent_request_key` exists to make visible instead of assumed.
    _idempotent_request_key = False

    def __init__(
        self,
        *,
        trail_path: Path,
        project: str = "fake-project",
        run: str = "fake-run",
        core_version: str = "0.0.0-fake",
        decide: Callable[[str, Sequence[DecisionOption]], HumanDecision | None] | None = None,
    ) -> None:
        super().__init__(trail_path=trail_path, project=project, run=run, core_version=core_version)
        self._parents: dict[str, str | None] = {}
        # Default: pick the first offered option, immediately. A test that cares which option
        # gets chosen passes its own `decide` callback; a test that wants a decision to sit
        # unanswered passes one that returns None and calls `answer()` later.
        self._decide = decide or (lambda _prompt, options: HumanDecision(option_id=options[0].id, responder="fake-human"))

    # Work items stay in-memory, per instance: nothing in the port's contract claims a work
    # item id survives across processes, unlike a decision handle (DecisionHandle's docstring).
    def _do_create_work_item(self, *, title: str, parent: str | None) -> str:
        item_id = f"fake-work-{uuid.uuid4().hex[:12]}"
        self._parents[item_id] = parent
        return item_id

    def _do_open_human_decision(
        self,
        *,
        request_key: str,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None,
    ) -> str:
        # `request_key` is deliberately not used to mint the id. This adapter stands in for a
        # platform with no idempotency mechanism of its own — the weakest thing the port has
        # to hold against — so every call here mints a fresh id, and the one-decision-per-
        # attempt guarantee has to come from the port's trail check rather than from anything
        # this adapter does. An adapter that deduped here would hide a port that did not
        # (PRO-18), which is the same reason this adapter exists at all.
        #
        # uuid, not a per-instance counter: two processes opening decisions against the same
        # trail must not mint the same id, now that a decision is designed to be resumed by a
        # process other than the one that opened it (PRO-13 finding 1).
        decision_id = f"fake-decision-{uuid.uuid4().hex[:12]}"
        answer = self._decide(prompt, options)
        if answer is not None:
            self._store_answer(decision_id, answer)
        return decision_id

    def _do_resume_human_decision(self, handle: DecisionHandle) -> HumanDecision | None:
        return self._load_answers().get(handle.id)

    def answer(self, decision_id: str, option_id: str, *, responder: str = "fake-human", reason: str | None = None) -> None:
        """Test helper: the human answers a decision that was left open.

        This is how a test models the thing the amendment is about — the answer arriving
        after the process that asked has already returned, possibly from a different process
        than the one that opened it.
        """
        self._store_answer(decision_id, HumanDecision(option_id=option_id, responder=responder, reason=reason))

    def parent_of(self, work_item: str) -> str | None:
        """Test helper: what parent a fake work item was created with."""
        return self._parents[work_item]

    # -- Answer persistence ----------------------------------------------------------------
    #
    # A real platform's "a human answered" state lives on a server, not in the process that
    # happened to open the decision — that is the whole premise `pending_decisions()` and
    # `resume_human_decision` are built on (ADR-0002 amendment). An in-memory dict scoped to
    # one `FakeAdapter` instance cannot honor that: a second instance, constructed fresh in a
    # second process from nothing but the trail path, saw a pending handle but could never
    # resolve it (PRO-13 finding 1, reproduced with two real subprocesses). A plain JSON file
    # next to the trail — written and read under the same file lock `evidence.py` uses for the
    # trail itself — is this adapter's stand-in for "the platform", durable across processes
    # and visible to any `FakeAdapter` pointed at the same trail path.
    #
    # Unlike the trail, the sidecar is not append-only (ADR-0003 is a trail property, not a
    # sidecar one): every `_store_answer` truncates the whole file and rewrites it. A reader
    # with no lock can therefore land mid-truncate (empty file, reads as "no answers yet" — an
    # already-answered decision silently looks unanswered) or mid-write (invalid JSON,
    # `JSONDecodeError` out of the public `resume_human_decision()`). Both are the same
    # silent-wrong-answer shape the trail's corrupt-line handling exists to rule out (PRO-19
    # finding 2) — just in this file instead of that one (PRO-17 finding 1). `_load_answers`
    # takes the same lock `_store_answer` holds across its own read-modify-write, so the two
    # can never interleave.

    @property
    def _answers_path(self) -> Path:
        return self._trail_path.with_name(self._trail_path.name + ".fake-answers.json")

    def _load_answers(self) -> dict[str, HumanDecision]:
        path = self._answers_path
        with evidence_mod.file_lock(path.with_name(path.name + ".lock")):
            if not path.exists():
                return {}
            raw: dict[str, dict[str, str | None]] = json.loads(path.read_text(encoding="utf-8") or "{}")
            return {
                decision_id: HumanDecision(
                    option_id=fields["option_id"], responder=fields.get("responder"), reason=fields.get("reason")
                )
                for decision_id, fields in raw.items()
            }

    def _store_answer(self, decision_id: str, answer: HumanDecision) -> None:
        path = self._answers_path
        with evidence_mod.file_lock(path.with_name(path.name + ".lock")):
            raw: dict[str, dict[str, str | None]] = {}
            if path.exists():
                raw = json.loads(path.read_text(encoding="utf-8") or "{}")
            raw[decision_id] = {
                "option_id": answer.option_id,
                "responder": answer.responder,
                "reason": answer.reason,
            }
            path.write_text(json.dumps(raw), encoding="utf-8")
