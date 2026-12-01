# Timeout-fixture repair: verification

Date: 2026-11-25. Authorized by the user's request to complete the three recommended next items.

The unchanged baseline timeout test previously assumed that a Python fixture could start, read its input, launch a descendant and emit a protocol event within 0.2 seconds. It failed before its descendant check, including against exact baseline files. The repair changes only `tools/test_codex_executor.py`; the production adapter and execution port are unchanged.

The test now sends the actual prompt and waits up to five seconds for a descendant readiness record written after that child installs its SIGTERM-ignore handler. It then calls the original `communicate` with the original 0.2-second deadline. It retains timeout, thread/protocol, log and completed-process assertions, and requires the descendant's delayed survivor marker to remain absent. Failure paths kill the group and reap the parent with bounded waits.

Independent QA ran `.venv/bin/python tools/test_codex_executor.py`: **21 tests passed**, exit 0, in 2.010 seconds. It independently replaced group cleanup in memory with parent-only termination; the repaired test failed at the expected survivor-marker assertion. This confirms the cleanup coverage actually observes a running descendant. No weakened assertion or passing early-exit substitute was used.

Reviewed test SHA256: `caa80ebd7dba7336370798d397d62487fde8167670f1135d66e5866b7f979f3e`.

The coordinating agent then ran all existing 38 framework validation/test scripts: `tools/check_identity.py`, `tools/check_containment.py`, `tools/check_ci_coverage.py`, `tools/validate.py` and every `tools/test_*.py`. **All 38 passed**, exit 0. Private per-script logs and the summary are retained in the local `timeout-repair-validation-*` temporary directory. The earlier 37/38 result remains documented in [continuation QA](work-continuation-qa.md); it was not overwritten.

Independent QA found no blockers. This is local subprocess/fixture evidence, not hosted CI or verification on another operating system. No runtime permissions, credentials, new dependencies, Paperclip, publication or product source changes were involved.
