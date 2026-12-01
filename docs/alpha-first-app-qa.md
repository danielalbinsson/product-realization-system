# First Alpha Notes app: independent host and browser QA

2026-12-01. The operator approved the exact setup and first-feature scope for a real Alpha Notes project created from the clean-source rehearsal. A real product lead and engineer produced the candidate; this app is not a fixture implementation. The coordinating independent model QA initially blocked because actual browser and startup/storage evidence was missing. This report records the requested candidate-bound observations and their receipt repair; it does not record candidate acceptance, a release or a colleague-machine trial.

First observed candidate: `dab1de21b621303eb35254cfd50e047aeb18151ef7350e455d0be00bedf9674a`. Its browser observations below remain factual. Subsequent independent model source review requested two material corrections: rejecting hostile Host headers on notes endpoints and preventing cross-process loss of acknowledged saves. The approved first fix round produced candidate `d4d616beac36363b7632795e3d0ec79c82bf56fc13e11b8ed52b69581069cf1c`; its bounded functional confirmation is recorded separately below after execution. Original evidence and receipts remain unchanged.

## Actual observations

The reviewed host helper ran once through the existing HostVerification mechanism. It started owned app processes from the real candidate, drove a cached Chromium browser at desktop and narrow widths, recorded machine JSON and screenshots, then reaped the children and removed only its newly owned ignored test data. It refused to run over existing `.local` data. A separate owned read-only storage fixture exercised failure without touching any pre-existing notes. No model or product-source edit was made by the helper.

All ten approved criteria passed their actual observations:

| Criterion | Observed evidence |
| --- | --- |
| AC-01 Clean start | The actual CLI app with initially absent default storage showed empty lists, a labelled textarea and available submit at desktop and narrow widths, without browser errors. |
| AC-02 Save and list | Keyboard navigation, text insertion, Tab and Enter saved two distinct notes. Both appeared without manual reload and the successful-save status role was observed. Narrow read-back matched. |
| AC-03 Restart persistence | The original app child was stopped/reaped and its port closed. A new process on a different explicit port read both notes at desktop and narrow widths. |
| AC-04 Plain-text fidelity | Exact non-ASCII, multiline and HTML-like text was saved. DOM text and stored JSON matched, no markup elements were created and CSS preserved line breaks at both widths. |
| AC-05 Blank input | Both widths observed an actual whitespace POST rejection with HTTP 400 and the exact returned error in the status region; the list stayed unchanged after reload. |
| AC-06 Save failure | An owned filesystem parent demonstrably rejected writes. Actual browser submissions displayed an error, retained each draft and kept the old note readable. Existing store bytes were unchanged. |
| AC-07 Local data | Actual default notes were stored under ignored `.local/notes.json`, matched the test text and excluded the ephemeral health token. This new repository had zero tracked files, so the stronger whole-source candidate fingerprint before/after/cleanup also established that notes were not inserted into source. All observed application requests were same-origin and no dependency was installed. |
| AC-08 Startup compatibility | Actual `app.py --port 0` emitted its bound port as JSON; restart honored a specified different port. `lsof` recorded only owned `127.0.0.1` listeners. The app children were reaped and ports closed. |
| AC-09 Health | Actual `/health` returned HTTP 200/status ok without `smoke_token`, then echoed an owned ephemeral token after restart. Stored notes excluded that token. |
| AC-10 Regression checks | The three frozen compile/unit/smoke records passed for this exact candidate with guest-start evidence. The existing seven unit tests also ran independently through the protected loopback check runner and passed with a fresh guest marker. |

The browser phases passed **64 assertions**: 20 initial/save, 28 restart/literal/blank-input and 16 failure-path assertions. Eight screenshots recorded clean, saved, literal-text and failed-save states across the two widths. Independent inspection confirmed readable labels, literal markup and retained failure text without horizontal overflow. All six owned child processes completed or were explicitly interrupted/reaped; the injected failure-store server's `-2` return code was its expected controlled SIGINT stop. The two normal CLI app children returned zero. Default `.local` test storage was removed, and the source candidate remained unchanged.

## Receipt integration defect and bounded repair

The original helper incorrectly collected the host-owned top-level `journal.json` as an evidence artifact. The host finalized that journal after hashing the evidence, so the original receipt correctly became unavailable with an artifact-changed refusal. Only `journal.json` differed; all actual browser/host observations had passed and all other artifact hashes matched. The original attempt `e58c5614006cc23778a34254` remains preserved with this unavailable receipt; it is not described as an originally clean automation pass.

The repair did **not** repeat the browser/app audit. A new reviewed helper froze the original receipt, recipe, observation programs and immutable artifacts in a local archive. It checked the original receipt payload hash, candidate, recipe and program hashes, every immutable artifact hash/size, actual browser results including the hardened HTTP-400 observations, and recorded source/cleanup checks. It excluded only the mutable journal, copied **23 verified immutable artifacts** under `observed/`, wrote explicit provenance, and rechecked the source candidate before and after import.

The new attempt `f41bf3182ba4a3883740d940` produced a valid receipt with those 23 copied artifacts plus `provenance.json`. Independent read-only verification confirmed all **24 artifact hashes**, the receipt payload hash, ten passing observations and the unchanged candidate. The original machine observations are reused transparently; the import is not a new browser pass or manual success attestation. The coordinator resumed model QA with this matching receipt under the existing approved scope and budget.

The reusable core now rejects top-level `journal.json` and `receipt.json` as evidence artifacts before creating a passing receipt. Explicitly named immutable copies under separate evidence paths remain allowed and continue to be hash checked. Independent execution passed all **13 host-verification tests**, plus a separate managed-journal rejection fixture confirming failure, no receipt/QA continuation and unchanged coordinator bytes/model-call count. No integrity check or architecture boundary was weakened.

## Functional correction confirmation

The subsequent model source review accepted the ten observed functional criteria but requested two material source fixes. The existing approved first fix round addressed them without expanding the scope or role budget. The new candidate is `d4d616beac36363b7632795e3d0ec79c82bf56fc13e11b8ed52b69581069cf1c`. Its frozen checks reran, and the core refused the old candidate's host receipt before consuming a new QA invocation.

One bounded functional confirmation ran against this new candidate. It repeated the original ten criteria because the implementation had changed, not as another visual-polish pass, and added two narrow correction observations:

- Actual hostile Host headers on **GET /notes** and **POST /notes** returned HTTP 400. Note-store bytes stayed unchanged. This check covers the sensitive notes endpoints; it does not claim that public static/health responses are blocked by Host filtering.
- Two distinct owned real CLI processes shared the default store and concurrently handled 24 alternating valid submissions. Every submission returned HTTP 201 and acknowledged its note. Both processes read back all 27 prior/new notes without loss or duplication. The ephemeral health token remained absent from stored notes.

All **12 host checks** passed. The browser phases again passed **64 assertions** (20 initial/save, 28 restart/literal/blank and 16 failure), with eight confirmation screenshots. The existing unit suite independently passed **nine tests** under the protected loopback check runner. All seven directly owned children were reaped; the expected SIGINT stop of the injected failure-store server remained distinguishable from the three normal CLI app children. Only the newly owned notes file and known `.local/notes.json.lock` were removed after stopping the processes, and `.local` was absent afterward.

The confirmation helper used an explicit immutable artifact whitelist, so managed host metadata could not be collected again. Attempt `cd080cd30db16430fda4466c` produced stable receipt `4f445fd88d5cc478cacfae875c2233dad043c104a809f40df6aec45f8bfc5edd`. Independent read-only verification confirmed all **15 artifact hashes**, the receipt payload hash, all 12 passing checks, both process read-back records, child cleanup and the unchanged source candidate. No extra app/browser/model execution was performed for that integrity verification.

The original candidate, failed receipt, immutable import and source-review findings remain preserved. The coordinator resumed final model QA as role call six of the original seven-call budget, with one approved fix round consumed. This report does not substitute those host observations for the model verdict or the operator's exact candidate acceptance.

## Evidence and limits

Coordinator follow-up: final independent model QA completed with `accept` and all ten criteria passing for the corrected candidate. The run reached `awaiting_acceptance` after six role calls and one fix round. The operator's exact candidate decision remains separate from this QA result.

Private reviewed recipes, helper programs, import manifest and independent integrity checks are under `.git/operator-preflight/alpha-first-app-qa-001/`. Actual primary and repaired evidence are retained in the pilot's protected verification attempts. The original user decisions and model workflow remain in the coordinator; no approval or acceptance is invented by this report.

This verifies the actual app candidate locally on macOS with Chromium and the existing Codex harness. It does not establish a remote clone, another person's machine, Safari/other browsers, live OpenRouter account/model compatibility, deployment or unattended delivery. Model QA and exact candidate acceptance remain distinct coordinator decisions. No original product data, model scope, source candidate or approved budget was changed by this QA.
