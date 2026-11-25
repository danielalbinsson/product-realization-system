# Improve the framework through real delivery

Real product work should improve both the product and this reusable delivery system. Use observed failures and repeated manual steps as input; do not invent gaps or claim automation because a checklist was added.

## At each completed delivery slice

1. Capture the observation in the product’s evidence or handoff: what happened, the actual command/behavior, and why it matters.
2. Decide whether it is product-specific or reusable. Keep domain, repository identity and platform-specific settings in the target product/configuration. A reusable fix belongs in the core rather than a permanent project override.
3. Apply a small relevant shared improvement when authorized by the task. Record the changed asset and validate it. For code, add an appropriate regression and have independent QA check the framework behavior. Documentation changes should describe the actual current behavior.
4. For larger missing automation, record a follow-up with an evidence link, an observable acceptance condition and the manual boundary that remains. Track it in the product handoff until it becomes a scoped framework change.
5. Report shared contributions alongside the product outcome, including checks and limitations. If no reusable change was warranted, say why; do not manufacture one to fill the report.

## Distinguish progress from completion

Use explicit statuses: **observed**, **implemented**, **verified**, or **deferred**. A recorded lesson is observed; edited guidance is implemented documentation. Only executed checks establish verified executable behavior. A framework fix is not verified merely because product tests passed. A successful lifecycle demonstration does not establish real-product automation or release readiness.

## Lessons to carry into verification

- Verify the packaged artifact people will actually open, not only its source or an intermediate executable. A successful build and an on-disk metadata/signature check do not establish native launch. Preserve the actual artifact identity and observed launch result.
- Renames affect package, executable, bundle/launcher, identifiers, examples, tests and on-disk paths. Verify the complete set while preserving the original names and hashes in historical evidence.
- Native visual checks should cover supported sizes/themes in a bounded batch. Keep framework-level interaction tests distinct from OS input/accessibility automation.
- Process fixtures need explicit child ownership, checked termination/wait outcomes, and bounded cleanup on failure or partial startup. Test context may include legitimate related processes; verify observed relationships rather than incidental array sizes.
- Manual handoffs and repeated harness setup are automation candidates. Record what remains manual and the condition that would prove it automated; do not label hand-driven delivery as an automated run.

Use the existing core/config seam, evidence and human-decision policies. This feedback loop adds no authority to publish, purchase, merge, deploy, start external orchestration, or fabricate approvals.


Observed during the first exact-port pilot: protected checks could run Rust terminal tests but could not bind a loopback TCP fixture. See [local socket verification gap](loopback-check-gap.md). That prerequisite was resolved by the implemented and independently verified opt-in loopback policy; see [QA evidence](loopback-check-qa.md). The original failed probes remain recorded separately.
