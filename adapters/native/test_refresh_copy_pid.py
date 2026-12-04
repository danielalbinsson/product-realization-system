"""Fresh-candidate binding and orchestration checks; no native execution."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock
from adapters.native import refresh_copy_pid as refresh
from adapters.native.refresh_copy_pid_recipe import recipe


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve(); self.target = self.root/'product'; self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target/'source.txt').write_text('candidate one')
        self.definition = dict(criteria=['copy PID'])
        self.binding = dict(schema_version=1, target=str(self.target), run_id='copy-001',
            candidate=refresh.source_fingerprint(self.target), definition_digest=refresh.digest(self.definition))
        self.directory = self.target/'.git/delivery-work/copy-001'
        self.directory.mkdir(parents=True)
        self.state = dict(target=str(self.target), run_id='copy-001', expected_fingerprint=self.binding['candidate'],
            definition_digest=self.binding['definition_digest'], definition=self.definition,
            status='blocked', blocked_kind='prerequisite', phase='qa', inflight=None)
        self.write_state()
        self.binding_path = self.root/'binding.json'; self.binding_path.write_text(json.dumps(self.binding))
        self.args = argparse.Namespace(target=self.target, output=self.root/'attempt', cargo='/cargo',
            prior_binding=self.binding_path, timeout_seconds=1500)
        self.run = refresh.RefreshCopyPIDVerification(self.args)

    def write_state(self):
        (self.directory/'state.json').write_text(json.dumps(self.state))

    def test_only_exact_current_paused_candidate_can_get_recipe(self):
        result = recipe(python='/usr/bin/python3', cargo='/cargo', binding=self.binding_path)
        self.assertEqual(len(result['checks']), 5)
        self.assertNotIn('prior_binding.json', [item['path'] for item in result['files']])
        for field, value in [('phase', 'engineer'), ('status', 'complete'), ('inflight', {'role':'qa'}),
                ('expected_fingerprint', 'old-candidate'), ('definition_digest', 'wrong')]:
            with self.subTest(field=field):
                old = self.state[field]; self.state[field] = value; self.write_state()
                with self.assertRaises(refresh.VerificationBlocked): refresh.validate_binding(self.binding, self.target)
                self.state[field] = old
        self.write_state()
        (self.target/'source.txt').write_text('candidate two')
        with self.assertRaises(refresh.VerificationBlocked): refresh.validate_binding(self.binding, self.target)

    def test_no_prior_passes_are_carried_into_new_candidate(self):
        self.run.load_binding()
        self.assertEqual(self.run.observations, [])
        self.assertEqual(self.run.prior, dict(receipt_hash=None, recipe_hash=None))
        old = copy.deepcopy(self.binding); old['candidate'] = 'old'
        with self.assertRaises(refresh.VerificationBlocked): refresh.validate_binding(old, self.target)

    def test_fixture_feedback_reuses_same_sampler_with_synthetic_identity(self):
        self.run.fixture_mode = True; self.run.app = mock.Mock(pid=123)
        self.assertEqual(self.run.feedback_pid(), 991102)
        self.assertEqual(self.run.feedback_identity(), dict(fixture_pid=991102, fixture_app_pid=123,
            synthetic=True, assigned_port=3000))
        with mock.patch.object(self.run, 'verify_live_feedback') as timing:
            self.run.verify_fixture_feedback()
        timing.assert_called_once_with()
        with mock.patch.object(refresh, 'classify', return_value='normal') as classifier:
            self.assertEqual(self.run.classify_feedback(dict(lines=['observed'], query_lines=[])), 'normal')
        classifier.assert_called_once_with(['observed'], feedback=True)

    def test_prepare_only_never_executes_native(self):
        with mock.patch.object(refresh.RefreshCopyPIDVerification, 'prepare'), \
                mock.patch.object(refresh.RefreshCopyPIDVerification, 'execute_native', side_effect=AssertionError('native')), \
                mock.patch.object(refresh.RefreshCopyPIDVerification, 'finish', return_value=2):
            result = refresh.main(['--target', str(self.target), '--output', str(self.root/'prepare'),
                '--cargo', '/cargo', '--binding', str(self.binding_path), '--prepare-only'])
        self.assertEqual(result, 2)
        self.assertEqual(json.loads((self.root/'prepare/preparation.json').read_text())['status'], 'prepared_not_verified')


if __name__ == '__main__': unittest.main()
