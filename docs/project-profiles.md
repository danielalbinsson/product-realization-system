# Choose a project setup

In **New project**, describe the problem and first feature, leave **Recommend from my idea**, then **Save idea**. The factory displays a suggested setup and its reason. This is a transparent rules-based suggestion, not a model call or an architecture assessment. Choose a different option in **Setup for this idea** whenever your constraints call for it, save, and review the updated setup before approval.

| Setup | Useful starting point | Extra tools |
| --- | --- | --- |
| Python local web | Small local browser tools with few dependencies | None beyond the factory's Python runtime |
| Rust CLI | Terminal utilities and command-line workflows | Rust/Cargo 1.85+, rustfmt, Clippy, native linker/SDK |
| React + TypeScript + Vite | Interactive browser interfaces and dashboards | Node.js 22.12+, npm 10+ |
| Next.js + TypeScript | React with server rendering or a full-stack web starting point | Node.js 22.12+, npm 10+ |
| Node.js + TypeScript API | JSON APIs, webhooks and backend endpoints | Node.js 22.12+, npm 10+ |

Rules look for terminal/Rust terms first, then Next/server-rendering/full-stack terms, API/backend terms, and React/dashboard terms. A simple Python web app is the fallback. Mixed ideas may need your override: a dashboard mentioning an API can suggest the API profile. These are small starting points, not complete database, authentication, deployment or platform integrations. Existing saved ideas without a setup field keep their original Python profile and approval identity.

## Check prerequisites

After saving, choose **Check requirements**. The checklist shows each required component, minimum version, observed version and installed/missing/incompatible status. Expand **Installation guidance** to find the official instructions. Install or update tools yourself, then choose **Check again**. If the dashboard inherited an old terminal environment, stop it after active work finishes and relaunch with the same workspace and AI choice.

For JavaScript profiles, install a supported [Node.js LTS distribution](https://nodejs.org/en/download) meeting the minimum versions; npm is included. TypeScript belongs to the project, so no global TypeScript installation is needed. Rust instructions are at [the official installer](https://www.rust-lang.org/tools/install); include rustfmt and Clippy. On macOS, the checklist also checks selected Apple build tools and SDK; follow its Command Line Tools/Xcode guidance. Another operating system is not verified by this Mac's results.

Checks read tool versions through bounded local processes. They do not download toolchains, install global packages, start an AI model, or run automatically on saves, GET requests or polling. Missing or incompatible required tools block project creation. Tool facts are checked again before setup proceeds; changed paths or versions require a new exact review. A passing prerequisite check establishes readiness, not a delivered feature.

## Review installation and create

**Review setup** shows the chosen starter, destination, scaffold hashes, recipe, commands, dependency effects and role/fix limits. Approve only that exact setup. Setup creates a separate local Git repository and starts the product lead; the first feature still needs its own exact scope approval, checks, independent QA and candidate acceptance.

Python web and Rust CLI start without third-party application dependencies. JavaScript profiles use checked-in pinned manifests and lockfiles. Approval permits project-local installation from the npm registry with lifecycle scripts, audit and funding requests disabled; it does not permit global installs. Network access is needed for this installation. Product build/test/smoke checks subsequently use the reviewed tools with loopback-only network access.

Frozen checks invoke tools directly rather than trusting editable npm scripts. Installed dependency bytes are inventoried and verified. Changing a package manifest, lockfile or installed package does not authorize another download or new check command. Dependency changes need a separately reviewed workflow; this slice does not automate that migration. On setup failure, read the saved error and use only the offered retry for a provably owned partial setup. Existing folders are never overwritten or adopted.

## Run and check the generated project

Read your generated project's README for its exact commands. These run your app separately from the factory dashboard, and their preview processes must be stopped with Ctrl-C.

| Profile | Local use | Checks |
| --- | --- | --- |
| Python web | `python3 app.py --port 0`; open the printed port | Frozen compile, unit and HTTP smoke |
| Rust CLI | `cargo run --locked --offline -- --help` | Frozen formatting, Clippy, build, unit and CLI smoke |
| React/Vite, Next.js | `npm run build`, `npm test`, `npm run dev` | Frozen direct build/typecheck, unit and HTTP smoke |
| Node API | `npm run build`, `npm test`, `npm run dev` | Frozen direct TypeScript build, unit and HTTP smoke |

From the project's root, the protected recipe is `python3 .git/delivery-starter/recipe.py compile`, then the same command with `unit` and `smoke`. Use the installed Python interpreter available on your machine. JavaScript profiles also provide `python3 .git/delivery-starter/recipe.py serve --port 0` after a successful build, binding loopback and printing the actual port as JSON. These protected recipes depend on the local Git metadata; a source-only copy does not carry the private recipe automatically.

When QA requests browser observations, Python, React/Vite and Next.js projects can use the [reviewed browser-check flow](browser-self-service.md). JavaScript verification copies verified dependency bytes and builds isolated candidate copies without installing packages. Rust CLI and Node API use their CLI/HTTP checks; they do not acquire a browser verification claim. No scaffold or passing starter check establishes that an AI-built feature works.

See the [tester walkthrough](tester-quickstart.md), [intake lifecycle](project-intake.md), [scope](project-profiles-scope.md) and [current status](current-status.md). The factory's own Python/Codex/optional Claude requirements and AI-account selection remain separate from the tools required by a generated project.
