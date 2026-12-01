# Organization-compatible Claude Code execution

Authorized in conversation on 2026-12-01: support the user's existing Claude work subscription, show account/runtime/admin readiness in the dashboard, test a small project through the existing gates, then commit and push verified changes. This follows the earlier bounded Claude adapter; it does not authorize bypassing company policy, creating credentials, deploying or merging.

## Acceptance conditions

1. Team/Enterprise subscription type alone is no longer a rejection. Authentication, external confinement and organization incompatibilities have separate bounded, sanitized diagnostics. Unknown or invalid authentication is not called ready.
2. The complete model CLI and all descendants—including administrator hooks, plugins and helpers—run inside an externally enforced filesystem/network sandbox. Model tools remain disabled and proposed edits are applied only by the validating host. The original source, Git/controller state and unrelated home data cannot be read or changed. Only selected authentication/policy inputs and owned runtime scratch are exposed. Broad Keychain access is not an implicit grant.
3. Native organization policies retain their precedence and startup/refresh behavior. No clean profile, altered managed file, policy omission or unsandboxed retry is used to get around them. Required behavior that is incompatible with confinement stops explicitly and names the administrator action needed without exposing private policy contents.
4. Provider networking is restricted to fixed necessary domains. Arbitrary external addresses, proxy bypass and unrelated loopback services remain denied. No caller-supplied arbitrary domain/command authority is introduced.
5. Doctor and the dashboard show the same startup readiness facts with a concrete next action. Reads and readiness invoke no model. Each actual role call revalidates the runtime; stale startup readiness cannot grant execution authority.
6. Existing snapshot bounds, path/source-drift validation, transactional edits, strict reports, protected Codex checks, candidate evidence, finite role/fix budgets and exact human scope/acceptance gates remain intact.
7. Independent fixtures exercise malicious CLI/hook descendants, unknown private home data, original/controller metadata, forbidden networking, policy incompatibility, timeout cleanup and secret-free diagnostics. Real supported-platform observations remain separate from fixture model reports.
8. A separate disposable real-account project exercises proposal, exact scope review, engineering, frozen checks, browser evidence and independent QA within finite bounds. Generated product-scope approval and candidate acceptance remain real user decisions; neither is fabricated to finish the test.

Initial platform target is macOS, where the actual work account exists. Other platforms require separate evidence. Preserve all existing products, Alpha Notes and local factory state. Larger enterprise gateways, arbitrary policy execution exemptions, new credentials and administrator configuration changes are outside this slice. Account/provider limits and any genuine administrator prerequisite remain explicit in the handoff.

## Observed bootstrap recovery repair

The first approved lead attempt stopped before producing a proposal because native Claude used its shared temp path despite TMPDIR. Keep that failed attempt and its consumed slot. Set the documented CLAUDE_CODE_TMPDIR to owned scratch; do not grant the shared directory.

The existing recover command also refused a completed, unchanged-source lead bootstrap failure because there was neither interrupted work nor source drift. Permit explicit recovery only before scope/proposal/approval, for a recorded failed lead attempt whose source is unchanged and whose process completion and absence are verified. Reason and stopped confirmation remain required, limits/attempts remain cumulative, and recovery starts no model. A separate resume requests the next proposal attempt. This does not open retries for completed engineering, QA, accepted candidates or exhausted budgets.
