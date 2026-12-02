# Colleague alpha release review

The tester branch is `main` in `noshitsherlock/product-realization-system`. The user authorized committing and pushing this work on 2026-12-01, followed by building and publishing the browser-verification improvement. The user also authorized updating main with the completed core changes. The user subsequently approved making the repository public on 2026-12-01. Anonymous repository and tester-guide access were verified; only the owner was listed with push permission, and there were no deploy keys. Tags and deployment remain separate actions. Dated pre-publication evidence below records what was verified before publication; a source commit is not a claim that the remaining self-service gap is solved.

## Included experience

- `./start`: isolated Python setup, model-free readiness, protected local sandbox probe and automatic authenticated browser launch.
- `delivery doctor`: safe prerequisite/remediation report with optional JSON and sandbox proof.
- New project through supported Python-web scaffold, exact setup/scope decisions, engineering, frozen checks, independent QA and candidate acceptance.
- Task backlog, readable guidance, activity, guided host verification and project discovery chat.
- Accepted-source managed previews with owned Stop/Restart, actual full-candidate change review and explicitly authorized local commit receipts; publication remains separate.
- Explicit Codex-login/OpenAI-API/OpenRouter settings and bounded Claude Code profiles; protected checks remain on Codex and provider/account limits stay visible.
- Managed Chromium installation and explicitly reviewed declarative browser checks for supported Python, React/Vite and Next.js starters.
- MIT license selected by the user on 2026-12-01; historical third-party dependencies keep their own licenses.

## Evidence to review

See [alpha QA](alpha-onboarding-qa.md), [tester instructions](tester-quickstart.md), prior component evidence and the dated [current status](current-status.md). Distinguish:

- Unit/HTTP/fixture delivery results from an actual model completing a new project.
- A fresh isolated source snapshot on this Mac from a colleague's independent-machine test.
- Credential presence and correct routing from a live provider/model trial.
- Local acceptance from a commit, package, deployment or release.

macOS is the first runtime target. OpenRouter still needs a live account/model trial. The Claude Code adapter now confines the whole native macOS process, including organization customizations. Work subscription category alone is no longer a refusal; actual platform/account/policy evidence and remaining administrator limits are in [work-account QA](claude-organization-qa.md). See [the browser/Claude verification report](browser-self-service-qa.md) for current evidence. The native NoShitSherlock capture recipe is product-specific and is not required for the Python starter.

## Before publication

1. Review the complete coherent source change, including the currently untracked dashboard, onboarding, starter, chat, assets, examples, tests and docs. Publishing only tracked diffs would omit essential modules.
2. Verify all required repository checks in the candidate checkout and record any limitations. CI references are not substitutes for executed checks; local results are not hosted CI results.
3. Review the exact file list and content. Keep `.git` operator state, `.venv`, temporary QA tooling, `.env`, keys, raw prompts/protocols, launch links and actual products out of the source distribution. Examples contain environment-variable names only. Dated public reports may retain historical local paths/hashes without including their private evidence files.
4. Preserve executable mode on `start`; use a real Git clone with its own metadata. Do not copy this machine's private `.git` directories or environment into a colleague's checkout.
5. Present the concrete final diff/file manifest, license, checks and known limits for commit/push/tag approval. After publication, rehearse the documented commands against that exact remote revision.
6. Ask the colleague to build one small local app from a fresh workspace and record their actual onboarding/model/build/handoff result. Use normal exact setup, scope and candidate gates. Capture failed steps rather than resetting budgets or reporting an unattended success.

Persistent previews, arbitrary framework recipes, another harness, verified Linux support and deployment automation are later slices. The alpha offers five bounded local setup profiles with explicit reviews; real model-delivery evidence is recorded separately from starter build and fixture checks. See [project profile boundaries](project-profiles.md).
