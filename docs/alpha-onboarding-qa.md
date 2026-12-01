# Alpha onboarding and execution profiles: independent QA

2026-12-01. This report separates a clean local source snapshot, fixture execution, actual local sandbox probes and genuine model-provider validation. A snapshot of unpublished working files is not a remote clone or published alpha.

## Verification plan

- Start from source without the workspace virtual environment, private Git state, registered products, operator caches or login. Create a fresh isolated Python environment and install declared dependencies.
- Exercise bootstrap path quoting, dependency ownership, prerequisite failure and bounded remediation. Verify doctor never starts a model or prints credentials/session capabilities.
- Verify explicit execution-profile parsing, immutable routing, default login behavior, selected-key isolation and no credential forwarding to host checks. OpenRouter fixture compatibility does not prove a live account/model works.
- Exercise CLI help/startup and loopback dashboard access using disposable workspace/operator state. Confirm session-required and fresh-session behavior.
- Exercise the supported starter-to-accepted-result contract with labelled fixture roles; keep real clean-machine, live-model project delivery pending its explicit setup/scope/candidate decisions.
- Preserve existing product records and leave the user's dashboard and projects untouched except for coordinator-owned, explicitly idle restarts.

## Environment preparation

Independent QA created a new virtual environment under a disposable temporary directory using Python 3.15.2, with `include-system-site-packages = false`. Declared requirements installed with an isolated operator home, disabled pip configuration and no package cache reuse. The source workspace's `.venv`, Git control state and products were not used for that installation. This is not a claim that Python 3.11 or another machine has been exercised.

Private logs, source manifests and product-preservation hashes are under `.git/operator-preflight/alpha-qa-001/`. No publication, commit, push, merge, deployment, license selection or live OpenRouter call was performed by this QA.

## Independent execution-profile checks

Five combined scenarios passed using an independent subprocess fixture and a strict report schema:

- Default login filtered inherited OpenAI, OpenRouter and unrelated credential variables.
- Explicit OpenRouter routing passed only the selected key across product-lead, engineer and QA contexts. Actual TOML parsing verified the fixed Responses route, role sandboxes, never-approve policy, core shell environment and disabled workspace product networking. Public settings and ordinary command/prompt/report/protocol logs contained no credential value.
- A missing selected key blocked before execution or evidence creation.
- Strict fields, reserved environment names, symlink rejection and an immutable loaded profile prevented configuration retargeting or secret-bearing configuration fields.
- Protected check commands had no provider credential or model-routing dependency.

Command: `.venv/bin/python .git/operator-preflight/alpha-qa-001/independent_settings.py`. These are transport/configuration contracts, not live API or model compatibility results.

## Clean source and bootstrap rehearsal

QA copied 346 source files to a disposable checkout whose path contained spaces and a literal semicolon, excluding `.git`, virtual environments, caches, node modules and dotenv files. The temporary source repository was initialized without copying operator state or product data. `./start` ran from outside the checkout, created its own isolated `.venv`, installed the declared dependencies and started a loopback dashboard on a free port with explicit external operator state and workspace paths. A fake selected API key exercised presence/configuration only; no provider endpoint or model was called.

Authenticated dashboard GETs succeeded, unauthenticated API GETs were refused, the API profile was disclosed without its key value, and no product directory was created. The new environment did not include system site packages or refer to the development workspace's `.venv`. Initial actual bootstrap passed; after the architecture correction described below, a targeted final launch passed again using the independently created dependency environment. An isolated operator with no subscription login stopped at readiness with `codex login` remediation and no launch or model work. QA-owned dashboard processes were stopped afterward; the source snapshot remains available for the separately authorized real-project rehearsal.

This establishes a local clean-source setup rehearsal, not a remote clone, another person's machine, a live OpenRouter build or a finished real project. The current bootstrap selected Python 3.12.16 on this machine; the separate initial isolated environment used Python 3.15.2. Python 3.11 and Linux were not independently exercised.

## Corrections and fresh-environment regression

The first fresh-source test run exposed a fixture portability gap: test-generated executables used a shebang containing the virtual-environment interpreter path, which contained spaces. Production `./start` had already succeeded with that path. The fixtures were corrected to a portable launcher while preserving their assertions.

The coordinating regression run also identified concrete adapter imports outside the established architecture seam. The doctor now receives its protected check executor from the CLI composition root; settings-to-adapter integration tests moved to the existing adapter test module. The QA source snapshot was updated only with the five corrected files, and the final bootstrap and affected tests were rerun.

All final fresh-source tests passed:

| Suite | Tests |
| --- | ---: |
| Onboarding/bootstrap | 12 |
| Generic execution settings | 4 |
| Codex adapter and explicit routing | 26 |
| Project setup/starter contracts | 16 |
| Dashboard HTTP contracts | 22 |
| **Total** | **80** |

CI-registration and architecture-containment checkers also passed in the clean source. Fixture role reports and decisions in these tests are synthetic; their filesystem, HTTP and subprocess behavior is real. They do not establish another live-model product delivery. The initial failed logs are preserved separately from the final passing logs.

## Actual local readiness and browser startup

Independent QA exercised the actual installed Codex CLI 0.172.0 and Git 2.56.0 on macOS. Ten doctor checks passed, including the existing local login and a disposable, model-free sandbox that allowed loopback binding and denied Git metadata writes. No model was requested, and external egress was not re-probed by this slice.

Desktop and narrow browser checks covered valid, absent and stale launch sessions plus unavailable browser storage. Forty-eight foundational observations and 36 focused positive-state observations passed: startup/polling used GETs only, no browser errors or horizontal overflow occurred, missing/stale sessions replaced indefinite Connecting placeholders with launch remediation, valid/blocked-storage sessions reached the project-creation entry point, and the provider/model disclosure explicitly retained the need for a live compatibility trial. Credential values were absent.

The primary harness initially assumed a visible narrow sync label and a unique New project button in an empty workspace. The narrow label is intentionally hidden, and the rail and empty-state New project controls are both legitimate. Locator assumptions were corrected without application changes; affected positive-state assertions then passed. This was not an application defect or another visual-polish loop.

| Before | After | Evidence |
| --- | --- | --- |
| Missing launch authentication could leave Connecting placeholders. | Missing/stale sessions show a concrete current-launch-link instruction and keep actions disabled. | Desktop/narrow missing and stale session checks. |
| Active model routing was not visible. | AI connection names the provider/model and states that live compatibility requires a separate trial. | Desktop/narrow valid and blocked-storage checks. |

Preferred Browser runtime setup failed because importing `node:process` is disallowed in this environment. QA used existing private Playwright tooling and the cached Chromium binary after fetching current documentation through Context7; no application dependency was added.

## Preservation and remaining proof

All **720 original product metadata files** matched their baseline hashes after verification. No existing product conversation, task, setup, scope approval, QA continuation or acceptance was invoked by QA. Its private source hashes and manifests identify the reviewed implementation.

No blocking finding remains for this onboarding/configuration slice. OpenAI API and OpenRouter account access, chosen-model tool/structured-report compatibility, the colleague's harness, another machine and Linux remain unverified. Current agent execution and protected checks still require the Codex harness. The real first-project rehearsal and its explicit user gates are tracked separately by the coordinator; fixture approvals here are not substituted for those gates or a published release.
