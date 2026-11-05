"""The real `ForgePort` adapter (ADR-0007): the GitHub REST API, read-only, two calls.

1. `GET /repos/{owner}/{repo}/pulls/{pr_number}` -> the live `head.sha`. This is the only
   place a head commit enters the system for `ci-green-on-head` — it is read from the forge,
   never accepted as a parameter (`delivery/forge/port.py`'s module docstring).
2. `GET /repos/{owner}/{repo}/actions/runs?head_sha=<that sha>` -> every workflow run that has
   ever executed on that exact commit. Filtered to runs whose own `head_sha` actually equals
   the one just resolved (PRO-38: never assume the query parameter did the filtering — see
   `_latest_required_run`) and to the configured `required_workflow`, then to the one with the
   highest `run_number` — GitHub does not document run ordering in this listing, and
   `run_number` is the one monotonically increasing field every run carries, so it is what
   "latest" means here rather than list order or `created_at` string comparison.

Both reads are demonstrated under the fine-grained PAT this programme holds (`Actions:
read-only`, `Contents`/`Pull requests: read-write`) — see PRO-34's brief, section 4. Neither
needs the `Checks` permission this credential does not have.

Repository and the required workflow are constructor arguments, sourced by the caller from
`.delivery/config.yaml` (ADR-0004) — never read from an environment variable or a
runner-supplied document by this module itself.

No retry/backoff beyond the one `timeout_seconds`: an unavailable forge resolves to `blocked`
via `ForgeUnavailable`, which is already the correct, honest answer (PRO-34 brief, section 3)
— resilience engineering here would only delay reaching an outcome that is already right.

`urlopen` is an injectable seam, not `urllib.request.urlopen` called directly, for the same
reason `adapters/paperclip/transport.py` takes the same shape: `tools/test_github_forge.py`
drives this class itself against scripted HTTP responses (a fake `urlopen`), not a stub that
replaces this class — a stub can never catch this class sending the wrong request or
misreading a response.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Callable

from delivery.forge.port import ForgePort, ForgeUnavailable, PRHeadCIStatus

TOKEN_ENV_VAR = "GITHUB_TOKEN"
API_BASE = "https://api.github.com"

Urlopen = Callable[[urllib.request.Request], Any]


def _env_token() -> str:
    token = os.environ.get(TOKEN_ENV_VAR)
    if not token:
        raise ForgeUnavailable(f"adapters.github.forge: environment variable {TOKEN_ENV_VAR} is not set")
    return token


class GitHubForge(ForgePort):
    name = "github"

    def __init__(
        self,
        *,
        owner: str,
        repo: str,
        required_workflow: str,
        timeout_seconds: float = 15.0,
        urlopen: Urlopen | None = None,
    ) -> None:
        if not owner or not repo:
            raise ValueError("GitHubForge: owner and repo are both required")
        if not required_workflow:
            raise ValueError("GitHubForge: required_workflow is required")
        self._owner = owner
        self._repo = repo
        self._required_workflow = required_workflow
        self._timeout = timeout_seconds
        self._urlopen = urlopen or urllib.request.urlopen
        self.repository = f"{owner}/{repo}"

    def _get(self, path: str) -> Any:
        request = urllib.request.Request(f"{API_BASE}{path}", method="GET")
        request.add_header("Authorization", f"Bearer {_env_token()}")
        request.add_header("Accept", "application/vnd.github+json")
        request.add_header("X-GitHub-Api-Version", "2022-11-28")
        try:
            with self._urlopen(request, timeout=self._timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            # Never includes the token: HTTPError's own message/body may echo request
            # headers back on some error paths, so only the status and path are reported.
            raise ForgeUnavailable(f"adapters.github.forge: GET {path} -> HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise ForgeUnavailable(f"adapters.github.forge: GET {path} -> {exc.reason}") from exc
        except OSError as exc:
            raise ForgeUnavailable(f"adapters.github.forge: GET {path} -> {exc}") from exc
        try:
            return json.loads(raw) if raw else None
        except json.JSONDecodeError as exc:
            raise ForgeUnavailable(f"adapters.github.forge: GET {path} -> unparseable response ({exc})") from exc

    def _resolve_head_sha(self, pr_number: int) -> str:
        payload = self._get(f"/repos/{self._owner}/{self._repo}/pulls/{pr_number}")
        if not isinstance(payload, dict):
            raise ForgeUnavailable(f"adapters.github.forge: PR #{pr_number} response was not an object")
        head_sha = (payload.get("head") or {}).get("sha")
        if not head_sha:
            raise ForgeUnavailable(f"adapters.github.forge: PR #{pr_number} carries no head.sha")
        return str(head_sha)

    def _latest_required_run(self, head_sha: str) -> dict[str, Any] | None:
        """The required workflow's highest-`run_number` entry among runs on exactly `head_sha`.

        PRO-38 hardening: the `?head_sha=` query parameter asks GitHub to filter server-side,
        but this method used to trust that filter completely and match a returned run on
        workflow name/path alone — never re-checking the run's own `head_sha` against the one
        it asked for. A run that comes back on a different commit (a stale index, a query bug,
        a future response shape this adapter has not seen) was treated as if it ran on the live
        head simply because it was in the list GitHub returned for that query. The `head_sha`
        equality check below is independent of the query string: it holds even if the server
        side filter is wrong, absent, or bypassed, which `tools/test_github_forge.py`'s
        mismatched-head-sha case proves by feeding exactly such a run through and asserting it
        is excluded despite otherwise matching on workflow and having the highest `run_number`.
        """
        payload = self._get(
            f"/repos/{self._owner}/{self._repo}/actions/runs?head_sha={head_sha}&per_page=100"
        )
        runs = (payload or {}).get("workflow_runs") if isinstance(payload, dict) else None
        if not isinstance(runs, list):
            raise ForgeUnavailable(
                f"adapters.github.forge: actions/runs for {head_sha} did not carry a workflow_runs list"
            )
        matching = [
            run
            for run in runs
            if isinstance(run, dict)
            and run.get("head_sha") == head_sha
            and (
                run.get("name") == self._required_workflow
                or str(run.get("path", "")).endswith(f"/{self._required_workflow}")
                or run.get("path") == self._required_workflow
            )
        ]
        if not matching:
            return None
        return max(matching, key=lambda run: run.get("run_number") or 0)

    def get_pr_head_ci_status(self, *, pr_number: int) -> PRHeadCIStatus:
        head_sha = self._resolve_head_sha(pr_number)
        run = self._latest_required_run(head_sha)
        if run is None:
            return PRHeadCIStatus(
                head_sha=head_sha,
                workflow=self._required_workflow,
                status=None,
                conclusion=None,
                run_id=None,
                run_attempt=None,
                run_url=None,
            )
        return PRHeadCIStatus(
            head_sha=head_sha,
            workflow=self._required_workflow,
            status=run.get("status"),
            conclusion=run.get("conclusion"),
            run_id=str(run["id"]) if run.get("id") is not None else None,
            run_attempt=run.get("run_attempt"),
            run_url=run.get("html_url"),
        )
