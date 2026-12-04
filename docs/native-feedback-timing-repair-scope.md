# Repair native feedback timing verification

The actual live attempt passed listener-owner matching and exact native paste. Its timed feedback observation remained blocked because the samples did not tightly bracket two seconds. Earlier fixture proof still passes; the candidate and eight consumed delivery calls remain unchanged. The blocked helper has already cleaned up, so this repair does not require cancelling an active helper.

Twenty-nine saved frames exist, but the helper threw from its interval decision before persisting precise sample timestamps and diagnostics. File modification times cannot replace those missing measurements. The existing frames therefore do not establish a timing pass. This is a bounded verifier reliability and observability repair under the original requirement, not a new product feature.

## Implementation bounds

- Allow the automatic 2.1-second settle, then finish one normal setup image and its OCR before the user chooses **Start timing**. Then begin the actual eight-second measurement clock and persist a fresh baseline before displaying “click now.” Do not require a manual one-second countdown or run OCR inside the capture loop.
- Bound each recording to eighty photos including setup (at most seventy-nine timed photos), with at most three explicit recordings per session. Use measured timestamps and a scheduling reserve of at least 0.5 seconds or the largest observed capture cycle. Eight seconds is the measurement window/target, not an operating-system hard realtime guarantee. Save any unexpected image interval crossing the window as uncertain so it cannot pass; never drop or backfill it.
- Persist complete timing samples, transition bounds, uncertainty and failure diagnostics atomically before deciding pass or failure. Missing, slow or ambiguous samples must remain an honest failure with inspectable evidence.
- Add a bounded retry for the timed step within the same still-active session and original deadline, retaining already-passed owner/paste/session evidence under its exact candidate, recipe and integrity guards. It must not revive the cleaned old attempt. It must not relabel old frames, overwrite prior results or restart the whole fixture merely to repeat timing.
- Persist aggregate diagnostics with actual timestamps and hashes, bounded OCR plus full-data hash, within eight MiB of encoded JSON. Keep the existing maximum of twenty-two receipt artifacts. A tightly measured nonmatching duration stops for review; only eligible uncertainty can preserve the active session for explicit retry.
- Independently verify interval mathematics, meaningful failure cases, bounds, evidence preservation and cleanup. Keep the same native observation requirement and acceptance thresholds; do not weaken them to obtain a pass.

## Acceptance conditions

1. Every interval decision, including exceptions/failures, has persisted precise samples and diagnostic attribution; no conclusion uses file modification times as sample timestamps.
2. A timely observed sequence can pass the existing two-second bounds; insufficient, slow, discontinuous, ambiguous or out-of-bound sequences fail with retained diagnostics.
3. Scheduling honors the eight-second measurement target and eighty-photo bound (including setup), permits no more than three explicit recordings per session, persists actual before/after timestamps and conservatively rejects a capture crossing the window. It runs no OCR inside the loop and preserves bounded owned-process cleanup.
4. A reviewed timed-step retry preserves valid owner/paste/session evidence and source/candidate identity within the same active session/original deadline and owned PID, with no new clipboard read; it rejects cleaned, expired, stale or mismatched state and records the retry separately.
5. Product behavior/source, scope, consumed calls, capacity and acceptance stay unchanged. Offline checks are reported separately from actual native observations.

Offline frame inspection and tests do not start a native retry. The coordinating operator must complete the applicable concrete independent review and activate the verified updated helper within the existing approved live-check effects before offering it for use; this does not assert a new human hash approval or start native work automatically. Actual Run remains the user’s action. No successful timing result is claimed by this scope.

## Verified implementation and remaining runtime gap

All 76 core CI commands passed on their initial run. Independent QA passed nineteen timing tests (twelve implementation tests and seven independent contracts), plus desktop/narrow GUI confirmation at 1440/320 with six inspected screenshots. The fixture exercised Start → recording → Retry with the same PID and retained paste proof, then Cancel, without errors or overflow; its owned fixture was stopped. See [independent QA and limits](native-feedback-timing-qa.md).

These checks validate the repair, not a new successful native duration observation. The old attempt remains blocked and cannot be retrofitted with timing that was never recorded. Candidate/source, original scope/task state, eight role calls and prior fixture proof are retained. The coordinating operator will review and activate the updated maintenance helper within the same approved effects, without asserting a new human hash approval. No native Run follows automatically.
