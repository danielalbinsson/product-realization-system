# The MVP without Paperclip — PRO-59 acceptance transcript

[PRO-58](../) checked the local, Paperclip-free MVP against merged `main` (`8146159`) and found
six things it still needed to be "one local command a stranger can run and read" (see that
check's own account of the gaps, carried below). [PRO-59](../) closes five of them in one PR —
`delivery init`, the ledger's decision line, the real project key in the ledger header, the
ledger printed at the end of `delivery run`, and a dependency manifest — and this directory is
the unedited proof. `G5` (renaming `FakeAdapter`/`FakeForge`) was explicitly out of scope for
this slice and is untouched.

`verify-local.sh` runs the acceptance transcript from PRO-59's own description, in order, and
`transcript.txt` is its output, unedited.

- **Core under test:** this PR's branch, built on `8146159` (the `main` commit PRO-58 checked).
- **Dependencies:** `python3`, `PyYAML`, `jsonschema` — see `requirements.txt` at the repo root
  (G6; this is also what that gap's acceptance looks like fixed).

## Reproduce it

```sh
sh verify-local.sh    # writes the same transcript.txt; creates and removes a throwaway work/ dir
```

(No repository is named here on purpose: ADR-0004 keeps identity in `.delivery/config.yaml`,
and `tools/check_identity.py` enforces it against this file too.)

## What the transcript shows, against PRO-59's own six acceptance points

| # | What it proves | Evidence in `transcript.txt` |
|---|---|---|
| 1 | `delivery init` scaffolds a working config in an empty directory (G1) | `init: wrote .../.delivery/config.yaml`, then `delivery validate` passes against it unedited |
| 2 | One `delivery run`, both decisions answered up front | `7/7 stages`, `run: complete`, `EXIT=0` |
| 3 | The ledger prints at the end of that **same** command (G4), and names the decision, not `None` (G2) | `**requirements** (1):` / `- `fake-run` at ...: **approved** by `delivery-run-cli`` — same for `release` |
| 4 | The ledger header shows the real project key, not `fake-project` (G3) | `- Project key(s): approve`, matched against `project.key` in the scaffolded `config.yaml` |
| 5 | Rejection still works | `--answer release=reject` → `release exited outcome=fail`, `run: stopped`, `EXIT=1`, and a `rework.started` event on the trail |
| 6 | None of it needs Paperclip | steps 1-3 repeated under `env -i` with every `PAPERCLIP_*` variable stripped → `7/7`, `EXIT=0` |

The ledger's decision lines, quoted verbatim from `transcript.txt`:

```
**requirements** (1):
- `fake-run` at `2026-11-10T21:38:02Z`: **approved** by `delivery-run-cli`

**release** (1):
- `fake-run` at `2026-11-10T21:38:02Z`: **approved** by `delivery-run-cli`
```

— and, in the rejection run (point 5), the same stage rendering `**rejected**` instead.

## The gaps PRO-58 found, and their state after this PR

- **G1 — no `delivery init`.** Closed: `delivery/init.py` + `delivery/cli.py`'s new `init`
  subcommand. Refuses (non-zero) when a config already exists unless `--force`.
- **G2 — the ledger could not say what was decided.** Closed: `delivery/ledger.py` now reads
  `decision.selected_option_id` / `decision.responder` off `human.decision_answered`, rather
  than a `reason` field those events do not carry. Covered by
  `tools/test_ledger.py::test_decision_answered_renders_the_actual_decision_not_none`.
  Deliberately unchanged: the event schema and what the runner writes to the trail.
- **G3 — ledger header said `Project key(s): fake-project`.** Closed: `delivery run` now reads
  `project.key` from `.delivery/config.yaml` when one exists and threads it through to every
  event this run's `FakeAdapter` writes.
- **G4 — `delivery run` did not print the ledger.** Closed: the ledger renders at the end of
  the same command, for a complete run, a gate stop, or a pause. `--no-ledger` skips it.
- **G5 — `FakeAdapter`/`FakeForge` naming, `orchestration.adapter` handling.** Out of scope for
  this slice by the parent task's own instruction; untouched.
- **G6 — no install story.** Closed: `requirements.txt` at the repo root, and a one-line install
  instruction in the top-level `README.md`.

## The limitation that is not a gap

**The forge is fake.** Verification's CI check runs against `FakeForge`. A real repository with
real GitHub Actions is a later slice's concern, not this command's.
