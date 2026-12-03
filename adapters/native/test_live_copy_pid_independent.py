"""Independent LIVE helper contracts: synthetic files/processes, no native APIs."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from adapters.native.live_copy_pid import (LiveCopyPIDVerification,VerificationBlocked,Cancelled,
    validate_prior,digest,matched_paste,classify_live,source_fingerprint)
from adapters.native.live_copy_pid_recipe import recipe
from adapters.native.copy_pid import CopyPIDVerification
import adapters.native.test_live_copy_pid as fixture


class IndependentLiveCopyPIDTests(unittest.TestCase):
    def setUp(self):
        self.fx=fixture.LiveCopyPIDTests('test_prior_identity_paths_and_exact_receipt_are_required')
        self.fx.setUp();self.addCleanup(self.fx.doCleanups)
        self.binding=copy.deepcopy(self.fx.binding)
        artifacts=self.binding['receipt_record']['receipt']['report']['artifacts']
        for i in range(1,12):
            path=self.fx.attempt/f'fixture-{i:02}.json';path.write_text('Synthetic prior artifact; not a native image '+str(i))
            artifacts.append(dict(path=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),description='Synthetic prior bytes'))
        self.resign()

    def resign(self):
        self.binding['receipt_record']['receipt_hash']=digest(self.binding['receipt_record']['receipt'])
        (self.fx.attempt/'receipt.json').write_text(json.dumps(self.binding['receipt_record']))
        self.fx.binding_path.write_text(json.dumps(self.binding))

    def runner(self):
        args=argparse.Namespace(output=self.fx.attempt.parent/('b'*24),target=self.fx.target,prior_binding=self.fx.binding_path,cargo='/fixture/cargo',timeout_seconds=60)
        value=LiveCopyPIDVerification(args);value.binding=copy.deepcopy(self.binding);value.build_root=self.fx.base/'build'
        value.build_root.mkdir(exist_ok=True);value.binary=value.build_root/'sherlock';value.binary.write_bytes(b'Not an executable')
        value.receiver_binary=value.output/'receiver';return value

    def test_twelve_prior_artifacts_copy_exactly_with_original_identity_and_no_reexecution(self):
        original={row['path']:(self.fx.attempt/row['path']).read_bytes() for row in self.binding['receipt_record']['receipt']['report']['artifacts']}
        output=self.fx.base/'new-evidence';output.mkdir()
        carried=validate_prior(self.binding,self.fx.target,copy_to=output)
        self.assertEqual(len(carried['artifacts']),12)
        self.assertEqual(carried['observations'],self.binding['receipt_record']['receipt']['report']['observations'])
        for row in carried['artifacts']:
            name=str(Path(row['path']).relative_to('prior'));self.assertEqual((output/row['path']).read_bytes(),original[name])
            self.assertEqual(carried['candidate'],self.binding['candidate']);self.assertEqual(carried['receipt_hash'],self.binding['receipt_record']['receipt_hash'])
            self.assertEqual((self.fx.attempt/name).read_bytes(),original[name])
        self.assertEqual(source_fingerprint(self.fx.target),self.binding['candidate'])
        configured=recipe(python='/fixture/python',cargo='/fixture/cargo',prior_binding=self.fx.binding_path)
        self.assertNotIn('copy_pid_fixture.rs',{row['path'] for row in configured['files']})
        self.assertLessEqual(len(configured['files']),24)

    def test_thirteenth_or_duplicate_artifact_and_changed_protected_definition_refuse(self):
        artifact=self.fx.attempt/'extra.json';artifact.write_text('Synthetic extra')
        self.binding['receipt_record']['receipt']['report']['artifacts'].append(dict(path=artifact.name,sha256=hashlib.sha256(artifact.read_bytes()).hexdigest()))
        self.resign()
        with self.assertRaises(VerificationBlocked):validate_prior(self.binding,self.fx.target)
        self.binding['receipt_record']['receipt']['report']['artifacts'].pop()
        tail=copy.deepcopy(self.binding['receipt_record']['receipt']['report']['artifacts'][-1])
        self.binding['receipt_record']['receipt']['report']['artifacts'][-1]=copy.deepcopy(self.binding['receipt_record']['receipt']['report']['artifacts'][0]);self.resign()
        with self.assertRaises(VerificationBlocked):validate_prior(self.binding,self.fx.target)
        self.binding['receipt_record']['receipt']['report']['artifacts'][-1]=tail;self.resign()
        validate_prior(self.binding,self.fx.target)
        # A reviewed manifest cannot override the actual protected definition.
        state=self.fx.attempt.parent.parent.parent/'state.json'
        current=json.loads(state.read_text());current['definition']['changed']='tampered';state.write_text(json.dumps(current))
        with self.assertRaises(VerificationBlocked):validate_prior(self.binding,self.fx.target)

    def test_symlink_or_tampered_prior_bytes_never_copy_outside_protected_attempt(self):
        path=self.fx.attempt/'proof.txt';path.unlink();path.symlink_to(self.fx.target/'README.md')
        output=self.fx.base/'new-evidence';output.mkdir()
        with self.assertRaises((VerificationBlocked,OSError)):validate_prior(self.binding,self.fx.target,copy_to=output)
        self.assertFalse((output/'prior/proof.txt').exists())

    def test_dynamic_paste_exact_bytes_and_safe_decision_fields_are_required(self):
        decision=dict(status='matched',user_paste=True,expected_utf8=list(b'72391'),at=123.25,unexpected='PRIVATE-FIXTURE')
        result=matched_paste(decision,72391)
        self.assertIsNotNone(result);self.assertNotIn('unexpected',result);self.assertNotIn('PRIVATE-FIXTURE',json.dumps(result))
        for expected in (True,0,-1,None):self.assertIsNone(matched_paste(decision,expected))
        for change in (dict(expected_utf8=list(b'991102')),dict(expected_utf8=list(b'72391\n')),dict(user_paste=False),dict(at=float('nan')),dict(status='rejected')):
            self.assertIsNone(matched_paste(dict(decision,**change),72391))
        arguments=dict(pid=12345,port=45678,control_pid=55555,marker='verify-marker',query_lines=['verify-marker'])
        self.assertEqual(classify_live(fixture.live_rows(),**arguments),'normal')
        for change in (dict(pid=12346),dict(port=45679),dict(control_pid=12345),dict(query_lines=['other'])):
            with self.assertRaises(VerificationBlocked):classify_live(fixture.live_rows(),**dict(arguments,**change))

    def test_live_identity_checks_both_owned_loopback_listeners_without_real_sockets(self):
        run=self.runner();run.target=mock.Mock(pid=12345);run.target.poll.return_value=None;run.target_port=45678
        run.control=mock.Mock(pid=55555);run.control.poll.return_value=None;run.control_port=45679
        with mock.patch('socket.create_connection',return_value=mock.MagicMock()) as connect:
            run.live_identity()
            self.assertEqual({call.args[0] for call in connect.call_args_list},{('127.0.0.1',45678),('127.0.0.1',45679)})
        with mock.patch('socket.create_connection',side_effect=OSError('Synthetic closed socket')),self.assertRaises(VerificationBlocked):run.live_identity()
        self.assertIs(LiveCopyPIDVerification.frame,CopyPIDVerification.frame)

    def test_runtime_requires_protected_attempt_then_uses_same_owned_pid_for_cli_and_receiver(self):
        run=self.runner();run.helper=mock.Mock(return_value=dict(screen_capture=True))
        target=mock.Mock(pid=72391);control=mock.Mock(pid=72392);app=mock.Mock(pid=72393);receiver=mock.Mock(pid=72394)
        run.server=mock.Mock(side_effect=[(target,45678),(control,45679)]);run.launch_owned=mock.Mock(side_effect=[app,receiver])
        run.cli=mock.Mock();run.guided=mock.Mock();run.live_identity=mock.Mock();run.window=mock.Mock(return_value=dict(owner_pid=receiver.pid,window_id=42))
        definition=dict(id='native-live-copy-pid',candidate=self.binding['candidate'],definition_digest=self.binding['definition_digest'],blocker_hash='current-blocker',files={'prior_binding.json':hashlib.sha256(self.fx.binding_path.read_bytes()).hexdigest()})
        current=dict(definition=definition,recipe_hash=digest(definition))
        (self.fx.attempt.parent.parent/'recipe.json').write_text(json.dumps(current))
        (run.output/'journal.json').write_text(json.dumps(dict(status='running',attempt_id=run.output.name,recipe_hash=current['recipe_hash'],candidate=self.binding['candidate'],blocker_hash=definition['blocker_hash'])))
        run.wait_check=mock.Mock(side_effect=Cancelled('Synthetic stop before native paste'))
        with self.assertRaises(Cancelled):run.execute_native()
        run.cli.assert_called_once_with(run.binary,target.pid)
        app_argv=run.launch_owned.call_args_list[0].args[0];receiver_argv=run.launch_owned.call_args_list[1].args[0]
        self.assertEqual(app_argv,[str(run.binary),'gui']);self.assertEqual(receiver_argv[-2:],['--expected-pid',str(target.pid)])
        self.assertIn(str(target.pid),repr(run.guided.call_args));self.assertIn('45678',repr(run.guided.call_args))
        self.assertFalse(any(row['id'] in {'live-native-paste','live-native-feedback'} for row in run.observations))
        self.assertFalse((run.output/'live-native-paste.json').exists())
        blocked=self.runner();blocked.output=self.fx.base/'unprotected';blocked.output.mkdir();blocked.helper=mock.Mock()
        with self.assertRaises(VerificationBlocked):blocked.execute_native()
        blocked.helper.assert_not_called()

    def test_failed_cleanup_and_artifact_budget_cannot_become_passing_report(self):
        run=self.runner();run.children=[mock.Mock(),mock.Mock()]
        run.stop=mock.Mock(side_effect=[subprocess.TimeoutExpired('owned fixture',1),None])
        run.artifacts=[dict(path='synthetic-'+str(i),description='No real evidence') for i in range(24)]
        code=run.finish('passed','Controlled failure case, not native evidence')
        self.assertNotEqual(code,0)
        self.assertEqual(json.loads((run.output/'report.json').read_text())['status'],'blocked')
        self.assertEqual(run.stop.call_count,2)

    def test_dynamic_receiver_pure_swift_preserves_no_read_before_changed_counter(self):
        compiler=shutil.which('swiftc')
        if compiler is None:self.skipTest('Swift unavailable; native receiver not executed')
        text=(Path(__file__).parent/'copy_pid_receiver.swift').read_text();start=text.index('func receive(');brace=text.index('{',start);depth=1;end=brace+1
        while depth:
            if text[end]=='{':depth+=1
            elif text[end]=='}':depth-=1
            end+=1
        pure=text[start:end]+r'''
var reads=0
assert(receive(baseline:4,expected:"72391",count:{4},text:{reads+=1;return "PRIVATE"})=="unchanged")
assert(reads==0)
assert(receive(baseline:4,expected:"72391",count:{5},text:{"72391"})=="matched")
for value in ["991102","72391\n","PRIVATE",""] { assert(receive(baseline:4,expected:"72391",count:{5},text:{value})=="rejected") }
var n=4
assert(receive(baseline:4,expected:"72391",count:{n+=1;return n},text:{"72391"})=="rejected")
print("dynamic pure gate passed")
'''
        self.assertNotIn('NSPasteboard',pure);self.assertNotIn('NSApplication',pure)
        source=self.fx.base/'pure.swift';source.write_text(pure);binary=self.fx.base/'pure'
        result=subprocess.run([compiler,'-module-cache-path',str(self.fx.base/'swift-cache'),str(source),'-o',str(binary)],capture_output=True,text=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stderr)
        result=subprocess.run([str(binary)],capture_output=True,text=True,timeout=5)
        self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(result.stdout.strip(),'dynamic pure gate passed')

if __name__=='__main__':unittest.main()
