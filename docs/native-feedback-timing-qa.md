# Native feedback timing repair: independent QA

## Result

The repair passes independent synthetic verification. This is approval of the verifier implementation and timed controls, **not a native product PASS**. The earlier real attempt remains blocked; its screenshots cannot establish timing without the missing measured timestamps. No native capture, clipboard read/write, paste, product launch, real-run modification or model call occurred during this QA.

## Observed checks

`python3 -m unittest adapters.native.test_feedback_timing adapters.native.test_feedback_timing_independent` passed **19 tests** (12 engineer tests and 7 independent tests). Both modules run in CI. The independent module lives under `adapters/native/` to preserve adapter containment.

Independent cases verify:

- The unchanged interval oracle gives 1.88–2.12 seconds for explicitly measured synthetic two-second feedback. Tight short/long intervals block without retry. Invalid/nonfinite/bool timestamps, overlaps, gaps, missing fields, disjoint Copied intervals and missing bracketing normals cannot pass.
- An honestly measured 7.84–8.12 frame exceeds the eight-second window, is not mutated or discarded, and forces measurement uncertainty. The sampler reserves at least .5 seconds or the largest observed full-cycle cost before scheduling. This is a measurement window, not a hard real-time OS dispatch guarantee.
- Malformed OCR blocks after saving the actual captured identities/times, raw OCR hash and bounded OCR diagnostics. Full input is classified even when retained OCR is compacted; a conflicting owner beyond retained rows still blocks.
- The inherited real global deadline checkpoint interrupts a synthetic partial recording and preserves its data. Cancellation and terminal cleanup flags are covered by the engineer module.
- An uncertain first take and precise second take preserve the original owner/port and passed paste observations. A sealed synthetic paste artifact remains byte-identical. Launch, server creation and paste callbacks are forbidden by test mocks. Setup plus timed photos stay within 80 per take; takes require explicit controls.
- Wrong-step capture and Next commands do not start timed recording. Only the matching Capture operation does. Prior checks remain visibly retained.

## Bounded GUI verification

A disposable repository and clearly labelled Python protocol fixture exercised the existing dashboard through managed Chromium, at **1440×1000** and **320×844**. Both widths showed Start timing recording, the recording phase with capture unavailable, and Retry timing recording for take two. PID 12345, retained owner/paste information and Cancel remained visible; there was no horizontal page overflow or browser exception. The `capture_mode` implementation field was hidden. Screenshot review confirmed readable wrapping and controls at both widths. The synthetic run was cancelled and its server stopped.

Private reproducibility artifacts are under `.git/operator-preflight/native-feedback-timing-001/`: `gui_fixture.py`, `gui_qa.mjs`, `gui-results.json` and six state/viewport PNGs. They are synthetic GUI evidence only.

## Remaining real verification

The updated native verifier still needs a newly authorized real attempt. Actual timestamps, frame identities and OCR must be persisted by that attempt before any timing decision. No previous attempt is retroactively promoted, no native capability is granted, and the original two-second acceptance thresholds remain unchanged.
