# The MVP without Paperclip — PRO-58

[PRO-58](../) revised the MVP to this: **one local command running all seven stages, with local
approval and rejection, persisted state, resume, and a readable ledger, requiring no Paperclip
server, account, token or API.**

This directory is the check of how much of that already exists. The answer is: all six
properties, on merged `main`, today. `verify-local.sh` runs them and `transcript.txt` is its
output, unedited.

> **Directory name.** This was captured from a working directory named `demo-pro58-local/`, and
> the paths printed inside `transcript.txt` still say so — it is an unedited capture and has not
> been rewritten. It is stored here as `demo-pro58-check/` so that it does not collide with
> PRO-59's *post*-fix acceptance transcript (PR #25), which keeps the `demo-pro58-local/` name.
> This directory is the **before**: the measurement that found the gaps below. That one is the
> **after**.

- **Core under test:** `8146159` — the merge of PR #22 (`delivery run`), which is what `main`
  holds. Not a branch, not a patched copy.
- **Dependencies:** `python3`, `PyYAML`, `jsonschema`. No network, no daemon, no account.

## Reproduce it

```sh
git clone <this repository> core
(cd core && git checkout 8146159)
sh verify-local.sh          # writes the same transcript.txt
```

(The repository is not named here on purpose: ADR-0004 keeps identity in
`.delivery/config.yaml`, and `tools/check_identity.py` enforces it against this file too.)

## What the transcript shows, section by section

| § | What it proves | Evidence |
|---|---|---|
| **A** | One command, all seven stages, both approvals given locally | `delivery run --answer requirements=approve --answer release=approve` → `7/7 stages`, `EXIT=0` |
| **B1** | A missing answer pauses the run and persists it | `PAUSED` at requirements, `EXIT=2`, trail left open |
| **B2** | A **separate process** resumes it and redoes nothing | four stages run, discovery reads `already done` |
| **B3** | **Rejection** works locally and is recorded, not just refused | `release exited outcome=fail`, `EXIT=1`, and a `rework.started` event carrying the reason |
| **C** | None of it needs Paperclip | the same run under `env -i` with every `PAPERCLIP_*` variable stripped → `7/7`, `EXIT=0`; and zero imports of the adapter in `delivery/` on `main` |
| **D** | There is a readable ledger | `delivery ledger` → a markdown report, 37 events, 0 problems |

Persisted state is `.delivery/evidence/trail.jsonl`, append-only. There is no runner state
anywhere else, which is why B2 and B3 work from cold processes (ADR-0002, as amended).

## The gaps this check found

These are the whole remaining distance to the MVP as PRO-58 defines it. None is deep.

**G1 — it is not yet one command.** `delivery run` needs `.delivery/config.yaml` to have been
hand-authored and `delivery apply` to have been run first. (A bare directory does work, against
core defaults — that is how the PRO-44 live run was driven — but then `delivery validate` has no
config to validate.) Missing: `delivery init`.

**G2 — the ledger cannot say what was decided, or by whom.** Section D of the transcript ends on
the real symptom:

```
**requirements** (1):
- `fake-run` at `2026-11-10T19:45:00Z`: None
```

The `None` is a defect, not an absence of data: `delivery/ledger.py:466` records
`{"run", "at", "reason"}` for a `human.decision_answered` event, but that event has no top-level
`reason` — the answer lives at `decision.selected_option_id` and `decision.responder`, both of
which *are* on the trail (section B3 prints them). So the one line a reader most needs — approved
or rejected, and by whom — renders as `None`.

**G3 — the ledger's header says `Project key(s): fake-project`.** It reports the adapter's
project label rather than `project.key` from `config.yaml`. Cosmetic, but it makes real output
look like test output.

**G4 — the ledger is a second command.** `delivery run` finishes without printing it.

**G5 — the local path is named `FakeAdapter` / `FakeForge`.** A test double is the product's
default runtime. The fixture `config.yaml` even declares `orchestration.adapter: paperclip`,
which `delivery run` silently ignores. Nothing is broken; the names and that dead config key
describe the product wrongly.

**G6 — no install story.** No `requirements.txt` and no `pyproject.toml`, though the code needs
PyYAML and jsonschema.

## The limitation that is not a gap

**The forge is fake.** Verification's CI check runs against `FakeForge`. A real repository with
real GitHub Actions is Pilot C, which is on hold. That is a deliberate boundary of this MVP, not
something the remaining scope closes.
