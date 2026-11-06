"""Concrete stage runners (PRO-27, PRO-14 S1b, PRO-38 S2): one `produce_artifacts` + one
`evaluate_gate` per stage, plumbed into the generic `delivery.stage_runner.run_stage` (PRO-14).

`discovery`, `architecture`, `implementation` (PRO-27, S1a), `verification` and `outcomes`
(S1b) carry no required human decision. `requirements` and `release` (PRO-38, S2) are the two
that do — the two `delivery/stage_runner.py`'s pause/resume path exists for in the first place.
All seven of `lifecycle/stages.yaml`'s stages now have a runner here; `requirements`'s output
(a declared *input* to `architecture`, `verification` and `outcomes`) is produced by a real
stage run rather than hand-seeded by each of their test suites, as it was before this PR.

`evaluate_gate` in each module is a deterministic structural check, not an agent's judgement:
every gate these five stages clear declares at least one criterion `method: agent_judgement`
(`verification`'s `ci-green-on-head` is `method: automated`, and gets the same treatment —
see `delivery/runners/verification.py`'s module docstring for why), and this package has no
model in the loop to supply one. What is here instead is a proxy that reads the artifact
actually written to disk and checks the concrete, decidable half of each criterion's
`fails_when` — enough to demonstrate the runner genuinely gates on content rather than always
passing, and exactly the kind of check a human or an agent could still override by design: it
can never be the last word on an `agent_judgement` criterion, only a floor under it.

One criterion is a genuine exception rather than a proxy: `outcomes`'s `ledger-attached` is
checked against a process ledger `delivery/runners/outcomes.py` actually generates from the
evidence trail via `delivery/ledger.py`, not a stand-in for a judgement nobody here can make.

As of S2 continued (PRO-38), `discovery`, `requirements`, `architecture`, `implementation` and
`verification` all take a required `commit` and forward it to `stage_runner.run_stage`, so their
`gate.evaluated` events carry the candidate commit the same way `release`'s always has. See
`docs/adr/0008-candidate-commit-identity.md` for what "the candidate commit" means across stages
that run before any code exists, and `demo-pro14-s2/` for a real seven-stage run on one candidate
commit, produced by these runners rather than hand-seeded.
"""
