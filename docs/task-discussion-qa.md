# Task discovery conversation: independent QA

2026-11-30. **Pass; no blocking findings remain.** Scope: [task discovery conversation](task-discussion-scope.md). This report covers an uncommitted worktree based on `dbefd4bebef926d640999f993709a2647de1faaf`, with exact source hashes in `.git/operator-preflight/task-discussion-qa-001/source-hashes.json`.

## Independent backend and HTTP checks

Ten independent scenarios passed against disposable Git repositories, real loopback HTTP servers and labelled fixture role reports. The original eight ran together; two directed supplements exercised subsequently added editable-draft context and the corrected multibyte body contract.

| Acceptance condition | Test evidence and observed result |
| --- | --- |
| Open/read/reopen without starting work | Conversation creation/list/get invoked no executor and created no task or coordinator run. |
| Bounded conversational role | Each explicit send consumed one read-only product-lead call, used saved transcript and curated project context, and supplied at most a 180-second execution timeout. The 12-call limit refused another send without planning work. |
| Explicit editable task save | Two conversational turns produced proposals only. Explicit saving used operator-edited fields, created one unplanned task and remained idempotent on repeat/reopen. |
| Stale/overlapping/cross-project refusal | Old revisions, duplicate sends, another project’s conversation ID and overlapping dashboard execution were refused. |
| Failure/privacy and no replay | Failed replies retained user messages, consumed the bounded call, exposed no raw adapter error/log sentinel, and allowed another explicit send. Reads never retried. An unfinished reserved turn appeared interrupted and refused send/save; a new conversation remained available. |
| Input/report/storage integrity | Empty/oversized messages, unknown request/report fields, oversized reports, malformed editable drafts and symlink metadata were refused. No outside-file sentinel was exposed. |
| Existing local HTTP authority | Missing capability and missing Origin were refused before model invocation. Prompts used the supplied project context and excluded private role-log sentinels. |
| Editable-draft context | A partially completed operator draft reached labelled unsaved-proposal context. Unsupported keys, excessive field lengths and invalid priority consumed no additional call. |
| Multibyte body contract | A valid approximately 48 KB UTF-8 request with 4,000-character message/problem/outcome fields was accepted. Message and editable draft remained exact. Curated context stayed within 40 KB and disclosed truncation. Run-action body limits were not widened by this check. |

Commands, from the framework root:

```sh
.venv/bin/python .git/operator-preflight/task-discussion-qa-001/independent_qa.py
.venv/bin/python .git/operator-preflight/task-discussion-qa-001/independent_qa.py DiscussionQA.test_optional_editable_draft_context_and_invalid_draft_refusal
.venv/bin/python .git/operator-preflight/task-discussion-qa-001/independent_qa.py DiscussionQA.test_multibyte_message_and_draft_body_preserves_field_contract
```

The first command’s recorded run contained the original eight scenarios; the later methods were added to the same private harness afterward. Logs are `independent-qa.log`, `optional-draft-qa.log` and `multibyte-qa.log`. No fixture role report is claimed as a genuine product delivery or customer research.

## Browser checks

The primary desktop/narrow batch passed **119 observations**: 87 main-flow observations (including 31 unchanged-original-record assertions) and 32 error/navigation observations. One final bounded confirmation passed **36 observations**, including the actual NoShitSherlock surface with GET-only requests.

Coverage included:

- Exploratory starter buttons filled the composer locally; only explicit Send requested a reply.
- Pending replies displayed progress and disabled overlapping sends. Unicode user text, unsent follow-ups and manually edited drafts survived replies, polling, page refresh and saved-conversation reopening.
- Evidence and assumptions were readable; applying a proposal was explicit. Replies did not overwrite draft edits.
- Explicit Save created one task from edited fields, retained a separate Plan task action, and invoked no coordinator action or additional model call. Reopening did not duplicate it.
- Manual task entry remained available. Projects retained separate transcripts and drafts. Delayed completion did not hijack another project view.
- Failed replies retained sent text, hid private errors, gave recovery guidance and never retried on polling. A subsequent explicit question-only reply cleared the old error without inventing a draft.
- Representative desktop/narrow views had no horizontal page overflow or browser errors. Approval/implementation/QA/acceptance actions were never invoked by the chat flow.

| Before | After | Why |
| --- | --- | --- |
| A completed reply banner instructed the operator to open Add task even inside that conversation. | It points to the reply below; outside the conversation it identifies Saved conversations. Saving a task suppresses stale reply-success copy. | The next action reflects where the operator actually is. |
| The saved-conversation navigation and explanatory form copy were cramped. | Navigation has a 24 px top gap and explanatory copy a 10 px gap. | Reading groups are easier to distinguish. |

The primary setup first used an in-memory fixture server from before the optional-draft API update. It refused the newer UI body before any model invocation; restarting the disposable server resolved that harness mismatch. A separate locator assumption was corrected: Playwright’s exact `getByLabel` failed for a selected native dropdown, while its accessibility snapshot named the combobox correctly. Role-based locators matched the actual accessible name. These harness failures are preserved privately and are not reported as application defects.

Preferred Browser setup failed because its `node:process` import is disallowed in this runtime. QA used existing private Playwright 1.58.2 tooling and cached Chromium 1255 after fetching current documentation through Context7. No browser dependency was added to the application. Primary and final scripts, screenshots and logs are under `.git/operator-preflight/task-discussion-qa-001/`. The disposable fixture server was stopped after verification; the user dashboard was left running.

## Real model evidence

The coordinating engineer ran a two-turn smoke using the real Codex CLI against one disposable repository with curated NoShitSherlock context. Independent QA read both saved raw protocols and the final conversation: each protocol completed one turn and contained only `agent_message` items, with no command, file, MCP or web-tool item. The original 85-byte fixture README exactly matched its original content and hash. The first reply offered two evidence-qualified suggestions and a question; the follow-up produced an explicit assumption-qualified draft. Four messages/two replies were saved, two calls consumed, and `task_id` remained null.

This establishes observed two-turn integration, not a completed product feature. The smoke records are `.git/operator-preflight/task-discussion-001/live-smoke.json`, `live-followup.json` and `live-conversation-final.json`; independent protocol/source review is `real-model-read-only-review.json` in the QA evidence directory. Private protocols and launch capabilities remain unshared.

## Real-project preservation and limits

Actual NoShitSherlock inspection opened Add task and filled a starter only; all observed requests were GET. No actual conversation, task, plan, native verification, QA continuation or acceptance was created or invoked. All **720 original product metadata files** matched the coordinating engineer’s baseline after restart and read-only inspection.

This is project-bound discovery using curated records and unsaved draft context, not a source-code audit or a global project-creation assistant. Suggestions remain proposals and may depend on incomplete records; source-file facts and customer demand are not independently established by a generated reply. Browser checks cover the stated Chromium desktop/narrow environment, not all browsers or a full security penetration test. Interrupted work is not recovered or replayed automatically. Commit/release tracking, publication and deployment remain outside this slice. No commit, push, merge, deployment or purchase was performed by QA.
