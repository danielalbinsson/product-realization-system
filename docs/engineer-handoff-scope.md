# Separate implementation handoff from pending verification

## Authority and observed problem

The user explicitly approved this focused system handoff fix after previously asking to avoid unrelated system changes. Preserve NoShitSherlock's Copy PID source, approved scope, recorded attempts and evidence. Verify the existing candidate, then prepare an exact capacity-extension proposal for the user's later decision. This authorization includes no new model call, extension approval, automatic resume, product code change, criterion waiver, push, merge or deployment.

Read-only inspection of the saved Copy PID run found five charged calls: one lead and four engineer invocations, zero of one allowed fix rounds, approved scope, and no recorded frozen host checks or QA. The last engineer claims `status=implemented` while `blockers` contains pending native paste/visible-confirmation observations and pending frozen formatting/Clippy/test results. These are reported claims, not independently verified test results. The coordinator currently blocks on any engineer blockers before reaching host checks, so ordinary prerequisite resume repeated engineering until the five-call limit.

The product's current Git diff includes earlier uncommitted work; it is not evidence that every diff entry belongs to Copy PID. This slice does not edit or reinterpret that source history. The applicable current candidate, definition/check recipe, scope approval and original reports remain the authority for verification and extension preparation.

## Decision

Introduce only a bounded structured `verification_pending` field for fresh engineer handoffs. New provider-facing output is strict and includes the field, even when empty. Preserve legacy report validation/readability without inserting absent fields or changing stored report bytes/digests.

`blockers` continues to mean an actual obstacle to completing implementation. A fresh `implemented` report with `blockers=[]` can list pending frozen host checks, QA or native observations in `verification_pending`; it advances through the existing host-check and evidence/QA gates. The new field does not say verification passed, grant a capability or authorize extra commands. Genuine implementation blockers still stop progression.

A fresh contradictory `implemented` plus nonempty `blockers` report is an actionable protocol failure, not an ordinary prerequisite that invites another blind engineer loop. Do not ignore blockers by keyword, parse their prose to infer readiness, move old text automatically into the new field, reinterpret a historical report or claim unobserved evidence passed. This fix changes the output contract and its handling, not the original product acceptance requirements.

## Acceptance conditions

| ID | Criterion |
| --- | --- |
| E1 | New engineer generation uses a strict schema with bounded `verification_pending`, and instructions distinguish unfinished implementation from later host/QA/native verification. Legacy engineer reports with no new field remain valid/readable and retain exact stored identities. Lead/QA schemas and unrelated workflow features are unchanged. |
| E2 | A fresh implemented handoff with empty real blockers proceeds to the unchanged frozen host checks even when verification is pending. Actual check observations, candidate-bound evidence and independent QA still decide progression/acceptance; the role's pending list or optimistic summary cannot supply a pass. |
| E3 | A genuinely blocked implementation still stops with its actual blocker and no premature checks/QA acceptance. A fresh implemented-plus-blockers contradiction stops with a specific actionable protocol diagnostic and no automatic repeat call or heuristic override. Missing/malformed new output is handled honestly under normal schema/execution failure accounting. |
| E4 | The pending-verification field remains untrusted report data and reaches later review where relevant. It cannot change source/scope/check argv/network policy, grant native automation/access, adopt a new candidate, reset charged calls/fixes or waive required observations. Existing host-verification and repeat-evidence QA safeguards remain active. |
| E5 | Focused fixture tests demonstrate implemented→host checks→normal QA/evidence gating, genuine implementation blocking, contradictory handoff refusal and legacy compatibility. Tests use synthetic roles and real bounded host-check subprocesses where appropriate; no live model, real-product mutation or fabricated human decision is used as proof. |
| E6 | Existing Copy PID verification runs only its approved frozen commands/policy and any separately authorized observed native procedure. Formatting/Clippy/test results and native paste/visible feedback are recorded separately. Missing native observation remains explicitly unverified rather than treated as covered by GUI-event tests or a host test summary. Product source, original reports/scope/attempts and consumed budgets remain unchanged. |
| E7 | After verification, prepare one concrete exact cumulative capacity proposal naming the remaining pending role/work, observed results and unresolved evidence. Preserve the existing five consumed calls and zero consumed fixes. Preparation is reviewable authority metadata only; the user must separately approve its exact hash before any later resume/model invocation. This slice performs neither approval nor resume. |
| E8 | Handoff documentation records the reusable output-contract correction, executed focused checks and practical limits. It distinguishes the actual saved product state, engineer claims, host observations, native evidence and fixture QA. Do not claim the Copy PID feature is accepted or the old run repaired merely because the core contract changed or an extension was prepared. |

## Delivery and limits

Use the existing product lead, engineer and independent QA responsibilities from `TEAM.md`, reusing the existing role guidance/templates. Backend engineering owns the small contract/coordinator change; independent QA reports focused results without modifying the implementation. The coordinating agent owns read-only product verification/preservation checks and the exact extension proposal.

No new lifecycle, generic source-adoption/recovery action, budget policy, acceptance exception, model-provider capability or unrelated schema field is included. Original artifacts remain preserved. A future corrected engineer call and QA/native observation may still need separate user-approved capacity and the normal evidence gates; their success is not inferred in advance.
