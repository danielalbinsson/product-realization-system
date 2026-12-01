# Run activity: independent QA

2026-11-25. Scope: [run-activity-scope.md](run-activity-scope.md). QA used disposable filesystem/Git fixtures and an actual loopback HTTP server. Roles, approvals and command output in these fixtures are synthetic test evidence, not another live-model delivery or human product acceptance.

## Observed results

The independent suite passed **7 scenarios**:

| Scenario | Observed behavior |
| --- | --- |
| Growing and partial JSONL | Completed commands and concise updates appear; an incomplete line is ignored and appears after its remaining bytes/newline are appended. Explicit prompt, reasoning, tool-argument/result and structured-report-body sentinels are absent. |
| Malformed provider records | Invalid JSON/UTF-8 and non-string command/output values do not suppress a subsequent valid event or crash the projection. Extra manual probes tolerated non-string event/item types and status. |
| Bounded evidence | Large growing files retain recent entries, limit items/events and enforce the 4096-byte aggregate output budget; truncation is disclosed. |
| Unsafe paths/files | Leaf and parent symlinks, FIFO files and invalid attempt paths expose no file contents; FIFO refusal returns without waiting for a writer. |
| Human gates and saved inflight state | Scope and candidate gates show waiting without a live indicator; interrupted state remains interrupted; saved inflight state without a local worker does not claim live execution. A phase name alone does not mark checks complete. |
| Repeated correction rounds | A new fix round resets applicable completion checkpoints; the current check stays active and its actual output appears. |
| Actual HTTP read boundary | Appended local evidence appears on the next authenticated detail read. Reads create no executor, make no role calls and leave saved coordinator state bytes unchanged. Bad capability, Origin and Host remain refused. |

Independent commands from the framework directory:

```sh
.venv/bin/python .git/operator-preflight/run-activity-qa-001/independent_qa.py
.venv/bin/python tools/test_run_activity.py
.venv/bin/python tools/test_dashboard.py
```

The focused activity suite passed **7 tests**, and the dashboard HTTP suite passed **18 tests**. Whitespace verification passed. Private scripts, raw logs and verified backend source hashes remain under `.git/operator-preflight/run-activity-qa-001/`.

## Review corrections

Before running the independent suite, QA identified two source-level concerns: completion inferred from phase position rather than observed coordinator events, and malformed command fields reaching string-length operations. The engineer changed stage projection to use actual checkpoints with a most-recent-fix cutoff and added provider-value type guards. The independent regression scenarios above passed on the corrected source. No blocking findings remain from this bounded backend/HTTP pass.

## Limits

Browser layout, automatic Plan-to-run navigation, expansion/scroll/focus preservation and typed approval inputs are verified separately by the coordinating agent. This report does not claim native input automation, another live-model feature delivery, full hosted CI, other operating systems, publication, deployment or a real product action. Output excerpts remain local observed text and are not approval or proof of correctness. Unknown provider event kinds are omitted; this is a curated recent-activity view, not a complete terminal transcript.


## Coordinating agent browser and integration pass

A disposable Git project and fixture executor emitted actual growing JSONL command/message records and a real subprocess check's stdout, with controlled role/check release points. The primary browser pass passed **19 observations** across planning, scope approval, engineering, project checks, QA and candidate review. It checked automatic Plan-to-run selection, active-worker labels, command/output text, excluded reasoning, HTML rendered literally, disclosure state, output scroll preservation and controlled following, refresh without another role call, human-gate labels, retained approval text/focus, exact three-role dispatch, no runtime exceptions and no page overflow. Fixture scope approval was confined to the disposable project.

The final confirmation passed **10 observations**: a deliberately delayed genuine fixture planning response did not hijack another task/editor; the actual already-planned NoShitSherlock run reconstructed its recorded activity at desktop 1440×960 and narrow 390×844 sizes, without falsely claiming an active worker, overflow or runtime errors. Real project inspection used reads only. Planning remains at `awaiting_scope`; no real engineering approval, task rerun or acceptance was performed by this work.

Desktop/narrow screenshots were inspected in a single primary batch and one confirmation. The visual correction removed a duplicate separator between activity and review. One test-harness assertion originally expected capitalized “Check” in the actual “Project checks” label; it was corrected and the primary flow rerun on a fresh fixture. Scrolling to the page top before full-page confirmation avoids a capture artifact from the offscreen fixed skip link. Later notice-copy refinement was verified with the seven activity tests; it does not change execution or stage logic.

| Before | After | Why |
| --- | --- | --- |
| Plan task left the operator in the task editor | The requested run opens with startup/current activity | Make the result of the action immediately visible |
| A generic running message gave little context | Observed role, stages, commands, output and event history | Explain current work and the next human gate |
| An activity bottom rule duplicated the next section's rule | One existing section separator | Preserve the Review desk rhythm |

All **42** local framework validation/test scripts passed: every `tools/check_*.py`, every `tools/test_*.py`, and `tools/validate.py`. The final activity notice-copy change was followed by another passing seven-test activity run. JavaScript syntax, Python compilation, changed-document local links, CI coverage and whitespace were checked. Broad logs remain private at `/var/folders/r8/5lxb5qls3j70jf5jp40g08sr0000gn/T/run-activity-validation-lfw8m_z3/`; browser scripts/logs/captures are in the existing private temporary browser QA directory and `.git/operator-preflight/run-activity-001/`.

The local dashboard was restarted with its durable registry after the preceding planning job completed, rotating its capability. No job was replayed. The user's existing GUI-port task had **12** curated activity items and **5** recorded coordinator events on its first authenticated activity read, explicitly labelled as waiting for scope approval. No new live-model delivery is claimed: the engineering/check/QA browser flow used fixtures, while actual user work was inspected only.
