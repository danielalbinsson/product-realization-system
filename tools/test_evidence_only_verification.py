#!/usr/bin/env python3
"""Disposable subprocess evidence; no native app, clipboard, model or real run."""
from __future__ import annotations
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
from delivery.host_verification import HostVerification
from delivery.work import Coordinator, WorkError
from test_work_coordinator import FixtureExecutor, QA
from test_host_verification import HELPER


class EvidenceOnlyVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve(); self.target = self.base/'product'; self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target/'README.md').write_text('Disposable preserved fixture source\n')
        self.executor = FixtureExecutor(self.target)
        qa = copy.deepcopy(QA); qa.update(verdict='blocked', blockers=['Synthetic host observation missing.'])
        qa['acceptance'][0].update(verdict='blocked', evidence='Actual fixture observation is still unavailable.')
        self.executor.overrides['qa'] = qa
        self.work = Coordinator(self.target, 'evidence-only', self.executor)
        state = self.work.create('Observe a disposable fixture.', [[sys.executable, '-c', 'pass']], max_invocations=3, fix_limit=1)
        self.work.approve(self.work.scope_digest(state), 'fixture-scope')
        self.state = self.work.resume('Hold further QA until observed fixture evidence is available.')
        self.assertEqual(self.state['blocked_kind'], 'limit')
        self.assertEqual(self.state['limit_pending']['role'], 'qa')
        self.host = HostVerification(self.work)
        self.helper = self.base/'helper.py'; self.helper.write_text(HELPER)

    def register(self, mode='passed'):
        return self.host.register(dict(schema_version=1, id='evidence-only-fixture', title='Synthetic observed check',
            description='Not native or clipboard evidence.', effects=['Write disposable synthetic evidence.'],
            checks=[dict(id='native-case', title='Synthetic observation')],
            argv=[sys.executable, '{recipe_root}/helper.py', '{output}', mode],
            files=[dict(source=str(self.helper), path='helper.py')], timeout_seconds=10), 'fixture-operator')

    def passed(self):
        view = self.register(); self.host.reserve(view['recipe_hash'], view['candidate'], 'fixture-operator')
        result = self.host.perform()
        self.assertTrue(result['can_record']); self.assertFalse(result['can_continue'])
        return result

    def test_record_preserves_paused_authority_then_later_exact_capacity_can_review_evidence(self):
        before = self.work.load(); calls = list(self.executor.calls)
        old_report = (self.work.directory/'reports/03-qa.json').read_bytes()
        passed = self.passed()
        result = self.work.record_verification_receipt(passed['receipt_hash'], passed['candidate'], 'fixture-operator')
        self.assertEqual(result['status'], 'recorded'); self.assertFalse(result['can_continue']); self.assertFalse(result['can_record'])
        state = self.work.load()
        for key in ('definition', 'definition_digest', 'approval', 'attempts', 'fix_rounds', 'limit_pending', 'phase', 'status', 'blocked_kind'):
            self.assertEqual(state[key], before[key], key)
        self.assertEqual(self.executor.calls, calls)
        self.assertEqual((self.work.directory/'reports/03-qa.json').read_bytes(), old_report)
        self.assertEqual(self.host.context(state)['receipt_hash'], passed['receipt_hash'])
        self.work.resume('A text assertion must not run QA at the call limit.')
        self.assertEqual(self.executor.calls, calls)
        proposed = self.work.extend(max_invocations=4, fix_limit=1, reason='One separately reviewed QA call using recorded fixture evidence.')
        self.work.approve_extension(self.work.extension_digest(proposed), 'fixture-capacity')
        self.assertEqual(self.executor.calls, calls)
        self.executor.overrides['qa'] = copy.deepcopy(QA)
        final = self.work.resume()
        self.assertEqual(final['status'], 'awaiting_acceptance')
        self.assertEqual(len(final['attempts']), 4); self.assertEqual(final['fix_rounds'], 0)
        self.assertEqual(final['definition'], before['definition'])
        self.assertEqual(final['host_verification_attachments'], state['host_verification_attachments'])

    def test_registration_runs_no_role_and_refuses_other_limit_and_malformed_qa_states(self):
        before = self.work.state_path.read_bytes(); calls = list(self.executor.calls)
        view = self.register(); self.assertTrue(view['evidence_only']); self.assertTrue(view['can_run'])
        self.assertEqual(self.work.state_path.read_bytes(), before); self.assertEqual(self.executor.calls, calls)
        for change in ('engineer_limit', 'source_after', 'source_before', 'finding', 'fail', 'no_event', 'active', 'wrong_phase', 'overflow'):
            state = copy.deepcopy(self.state)
            if change == 'engineer_limit': state['limit_pending']['role'] = 'engineer'
            elif change in {'source_after', 'source_before'}: state['attempts'][-1][change] = 'stale'
            elif change == 'finding': state['reports']['qa']['findings'] = [dict(severity='high', description='Implementation defect', path='feature.txt')]
            elif change == 'fail': state['reports']['qa']['acceptance'][0]['verdict'] = 'fail'
            elif change == 'no_event': state['events'] = [event for event in state['events'] if event['event'] != 'report.recorded']
            elif change == 'active': state['inflight'] = dict(role='qa')
            elif change == 'wrong_phase': state['limit_pending']['phase'] = 'engineer'
            elif change == 'overflow': state['attempts'].insert(0, dict(number=99, role='engineer'))
            with self.subTest(change=change): self.assertFalse(self.host.evidence_only(state))

    def test_attachment_validates_prefix_event_anchor_and_artifact_after_later_events(self):
        passed = self.passed(); self.host.record(passed['receipt_hash'], passed['candidate'], 'fixture-operator')
        state = self.work.load()
        for change in ('prefix', 'event', 'anchor', 'missing_anchor'):
            modified = copy.deepcopy(state)
            if change == 'prefix': modified['events'][0]['detail']['unexpected'] = 'changed'
            elif change == 'event': modified['events'][-1]['detail']['actor'] = 'changed'
            elif change == 'anchor': modified['host_verification_attachments'][0]['actor'] = 'changed'
            elif change == 'missing_anchor': del modified['host_verification_attachments']
            with self.subTest(change=change), self.assertRaises(WorkError): self.host.context(modified)
        proof = self.host._attempt(passed['attempt_id'])/'proof.txt'; proof.chmod(0o600); proof.write_text('Tampered fixture evidence')
        with self.assertRaises(WorkError): self.host.context(state)
        self.assertFalse(self.host.view()['can_continue']); self.assertFalse(self.host.view()['can_record'])

    def test_wrong_candidate_failed_receipt_source_drift_and_record_replay_do_not_mutate_run(self):
        passed = self.passed(); before = self.work.state_path.read_bytes()
        with self.assertRaises(WorkError): self.host.record(passed['receipt_hash'], 'stale', 'fixture-operator')
        self.assertEqual(self.work.state_path.read_bytes(), before)
        self.host.record(passed['receipt_hash'], passed['candidate'], 'fixture-operator')
        recorded = self.work.state_path.read_bytes()
        with self.assertRaises(WorkError): self.host.record(passed['receipt_hash'], passed['candidate'], 'fixture-operator')
        self.assertEqual(self.work.state_path.read_bytes(), recorded)
        (self.target/'feature.txt').write_text('Source drift')
        with self.assertRaises(WorkError): self.register()
        self.assertEqual(self.work.state_path.read_bytes(), recorded)

    def test_dashboard_records_without_executor_and_activity_distinguishes_ready_and_recorded(self):
        from delivery.dashboard import Dashboard
        passed = self.passed()
        def no_executor(_target):
            raise AssertionError('Evidence-only operations must not construct an AI adapter.')
        dashboard = Dashboard({'Disposable fixture': self.target}, executor_factory=no_executor)
        self.addCleanup(dashboard.close)
        project_id = next(iter(dashboard.projects))
        detail = dashboard.detail(project_id, self.work.run_id)
        self.assertEqual(detail['activity']['current']['label'], 'Verification passed; record evidence')
        self.assertFalse(detail['verification_task']['can_continue'])
        self.assertTrue(detail['verification_task']['can_record'])
        with self.assertRaises(WorkError):
            dashboard.submit_verification(project_id, self.work.run_id, dict(action='continue-verified', receipt_hash=passed['receipt_hash']))
        before = self.work.load(); calls = list(self.executor.calls)
        dashboard.submit_verification(project_id, self.work.run_id, dict(action='record-verification', receipt_hash=passed['receipt_hash'], candidate=passed['candidate'], actor='fixture-operator'))
        dashboard._future.result(timeout=5)
        self.assertEqual(dashboard.job()['status'], 'completed')
        detail = dashboard.detail(project_id, self.work.run_id)
        self.assertEqual(detail['activity']['current']['label'], 'Evidence recorded; review QA capacity')
        self.assertFalse(detail['verification_task']['can_continue'])
        self.assertFalse(detail['verification_task']['can_record'])
        self.assertEqual(self.work.load()['attempts'], before['attempts'])
        self.assertEqual(self.executor.calls, calls)

    def test_later_qa_prerequisite_preserves_valid_receipt_without_reauthorizing_old_check(self):
        passed = self.passed()
        self.work.record_verification_receipt(passed['receipt_hash'], passed['candidate'], 'fixture-operator')
        recipe_before = (self.host.directory/'recipe.json').read_bytes()
        proposed = self.work.extend(max_invocations=4, fix_limit=1, reason='Review recorded fixture observations.')
        self.work.approve_extension(self.work.extension_digest(proposed), 'fixture-capacity')
        qa = copy.deepcopy(QA)
        qa.update(verdict='blocked', blockers=['Original scope also requires a controlled live listener observation.'])
        self.executor.overrides['qa'] = qa
        state = self.work.resume()
        self.assertEqual(state['blocked_kind'], 'prerequisite')
        self.assertTrue(all(item['verdict'] == 'pass' for item in state['reports']['qa']['acceptance']))
        before = self.work.state_path.read_bytes()
        view = self.host.view()
        self.assertEqual(view['status'], 'additional_required')
        self.assertFalse(view['can_run']); self.assertFalse(view['can_continue']); self.assertFalse(view['can_record'])
        self.assertIsNone(view['error'])
        self.assertIn('remains valid', view['notice'])
        self.assertIn('live listener', view['notice'])
        self.assertEqual(self.host.context(state)['receipt_hash'], passed['receipt_hash'])
        self.assertEqual(self.work.state_path.read_bytes(), before)
        self.assertEqual((self.host.directory/'recipe.json').read_bytes(), recipe_before)
        self.assertEqual(len(state['attempts']), 4)
        from delivery.dashboard import Dashboard
        dashboard = Dashboard({'fixture': self.target})
        detail = dashboard.detail('project-1', self.work.run_id)
        self.assertEqual(detail['presentation']['status_label'], 'Additional verification needed')
        self.assertNotIn('Candidate or blocker changed', detail['presentation']['guidance']['happened'])
        self.assertEqual(detail['presentation']['guidance']['target'], 'host')
        self.assertEqual(detail['verification_task']['status'], 'additional_required')
        artifact = self.host._attempt(view['attempt_id'])/view['report']['artifacts'][0]['path']
        artifact.write_bytes(b'changed proof')
        self.assertEqual(self.host.view()['status'], 'unavailable')
        with self.assertRaises(WorkError):
            self.host.context(state)

    def test_reviewed_replacement_recipe_is_not_hidden_by_older_passed_journal(self):
        passed = self.passed()
        self.host.record(passed['receipt_hash'], passed['candidate'], 'fixture-operator')
        proposed = self.work.extend(max_invocations=4, fix_limit=1, reason='Review existing evidence.')
        self.work.approve_extension(self.work.extension_digest(proposed), 'fixture-capacity')
        qa = copy.deepcopy(QA)
        qa.update(verdict='blocked', blockers=['Additional original live prerequisite remains.'])
        self.executor.overrides['qa'] = qa
        state = self.work.resume()
        self.assertEqual(self.host.view()['status'], 'additional_required')
        old_receipt = (self.host._attempt(passed['attempt_id'])/'receipt.json').read_bytes()
        replacement = self.register()
        self.assertNotEqual(replacement['recipe_hash'], passed['recipe_hash'])
        self.assertEqual(replacement['status'], 'review')
        self.assertTrue(replacement['can_run'])
        self.assertFalse(replacement['can_continue'])
        self.assertIsNone(replacement['error'])
        self.assertEqual(replacement['previous_attempt']['recipe_hash'], passed['recipe_hash'])
        self.assertEqual(self.work.load(), state)
        self.assertEqual((self.host._attempt(passed['attempt_id'])/'receipt.json').read_bytes(), old_receipt)

    def test_record_invalidates_existing_pending_capacity_review_without_rewriting_history(self):
        proposed = self.work.extend(max_invocations=4, fix_limit=1, reason='A pending fixture capacity review.')
        old_hash = self.work.extension_digest(proposed); old_proposal = copy.deepcopy(proposed['extensions'])
        passed = self.passed(); self.host.record(passed['receipt_hash'], passed['candidate'], 'fixture-operator')
        with self.assertRaises(WorkError): self.work.approve_extension(old_hash, 'stale-approval')
        state = self.work.load(); self.assertEqual(state['extensions'], old_proposal)
        self.assertEqual(len(state['attempts']), 3); self.assertEqual(state['blocked_kind'], 'limit')


if __name__ == '__main__':
    unittest.main()
