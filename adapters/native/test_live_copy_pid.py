"""Synthetic protocol/native-observer contracts; no native app, paste or sockets."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from adapters.native.live_copy_pid import (LiveCopyPIDVerification, VerificationBlocked, classify_live,
    digest, matched_paste, source_fingerprint, validate_prior, main)
from adapters.native.live_copy_pid_recipe import recipe
from delivery.work import source_fingerprint as core_fingerprint


def row(text, y=.1, x=.1):
    return dict(text=text, confidence=.99, x=x, y=y, width=.2, height=.03)


def live_rows(copied=False):
    return [row('Port 45678'), row('Runtime: All', .15), row('Purpose: All', .2),
            row('python PID 12345', .4, .2), row('Copied' if copied else 'Copy PID', .4, .8),
            row('Live refresh paused', .8)]


class LiveCopyPIDTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve(); self.target = self.base/'candidate'; self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target/'README.md').write_text('Synthetic preserved candidate\n')
        candidate = source_fingerprint(self.target)
        directory = self.target/'.git/delivery-work/fixture/verification'
        self.bundle = directory/'bundles'; self.bundle.mkdir(parents=True)
        self.executable = self.base/'reviewed-interpreter'; self.executable.write_bytes(b'Synthetic interpreter identity; never executed')
        import hashlib
        self.hash = lambda value: hashlib.sha256(value).hexdigest()
        run_definition = {'request': 'Synthetic preserved scope', 'checks': []}
        definition_digest = digest(run_definition)
        definition = dict(candidate=candidate, definition_digest=definition_digest, blocker_hash='b'*64,
            files={'old-helper.py': self.hash(b'Synthetic prior helper')},
            executable=dict(path=str(self.executable), sha256=self.hash(self.executable.read_bytes())))
        recipe_record = dict(definition=definition, recipe_hash=digest(definition))
        self.bundle = self.bundle/recipe_record['recipe_hash']; self.bundle.mkdir()
        (self.bundle/'old-helper.py').write_bytes(b'Synthetic prior helper')
        self.attempt = directory/'attempts'/('a'*24); self.attempt.mkdir(parents=True)
        (self.attempt/'proof.txt').write_bytes(b'Synthetic carried artifact; not native observation')
        report = dict(status='passed', summary='Synthetic protocol-only fixture',
            observations=[dict(id=name, status='passed', evidence='Synthetic receipt contract, not native evidence')
                          for name in ('native-paste', 'native-feedback')],
            artifacts=[dict(path='proof.txt', description='Synthetic preserved bytes', sha256=self.hash((self.attempt/'proof.txt').read_bytes()))])
        receipt = dict(attempt_id='a'*24, recipe_hash=recipe_record['recipe_hash'], candidate=candidate,
            definition_digest=definition_digest, blocker_hash='b'*64, report=report)
        receipt_record = dict(receipt=receipt, receipt_hash=digest(receipt))
        (self.attempt/'receipt.json').write_text(json.dumps(receipt_record))
        self.binding = dict(schema_version=1, target=str(self.target), run_id='fixture', candidate=candidate,
            definition_digest=definition_digest, recipe_record=recipe_record, receipt_record=receipt_record,
            attempt_directory=str(self.attempt), bundle_directory=str(self.bundle))
        (directory.parent/'state.json').write_text(json.dumps(dict(target=str(self.target), run_id='fixture', expected_fingerprint=candidate, definition=run_definition, definition_digest=definition_digest)))
        self.binding_path = self.base/'prior_binding.json'; self.binding_path.write_text(json.dumps(self.binding))

    def test_candidate_fingerprint_matches_core_identity_and_prior_copies_exact_bytes(self):
        self.assertEqual(source_fingerprint(self.target), core_fingerprint(self.target))
        output = self.base/'new-evidence'; output.mkdir()
        before = (self.attempt/'proof.txt').read_bytes()
        result = validate_prior(self.binding, self.target, copy_to=output)
        self.assertEqual((output/'prior/proof.txt').read_bytes(), before)
        self.assertEqual((self.attempt/'proof.txt').read_bytes(), before)
        self.assertEqual(result['receipt_hash'], self.binding['receipt_record']['receipt_hash'])
        self.assertEqual(len(result['observations']), 2)
        self.assertEqual(source_fingerprint(self.target), self.binding['candidate'])

    def test_prior_identity_paths_and_exact_receipt_are_required(self):
        for key, value in [('candidate', 'stale'), ('definition_digest', 'stale'), ('attempt_directory', str(self.base)),
                           ('bundle_directory', str(self.base)), ('run_id', '../escape')]:
            with self.subTest(key=key), self.assertRaises((VerificationBlocked, OSError)):
                validate_prior(dict(self.binding, **{key: value}), self.target)
        changed = copy.deepcopy(self.binding); changed['receipt_record']['receipt']['report']['status'] = 'blocked'
        with self.assertRaises(VerificationBlocked): validate_prior(changed, self.target)
        (self.attempt/'receipt.json').write_text('{}')
        with self.assertRaises(VerificationBlocked): validate_prior(self.binding, self.target)

    def test_old_helper_executable_and_artifact_tampering_fail_closed(self):
        for path in (self.bundle/'old-helper.py', self.executable, self.attempt/'proof.txt'):
            before = path.read_bytes(); path.write_bytes(b'Changed protected input')
            with self.subTest(path=path.name), self.assertRaises(VerificationBlocked):
                validate_prior(self.binding, self.target)
            path.write_bytes(before)
        artifact = self.attempt/'proof.txt'; artifact.unlink(); artifact.symlink_to(self.target/'README.md')
        with self.assertRaises(OSError): validate_prior(self.binding, self.target)

    def test_live_classifier_requires_actual_expected_pid_port_filters_and_control_exclusion(self):
        arguments = dict(pid=12345, port=45678, control_pid=55555, marker='verify-marker', query_lines=['verify-marker'])
        self.assertEqual(classify_live(live_rows(), **arguments), 'normal')
        self.assertEqual(classify_live(live_rows(True), **arguments), 'copied')
        bad = []
        rows = live_rows(); rows[0]['text']='Port 45679'; bad.append(rows)
        rows = live_rows(True); rows[3]['text']='python PID 991102'; bad.append(rows)
        rows = live_rows(True); rows[4]['y']=.7; bad.append(rows)
        rows = live_rows(True); rows.append(row('python PID 55555',.6)); bad.append(rows)
        rows = live_rows(True); rows.append(row('Copied',.6,.8)); bad.append(rows)
        rows = live_rows(); rows[3]['confidence']=.4; bad.append(rows)
        for rows in bad:
            with self.subTest(rows=rows), self.assertRaises(VerificationBlocked): classify_live(rows, **arguments)
        with self.assertRaises(VerificationBlocked): classify_live(live_rows(), **dict(arguments, query_lines=['other']))

    def test_paste_only_keeps_exact_known_pid_and_never_unexpected_payload(self):
        decision = dict(status='matched', user_paste=True, expected_utf8=list(b'12345'), at=123., unexpected_payload='private-secret')
        clean = matched_paste(decision, 12345)
        self.assertEqual(set(clean), {'status','user_paste','expected_utf8','at'})
        self.assertNotIn('private-secret', str(clean))
        for field, value in [('expected_utf8', list(b'12345\n')), ('expected_utf8', list(b'991102')), ('user_paste', False), ('at', 'untrusted'), ('at', float('nan'))]:
            with self.subTest(field=field): self.assertIsNone(matched_paste(dict(decision, **{field:value}),12345))
        self.assertIsNone(matched_paste(decision, True))

    def test_recipe_freezes_prior_binding_and_no_synthetic_wrapper_or_real_pid_argument(self):
        with mock.patch.object(LiveCopyPIDVerification, 'execute_native', side_effect=AssertionError('No native execution')):
            value = recipe(python=sys.executable, cargo='/reviewed/cargo', prior_binding=self.binding_path)
        names = {item['path'] for item in value['files']}
        self.assertIn('prior_binding.json', names); self.assertNotIn('copy_pid_fixture.rs', names)
        self.assertEqual(len(value['checks']),5)
        self.assertNotIn('--expected-pid',value['argv'])
        self.assertNotIn('991102',value['argv'])

    def test_current_definition_and_runtime_attempt_binding_cannot_reuse_old_proof_elsewhere(self):
        path = self.attempt.parents[1].parent/'state.json'
        state = json.loads(path.read_text()); state['definition']['request'] = 'Different scope'
        path.write_text(json.dumps(state))
        with self.assertRaises(VerificationBlocked): validate_prior(self.binding, self.target)
        args = argparse.Namespace(target=self.target, output=self.base/'arbitrary-output', prior_binding=self.binding_path,
                                  cargo='/reviewed/cargo', timeout_seconds=60)
        run = LiveCopyPIDVerification(args); run.binding = self.binding
        with mock.patch.object(run, 'server', side_effect=AssertionError('No socket before binding')):
            with self.assertRaises(VerificationBlocked): run.execute_native()

    def test_live_identity_checks_both_owned_listeners_without_real_sockets(self):
        run = LiveCopyPIDVerification(argparse.Namespace(target=self.target, output=self.base/'identity', timeout_seconds=60))
        run.target = mock.Mock(pid=12345); run.target.poll.return_value=None; run.target_port=45678
        with mock.patch.object(run, 'control_alive') as control, mock.patch('adapters.native.live_copy_pid.socket.create_connection') as connection:
            run.live_identity()
            control.assert_called_once(); connection.assert_called_once_with(('127.0.0.1',45678),timeout=1)
        with mock.patch.object(run, 'control_alive'), mock.patch('adapters.native.live_copy_pid.socket.create_connection',side_effect=OSError):
            with self.assertRaises(VerificationBlocked): run.live_identity()

    def test_guided_capture_uses_guarded_owned_window_frames_and_preserves_ocr_contract(self):
        run = LiveCopyPIDVerification(argparse.Namespace(target=self.target, output=self.base/'capture', timeout_seconds=60))
        run.app = mock.Mock(pid=12345)
        owned = dict(window_id=77, owner_pid=12345)
        frame = dict(path='frame.png', sha256='f'*64, before=1.,after=1.1)
        with mock.patch.object(run,'live_identity') as alive, mock.patch.object(run,'window',return_value=owned), \
             mock.patch.object(run,'frame',return_value=frame) as capture, \
             mock.patch.object(run,'helper',return_value={'lines':[{'text':'PID 12345'}], 'query_lines':['verify-marker']}):
            self.assertEqual(run.capture('owned'),'PID 12345')
        alive.assert_called_once(); capture.assert_called_once_with('owned',owned)
        self.assertEqual(run.query_lines,['verify-marker'])
        self.assertEqual(json.loads((run.output/'owned.json').read_text())['frame'],frame)

    def test_prepare_only_never_executes_native_work(self):
        output = self.base/'prepare'
        with mock.patch.object(LiveCopyPIDVerification,'prepare'), \
             mock.patch.object(LiveCopyPIDVerification,'execute_native',side_effect=AssertionError('No native work')), \
             mock.patch.object(LiveCopyPIDVerification,'server',side_effect=AssertionError('No sockets')), \
             mock.patch.object(LiveCopyPIDVerification,'finish',return_value=2) as finish:
            result = main(['--target',str(self.target),'--output',str(output),'--cargo','/reviewed/cargo',
                '--prior-binding',str(self.binding_path),'--prepare-only'])
        self.assertEqual(result,2); self.assertEqual(finish.call_args.args[0],'blocked')
        self.assertEqual(json.loads((output/'preparation.json').read_text())['status'],'prepared_not_verified')


if __name__ == '__main__': unittest.main()
