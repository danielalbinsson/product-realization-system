# Local control room: verification

Date: 2026-11-25. Scope and Review desk direction were explicitly approved by the user. The implementation is local work on `feat/local-control-room`, based on `dbefd4b`; no publication, merge or deployment is implied.

## Result

Independent backend QA found no remaining blockers. The corrected dashboard suite passed **11 tests**. The final Chromium browser pass passed **16 assertions/action observations**, and the full framework run passed **all 39 validation/test scripts**.

This verifies the bounded local dashboard. It does not establish hosted CI, remote access, new-run creation in the GUI, authenticated human identity, fully unattended delivery or verification of a product's live integrations.

## Independent HTTP and authority evidence

An independent read-only QA role exercised its own private `/tmp/dashboard-independent-qa.py` harness against disposable Git projects, real HTTP requests and actual local check subprocesses. Model roles were explicit fixtures. Eight initial scenarios passed in 5.836 seconds. Targeted malformed-request and projection rechecks passed after the engineer's bounded corrections; the final two-case recheck passed in 1.372 seconds. The original repository dashboard suite also passed independently before the added summary regression.

Observed coverage:

| Scope | Evidence |
| --- | --- |
| D1–D2 | Explicit registered projects only; saved scope/check/candidate projections; distinctive private prompts, raw logs and log paths withheld. |
| D3–D4 | Actual HTTP scope approval, candidate acceptance and extension operations called existing coordinator authority. Wrong/stale identifiers, changed source/artifacts, unknown actions and extra fields were refused. |
| D5 | Reads stayed responsive during a deliberately held fixture engineer. Duplicate submission and concurrent target-lock acquisition were refused. |
| D6 | Restart rotated the capability, created no job and preserved synthetic inflight state/call counts without replay. |
| D7 | Loopback binding, capability, exact Host/Origin, JSON mutation policy, security headers and no-CORS checks passed. Malformed targets returned 400. |
| D8 | Traversal/arbitrary file routes and unsafe symlinked/oversized metadata were unavailable. UI source renders project text as text. |
| D9–D10 | Parent browser evidence below complements independent HTTP testing. Actual product projects were inspected read-only; browser mutations used disposable fixtures. |

The new `tools/test_dashboard.py` is registered in the existing CI workflow. Local coverage checks passed; no hosted workflow result is claimed.

## Browser evidence and correction batch

The integrated browser bootstrap failed during setup. Browser QA instead used a transient Playwright installation outside the repository with headless Chromium. No browser automation dependency was added to the product/framework runtime.

Actual project inspection used the registered calendar and process-tool repositories without mutations. The batched captures covered desktop **1440 × 960** and narrow **390 × 844**. Both document widths matched their viewports, and no uncaught page errors were observed.

The first pass found the following issues, fixed together in one correction batch:

| Before | After | Why |
| --- | --- | --- |
| Accepted work displayed its old planning summary | Accepted/awaiting-acceptance work uses QA/engineer reports with an honest status fallback; planning keeps its proposal summary | Avoid contradictory completion claims |
| Skip link scrolled without moving focus into the work area | The main destination is programmatically focusable | Make the keyboard shortcut useful |
| Project labels carried decorative ordinal badges | Project labels contain their names only | Improve navigation and accessible names |

The sole final browser confirmation passed all 16 assertions/action observations:

- Launch capability removed from the visible URL.
- First Tab reaches the skip link; activation moves focus to main work.
- Polling preserves the actor input and its keyboard focus.
- Actor input survives the scope-to-candidate transition.
- Scope approval, real fixture checks and exact candidate acceptance complete through the page.
- Extension preparation, exact approval and separate resume advance pending fixture QA.
- Empty projects show an honest empty state.
- Narrow layout tolerates a long project name without page overflow.
- Narrow selection focuses detail; the back control restores the queue and selected-row focus.
- Reduced-motion preference is active and control transition duration is zero.
- No uncaught browser errors occurred.

Private scripts, result JSON and screenshots are retained in the local `delivery-browser-qa-*` temporary directory. Real launch capabilities, raw prompts/logs and screenshots containing local filesystem paths are not committed here. Disposable fixture servers were stopped; the actual local dashboard was left running for the user.

Impeccable's one mechanical detector pass reported quality warnings for compact 10px status/code/path metadata and the warm canvas. The warm palette is the user's selected direction; body copy is larger than that metadata. These warnings are retained rather than described as a clean detector run. A comprehensive screen-reader/contrast/zoom audit, touch-device test and cross-browser certification were not performed. No extra open-ended visual-polish loop followed the final confirmation.

## Final source identities

| File | SHA256 |
| --- | --- |
| `delivery/dashboard.py` | `1405e79904a3a95f9519536a42c9750f2a86cc835963143e8c755826d947d7bd` |
| `delivery/dashboard_assets/index.html` | `253a71084077065fddc25c685e7ebf603d80096181e71ceb0ae2788000a906d3` |
| `delivery/dashboard_assets/app.js` | `6265d89509ffa714aeb0cf796547d1e58026893d59b54f6ccf3a59c642821bbd` |
| `delivery/dashboard_assets/style.css` | `5854c372a4b64014f5fcd0b223effef0c7b7623931a7f1c28ee3919606aa7166` |
| `delivery/cli.py` | `84786fbacb4143b2f5aadbfbd96d9d0522397cba043f7d9abffba88ef5f72c83` |
| `tools/test_dashboard.py` | `fa7c25c9d582213bcc78e15f1290758955033ec16868d3cd3daf151c891ebe51` |
| `.github/workflows/ci.yml` | `1d8e62cdd3822c14b82b373e82d519bbc56a1cb5e7d0e72d75ac4e8b62056723` |

## Full local verification

The coordinator ran `tools/check_identity.py`, `tools/check_containment.py`, `tools/check_ci_coverage.py`, `tools/validate.py` and every `tools/test_*.py`, sequentially. All **39 scripts passed**, exit 0. Per-script stdout/stderr and the summary remain in the private `local-dashboard-validation-*` temporary directory. This includes the repaired adapter tests, existing coordinator regressions and the new dashboard tests. JavaScript syntax, changed-document links and whitespace were also checked locally.

No production coordinator/adapter permissions or authority methods were changed by the dashboard. The [accepted second-product feature](family-calendar-reuse-pilot.md) and [timeout repair](timeout-fixture-qa.md) have separate evidence; browser fixtures are not substituted for those real delivery records.
