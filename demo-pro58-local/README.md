# The MVP without Paperclip — PRO-59 acceptance transcript

> This demonstrates standalone local workflow operation. The forge is a fake: CI is not
> verified, and nothing here has been delivered against a real repository. Real-repository
> CI is Pilot C, which is on hold.

[PRO-58](../) checked the local, Paperclip-free MVP against merged `main` (`8146159`) and found
six things it still needed to be "one local command a stranger can run and read" (see that
check's own account of the gaps, carried below). [PRO-59](../) closes five of them in one PR —
`delivery init`, the ledger's decision line, the real project key in the ledger header, the
ledger printed at the end of `delivery run`, and a dependency manifest — and this directory is
the unedited proof, including the board's four amendment conditions (A1-A4) added to PRO-59
after the original acceptance list. `G5` (renaming `FakeAdapter`/`FakeForge`) was explicitly out
of scope for this slice and is untouched.

`verify-local.sh` runs the acceptance transcript, in order, and `transcript.txt` is its output,
unedited.

- **Core under test:** this PR's branch, built on `8146159` (the `main` commit PRO-58 checked).
- **Dependencies:** `python3`, `PyYAML`, `jsonschema` — see `requirements.txt` at the repo root
  (G6), installed fresh into an empty virtualenv by the script itself (A1).

## Reproduce it

```sh
sh verify-local.sh    # creates a throwaway .venv-clean-install/ and work/, writes transcript.txt
```

(No repository is named here on purpose: ADR-0004 keeps identity in `.delivery/config.yaml`,
and `tools/check_identity.py` enforces it against this file too.)

## What the transcript shows

| § | What it proves | Evidence in `transcript.txt` |
|---|---|---|
| A1 | A clean install: fresh, empty virtualenv, nothing preinstalled | `ModuleNotFoundError: No module named 'yaml'` *before* `pip install -r requirements.txt`, then both packages importable from the same venv after |
| 1 | `delivery init` scaffolds a working config in an empty directory (G1) | `init: wrote .../.delivery/config.yaml`, then `delivery validate` passes against it unedited |
| A2.1 | No `--answer`: the run pauses at `requirements` and persists | `PAUSED`, `run: paused at 'requirements'`, `EXIT=2` |
| A2.2 | A **separate process** approves `requirements`: resumes, redoes nothing, pauses at `release` | `discovery already done`, `PAUSED` at `release`, `EXIT=2` |
| A2.3 / 3 | A **separate process** approves `release`: resumes to completion, and prints the ledger itself (G4), naming the decision (G2) instead of `None` | `7/7`, `run: complete`, `EXIT=0`, then `**requirements** (1): ... **approved** by `delivery-run-cli`` / same for `release` |
| 4 | The ledger header shows the real project key, not `fake-project` (G3) | `- Project key(s): approve`, matched against `project.key` in the scaffolded `config.yaml` |
| 5 | Rejection still works | `--answer release=reject` → `release exited outcome=fail`, `run: stopped`, `EXIT=1`, and a `rework.started` event on the trail |
| 6 | None of it needs Paperclip | step 1 and the full A2 pause/resume/resume sequence repeated under `env -i` with every `PAPERCLIP_*` variable stripped, `PATH` limited to this venv's `bin` plus `/usr/bin:/bin` → same pattern, `7/7`, `EXIT=0` |

The ledger's decision lines, quoted verbatim from `transcript.txt`'s final `A2.3 / 3` section:

```
**requirements** (1):
- `fake-run` at `2026-11-10T21:45:47Z`: **approved** by `delivery-run-cli`

**release** (1):
- `fake-run` at `2026-11-10T21:45:47Z`: **approved** by `delivery-run-cli`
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

## The board's amendment conditions (A1-A4), and their state

- **A1 — clean install.** Closed: the transcript begins by creating an empty virtualenv,
  confirming `PyYAML` is *not* importable yet, then `pip install -r requirements.txt`, then
  confirming it is. Every command after that point runs with that venv's `python3` only.
- **A2 — pause, separate-process approval, resume, twice.** Closed: the original single
  `--answer requirements=approve --answer release=approve` invocation is gone. The transcript
  now shows three separate `delivery run` processes against the same work item: no answer
  (pauses at `requirements`), a new process answering `requirements` (resumes, pauses at
  `release`), and a new process answering `release` (resumes to completion). The same pattern
  repeats under `env -i` in step 6.
- **A3 — preserve existing tests.** No existing test was deleted, skipped, marked `xfail`, or
  had an assertion loosened. `git diff --stat main -- tools/` for this PR is purely additive:
  `tools/test_init.py` (new) and one new test case appended to `tools/test_ledger.py`.
- **A4 — label the fake forge.** This file's own opening line, and the PR description, both
  carry the board's exact wording verbatim (see the quoted block at the top of this file).

## The limitation that is not a gap

**The forge is fake.** Verification's CI check runs against `FakeForge`. A real repository with
real GitHub Actions is a later slice's concern, not this command's — see the disclaimer at the
top of this file (A4).
