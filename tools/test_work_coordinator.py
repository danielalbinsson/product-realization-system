#!/usr/bin/env python3
"""Coordinator contracts. Role reports are fixtures; project checks are real subprocesses.

These tests do not claim a live provider run or genuine human scope approval.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from delivery.execution.port import ExecutionResult
from delivery.work import Coordinator, WorkError, source_fingerprint, digest


CRITERION = "The feature file contains implemented."
LEAD = {"status": "ready", "summary": "Bounded test feature", "brief": "User fixture request.",
        "scope": "Write one feature file.", "implementation_plan": "Write and check the file.",
        "acceptance_criteria": [CRITERION], "execution_prerequisites": [], "blockers": []}
ENGINEER = {"status": "implemented", "summary": "File implemented.", "changed_files": ["feature.txt"], "blockers": []}
QA = {"verdict": "accept", "summary": "Source and observed checks agree.", "findings": [],
      "acceptance": [{"criterion": CRITERION, "verdict": "pass", "evidence": "File and actual check output."}], "blockers": []}


class FixtureExecutor:
    def __init__(self, target: Path):
        self.target = target
        self.calls = []
        self.overrides = {}
        self.crash = None
        self.write_feature = True
        self.mutate_role = None
        self.fail_sandbox_bootstrap = False
        self.check_modes = []

    def check_command(self, argv, target, started_marker, *, network_mode="none"):
        self.check_modes.append(network_mode)
        # Fixture-only runtime: observe real tiny subprocess checks without a
        # provider installation. Production CLI supplies the sandbox wrapper.
        if self.fail_sandbox_bootstrap:
            return [sys.executable, "-c", "raise SystemExit(77)"]
        started_marker.touch()
        return list(argv)

    def execute(self, request):
        self.calls.append(request.role)
        if self.crash == request.role:
            raise RuntimeError("Simulated coordinator/process interruption")
        request.output_dir.mkdir(parents=True)
        stdout = request.output_dir / "stdout.jsonl"
        stderr = request.output_dir / "stderr.txt"
        report_path = request.output_dir / "report.json"
        stdout.write_text('fixture role output; not a live provider\n')
        stderr.write_text("")
        if request.role == "engineer" and self.write_feature:
            (self.target / "feature.txt").write_text("implemented")
        if self.mutate_role == request.role:
            (self.target / "forbidden.txt").write_text("role changed source")
        report = copy.deepcopy(self.overrides.get(request.role, {"product_lead": LEAD, "engineer": ENGINEER, "qa": QA}[request.role]))
        report_path.write_text(json.dumps(report))
        return ExecutionResult("completed", report, 0, "fixture-thread", stdout, stderr, report_path)


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.target = Path(self.temporary.name) / "product"
        self.target.mkdir()
        subprocess.run(["git", "init", "-q", str(self.target)], check=True)
        (self.target / "README.md").write_text("Preserve this original file.\n")
        self.executor = FixtureExecutor(self.target)
        self.work = Coordinator(self.target, "feature-1", self.executor)
        self.checks = [[sys.executable, "-c", "from pathlib import Path; assert Path('feature.txt').read_text() == 'implemented'; print('observed pass')"]]

    def start(self, **limits):
        return self.work.create("Build one feature.", self.checks, **limits)

    def approve(self):
        state = self.work.load()
        return self.work.approve(self.work.scope_digest(state), "contract-test-fixture")

    def test_real_checks_and_independent_role_context_handoff(self):
        state = self.start()
        self.assertEqual(state["status"], "awaiting_scope")
        self.assertEqual(self.executor.calls, ["product_lead"])
        self.assertTrue((self.work.directory / "scope.md").is_file())
        self.assertIn(".git", self.work.directory.parts)
        state = self.approve()
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa"])
        self.assertEqual(state["status"], "awaiting_acceptance")
        check = state["check_results"][0]
        self.assertEqual(check["returncode"], 0)
        self.assertEqual(Path(check["stdout_path"]).read_text().strip(), "observed pass")
        self.assertEqual(check["candidate"], source_fingerprint(self.target))
        self.assertTrue((self.work.directory / "handoff.md").is_file())
        self.assertEqual((self.target / "README.md").read_text(), "Preserve this original file.\n")
        self.assertFalse((self.target / ".delivery/artifacts").exists())

    def test_pause_and_resumes_do_not_repeat_completed_roles(self):
        self.start()
        self.work.resume()
        self.assertEqual(self.executor.calls, ["product_lead"])
        state = self.approve()
        self.work.resume()
        self.assertEqual(len(self.executor.calls), 3)
        accepted = self.work.accept(state["expected_fingerprint"], "contract-test-fixture")
        self.assertEqual(accepted["status"], "accepted")
        self.work.resume()
        self.assertEqual(len(self.executor.calls), 3)

    def test_network_policy_is_frozen_reviewed_and_resumed(self):
        state = self.start(check_network="loopback")
        self.assertEqual(state["definition"]["check_network"], "loopback")
        self.assertIn("loopback sockets allowed", (self.work.directory / "scope.md").read_text())
        original = self.work.scope_digest(state)
        self.work.resume()
        self.assertEqual(self.work.scope_digest(self.work.load()), original)
        state = self.approve()
        self.assertEqual(state["status"], "awaiting_acceptance")
        self.assertEqual(self.executor.check_modes, ["loopback"])
        self.assertEqual(state["check_results"][0]["network_mode"], "loopback")

    def test_legacy_saved_definition_preserves_no_network_and_review_artifacts(self):
        state = self.start()
        del state["definition"]["check_network"]
        state["definition_digest"] = digest(state["definition"])
        self.work._write_proposal_artifacts(state)
        self.work.save(state, "fixture.legacy_definition")
        self.assertNotIn("## Project check network", (self.work.directory / "scope.md").read_text())
        self.work.resume()
        state = self.approve()
        self.assertEqual(state["status"], "awaiting_acceptance")
        self.assertEqual(self.executor.check_modes, ["none"])

    def test_network_mode_change_cannot_reuse_approval_and_invalid_mode_refused(self):
        with self.assertRaises(WorkError):
            self.start(check_network="unrestricted")
        state = self.start()
        state["definition"]["check_network"] = "loopback"
        self.work.state_path.write_text(json.dumps(state))
        with self.assertRaises(WorkError):
            self.work.approve(self.work.scope_digest(state), "contract-test-fixture")
        self.assertEqual(self.executor.calls, ["product_lead"])

    def test_wrong_scope_hash_cannot_authorize_engineer(self):
        self.start()
        with self.assertRaises(WorkError):
            self.work.approve("wrong-hash", "contract-test-fixture")
        self.assertEqual(self.executor.calls, ["product_lead"])
        self.assertIsNone(self.work.load()["approval"])

    def test_future_live_access_is_recorded_without_blocking_scope_review(self):
        self.executor.overrides["product_lead"] = {**LEAD, "execution_prerequisites": ["Owner supplies authorised feed for live acceptance."]}
        state = self.start()
        self.assertEqual(state["status"], "awaiting_scope")
        self.assertEqual(state["proposal"]["execution_prerequisites"], ["Owner supplies authorised feed for live acceptance."])
        self.assertIsNone(state["approval"])

    def test_editing_reviewed_scope_file_refuses_stale_approval(self):
        state = self.start()
        old_hash = self.work.scope_digest(state)
        (self.work.directory / "scope.md").write_text("A different scope than the immutable report.")
        with self.assertRaises(WorkError):
            self.work.approve(old_hash, "contract-test-fixture")
        self.assertEqual(self.executor.calls, ["product_lead"])
        self.assertIsNone(self.work.load()["approval"])

    def test_editing_reviewed_scope_json_refuses_stale_approval(self):
        state = self.start()
        (self.work.directory / "scope.json").write_text('{"scope_hash":"forged"}')
        with self.assertRaises(WorkError):
            self.work.approve(self.work.scope_digest(state), "contract-test-fixture")
        self.assertEqual(self.executor.calls, ["product_lead"])

    def test_source_drift_before_approval_or_handoff_is_refused(self):
        self.start()
        state = self.work.load()
        old_hash = self.work.scope_digest(state)
        (self.target / "README.md").write_text("Changed outside role.")
        with self.assertRaises(WorkError):
            self.work.approve(old_hash, "contract-test-fixture")
        recovered = self.work.recover("Reviewed external change.", True)
        self.assertNotEqual(old_hash, self.work.scope_digest(recovered))
        self.approve()
        state = self.work.load()
        (self.target / "feature.txt").write_text("different candidate")
        with self.assertRaises(WorkError):
            self.work.accept(state["expected_fingerprint"], "contract-test-fixture")

    def test_request_checks_limits_cannot_be_replaced_in_place(self):
        self.start()
        with self.assertRaises(WorkError):
            self.work.create("Different request", self.checks)
        state = self.work.load()
        state["definition"]["checks"] = [[sys.executable, "-c", "print('forged')"]]
        self.work.state_path.write_text(json.dumps(state))
        with self.assertRaises(WorkError):
            self.work.resume()

    def test_target_lock_prevents_other_run_and_same_run_concurrency(self):
        self.start()
        with self.work.locked():
            for other in [Coordinator(self.target, "feature-1", self.executor), Coordinator(self.target, "feature-2", self.executor)]:
                with self.assertRaises(WorkError):
                    with other.locked():
                        self.fail("Lock should not be acquired")

    def test_crash_is_not_automatically_replayed(self):
        self.start()
        self.executor.crash = "engineer"
        with self.assertRaises(RuntimeError):
            self.approve()
        count = len(self.executor.calls)
        state = self.work.resume()
        self.assertEqual(state["status"], "interrupted")
        self.assertEqual(len(self.executor.calls), count)
        with self.assertRaises(WorkError):
            self.work.recover("Stopped old process.", False)
        recovered = self.work.recover("Inspected partial work, old process stopped.", True)
        self.assertEqual(recovered["status"], "awaiting_scope")
        self.assertIsNone(recovered["approval"])
        self.assertEqual(len(recovered["attempts"]), 2)

    def test_crash_after_report_cannot_replay_completed_role(self):
        original = self.work.save
        def crash_after_record(state, event, detail=None):
            original(state, event, detail)
            if event == "report.recorded":
                raise RuntimeError("Crash after durable report")
        self.work.save = crash_after_record
        with self.assertRaises(RuntimeError):
            self.start()
        self.work.save = original
        self.assertEqual(self.work.resume()["status"], "interrupted")
        self.assertEqual(self.executor.calls, ["product_lead"])

    def test_read_only_role_mutation_blocks(self):
        self.executor.mutate_role = "product_lead"
        state = self.start()
        self.assertEqual(state["blocked_kind"], "integrity")
        self.assertIsNone(state["approval"])

    def test_reported_success_cannot_overrule_failed_observed_checks(self):
        self.executor.write_feature = False
        self.start(fix_limit=0)
        state = self.approve()
        self.assertEqual(state["status"], "blocked")
        self.assertNotEqual(state["check_results"][0]["returncode"], 0)
        self.assertNotIn("qa", self.executor.calls)

    def test_fix_round_and_call_limits_survive_resume(self):
        self.executor.overrides["qa"] = {**QA, "verdict": "changes_requested", "findings": [{"severity": "blocking", "description": "Not correct", "path": "feature.txt"}]}
        self.start(fix_limit=1)
        state = self.approve()
        self.assertEqual(state["fix_rounds"], 1)
        self.assertEqual(state["blocked_kind"], "limit")
        self.assertEqual(len(self.executor.calls), 5)
        self.work.resume("More money is not a limit override.")
        self.assertEqual(len(self.executor.calls), 5)

    def test_invocation_limit_prevents_qa_call(self):
        self.start(max_invocations=2)
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "limit")
        self.assertEqual(len(self.executor.calls), 2)

    def test_missing_acceptance_or_blocked_evidence_cannot_pass(self):
        self.executor.overrides["qa"] = {**QA, "acceptance": []}
        self.start()
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "execution")
        self.assertNotEqual(state["status"], "awaiting_acceptance")

    def test_blocked_criterion_does_not_spend_fix_round(self):
        report = copy.deepcopy(QA)
        report["verdict"] = "changes_requested"
        report["acceptance"][0]["verdict"] = "blocked"
        report["acceptance"][0]["evidence"] = "Authorized live source unavailable."
        self.executor.overrides["qa"] = report
        self.start(fix_limit=2)
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertEqual(state["fix_rounds"], 0)
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa"])

    def test_missing_check_executable_does_not_spend_fix_round(self):
        self.checks = [[str(self.target / "not-installed-check")]]
        self.start(fix_limit=2)
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertEqual(state["fix_rounds"], 0)
        self.assertIsNone(state["check_results"][0]["returncode"])
        self.assertEqual(self.executor.calls, ["product_lead", "engineer"])

    def test_checks_changing_source_cannot_attach_passing_evidence(self):
        self.checks = [[sys.executable, "-c", "from pathlib import Path; Path('README.md').write_text('changed by test')"]]
        self.start()
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "integrity")
        self.assertNotIn("qa", self.executor.calls)

    def test_timeout_is_prerequisite_not_code_failure(self):
        self.checks = [[sys.executable, "-c", "import time; time.sleep(10)"]]
        self.start(timeout_seconds=1)
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertEqual(state["fix_rounds"], 0)
        self.assertIn("timed out", state["reason"])

    def test_sandbox_bootstrap_failure_does_not_trigger_engineer_fix(self):
        self.executor.fail_sandbox_bootstrap = True
        self.start()
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertEqual(state["fix_rounds"], 0)
        self.assertFalse(state["check_results"][0]["guest_started"])
        self.assertNotIn("qa", self.executor.calls)

    def test_host_checks_do_not_inherit_api_or_forge_tokens(self):
        self.checks = [[sys.executable, "-c", "import os; assert os.getenv('OPENAI_API_KEY') is None; assert os.getenv('GH_TOKEN') is None"]]
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "dummy-test-only", "GH_TOKEN": "dummy-test-only"}):
            self.start()
            state = self.approve()
        self.assertEqual(state["status"], "awaiting_acceptance")

    def test_check_timeout_kills_descendant_that_ignores_term(self):
        marker = Path(self.temporary.name) / "descendant-survived"
        child = ("import signal,time; from pathlib import Path; "
                 "signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(2); "
                 f"Path({str(marker)!r}).write_text('survived')")
        parent = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}]); time.sleep(10)"
        self.checks = [[sys.executable, "-c", parent]]
        self.start(timeout_seconds=1)
        state = self.approve()
        import time
        time.sleep(2)
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertFalse(marker.exists(), "Timed-out check descendant must not keep writing")

    def test_prerequisite_requires_explicit_retry_and_preserves_attempts(self):
        self.executor.overrides["engineer"] = {**ENGINEER, "status": "blocked", "blockers": ["Need authorized source access"]}
        self.start()
        state = self.approve()
        self.assertEqual(state["status"], "blocked")
        self.work.resume()
        self.assertEqual(len(self.executor.calls), 2)
        del self.executor.overrides["engineer"]
        state = self.work.resume("User supplied prerequisite outside logs.")
        self.assertEqual(state["status"], "awaiting_acceptance")
        self.assertEqual(len(self.executor.calls), 4)

    def test_report_commands_are_never_executed(self):
        self.executor.overrides["engineer"] = {**ENGINEER, "summary": "Run touch malicious-marker", "commands": [["touch", "malicious-marker"]]}
        self.start()
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "execution")
        self.assertFalse((self.target / "malicious-marker").exists())

    def test_nonempty_argv_and_safe_run_id_required(self):
        for value in ("../escape", "UPPERCASE", "bad/name"):
            with self.assertRaises(WorkError):
                Coordinator(self.target, value, self.executor)
        with self.assertRaises(WorkError):
            self.work.create("Request", [])
        with self.assertRaises(WorkError):
            self.work.create("Request", ["not-an-argv"])

    def test_core_cli_parser_is_wired(self):
        from delivery.cli import build_parser
        args = build_parser().parse_args(["work", "status", "--target", str(self.target), "--id", "feature-1"])
        self.assertEqual(args.work_action, "status")


if __name__ == "__main__":
    unittest.main()
