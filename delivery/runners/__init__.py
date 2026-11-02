"""Concrete stage runners (PRO-27): one `produce_artifacts` + one `evaluate_gate` per stage,
plumbed into the generic `delivery.stage_runner.run_stage` (PRO-14).

`discovery`, `architecture` and `implementation` are the three built here — the first slice
of the six stages `delivery/stage_runner.py` left for later, chosen because none of them
carries a required human decision (`release` and `requirements` do, and are out of scope).

`evaluate_gate` in each module is a deterministic structural check, not an agent's judgement:
the gates these stages clear (`evidence-sufficiency`, `decision-record`) are declared
`method: agent_judgement` in their gate files, and this package has no model in the loop to
supply one. What is here instead is a proxy that reads the artifact actually written to
disk and checks the concrete, decidable half of each criterion's `fails_when` — enough to
demonstrate the runner genuinely gates on content rather than always passing, and exactly the
kind of check a human or an agent could still override by design: it can never be the last
word on an `agent_judgement` criterion, only a floor under it.
"""
