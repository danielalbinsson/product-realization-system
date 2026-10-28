"""What the Paperclip adapter needs from the control plane, and the one implementation of it
that actually speaks HTTP.

`PaperclipTransport` is the seam the adapter is tested against: `tools/test_orchestration_port.py`
exercises `PaperclipAdapter` with a stub transport, so the port contract suite never makes a
network call (M1-3 scope: no network in tests). `HttpPaperclipTransport` is the real thing,
used when this adapter actually runs inside a Paperclip agent.

Config comes from the environment, read at call time, never hard-coded and never logged:
`PAPERCLIP_API_URL`, `PAPERCLIP_API_KEY`, `PAPERCLIP_COMPANY_ID`. A missing variable raises
with the variable *name* in the message, never a value — nothing here ever formats a header
or a credential into an exception, a print, or a log line.
"""

from __future__ import annotations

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

    def poll_decision(self, *, decision_id: str) -> dict[str, Any] | None:
        """`None` while pending. Once resolved: `{"option_id", "responder", "reason"}`."""


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"adapters.paperclip: environment variable {name} is not set")
    return value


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
        company_id = _env("PAPERCLIP_COMPANY_ID")
        result = self._request(
            "POST",
            f"/api/companies/{company_id}/decisions",
            {
                "title": prompt,
                "body": prompt,
                "ruleKey": "orchestration_port.request_human_decision",
                "options": [{"id": o["id"], "label": o["label"], "effects": []} for o in options],
                "issueIds": [issue_id],
                "continuationPolicy": "wake_origin_agent",
            },
        )
        return result["id"]

    def poll_decision(self, *, decision_id: str) -> dict[str, Any] | None:
        result = self._request("GET", f"/api/decisions/{decision_id}")
        if result.get("status") != "resolved":
            return None
        return {
            "option_id": result["selectedOptionId"],
            "responder": result.get("resolvedByUserId") or result.get("resolvedByAgentId"),
            "reason": result.get("reason"),
        }
