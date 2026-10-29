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
skill docs and `tools/test_paperclip_transport.py` asserts the exact body sent. The *answered*
result shape does not: `request_confirmation`, `request_checkbox_confirmation`, and
`request_item_verdicts` each have a documented result JSON in the skill reference, but
`ask_user_questions` does not. The parsing below (`_parse_answered_result`) follows the same
pattern those three documented kinds use (a `result` object keyed by the question/option ids),
and raises a named, undisguised error if a real response doesn't match that shape, rather than
silently misreading a field — but it has not been exercised against a real answered
`ask_user_questions` interaction. That gap is real and is called out again on
`PaperclipAdapter._do_request_human_decision`; closing it needs one live run before M2 wires
a stage runner to this adapter.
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

    def create_decision(self, *, issue_id: str, prompt: str, options: Sequence[dict[str, str]]) -> str:
        """Open a pending decision bound to `issue_id`; return the decision id."""

    def poll_decision(self, *, decision_id: str, issue_id: str) -> dict[str, Any] | None:
        """`None` while pending. Once resolved: `{"option_id", "responder", "reason"}`.

        `issue_id` is the same one `create_decision` was given: the real listing endpoint is
        issue-scoped (`GET /api/issues/:issueId/interactions`), there is no documented
        single-interaction GET, so a transport cannot look a decision up by id alone.

        Raises if the interaction reached a terminal state that will never produce an
        answer (withdrawn, or the issue closed out from under it) — those are not "still
        pending" and silently returning `None` forever would hang `request_human_decision`'s
        poll loop until its timeout for a decision that is already known to be dead.
        """


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"adapters.paperclip: environment variable {name} is not set")
    return value


def _stable_key(option_ids: Sequence[str], prompt: str) -> str:
    """A deterministic fragment for an idempotency key. `hash()` is salted per-process
    (`PYTHONHASHSEED`), so it would mint a new key — and a duplicate card — on every retry
    from a fresh process; this must be stable across processes for retries to dedupe."""
    digest = hashlib.sha256("␟".join([prompt, *option_ids]).encode("utf-8")).hexdigest()
    return digest[:16]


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

    def create_decision(self, *, issue_id: str, prompt: str, options: Sequence[dict[str, str]]) -> str:
        question_id = "decision"
        idempotency_key = "decision:{}:orchestration-port:{}".format(
            issue_id, _stable_key([o["id"] for o in options], prompt)
        )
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
                                "id": question_id,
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
            return self._parse_answered_result(decision_id, interaction.get("result") or {})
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

    def _parse_answered_result(self, decision_id: str, result: dict[str, Any]) -> dict[str, Any]:
        """Parse an `ask_user_questions` answered result.

        Not confirmed against a real response — see this module's docstring. Follows the
        shape `request_item_verdicts` and `request_checkbox_confirmation` document: results
        keyed by the ids the request named (`questionId`, `selectedOptionIds`). Raises by
        name rather than guessing when a real response doesn't match.
        """
        answers = result.get("answers")
        if not isinstance(answers, list) or not answers:
            raise RuntimeError(
                f"adapters.paperclip: decision {decision_id!r} answered with no parseable "
                f"'answers' in its result ({sorted(result.keys())})"
            )
        answer = answers[0]
        selected = answer.get("selectedOptionIds")
        if not isinstance(selected, list) or not selected:
            raise RuntimeError(
                f"adapters.paperclip: decision {decision_id!r} answer carried no "
                f"'selectedOptionIds' ({sorted(answer.keys())})"
            )
        return {
            "option_id": selected[0],
            "responder": result.get("resolvedByUserId") or result.get("resolvedByAgentId"),
            "reason": answer.get("reason") or result.get("reason"),
        }
