# Independent QA: reviewed GitHub updates

The approved [scope](github-sync-scope.md) was exercised with disposable accepted Git projects, real isolated local bare repositories, fake GitHub metadata and the actual dashboard in Chromium. This QA did not update a user product, merge a PR, publish code or create remote GitHub resources.

## Independent contracts

`tools/test_github_sync_independent.py` has **14 independent tests**. The initial focused run passed; the coordinating agent's final **30 sync-contract** run combines these fourteen with sixteen engineering tests against the frozen backend. The coordinating agent separately reports **109 affected regression tests**; these counts describe their respective runs and must not be added as unique test coverage.

The independent tests establish:

- Views cause no network use. Explicit check and exact-diff review leave original source, HEAD, branch, index, Git configuration, model-call ledger and acceptance bytes unchanged.
- An explicitly confirmed same-history update fast-forwards to the reviewed SHA and exact Git tree. Repeating that review returns its recorded outcome without another transition.
- Untracked work, changed staging, switched local branch, changed upstream SHA/account, active delivery work and diverged history cannot silently update or discard source. An ignored incoming-path collision preserves the user's ignored file.
- Repository clean filters declared through `.git/info/attributes` and reference/checkout/merge hooks do not execute during check, review or update.
- A recorded PR can be observed as merged without applying code. An unexpected live PR URL, number or head SHA cannot become a trusted merged observation.
- A lost receipt after the final files/index/ref state can be reconciled by recording that already-complete state. An interruption between index installation and ref update remains inspectable; neither another update click nor inspection replays or repairs those source changes.

These tests use synthetic role reports and explicit synthetic local commits. They are contract evidence, not actual hosted GitHub merge or update evidence.

## Actual browser and DOM observations

An owned headless Chromium session used the actual local dashboard at **1440×1000** and **320×900**. Four projects represented a merged upstream update, dirty local work, diverged history and a completed Git transition whose receipt write was interrupted. The adapter fetched real local Git objects from disposable bare repositories and supplied fake GitHub facts.

The browser recorded **41 passing observations**, including two focused DOM checks of publication-button state. It verified:

- Project-toolbar navigation performs no fetch. **Check GitHub** observes the exact upstream SHA and merged PR while keeping local HEAD unchanged. **Review update** shows the incoming file changes and exact old/new identities without applying them.
- Reviewer text/focus, consent, incoming-commit history and file-diff disclosures survive polling. Checking consent alone does not update the project.
- Explicit confirmation performs the exact fast-forward. The task then reads **Historical accepted version**, the sync panel reads **Local project updated**, and the receipt explains that incoming work needs its own verification. Refresh restores the receipt without replaying the update.
- Dirty and diverged projects offer no update review. Their HEADs and user files remain intact.
- The interrupted-receipt case pauses another update. **Inspect interrupted update** records only the already-complete Git state; it does not move the branch again.
- Desktop and narrow review, dirty/diverged, interruption and saved-receipt states have no horizontal page overflow. There were no browser runtime errors.

A rapid project switch exposed a real toolbar timing defect: the old enabled GitHub control could race a pending new-project board load and the overview could replace the selected panel. The coordinating agent now disables that control synchronously during project selection. A deliberately delayed real loopback response confirmed the control stays disabled until the new board loads, then opens the correct project. This confirmation performed no source update.

The final copy/state confirmation also verified that a recorded PR hides an obsolete draft-edit warning, and that hidden editable defaults do not block an exact saved publication review after read-only reconciliation. Visible edited drafts still require a fresh review. These were DOM state checks, not publication attempts.

The first bounded browser attempt stopped on a harness heading mismatch before updating source. That exact assertion was corrected and execution continued from its saved review. After the navigation defect was fixed, the remaining scenarios and a bounded latest-source confirmation completed without repeating the already-finished fast-forward.

Raw scripts, observations, source-protection results and screenshots remain private under `.git/operator-preflight/github-sync-qa-001/`. Desktop updated-history and final narrow reconciled screenshots were visually inspected. The previously unavailable Browser plugin was not retried; QA used the approved, already-installed local Playwright/Chromium fallback. No dependency or browser download occurred.

## Protection and cleanup

Final independent checks confirmed both intended disposable projects reached their exact reviewed upstream SHAs, dirty/diverged projects retained their original HEADs and user files, all four original acceptance state hashes matched, and the sync adapters performed **zero GitHub mutations**. Only the owned QA dashboard and browser contexts were stopped. Disposable repositories were removed. The user's running dashboard and product source were not touched by this QA.

## Separate real read-only observation and limits

The coordinating agent separately checked the user's configured `noshitsherlock/sherlock` repository through the real GitHub CLI and an isolated fetch. It reported **local_ahead** with the remote still at the shared baseline, and verified unchanged original source fingerprint, acceptance, index and Git configuration. That is actual read-only connectivity/status evidence; it is not evidence that the user's product was updated or that a hosted PR was merged.

Actual user-product updating still requires its own exact reviewed confirmation. Hosted squash/merge behavior, a colleague's machine, every filesystem failure window, unsupported symlink/submodule layouts and automatic repair of partial file/index/ref states remain unverified or outside scope. Such states remain blocked or manual rather than inheriting the older task's QA or acceptance.


## Coordinating regression and activation

The affected regression command passed 109 tests. After the final backend hardening, all 30 sync engineering/independent contracts passed again (16 engineering and 14 independent). Python compilation, JavaScript syntax and diff-whitespace checks passed. The Impeccable mechanical check reported only the incumbent warm canvas, which is deliberately pinned by the user-selected Review desk design; no palette replacement was part of this operational slice.

The idle primary Codex dashboard was restarted with the same three project registrations and AI configuration. Actual authenticated dashboard HTTP confirmed that Copy PID is the first completed NoShitSherlock task, its local commit is recorded, GitHub destination review is enabled, and the sync panel reports the previously observed local-ahead state with Check GitHub available. New assets are served. No product source update, feature publication, PR creation or merge followed activation automatically.
