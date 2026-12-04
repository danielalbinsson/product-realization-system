"""Independent refresh contracts. Synthetic files/frames only, no native APIs."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock
from adapters.native import refresh_copy_pid as refresh
from adapters.native.copy_pid import CopyPIDVerification, classify
from adapters.native.live_copy_pid import LiveCopyPIDVerification, digest, source_fingerprint
from adapters.native.test_copy_pid import rows


class RefreshIndependentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve(); self.target = self.base/'candidate'; self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target/'README.md').write_text('Synthetic candidate, never native evidence')
        self.run_id = 'refresh-fixture'
        self.definition = dict(criteria=['Fixture and live proof are required'])
        self.binding = dict(schema_version=1, target=str(self.target), run_id=self.run_id,
            candidate=source_fingerprint(self.target), definition_digest=digest(self.definition))
        self.directory = self.target/'.git/delivery-work'/self.run_id
        self.directory.mkdir(parents=True)
        self.state = dict(target=str(self.target), run_id=self.run_id, expected_fingerprint=self.binding['candidate'],
            definition=self.definition, definition_digest=digest(self.definition), status='blocked', blocked_kind='prerequisite', phase='qa')
        self.write_state()
        self.binding_path = self.base/'fresh_binding.json'; self.binding_path.write_text(json.dumps(self.binding))
        args = argparse.Namespace(target=self.target, output=self.base/'output', prior_binding=self.binding_path,
            cargo='/synthetic/cargo', timeout_seconds=60)
        self.run = refresh.RefreshCopyPIDVerification(args)

    def write_state(self):
        (self.directory/'state.json').write_text(json.dumps(self.state))

    def test_candidate_binding_accepts_only_exact_paused_run_and_never_loads_prior_passes(self):
        with mock.patch.object(refresh, 'read_regular', wraps=refresh.read_regular) as reads:
            self.run.load_binding()
        self.assertEqual(self.run.verification_directory, self.directory/'verification')
        self.assertEqual(self.run.observations, [])
        self.assertEqual(self.run.prior, dict(recipe_hash=None, receipt_hash=None))
        self.assertFalse(any('receipt.json' in str(call.args[0]) for call in reads.call_args_list))
        (self.target/'README.md').write_text('Changed candidate')
        with self.assertRaises(refresh.VerificationBlocked): self.run.load_binding()

    def test_other_run_phase_definition_or_candidate_are_rejected(self):
        original = copy.deepcopy(self.state)
        changes = [dict(phase='engineer'), dict(status='running'), dict(blocked_kind='limit'),
            dict(inflight={'role':'qa'}), dict(expected_fingerprint='old'), dict(target=str(self.base)),
            dict(run_id='other'), dict(definition={'criteria':['weakened']})]
        for change in changes:
            self.state = dict(copy.deepcopy(original), **change); self.write_state()
            with self.subTest(change=change), self.assertRaises(refresh.VerificationBlocked):
                refresh.validate_binding(self.binding, self.target)

    def test_symlink_state_and_extra_prior_binding_fields_are_rejected(self):
        bad = dict(self.binding, receipt_record={'status':'passed'})
        with self.assertRaises(refresh.VerificationBlocked): refresh.validate_binding(bad, self.target)
        original = self.directory/'state.json'; saved=self.base/'state.json'; original.rename(saved); original.symlink_to(saved)
        with self.assertRaises(OSError): refresh.validate_binding(self.binding, self.target)

    def test_new_fixture_classifier_preserves_other_row_and_uses_same_bounded_sampler(self):
        self.run.fixture_mode = True
        self.assertEqual(self.run.classify_feedback(dict(lines=rows(True))), 'copied')
        bad = rows(True); bad[-1]['text'] = 'Copied'
        with self.assertRaises(refresh.VerificationBlocked): self.run.classify_feedback(dict(lines=bad))
        self.assertIs(refresh.RefreshCopyPIDVerification._feedback_take, LiveCopyPIDVerification._feedback_take)
        self.assertIs(refresh.RefreshCopyPIDVerification.verify_live_feedback, LiveCopyPIDVerification.verify_live_feedback)
        self.run.app = mock.Mock(pid=12345)
        identity = self.run.feedback_identity()
        self.assertNotIn('owned_pid', identity)
        self.assertEqual(identity['fixture_pid'], 991102)
        self.assertTrue(identity['synthetic'])

    def test_fixture_feedback_requests_fresh_timing_instead_of_old_fixed_sleep_loop(self):
        self.run.verify_live_feedback = mock.Mock()
        self.run.verify_fixture_feedback()
        self.run.verify_live_feedback.assert_called_once_with()

    def test_prepare_only_never_executes_native_work_and_cannot_pass(self):
        output = self.base/'preparation'
        with mock.patch.object(refresh.RefreshCopyPIDVerification, 'prepare'), \
             mock.patch.object(refresh.RefreshCopyPIDVerification, 'execute_native', side_effect=AssertionError('No native execution')):
            result = refresh.main(['--target', str(self.target), '--output', str(output), '--cargo', '/synthetic/cargo',
                '--binding', str(self.binding_path), '--prepare-only'])
        self.assertEqual(result, 2)
        report=json.loads((output/'report.json').read_text())
        self.assertEqual(report['status'], 'blocked')
        self.assertEqual({row['id'] for row in report['observations']}, set(refresh.CHECKS))
        self.assertTrue(all(row['status']=='blocked' for row in report['observations']))

    def protected_runner(self):
        run = self.run
        run.load_binding()
        verification = self.directory/'verification'
        run.output = verification/'attempts'/('d'*24); run.output.mkdir(parents=True)
        executable=self.base/'synthetic-interpreter'; executable.write_bytes(b'Not executable native evidence')
        definition=dict(id='native-refresh-copy-pid', candidate=self.binding['candidate'],
            definition_digest=self.binding['definition_digest'], blocker_hash='synthetic-current-blocker',
            files={'fresh_binding.json':refresh.sha256(self.binding_path)},
            executable=dict(path=str(executable), sha256=refresh.sha256(executable)))
        record=dict(definition=definition, recipe_hash=digest(definition))
        bundle=verification/'bundles'/record['recipe_hash']; bundle.mkdir(parents=True)
        (bundle/'fresh_binding.json').write_bytes(self.binding_path.read_bytes())
        (verification/'recipe.json').write_text(json.dumps(record))
        journal=dict(status='running', attempt_id=run.output.name, recipe_hash=record['recipe_hash'],
            candidate=self.binding['candidate'], blocker_hash=definition['blocker_hash'])
        (run.output/'journal.json').write_text(json.dumps(journal))
        return run, bundle

    def test_fresh_fixture_is_required_and_cleanup_precedes_live_mode(self):
        run, bundle = self.protected_runner()
        run.app=mock.Mock(pid=12345); run.stop=mock.Mock()
        def fixture(_self):
            self.assertTrue(run.fixture_mode)
            self.assertEqual(run.feedback_pid(), 991102)
            run.observations.extend(dict(id=key,status='passed') for key in ('native-paste','native-feedback'))
        with mock.patch.object(refresh, '__file__', str(bundle/'refresh_copy_pid.py')), \
             mock.patch.object(CopyPIDVerification, 'execute_native', fixture):
            run.begin_native()
        run.stop.assert_called_once_with(run.app)
        self.assertFalse(run.fixture_mode)
        self.assertEqual(run.feedback_step, 'live-native-feedback')
        self.assertEqual(run.feedback_prefix, 'live')
        self.assertEqual(len(run.observations), 2)

    def test_incomplete_or_failed_fixture_prevents_live_verification_and_cleans_up(self):
        run,bundle=self.protected_runner()
        run.app=mock.Mock(pid=12345); run.stop=mock.Mock(); run.server=mock.Mock()
        def fixture(_self):
            run.observations.append(dict(id='native-paste',status='passed'))
        with mock.patch.object(refresh, '__file__', str(bundle/'refresh_copy_pid.py')), \
             mock.patch.object(CopyPIDVerification, 'execute_native', fixture):
            with self.assertRaises(refresh.VerificationBlocked): run.execute_native()
        run.stop.assert_called_once_with(run.app)
        run.server.assert_not_called()
        self.assertFalse(run.fixture_mode)

    def test_stale_running_journal_is_rejected_before_native_launch(self):
        run,bundle=self.protected_runner()
        journal_path=run.output/'journal.json'
        journal=json.loads(journal_path.read_text()); journal['candidate']='old-candidate'
        journal_path.write_text(json.dumps(journal))
        with mock.patch.object(refresh, '__file__', str(bundle/'refresh_copy_pid.py')), \
             mock.patch.object(CopyPIDVerification, 'execute_native', side_effect=AssertionError('No native launch')):
            with self.assertRaises(refresh.VerificationBlocked): run.begin_native()

    def test_frozen_binding_tamper_is_rejected_before_native_launch(self):
        run,bundle=self.protected_runner()
        (bundle/'fresh_binding.json').write_text('Changed protected helper input')
        with mock.patch.object(refresh, '__file__', str(bundle/'refresh_copy_pid.py')), \
             mock.patch.object(CopyPIDVerification, 'execute_native', side_effect=AssertionError('No native launch')):
            with self.assertRaises(refresh.VerificationBlocked): run.begin_native()

    def test_unprotected_native_execution_never_launches_or_reaches_clipboard(self):
        self.run.load_binding()
        with mock.patch.object(CopyPIDVerification, 'execute_native', side_effect=AssertionError('No native work')):
            with self.assertRaises(refresh.VerificationBlocked): self.run.begin_native()


if __name__ == '__main__': unittest.main()
