# Discover and shape the next task

Authorized in conversation on 2026-11-30. Add task becomes a project conversation that can start from an idea, a request for suggestions or an open question such as “What could we build next?” Keep the existing manual task entry available.

The conversation uses bounded curated saved project context: task problems/outcomes, current status, accepted results, reported limitations and check-profile readiness. Label records, suggestions and assumptions distinctly. It does not silently inspect source files or treat a suggestion as a committed plan. One explicit message requests one read-only product-lead CLI call, at most 12 calls per conversation and 180 seconds per call; opening/polling never invokes a model. Preserve private raw logs; show concise saved status and safe errors.

Save/reopen project-bound conversations and show genuine waiting/completion/failure/interruption. Preserve input and drafts across polling, requests and navigation. Structured replies may propose up to three grounded suggestions and an optional task draft. Applying a suggestion/draft is explicit. The operator can edit title/problem/desired outcome/priority and explicitly Save task; repeated saves cannot create duplicates. Saving starts no delivery run. Plan task and exact scope approval remain separate existing steps.

Use the warm Review desk design with a reading-sized conversation, an adjacent editable draft on desktop and stacked sections on narrow windows. Show starter prompts, project context provenance, call budget and visible progress. Free-form project exploration uses the same conversation; cross-project/global agent chat, arbitrary tools/actions, automatic planning, task ranking changes, source execution and commit/release integration are outside this slice.

Verify backend/HTTP authority and persistence, malformed/stale/parallel requests, failure/restart behavior, explicit/idempotent task conversion, and independent bounded desktop/narrow browser behavior with disposable fixtures. Attempt a small real CLI conversation against a disposable target and report its actual result separately from fixtures. No real product task is created or advanced by QA. Preserve current workspace changes and existing product evidence. No commit, push, merge, deployment or Paperclip.

## Design decisions

| Before | After | Why |
| --- | --- | --- |
| Add task requires a formed title, problem and outcome. | A project conversation offers idea shaping, suggestions and open exploration, with manual entry still available. | The operator can begin without already knowing what to build. |
| Generated ideas could be mistaken for planned work. | Evidence/assumptions accompany suggestions; applying, editing, saving and planning are distinct actions. | Keeps proposals separate from authority and actual delivery. |
| A reply could replace work being edited. | Conversation messages and the task draft update independently. | Preserves operator edits and focus while replies arrive. |
| A conversation can look live after restart. | Only a confirmed worker is running; saved unfinished turns are inspection-only. | Avoids replaying model work or inventing progress. |

Mechanical design detection flagged the existing warm cream canvas; it is the user-selected Review desk palette and is intentionally preserved. No additional deterministic issue was reported. This warning is not substituted for the independent desktop/narrow browser pass.
