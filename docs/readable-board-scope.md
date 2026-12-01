# Readable project progress and task workspace

The user approved the recommendation to make project progress and required decisions understandable at a glance. This is a presentation and read-only projection improvement to the local factory. Existing task, profile, scope, extension, recovery and candidate authority remain unchanged.

## Acceptance conditions

1. Opening a project immediately answers **Completed**, **Working now**, **Needs you** and **Up next**, with clear empty states. Task titles are primary; technical run identifiers remain available in secondary history/details.
2. Each item explains its actual state, a concise relevant outcome/current activity, its next action and what that action starts or records. Explicit operator priority still orders queued tasks. Recorded update times do not imply a worker is live.
3. A selected task offers **Overview**, **Activity** and **Changes & verification**. Overview explains the problem, desired outcome, what has happened and the next decision; Activity retains existing live progress; verification distinguishes observed host checks, QA reports, acceptance and limitations.
4. Completion requires the canonical accepted coordinator run. Summaries and changed files from a role report are labelled as reported. Do not invent test counts, historical Git diffs, implementation success from planning prose, or green verification from obsolete rounds/candidates.
5. Preserve historical attempts and unlinked runs without presenting superseded blocked attempts as current unfinished task work. Do not rewrite or hide original statuses, scopes, budgets or evidence.
6. Preserve existing project creation/intake, Add/edit/save/Plan, profile adoption and exact scope/extension/candidate controls. Saving and navigation never start agents. Plan opens observed activity without hijacking subsequent navigation.
7. Polling preserves selected workspace/tab, output position and disclosures, typed approval fields and unsaved task text, including saves with whitespace and in-flight edits. Tabs support keyboard and narrow layouts. Project switching keeps task data and input isolated.
8. Project summaries and verification projections are safe read-only views. Preserve capability, Host/Origin and protected metadata boundaries; no command generation, executor creation, replay or real product mutation on reads.

## Delivery and verification

Use the product-lead/engineer/independent-QA responsibilities in TEAM.md. Verify projection logic and HTTP boundaries using disposable fixtures; inspect desktop and narrow browser layouts in one primary batch, correct concrete defects and confirm once. Actual product inspection remains read-only. Update usage, current status and product-to-framework feedback. No commit, push, merge, deployment, publication or Paperclip action is included.
