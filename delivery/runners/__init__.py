"""Concrete stage runners (PRO-27, PRO-14 S1b): one `produce_artifacts` + one `evaluate_gate`
per stage, plumbed into the generic `delivery.stage_runner.run_stage` (PRO-14).

`discovery`, `architecture`, `implementation` (PRO-27, S1a), `verification` and `outcomes`
(S1b) are the five built here — of the six stages `delivery/stage_runner.py` left for later,
every one that carries no required human decision (`release` and `requirements` do, and are
out of scope; `requirements`'s output is a declared *input* to two of these five, and is
hand-seeded by their test suites until a runner for it exists).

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
"""
