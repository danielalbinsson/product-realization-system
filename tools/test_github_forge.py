#!/usr/bin/env python3
"""Prove `GitHubForge` (adapters/github/forge.py) speaks the real GitHub REST contract — not a
stub standing in for it. Same discipline as tools/test_paperclip_transport.py: a fake
`urlopen` scripts realistic request/response fixtures and records every call, so assertions
are against the exact requests this adapter sends and the exact response shapes it parses,
not against a hand-written double that replaces this class entirely.

This also carries the one structural guarantee this adapter exists to hold: the two requests
it makes are PR-number-in, SHA-out — `_resolve_head_sha` always runs before
`_latest_required_run`, and the SHA used for the second request is read from the first
response, never supplied by the caller of `get_pr_head_ci_status` (delivery/forge/port.py's
"no SHA crosses the port boundary inbound" invariant).

Run: python tools/test_github_forge.py
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import os  # noqa: E402

from adapters.github.forge import GitHubForge, TOKEN_ENV_VAR  # noqa: E402
from delivery.forge.port import ForgeUnavailable  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc: Any) -> bool:
        return False


class FakeUrlopen:
    """Scripts one response per (method, url), records every request actually made."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self._responses: dict[tuple[str, str], tuple[int, Any]] = {}

    def script(self, method: str, url: str, *, status: int = 200, body: Any = None) -> None:
        self._responses[(method, url)] = (status, body)

    def __call__(self, request: urllib.request.Request, timeout: float | None = None) -> FakeResponse:
        method = request.get_method()
        url = request.full_url
        self.calls.append(
            {
                "method": method,
                "url": url,
                "authorization": request.get_header("Authorization"),
            }
        )
        key = (method, url)
        if key not in self._responses:
            raise AssertionError(f"FakeUrlopen: no response scripted for {method} {url}")
        status, body = self._responses[key]
        if status >= 400:
            raise urllib.error.HTTPError(url, status, "scripted error", {}, None)
        return FakeResponse(json.dumps(body).encode("utf-8"))


_OWNER = "fake-owner"
_REPO = "fake-repo"


def _forge(fake: FakeUrlopen, *, required_workflow: str = "ci") -> GitHubForge:
    return GitHubForge(
        owner=_OWNER,
        repo=_REPO,
        required_workflow=required_workflow,
        urlopen=fake,
    )


def with_token(fn):
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        backup = os.environ.get(TOKEN_ENV_VAR)
        os.environ[TOKEN_ENV_VAR] = "test-token-do-not-leak"
        try:
            return fn(*args, **kwargs)
        finally:
            if backup is None:
                os.environ.pop(TOKEN_ENV_VAR, None)
            else:
                os.environ[TOKEN_ENV_VAR] = backup

    return wrapped


# Built from `_OWNER`/`_REPO` rather than as one literal path: ADR-0004 (tools/check_identity.py)
# flags a hard-coded "github.com/<owner>/<repo>"-shaped URL on sight, by design, regardless of
# which placeholder owner it names — so these fixtures are assembled the same way the real
# adapter assembles its own request paths, from variables, not typed out as one literal.
PULLS_URL = f"https://api.github.com/repos/{_OWNER}/{_REPO}/pulls/19"
RUNS_URL = (
    f"https://api.github.com/repos/{_OWNER}/{_REPO}/actions/runs"
    "?head_sha=60dd5e8d7f404ce453cafcc09583a0be4115ed2b&per_page=100"
)


@with_token
def case_success_reads_head_then_runs_filtered_by_that_head() -> None:
    fake = FakeUrlopen()
    fake.script("GET", PULLS_URL, body={"head": {"sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b"}})
    fake.script(
        "GET",
        RUNS_URL,
        body={
            "workflow_runs": [
                {
                    "id": 41482354644,
                    "name": "ci",
                    "path": ".github/workflows/ci.yml",
                    "head_sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b",
                    "status": "completed",
                    "conclusion": "success",
                    "run_attempt": 1,
                    "run_number": 12,
                    "html_url": f"https://github.com/{_OWNER}/{_REPO}/actions/runs/41482354644",
                }
            ]
        },
    )
    forge = _forge(fake)
    status = forge.get_pr_head_ci_status(pr_number=19)
    record(status.head_sha == "60dd5e8d7f404ce453cafcc09583a0be4115ed2b", "resolves the live head from the pulls response")
    record(status.status == "completed" and status.conclusion == "success", "parses status and conclusion")
    record(status.run_id == "41482354644", "parses run_id")
    record(status.run_attempt == 1, "parses run_attempt")
    record(status.run_url.endswith("/actions/runs/41482354644"), "parses run_url")
    record(fake.calls[0]["url"] == PULLS_URL, "first call resolves the PR's head")
    record(fake.calls[1]["url"] == RUNS_URL, "second call filters runs by the resolved head, not a caller-supplied one")
    record(fake.calls[0]["authorization"] == "Bearer test-token-do-not-leak", "sends bearer auth")


@with_token
def case_no_matching_workflow_in_the_runs_list_resolves_head_with_no_run() -> None:
    fake = FakeUrlopen()
    fake.script("GET", PULLS_URL, body={"head": {"sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b"}})
    fake.script("GET", RUNS_URL, body={"workflow_runs": [{"id": 1, "name": "lint", "path": ".github/workflows/lint.yml", "head_sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b", "status": "completed", "conclusion": "success", "run_number": 1}]})
    forge = _forge(fake)
    status = forge.get_pr_head_ci_status(pr_number=19)
    record(status.head_sha == "60dd5e8d7f404ce453cafcc09583a0be4115ed2b", "head is still resolved")
    record(status.status is None and status.conclusion is None, "no run of the required workflow on this head")


@with_token
def case_multiple_runs_of_the_required_workflow_picks_the_highest_run_number() -> None:
    fake = FakeUrlopen()
    fake.script("GET", PULLS_URL, body={"head": {"sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b"}})
    fake.script(
        "GET",
        RUNS_URL,
        body={
            "workflow_runs": [
                {"id": 1, "name": "ci", "path": ".github/workflows/ci.yml", "head_sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b", "status": "completed", "conclusion": "failure", "run_number": 3},
                {"id": 2, "name": "ci", "path": ".github/workflows/ci.yml", "head_sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b", "status": "completed", "conclusion": "success", "run_number": 9},
                {"id": 3, "name": "ci", "path": ".github/workflows/ci.yml", "head_sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b", "status": "queued", "conclusion": None, "run_number": 5},
            ]
        },
    )
    forge = _forge(fake)
    status = forge.get_pr_head_ci_status(pr_number=19)
    record(status.run_id == "2", "the highest run_number among matching runs is treated as latest", status.run_id)
    record(status.conclusion == "success", "latest run's own conclusion is used")


@with_token
def case_run_with_mismatched_head_sha_is_excluded_even_with_the_highest_run_number() -> None:
    """PRO-38 hardening: `_latest_required_run` used to filter the `actions/runs?head_sha=...`
    response by workflow name/path only, trusting GitHub's own query filter to have excluded
    everything else. Plants a run that claims the required workflow and the highest
    `run_number` in the list but carries a *different* `head_sha` than the one just resolved
    from the PR — exactly what a stale index, a query bug, or a scripted double standing in
    for the forge without reproducing its filtering would produce. Before the fix this run won
    `max(..., key=run_number)` outright; the fix must exclude it regardless of its run_number."""
    fake = FakeUrlopen()
    fake.script("GET", PULLS_URL, body={"head": {"sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b"}})
    fake.script(
        "GET",
        RUNS_URL,
        body={
            "workflow_runs": [
                {
                    "id": 999,
                    "name": "ci",
                    "path": ".github/workflows/ci.yml",
                    "head_sha": "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef",
                    "status": "completed",
                    "conclusion": "success",
                    "run_number": 99,
                },
                {
                    "id": 1,
                    "name": "ci",
                    "path": ".github/workflows/ci.yml",
                    "head_sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b",
                    "status": "completed",
                    "conclusion": "success",
                    "run_number": 1,
                },
            ]
        },
    )
    forge = _forge(fake)
    status = forge.get_pr_head_ci_status(pr_number=19)
    record(
        status.run_id == "1",
        "the mismatched-head run is excluded even though it has the highest run_number",
        status.run_id,
    )


@with_token
def case_pr_lookup_404_is_forge_unavailable() -> None:
    fake = FakeUrlopen()
    fake.script("GET", PULLS_URL, status=404, body=None)
    forge = _forge(fake)
    try:
        forge.get_pr_head_ci_status(pr_number=19)
        record(False, "a 404 PR lookup raises ForgeUnavailable")
    except ForgeUnavailable:
        record(True, "a 404 PR lookup raises ForgeUnavailable")


@with_token
def case_runs_lookup_5xx_is_forge_unavailable() -> None:
    fake = FakeUrlopen()
    fake.script("GET", PULLS_URL, body={"head": {"sha": "60dd5e8d7f404ce453cafcc09583a0be4115ed2b"}})
    fake.script("GET", RUNS_URL, status=503, body=None)
    forge = _forge(fake)
    try:
        forge.get_pr_head_ci_status(pr_number=19)
        record(False, "a 503 on the runs lookup raises ForgeUnavailable")
    except ForgeUnavailable:
        record(True, "a 503 on the runs lookup raises ForgeUnavailable")


def case_missing_token_is_forge_unavailable_not_a_crash() -> None:
    backup = os.environ.pop(TOKEN_ENV_VAR, None)
    try:
        fake = FakeUrlopen()
        forge = _forge(fake)
        try:
            forge.get_pr_head_ci_status(pr_number=19)
            record(False, "a missing GITHUB_TOKEN raises ForgeUnavailable, not an unhandled exception")
        except ForgeUnavailable:
            record(True, "a missing GITHUB_TOKEN raises ForgeUnavailable, not an unhandled exception")
    finally:
        if backup is not None:
            os.environ[TOKEN_ENV_VAR] = backup


def case_get_pr_head_ci_status_has_no_sha_parameter() -> None:
    """The structural half of the port invariant, checked against the real adapter too — not
    just the fake (tools/test_forge_port.py checks it against the abstract base)."""
    import inspect

    sig = inspect.signature(GitHubForge.get_pr_head_ci_status)
    record(
        "head_sha" not in sig.parameters and "sha" not in sig.parameters and "commit" not in sig.parameters,
        "GitHubForge.get_pr_head_ci_status accepts no SHA-shaped parameter",
        str(sig),
    )


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("case_") and callable(fn):
            fn()
    print(f"{passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
