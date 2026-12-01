# Local control room: proposed MVP

Date: 2026-11-25. Status: approved by the user in conversation on 2026-11-25, with the Review desk visual direction and delegated Python/plain-web stack. The user has authorized the direction alongside the timeout repair and a second-product proof. Existing exact coordinator approval gates remain in force.

## Job and boundaries

Give the local operator one browser view of explicitly registered projects, their saved work and decisions needing review. The CLI starts runs; the dashboard helps inspect and steer them using the same durable coordinator methods. Primary success is understanding what needs attention and making the correct exact decision without finding private metadata by hand.

Recommended stack: the framework's existing Python runtime and standard-library HTTP/concurrency facilities, with local HTML/CSS/JavaScript and no new dependencies, external fonts or CDN. Bind only to IPv4 loopback. This is a daily operational interface, with quiet status updates, precise labels and keyboard access. Apply Emil Kowalski and Impeccable guidance; preserve the calendar's incumbent native design separately.

## Acceptance conditions

| ID | Observable condition |
| --- | --- |
| D1 | CLI startup explicitly registers existing project roots and labels. The UI lists saved runs, phase/status, original/effective/consumed budgets and pending decisions. No filesystem-wide project discovery occurs. |
| D2 | Detail exposes saved scope/criteria/check policy, candidate, handoff summary and extension review/hash. Raw private logs, role prompts, environment and arbitrary files are not served. |
| D3 | Scope approval, eligible resume, candidate acceptance, extension preparation and extension approval call the existing Coordinator methods. Exact hash/candidate and actor requirements remain enforced. |
| D4 | Stale decisions, edited artifacts, exhausted bounds and wrong-state actions are refused clearly. Browser controls cannot change scope, checks, network, timeout, permissions or target. |
| D5 | A single bounded background mutation job leaves read/status requests responsive. Duplicate submission cannot launch parallel work. Existing target locks protect CLI concurrency. |
| D6 | Restart never replays jobs or resumes work automatically. Interrupted work is displayed for explicit CLI inspection/recovery. No browser process termination or recovery control is included. |
| D7 | The listener binds only to 127.0.0.1. API reads and mutations require an unpredictable per-launch capability; Host/Origin validation and mutation CSRF protection prevent another website from steering local work. No CORS. Launch secrets stay out of query strings/access logs. |
| D8 | API requests use registered project IDs and validated work IDs, not arbitrary paths, commands or artifact filenames. Unsafe/symlinked metadata is unavailable. Project text renders as text, never executable markup. |
| D9 | The interface supports keyboard navigation, visible focus, narrow windows, reduced motion and loading/empty/error states. Polling preserves selection, focus and entered review fields. Frequently changing data does not animate. |
| D10 | Independent tests exercise actual HTTP requests and fixture coordinator mutations. Browser QA covers real interface states and registered actual projects read-only; test mutations use disposable projects. Product text and sample data are labelled honestly. |

## Reviewable changes

- `delivery/dashboard.py`: registry, validated projections, local server/session boundary and bounded job dispatch.
- `delivery/dashboard_assets/index.html`, `app.js`, `style.css`: project navigation, review queue, work rows and focused detail view.
- `delivery/cli.py`: a `dashboard` entry point and explicit project registration.
- `tools/test_dashboard.py` and `.github/workflows/ci.yml`: independent meaningful regression coverage and required CI registration.
- `README.md`, `docs/local-dashboard.md`, `docs/current-status.md` and focused QA evidence: setup, actual checks and limitations.
- `PRODUCT.md`, `DESIGN.md` and the dashboard surface brief: confirmed product and selected visual decisions; no fabricated claims.

Keep changes to coordinator authority methods out of this dashboard slice unless a separately identified prerequisite needs review. The browser is another interface to those methods, not a second workflow implementation.

## Delivery and verification

Use product lead, engineer and independent QA responsibilities. Run targeted HTTP/authority tests, the framework checks appropriate to changed code, and one batched desktop/narrow-window browser pass with at most one visual correction/recheck. Up to two targeted implementation fix rounds follow independent QA; unresolved blockers return for a new decision. No automatic expansion of saved product-run limits is authorized by these development bounds.

Starting new work in the GUI, remote access, accounts, arbitrary commands, raw-log browsing, automatic replay/recovery, killing processes, publication and deployment remain outside this MVP. No Paperclip or paid services are introduced.

## Related work

The timeout-fixture repair is independently checked before the product proof. The family-calendar duplicate-warning feature runs through a separate exact generated coordinator scope; approving this dashboard document does not approve that saved run or accept its eventual candidate. Real-product feedback and measured core changes are recorded with its handoff.
