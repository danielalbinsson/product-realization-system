# ADR-0011: Reviewed local updates from GitHub

Status: accepted for the approved GitHub sync slice.

Publishing a draft PR does not grant authority to pull source or merge work. A separate sync flow performs explicit repository/PR inspection, isolated fetch and exact incoming-source review, followed by a separately confirmed clean fast-forward.

The review binds the configured GitHub repository/account/default branch, exact remote SHA, local source manifest, index, checked-out branch and HEAD. It refuses dirty or diverged history, stale facts, unsupported files and active project operations. Inspection and ordinary status polling cannot change the user worktree, index or refs. The existing read-only forge port remains unchanged.

Apply reviewed regular-file bytes without running target checkout filters or hooks. Install only the owned reviewed index and guard the local ref update with the exact previous SHA. Save intent before mutation. The file/index/ref transition is inspectable, not falsely claimed to be one filesystem-atomic operation: interruption leaves a blocked partial transaction. Read-only reconciliation can record completion only when the exact final source/index/ref already agree; it never replays writes, resets, rebases, stashes, moves a ref or deletes a foreign lock to repair uncertainty.

Keep immutable old/new sync receipts and historical coordinator acceptance separate. A newer GitHub version cannot inherit an old task's QA/acceptance. Old tasks remain readable history; strict candidate guards still prohibit preview/commit/publication of changed source under that acceptance. New work plans from the explicitly updated local project.

Squash/rebased/diverged history, unsupported type transitions and manual partial-update recovery remain explicit limits. Actual product updates require their own exact confirmation even when adapter tests pass.
