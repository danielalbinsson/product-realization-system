# Second-product proof: family-calendar duplicate review

Date: 2026-11-25. Result: **accepted local feature**, following exact scope approval, actual engineering, frozen host checks, independent QA and exact human candidate acceptance.

The feature replaces the existing case/whitespace-normalized similar-content heuristic with a shared exact-UTF-8-byte predicate. It excludes the current draft by UUID, checks other pending drafts and confirmed event snapshots, and improves the existing Swedish inline review warning. Independent records, original text, child associations and explicit save/discard/delete actions remain intact. Similar but byte-distinct text is not called an exact duplicate.

## Recorded result

| Observation | Result |
| --- | --- |
| Target | Separate existing `products/family-calendar/` Git repository |
| Baseline HEAD | `aee3ecb` |
| Work ID | `duplicate-warning-001` |
| Exact approved scope | `b9376b3181a8676fccc6a3aab3ba353a1bb7e612ae547e2c4046896204d9a5bd` |
| Accepted candidate | `90d3cc87a012b297632d8e5d5625bc7a493d720aa556017e3583cb4531d70388` |
| Real role invocations | 3: product lead, engineer, independent QA |
| Fix rounds | 0; original bounds were 7 calls/2 fixes |
| Host network mode | `none` |
| Core tests | 20 passed, including 6 new duplicate-review tests |
| Native check | Core module/static library and unsigned arm64 iOS app compiled and linked |
| Independent QA | All 8 exact approved criteria passed; no findings or blockers |
| Human disposition | Exact scope approval and candidate acceptance explicitly received in conversation and recorded by the coordinator |

QA covered unrelated/current-only records, independent draft/event matches, differences in case/whitespace/line endings/Unicode composition, persistence/removal and independent confirmation for different synthetic children. UI source review verified a native wrapping Label/SF Symbol, shared predicate, selectable original text and preserved explicit actions. Visual/device behavior is not inferred from source review.

Changes were limited to the approved six product paths: `README.md`, `ios/README.md`, `ios/App/FamilyCalendarApp.swift`, `ios/Core/Sources/FamilyCalendarCore/Models.swift`, a new `DuplicateReviewTests.swift` and `docs/qa-duplicate-review.md`. The coordinating operator did not hand-edit product source or tests outside the coordinator.

## Reuse measurement

The shared coordinator/runtime required **zero changed lines** to deliver this product feature. A comparison against `dbefd4b` found no changes in `delivery/work.py`, `delivery/execution/port.py`, `adapters/codex/executor.py`, `roles/` or `templates/`. The concurrent dashboard work is a separately approved core feature, not a product-specific runtime override. The separately verified timeout-fixture repair changes a test, not product workflow authority.

This is evidence of real reuse across a Rust CLI product and a Swift native product. It is not yet proof of configuration-only, unattended onboarding: the operator supplied the request/checks, adapted compiler-cache locations, created a protected native-build helper, reviewed the generated scope and recorded human acceptance. No silent budget increase, retry or scope reset was needed.

## Sandbox preparation and limits

Preflight first exposed protected global compiler/manifest caches. SwiftPM passed after relocating module caches into ignored `.build` output and using its local manifest cache. Full Xcode package resolution still attempted protected user-global diagnostic caches, so it remained blocked. Direct SDK compilation initially also failed because Swift's macro server tried to create a nested sandbox. Disabling that compiler-owned nested sandbox made the direct build pass **inside the unchanged outer no-network coordinator sandbox**. No unsandboxed check fallback was used.

The frozen checks were:

1. Operator-selected SwiftPM test argv, with explicit local cache environment entries, `--package-path ios/Core`, `--disable-sandbox`, four jobs and local manifest caching.
2. An operator-created Python helper in protected Git metadata that compiles all Core source files with the installed iOS SDK, then compiles and links the app. The helper is not writable by model roles or host checks.

Earlier failed preflight records and final host logs remain private under the product Git metadata. They are not published here. The accepted fingerprint includes relevant source/HEAD; packaging output is ignored build material, not accepted source.

The native check does **not** establish an Xcode bundle, packaging, simulator/device launch, VoiceOver or Dynamic Type interaction, App Group behavior, signing or real email/WhatsApp sharing. No Vklass, SportAdmin, Svenskalag or other live source was accessed. No credentials, real children's data, commit, remote push, merge or deployment was involved. Local actor attribution is not independent authentication proof.

## Contributions and next gaps

- Shared framework improvement: the [timeout-fixture repair](timeout-fixture-qa.md) now has explicit readiness and a mutation proving descendant-cleanup coverage. All 38 existing framework scripts passed afterward.
- Reusable lesson: operator-owned build recipes need explicit writable cache locations and clear distinction between tool-internal and outer runtime sandboxes. A successful lower-level SDK build must not be relabelled as a full native bundle or device check.
- Deferred automation: replace the manually prepared protected helper/cache setup with reviewable project build recipes whose script identity, paths and observed artifact identity are bound to the run. Acceptance requires onboarding another native target without hand-writing metadata scripts or changing the core; this pilot alone does not close that gap.
- The [local dashboard](local-dashboard-scope.md) exposes the same durable work and approval gates without adding product-specific coordination.

Canonical state, exact scope, role reports and acceptance remain in `family-calendar`'s private `delivery-work/duplicate-warning-001` records. The pre-acceptance handoff is a saved review snapshot; the current status/acceptance record is authoritative afterward.
