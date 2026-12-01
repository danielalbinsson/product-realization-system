# Project types, recommendations and prerequisites

Authorized in conversation: extend project creation beyond the local Python web starter, including Rust CLI and modern React/TypeScript/Node/Next.js projects. Recommend a setup for the idea while keeping user steering and final choice explicit. The existing saved projects, exact setup/scope/acceptance gates and bounded coordinator remain authoritative.

## Supported first slice

- Existing dependency-free Python local web app.
- Rust command-line app with a dependency-free initial crate.
- React + TypeScript with Vite for a browser frontend.
- Next.js + TypeScript for a React application with server routes.
- Node.js + TypeScript API for a backend without a browser interface.

These are concrete starter/check profiles, not a promise to generate every framework or deploy a service. Other languages/frameworks can follow after the profile boundary is proven.

## Acceptance conditions

1. New-project setup displays supported choices and a transparent recommendation based on the saved idea. Recommendation is labelled as rules-based guidance, with a reason and alternatives; no model is called by saving, browsing or recommending. The user can choose another supported setup. Explicit choice persists across editing/reload and is shown in exact review.
2. Existing five-field saved/approved Python intakes and their frozen snapshots/hashes continue to work. A new empty starter choice means automatic recommendation; an explicit identifier fixes the user's choice. Changing the idea/selection invalidates pending review as appropriate, without modifying an accepted project.
3. An explicit prerequisite check shows installed, missing or incompatible tools with observed versions and fixed official installation guidance. It runs only allowlisted, bounded, offline CLI probes in a trusted directory with secrets/config hooks scrubbed. It never installs global tools, starts a model or downloads a Rust toolchain. Check again detects newly available supported tool locations. GET/poll remains inert.
4. Missing/incompatible required tools prevent project creation and model work. Prerequisites are rechecked before approved setup proceeds. UI explains the missing action; it does not ask users to invent a resolution statement. Installation of OS tools remains a user action.
5. Exact setup review freezes the selected starter, destination, scaffold, trusted check recipe, dependency effects and limits. JavaScript profiles require an explicit reviewed project-only dependency installation using pinned manifests/lockfiles and the public package registry; no global installation, unreviewed model commands or package lifecycle scripts. Failure/retry preserves ownership, evidence and existing files.
6. Actual starters build, test and run with their profile's trusted commands. Frozen checks do not delegate authority to mutable package scripts or allow changed dependency manifests/lockfiles to acquire packages. Rust starts without third-party crates; its checks are locked/offline. Node/React/Next source checks and server probes run through protected project checks with bounded owned process cleanup.
7. Web profiles have a fixed protected serving interface for candidate-copy browser verification, preserving local binding, actual invocation/nonce identity and source/data isolation. CLI/API profiles use appropriate CLI or HTTP smoke checks; a template alone is never reported as a verified delivered feature.
8. The GUI retains the Review desk design, accessible keyboard interaction, clear recommendation/override/prerequisite/review states and responsive desktop/narrow layouts. Saved input/focus survive polling. New HTTP actions retain capability/Host/Origin checks and the bounded single worker; no arbitrary commands, URLs or file paths are accepted from the browser.
9. Independent fixtures cover recommendation/manual override, legacy identity/hash preservation, version/missing/timeout probes, stale approval and unsafe manifests, dependency failure/retry, actual available-tool starter checks, relevant web browser evidence and bounded GUI inspection. Missing host toolchains and untested platforms remain explicit limitations; fixture model reports are not live-model delivery proof.

No existing product, Alpha Notes, acceptance or original PDF may be changed by verification. No Paperclip, model calls, new remote repositories, merge or deployment is needed for this slice. User project setup/engineering/candidate decisions stay separate from core implementation testing. Commit/push follows the user's existing authorization for this core work; no real user approval is fabricated in tests.
