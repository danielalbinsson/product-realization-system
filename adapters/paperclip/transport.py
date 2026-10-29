"""What the Paperclip adapter needs from the control plane, and the one implementation of it
that actually speaks HTTP.

`PaperclipTransport` is the seam the adapter is tested against: `tools/test_orchestration_port.py`
exercises `PaperclipAdapter` with a stub transport, so the port contract suite never makes a
network call (M1-3 scope: no network in tests). `tools/test_paperclip_transport.py` is the
companion suite for this module specifically: it drives `HttpPaperclipTransport` itself
against realistic HTTP request/response fixtures (a fake `urlopen`, not a transport-level
stub), because a stub that replaces this class can never catch this class getting the wire
contract wrong. `HttpPaperclipTransport` is the real thing, used when this adapter actually
runs inside a Paperclip agent.

Config comes from the environment, read at call time, never hard-coded and never logged:
`PAPERCLIP_API_URL`, `PAPERCLIP_API_KEY`, `PAPERCLIP_COMPANY_ID`. A missing variable raises
with the variable *name* in the message, never a value — nothing here ever formats a header
or a credential into an exception, a print, or a log line.

## The decision contract (PRO-4 review finding)

The first version of this file invented a `POST /api/companies/{id}/decisions` call with
fields (`issueIds`, `ruleKey`, `selectedOptionId`) that do not exist on the installed
Paperclip control plane — it was a guess, shaped like a plausible REST API, never checked
against the real one. The real contract, taken from this agent's own installed `paperclip`
skill (`skills/paperclip/SKILL.md` and `references/api-reference.md`, which is what every
Paperclip-hosted agent in this company actually runs against):

- Standalone `POST /api/companies/{companyId}/decisions` is for effects that span *other*
  issues or must stand alone from one thread (reassigning a different issue, clearing a
  blocker elsewhere). Its own worked example carries no `issueIds` field at all.
- "Routing rule: same issue → issue-thread interaction; other issues or bundles → decision."
  `request_human_decision` binds its decision to the *current* work item — same issue — so
  the right primitive is an **issue-thread interaction**: `POST /api/issues/{issueId}/interactions`.
- Of the five interaction kinds, `request_confirmation` is strictly binary (accept/reject)
  and `request_checkbox_confirmation` is a subset-select, not a pick-one-of-N. The port's
  `DecisionOption` (arbitrary `id`/`label` pairs, any count ≥ 1) matches `ask_user_questions`
  with one `single_select` question and `options: [{id, label}, ...]` — that kind is the only
  one whose wire shape is "offer N labelled options, get back which one was picked."
- Resolution happens through `POST .../interactions/{id}/respond`, not a bespoke "resolve"
  call, and status is read back via `GET /api/issues/{issueId}/interactions` (list; there is
  no documented single-interaction GET) filtered by id.

**What is verified against documentation versus inferred by convention.** The request shape
above — kind, idempotencyKey, payload.questionSet — has worked examples in the installed
skill docs and `tools/test_paperclip_transport.py` asserts the exact body sent.

The *answered* result shape was the open gap in the previous review pass: the skill docs have
no worked example of an answered `ask_user_questions` interaction, and the first version of
`_parse_answered_result` guessed a shape shared with the three kinds that *are* documented
(`selectedOptionIds`, `resolvedByUserId` nested under `result`) — a guess, not a check, and the
PRO-4 review caught it: the test fixture asserted against the parser's own invented field
names, so a green suite proved nothing about compatibility.

This pass corrects it against the actual persisted shape, read directly from the installed
Paperclip control plane's interaction-resolution source (the `answerQuestions` transaction and
`normalizeQuestionAnswers` in its issue-thread-interactions service). Two things were wrong:

1. Each answer is `{"questionId", "optionIds", "otherText"?}` — the field is `optionIds`, not
   `selectedOptionIds`, and it lives per-answer, matched by `questionId` against the question
   this transport asked (`_DECISION_QUESTION_ID`), not blindly taken as `answers[0]`.
2. `resolvedByAgentId` / `resolvedByUserId` are columns on the interaction row itself, set
   outside the `result` transaction payload — not fields inside `result`. The previous code
   read `result.get("resolvedByUserId")`, which the real response never populates.

The server enforces at most one `optionIds` entry for a `single`-selection, `required`
question (`normalizeQuestionAnswers` raises `"only allows one answer"` on the create/respond
path if more than one is sent), so a well-formed response should carry exactly one — but this
parser still checks that itself rather than assuming the server-side invariant always holds by
the time it reaches here, and raises a named error if it does not.

## Decision-attempt identity: what `idempotencyKey` is derived from (PRO-18)

Paperclip deduplicates interactions on `idempotencyKey`: posting the same key twice returns
the interaction that already exists rather than creating a second one. That makes the key's
*derivation* a correctness question, because it is the control plane's entire definition of
"this is the same decision you already asked".

The first version derived it from the question's content — a digest of the prompt and the
option ids. Both of the things that can go wrong, did:

- **A retry looked new to us.** The platform correctly returned the existing interaction, but
  the port recorded a second `human.decision_requested` against that one id, which
  `tools/validate.py` rejects. An ordinary retry produced an invalid trail.
- **A new attempt looked old to the platform.** `approve-release` asks the same sentence
  every time it is asked. A fresh approval opened after rejection and rework hashed to the
  key of the approval given for the *previous* candidate, so the control plane handed back
  the already-answered card and the release shipped on an approval nobody gave it.

The key is now derived from the caller's `request_key` and the issue id, and from nothing
else. Wording is no longer identity: two attempts that read identically are two cards, and one
attempt retried from ten runs is one card.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.request
from typing import Any, Protocol, Sequence


class PaperclipTransport(Protocol):
    """The three control-plane calls `PaperclipAdapter` makes. Nothing else — adding a
    fourth here is adding a dependency on Paperclip's model, which is the thing ADR-0002
    exists to keep out of the port itself.
    """

    def create_work_item(self, *, title: str, parent_issue_id: str) -> str:
        """Create a subtask/issue under `parent_issue_id`; return its id."""

    def create_decision(
        self, *, issue_id: str, prompt: str, options: Sequence[dict[str, str]], request_key: str
    ) -> str:
        """Open a pending decision bound to `issue_id`; return the decision id.

        `request_key` identifies the decision *attempt* and becomes the interaction's
        idempotency key — see this module's "Decision-attempt identity" section.
        """

    def poll_decision(self, *, decision_id: str, issue_id: str) -> dict[str, Any] | None:
        """`None` while pending. Once resolved: `{"option_id", "responder", "reason"}`.

        `issue_id` is the same one `create_decision` was given: the real listing endpoint is
        issue-scoped (`GET /api/issues/:issueId/interactions`), there is no documented
        single-interaction GET, so a transport cannot look a decision up by id alone.

        Raises if the interaction reached a terminal state that will never produce an
        answer (withdrawn, or the issue closed out from under it) — those are not "still
        pending", and since the M1-10 amendment removed the poll loop, `None` no longer
        times out: a dead decision returning `None` forever would leave the stage waiting
        for an answer nobody can give, on every run, indefinitely. Raising is the only thing
        that distinguishes "not answered yet" from "never will be".
        """


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"adapters.paperclip: environment variable {name} is not set")
    return value


_DECISION_QUESTION_ID = "decision"


def _stable_key(request_key: str) -> str:
    """A deterministic, wire-safe fragment for an idempotency key.

    Digested rather than passed through: a caller's request key is free-form text that may be
    long, or carry characters an idempotency key should not have to survive, and a digest is
    neither. sha256 and not `hash()` because `hash()` is salted per-process (`PYTHONHASHSEED`)
    and would mint a new key — and a duplicate card — on every retry from a fresh process,
    which is the only kind of retry this system has.

    What goes in is the request key *only*. It used to be the prompt and option ids, which
    made the platform's notion of "the same decision" mean "the same wording" — so a retry
    and a genuinely new approval of a reworked release were indistinguishable to it (PRO-18).
    """
    return hashlib.sha256(request_key.encode("utf-8")).hexdigest()[:32]


class HttpPaperclipTransport:
    """Speaks to the real Paperclip control plane over HTTP. Never constructed in a test —
    see `adapters/paperclip/transport.py`'s module docstring.
    """

    def __init__(self, *, timeout_seconds: float = 30.0) -> None:
        self._timeout = timeout_seconds

    def _base_url(self) -> str:
        base = _env("PAPERCLIP_API_URL").rstrip("/")
        if base.endswith("/api"):
            base = base[: -len("/api")]
        return base

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self._base_url()}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Authorization", f"Bearer {_env('PAPERCLIP_API_KEY')}")
        request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            # Deliberately not including request headers or body in the message: both can
            # carry the bearer token or a human's answer text.
            raise RuntimeError(f"adapters.paperclip: {method} {path} -> HTTP {exc.code}") from exc
        return json.loads(raw) if raw else {}

    def create_work_item(self, *, title: str, parent_issue_id: str) -> str:
        company_id = _env("PAPERCLIP_COMPANY_ID")
        result = self._request(
            "POST",
            f"/api/companies/{company_id}/issues",
            {"title": title, "parentId": parent_issue_id},
        )
        return result["id"]

    def create_decision(
        self, *, issue_id: str, prompt: str, options: Sequence[dict[str, str]], request_key: str
    ) -> str:
        # Issue-scoped as well as key-scoped: the same request key used against two issues is
        # two decisions, and the key alone would collapse them.
        idempotency_key = "decision:{}:orchestration-port:{}".format(issue_id, _stable_key(request_key))
        result = self._request(
            "POST",
            f"/api/issues/{issue_id}/interactions",
            {
                "kind": "ask_user_questions",
                "idempotencyKey": idempotency_key,
                "title": prompt,
                "payload": {
                    "version": 1,
                    "questionSet": {
                        "schema": "paperclip.question_set.v1",
                        "questions": [
                            {
                                "id": _DECISION_QUESTION_ID,
                                "prompt": prompt,
                                "answerMode": "single_select",
                                "required": True,
                                "options": [{"id": o["id"], "label": o["label"]} for o in options],
                            }
                        ],
                    },
                },
            },
        )
        return result["id"]

    def poll_decision(self, *, decision_id: str, issue_id: str) -> dict[str, Any] | None:
        listing = self._request("GET", f"/api/issues/{issue_id}/interactions")
        interactions = listing.get("interactions", listing if isinstance(listing, list) else [])
        interaction = next((i for i in interactions if i.get("id") == decision_id), None)
        if interaction is None:
            raise RuntimeError(f"adapters.paperclip: decision {decision_id!r} was not found")

        status = interaction.get("status")
        if status == "pending":
            return None
        if status == "answered":
            return self._parse_answered_result(decision_id, interaction)
        if status == "withdrawn":
            reason = (interaction.get("result") or {}).get("reason")
            raise RuntimeError(
                f"adapters.paperclip: decision {decision_id!r} was withdrawn"
                + (f" ({reason})" if reason else "")
            )
        raise RuntimeError(
            f"adapters.paperclip: decision {decision_id!r} reached terminal status {status!r} "
            "without an answer (issue closed, or the interaction expired)"
        )

    def _parse_answered_result(self, decision_id: str, interaction: dict[str, Any]) -> dict[str, Any]:
        """Parse an answered `ask_user_questions` interaction — see this module's docstring
        for what this is checked against (the installed control plane's own
        `answerQuestions`/`normalizeQuestionAnswers` persistence code) and what changed from
        the previous, unverified version.

        `interaction` is the full interaction row, not just its `result`: `resolvedByAgentId`
        and `resolvedByUserId` are resolved on the row itself, not nested under `result`.
        """
        result = interaction.get("result") or {}
        answers = result.get("answers")
        if not isinstance(answers, list) or not answers:
            raise RuntimeError(
                f"adapters.paperclip: decision {decision_id!r} answered with no parseable "
                f"'answers' in its result ({sorted(result.keys())})"
            )
        matching = [a for a in answers if isinstance(a, dict) and a.get("questionId") == _DECISION_QUESTION_ID]
        if len(matching) != 1:
            present = [a.get("questionId") for a in answers if isinstance(a, dict)]
            raise RuntimeError(
                f"adapters.paperclip: decision {decision_id!r} expected exactly one answer for "
                f"questionId {_DECISION_QUESTION_ID!r}, found {len(matching)} (questionIds present: {present})"
            )
        answer = matching[0]
        option_ids = answer.get("optionIds")
        if not isinstance(option_ids, list) or len(option_ids) != 1:
            found = option_ids if isinstance(option_ids, list) else None
            raise RuntimeError(
                f"adapters.paperclip: decision {decision_id!r} answer must carry exactly one "
                f"selected option in 'optionIds' for a single-select decision, found {found!r} "
                f"({sorted(answer.keys())})"
            )
        return {
            "option_id": option_ids[0],
            "responder": interaction.get("resolvedByUserId") or interaction.get("resolvedByAgentId"),
            "reason": answer.get("otherText") or None,
        }
