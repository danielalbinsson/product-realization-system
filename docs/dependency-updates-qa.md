# Reviewed dependency updates: QA evidence

Verified locally on 2026-12-02 against core base `d170d99` plus the uncommitted dependency-update implementation. Exact tested source hashes are retained privately in `.git/operator-preflight/dependency-updates-001/verified-source.json`. Scope: [dependency-updates-scope.md](dependency-updates-scope.md).

**Result:** no blocking findings remain from the bounded independent pass. The independent HTTP/CLI suite passed **8 tests** and is wired into CI. The combined browser pass recorded **28 passing assertions** at desktop 1440×1000 and narrow 320×844, with no browser exceptions or horizontal overflow. Actual chart rendering was observed independently from an isolated copy using the installed package bytes. No additional visual correction was required after that pass.

## Scope and evidence mapping

| Criteria | Observed coverage and evidence boundary |
| --- | --- |
| D1: optional proposal/legacy compatibility | Coordinator gate checks preserve old reports without adding absent fields or changing their digests, while a strict extended provider schema handles declared JavaScript requests. The coordinating agent's targeted legacy/browser compatibility confirmation passed. No live provider call was made to establish this. |
| D2: separate decisions | Actual HTTP and GUI exercised prepare before scope approval, refused installation without scope approval, required a separate graph confirmation/actor, and offered explicit Resume engineering after recording. Dependency operations did not invoke the fixture lead/engineer/QA or construct an AI connection. |
| D3: explicit preparation effects | Real bounded status-reader GET/list/poll routes changed no fixture disk bytes, contacted no registry and created no executor. GUI explained preparation's registry/graph effect separately from installation. Actual registry preparation/install evidence comes from the disposable producer fixtures, not the synthetic UI service. |
| D4: inspectable graph | Browser displayed requested exact version/category/purpose, archive origin, integrity, manifest/lock diff and source/scope/effect disclosures. Literal HTML-like package-purpose text created no image node and executed no script. |
| D5: exact authority | HTTP/CLI refused malformed hashes, blank/invalid actors, wrong exact fields, extra argv/path/force data and malformed requests. Scope, proposal, definition, approval, role attempts and fix counters remained identical through the synthetic installed-result transition. Real receipts and their accepted source bindings were independently inspected. |
| D6–D7: fixed registry/tool policy | The independent npm-worker contract passed: fixed public registry/script-free arguments, empty user/global npm configuration and omitted fake account/API/preload environment sentinels. This worker test uses a transparent CLI/sandbox fixture and is not separate production-network confinement proof. The producer's actual registry runs supplied the installed archive evidence. |
| D8–D9: transaction/recovery | Independent HTTP/CLI covered interrupted transaction flags, explicit recovery, an existing applied receipt recorded without another install, and stale-draft recovery usability. The focused real transaction suite covers staging/promotion/rollback/ownership and uncertain-state faults; its broader results are coordinating-agent evidence rather than a second independent registry installation. |
| D10: protected installed identity | Independently inspected all three actual native JavaScript installs: package manifest, lock entry and installed package reported exact `uplot@1.6.32`; protected package hashes matched; trusted recipe recomputation verified actual installed inventories and complete transition receipts. No old acceptance or real product record was rewritten. |
| D11: original delivery flow | The actual React chart proof retained its original scope/source identity, unchanged compile/unit/smoke commands, loopback policy and role limits. It reached a recorded browser-verification receipt, independent fixture QA acceptance, managed preview and local commit. The independent UI showed engineering stayed paused until explicit resume. |
| D12: conflicts/historical evidence | New HTTP actions refused a busy dashboard or active preview before dispatch. Existing accepted receipt/commit evidence remained historical; actual chart acceptance bytes and all 720 original metadata files were unchanged by independent verification. |
| D13: HTTP/CLI boundary | Actual loopback tests verified capability, Host/Origin, bounded body and strict payload rules. All five dependency CLI actions bypassed AI settings/executor selection even with an invalid AI-config path. Wrong/stale authority produced a refused action or failed saved job without an install. |
| D14: browser usability | Version choice and focus survived polling, tab changes and project navigation. Actor text/focus survived polling. A changed selected version disabled stale installation. Disabled stale version drafts did not strand recovery or receipt recording. Graph/receipt content stayed usable at 320px. |
| D15: actual versus synthetic proof | The evidence below distinguishes real registry/install/check/browser/Git effects, independently observed chart rendering, synthetic role/operator records and mocked UI installers. It does not claim another live-model delivery or a colleague-machine trial. |

## Actual package and chart observations

The producer exercised real public-registry resolution, staged installation and inventory publication on disposable React/Vite, Next.js and Node API profiles. The native service fixtures are distinct from the normal-coordinator React chart proof. Independent inspection recomputed installed inventories through each unchanged trusted recipe, checked package/lock/installed `uplot` versions and verified the global dependency transition receipts.

Actual unchanged protected checks passed for all three profiles: React compile/unit/smoke in the normal coordinator proof, plus Next.js and Node API compile/unit/smoke under the loopback-only host wrapper. The latter six processes returned zero, recorded a real guest-start marker, preserved source fingerprints and left recipe/manifest/inventory bytes unchanged. These processes were run by the implementing agent; their exact logs and machine evidence were inspected rather than rerun unnecessarily.

The official React proof recorded:

- Accepted candidate: `4117537b60ad7dfaa5ae3d69ec34de8b93fbc2fa3ee856d17e39f1042606c991`.
- Local commit: `2b870468c0a494899fc9794f215e1edc3ea62208`; tree `8bb62773793d5e12127ad04ffd903814a1dc8707`.
- Five synthetic role calls within the original seven-call limit, zero fixes, and a matching host/browser-verification receipt.
- Exact original scope/proposal/definition binding and historical acceptance preserved through the separate dependency transition and local-commit receipt.

Independent read-only inspection matched that actual commit/tree, clean worktree, accepted candidate, scope, dependency result and three passing host checks. Role replies and local actor labels remain explicitly synthetic; no paid or live model call was made.

For an independent browser observation, QA copied the accepted chart source and its already-installed verified dependency bytes into a new disposable profile and ran an owned isolated preview. It downloaded/installed nothing and left the official proof read-only. The actual chart showed seven daily values, updated its total **42 → 57** and redrew nonempty canvas strokes at both widths. Desktop stroke-pixel counts were **1994 → 1939**; narrow counts were **688 → 617**. Canvas checksums changed in both cases. Screenshots were inspected: the plotted line, textual values and controls were visible without clipping. The owned preview stopped after verification and its source/proof state remained unchanged.

## Independent tests and commands

The reusable regression entry is:

```sh
.venv/bin/python tools/test_dependency_dashboard.py
```

Its eight tests cover inert reads; HTTP capability/payload validation; scope/install separation and unchanged authority; receipt/recovery flags; busy/preview conflicts; malformed declarations; CLI status/prepare/install without AI settings; and CLI recover/record/malformed input. The registry/installer is deliberately synthetic in this suite; the real bounded status reader and coordinator methods remain under test.

Additional independent commands and private evidence are under `.git/operator-preflight/dependency-updates-001/`:

```sh
.venv/bin/python -m unittest adapters.npm.test_dependencies
.venv/bin/python .git/operator-preflight/dependency-updates-001/inspect_proofs.py
node .git/operator-preflight/dependency-updates-001/gui_qa.mjs
node .git/operator-preflight/dependency-updates-001/chart_continue.mjs
```

The browser chart assertion initially selected `.u-over canvas`, while the actual uPlot canvas is under `.u-wrap`. The harness was corrected to observe the real canvas and distinguish opaque stroke pixels from the transparent fill; no product code, source, role or installation was replayed. A tool-call quoting error occurred before the browser script was created and is not an application finding.

The root's **62 local validation/test commands**, including the new HTTP/CLI suite, passed after one recorded legacy BrowserVerification compatibility correction. That broad run, targeted gate/overview/task/activity confirmations, compilation and CI-coverage results remain coordinating-agent evidence. No hosted CI result is inferred from them.

## Corrections and preservation

| Before | After | Why |
| --- | --- | --- |
| A stale version draft could disable recovery/receipt recording when version inputs were unavailable | Dirty-version blocking applies to installation; explicit recovery and receipt recording remain available | Preserve a usable route out of an interrupted transaction |
| Applying the new runtime barrier to legacy browser eligibility could reject unrelated older evidence | The dependency barrier is required when the transition marker exists | Preserve legacy behavior while enforcing new transaction identity |

These were identified and corrected by the coordinating engineer before the final independent UI pass; the stale-draft recovery/record scenario passed independently. QA did not modify implementation. No additional UI defect or visual correction was required by the combined pass.

All **720 original real-product metadata files** matched their existing SHA-256 baseline. Independent QA used separate fixture state/servers and made no real product install, preview, scope/acceptance or commit action. Old accepted candidates and receipts were not relabelled. Private launch capabilities, raw paths and local scripts are not publication artifacts.

## Practical limits

This slice supports bounded **additive** packages in verifiable factory JavaScript profiles. It does not authorize upgrading/removing existing locked packages, altering trusted recipes/checks, arbitrary npm configuration, alternative registries, Python/Rust dependency migrations or automatic scope/budget changes. Security checks are not a comprehensive package audit or general secret detector.

Independent UI installers and role reports were synthetic; actual installs and the full coordinator proof were separately produced and inspected as described. Not every filesystem interruption point, malicious archive shape, registry redirect, platform or resource limit was independently re-executed. Windows/Linux runtime behavior, live-model dependency-gate behavior, colleague onboarding, remote publication and deployment remain unverified. No new registry access, package install, paid model call or real-product mutation was made by the independent GUI/HTTP/CLI checks.
