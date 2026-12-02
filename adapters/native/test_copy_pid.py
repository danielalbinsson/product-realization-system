"""Independent native-helper contracts; no native app, capture or clipboard runs."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from adapters.native.copy_pid import CopyPIDVerification,VerificationBlocked,snapshot,classify,feedback_interval
from adapters.native.copy_pid_recipe import recipe

ROOT=Path(__file__).resolve().parent


def line(text,y=.1,confidence=.99,x=.1):
    return dict(text=text,y=y,height=.03,x=x,width=.1,confidence=confidence)


def rows(copied=False):
    return [line('Port 3000'),line('custom-server PID 991102',.35,x=.2),line('Copied' if copied else 'Copy PID',.35,x=.8),line('node PID 991104',.65,x=.2),line('Copy PID',.65,x=.8)]


def frames():
    return [dict(before=i*.2,after=i*.2+.02,state='copied' if 2<=i<=11 else 'normal') for i in range(15)]


class CopyPIDContractTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        args=argparse.Namespace(output=self.root/'output',target=self.root/'candidate',cargo='/fixture/cargo',timeout_seconds=60)
        self.run=CopyPIDVerification(args)

    def test_exact_fixture_owner_is_synthetic_and_feedback_adds_only_second_listener(self):
        plain=snapshot();feedback=snapshot(feedback=True)
        owner=next(row for row in plain['processes'] if row['identity']['pid']==991102)
        self.assertEqual([x['port'] for x in owner['listeners']],[3000,8080])
        self.assertEqual(owner,next(row for row in feedback['processes'] if row['identity']['pid']==991102))
        self.assertEqual(len([row for row in feedback['processes'] if any(x['port']==3000 for x in row['listeners'])]),2)
        self.assertTrue(any(row['identity']['pid']==3000 and not row['listeners'] for row in plain['processes']))

    def test_classification_requires_unique_right_row_and_unchanged_other_copy_control(self):
        self.assertEqual(classify(rows(),feedback=True),'normal')
        self.assertEqual(classify(rows(True),feedback=True),'copied')
        bad=[]
        wrong=rows(True);wrong[2]['y']=.65;bad.append(wrong)
        wrong=rows(True);wrong[-1]['text']='Copied';bad.append(wrong)
        wrong=rows();wrong[0]['text']='Port 13000';bad.append(wrong)
        wrong=rows(True);wrong[1]['text']='PID 1991102';bad.append(wrong)
        wrong=rows(True);wrong[2]['confidence']=.5;bad.append(wrong)
        wrong=rows(True);wrong.pop();bad.append(wrong)
        for value in bad:
            with self.subTest(value=value),self.assertRaises(VerificationBlocked):classify(value,feedback=True)

    def test_feedback_brackets_both_observed_transitions_and_rejects_timing_gaps(self):
        actual=feedback_interval(frames())
        self.assertLessEqual(actual['lower_seconds'],2);self.assertGreaterEqual(actual['upper_seconds'],2)
        self.assertLessEqual(actual['upper_seconds']-actual['lower_seconds'],.8)
        bad=[]
        value=frames();value[0]['state']='copied';bad.append(value)
        value=frames();value[-1]['state']='copied';bad.append(value)
        value=frames();value[6]['state']='normal';bad.append(value)
        value=frames();value[7]['before']+=1;value[7]['after']+=1;bad.append(value)
        value=frames();value[4]['after']=value[4]['before']+.5;bad.append(value)
        value=frames();value[4]['before']=float('nan');bad.append(value)
        bad.append(frames()[:3])
        value=frames()
        for item in value:item['before']*=.5;item['after']*=.5
        bad.append(value)
        for value in bad:
            with self.subTest(value=value),self.assertRaises(VerificationBlocked):feedback_interval(value)

    def test_wrong_or_stale_window_never_reaches_capture_command(self):
        self.run.app=mock.Mock(pid=123);self.run.app.poll.return_value=None
        self.run.command=mock.Mock();self.run.helper=mock.Mock(return_value=dict(available=True,owner_pid=123,window_id=9))
        with self.assertRaises(VerificationBlocked):self.run.frame('wrong',dict(owner_pid=456,window_id=9))
        self.run.command.assert_not_called()
        self.run.helper.return_value=dict(available=True,owner_pid=123,window_id=10)
        with self.assertRaises(VerificationBlocked):self.run.frame('stale',dict(owner_pid=123,window_id=9))
        self.run.command.assert_not_called()

    def test_capture_is_exact_owned_window_and_postcapture_identity_change_discards_frame(self):
        self.run.app=mock.Mock(pid=123);self.run.app.poll.return_value=None
        window=dict(available=True,owner_pid=123,window_id=9)
        self.run.helper=mock.Mock(return_value=window)
        def capture(argv,**kwargs):
            Path(argv[-1]).write_bytes(b'SYNTHETIC IMAGE BYTES, NOT A SCREENSHOT')
        self.run.command=mock.Mock(side_effect=capture)
        value=self.run.frame('owned',window)
        argv=self.run.command.call_args.args[0]
        self.assertEqual(argv[:5],['/usr/sbin/screencapture','-x','-o','-l','9'])
        self.assertGreaterEqual(value['after'],value['before'])
        self.run.helper.side_effect=[window,dict(available=True,owner_pid=999,window_id=9)]
        with self.assertRaises(VerificationBlocked):self.run.frame('changed',window)
        self.assertFalse((self.run.output/'changed.png').exists())

    def test_cleanup_visits_only_owned_children_and_failed_teardown_cannot_pass(self):
        first=mock.Mock();second=mock.Mock();self.run.children=[first,second]
        self.run.stop=mock.Mock(side_effect=[subprocess.TimeoutExpired('owned fixture',1),None])
        code=self.run.finish('passed','Synthetic cleanup contract only; no native observation')
        self.assertNotEqual(code,0)
        self.assertEqual(self.run.stop.call_args_list,[mock.call(second),mock.call(first)])
        report=json.loads((self.run.output/'report.json').read_text())
        self.assertEqual(report['status'],'blocked')
        self.assertTrue(all(item['status']=='blocked' for item in report['observations']))

    def test_closed_receiver_refuses_before_sealing_paste_observation(self):
        receiver=mock.Mock(pid=121);receiver.poll.return_value=None
        app=mock.Mock(pid=122);app.poll.return_value=None
        self.run.receiver_binary=self.root/'receiver-not-executed';self.run.fixture_binary=self.root/'fixture-not-executed'
        self.run.launch=mock.Mock(side_effect=[receiver,app])
        def helper(operation,*args):
            if operation=='preflight':return {'screen_capture':True}
            if operation=='window':return dict(available=True,owner_pid=args[0],window_id=args[0])
            if operation=='ocr':return {'lines':rows()[:3]}
            raise AssertionError('Unexpected helper operation')
        self.run.helper=mock.Mock(side_effect=helper)
        image=self.run.output/'synthetic-frame.png';image.write_bytes(b'Not a screenshot')
        self.run.frame=mock.Mock(return_value=dict(path=image.name,before=0,after=.01,sha256='a'*64))
        self.run.wait_check=mock.Mock(side_effect=lambda *args:receiver.poll.configure_mock(return_value=1))
        with self.assertRaises(VerificationBlocked):self.run.execute_native()
        self.assertFalse((self.run.output/'native-paste-observation.json').exists())
        self.assertFalse(self.run.observations)

    def test_preparation_copies_exact_source_and_never_launches_or_captures(self):
        target=self.run.args.target;source=target/'src';source.mkdir(parents=True)
        (source/'gui.rs').write_text('// unchanged synthetic GUI source\n')
        (source/'lib.rs').write_text('// synthetic library\n')
        (target/'Cargo.toml').write_text('[package]\nname="fixture"\nversion="0.1.0"\n')
        (target/'Cargo.lock').write_text('# synthetic lock\n')
        original={str(path.relative_to(target)):path.read_bytes() for path in target.rglob('*') if path.is_file()}
        def compile_only(argv,**kwargs):
            if argv[0]=='/fixture/cargo':
                binary=self.run.build_root/'target/debug/native-copy-pid-fixture';binary.parent.mkdir(parents=True);binary.write_bytes(b'FAKE BUILD OUTPUT')
            elif '-o' in argv:Path(argv[argv.index('-o')+1]).write_bytes(b'FAKE SWIFT BUILD OUTPUT')
            Path(kwargs['output']).write_text('Synthetic compiler/self-test output; no native execution\n')
        self.run.command=mock.Mock(side_effect=compile_only)
        with mock.patch('adapters.native.copy_pid.sys.platform','darwin'),mock.patch.object(self.run,'launch',side_effect=AssertionError('Preparation launched a native app')),mock.patch.object(self.run,'helper',side_effect=AssertionError('Preparation queried native capture')):
            self.run.prepare()
        self.assertEqual((self.run.build_root/'src/gui.rs').read_bytes(),original['src/gui.rs'])
        self.assertEqual({str(path.relative_to(target)):path.read_bytes() for path in target.rglob('*') if path.is_file()},original)
        self.assertIn('--locked',self.run.provenance['build_argv']);self.assertIn('--offline',self.run.provenance['build_argv'])
        self.assertTrue(any('--self-test' in call.args[0] for call in self.run.command.call_args_list))
        self.assertFalse(any('/usr/sbin/screencapture' in call.args[0] for call in self.run.command.call_args_list))

    def test_symlink_candidate_source_is_rejected_before_compilation(self):
        target=self.run.args.target;target.mkdir();external=self.root/'external';external.mkdir();(external/'gui.rs').write_text('// external')
        (target/'src').symlink_to(external,target_is_directory=True)
        (target/'Cargo.toml').write_text('');(target/'Cargo.lock').write_text('')
        self.run.command=mock.Mock()
        with mock.patch('adapters.native.copy_pid.sys.platform','darwin'),self.assertRaises(VerificationBlocked):self.run.prepare()
        self.run.command.assert_not_called()

    def test_frozen_recipe_and_wrapper_declare_attribution_without_callback_override(self):
        value=recipe(python='/fixture/python',cargo='/fixture/cargo')
        self.assertEqual({item['path'] for item in value['files']},{'copy_pid.py','copy_pid_fixture.rs','copy_pid_receiver.swift','port_filter.py','macos_capture.swift'})
        wrapper=(ROOT/'copy_pid_fixture.rs').read_text()
        self.assertIn('include!("src/gui.rs")',wrapper)
        code='\n'.join(line for line in wrapper.splitlines() if not line.lstrip().startswith('//'))
        for forbidden in ('impl eframe::App','fn update(','fn copy_pid','copy_text(','set_clipboard','request_repaint','copied_pid =','copied ='):
            self.assertNotIn(forbidden,code)
        self.assertIn('copied: None',code);self.assertIn('copied_pid: None',code)
        self.assertIn('VERIFICATION FIXTURE',wrapper)

    def test_receiver_pure_swift_gate_reads_only_after_counter_change_and_redacts_values(self):
        compiler=shutil.which('swiftc')
        if compiler is None:self.skipTest('Swift compiler unavailable; native receiver not executed')
        text=(ROOT/'copy_pid_receiver.swift').read_text();start=text.index('func receive(');brace=text.index('{',start);depth=1;end=brace+1
        while depth:
            if text[end]=='{':depth+=1
            elif text[end]=='}':depth-=1
            end+=1
        pure=text[start:end]+r'''
var reads=0
assert(receive(baseline:4,count:{4},text:{reads+=1;return "PRIVATE-FIXTURE"})=="unchanged")
assert(reads==0)
for value in ["PRIVATE-FIXTURE","991102\n"," 991102","991102\u{200B}",""] {
 assert(receive(baseline:4,count:{5},text:{value})=="rejected")
}
assert(receive(baseline:4,count:{5},text:{nil})=="rejected")
var count=4
assert(receive(baseline:4,count:{count+=1;return count},text:{"991102"})=="rejected")
assert(receive(baseline:4,count:{5},text:{"991102"})=="matched")
print("pure receiver gate passed")
'''
        self.assertNotIn('NSPasteboard',pure);self.assertNotIn('NSApplication',pure)
        source=self.root/'pure-receiver.swift';source.write_text(pure);binary=self.root/'pure-receiver'
        result=subprocess.run([compiler,'-module-cache-path',str(self.root/'swift-cache'),str(source),'-o',str(binary)],capture_output=True,text=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stderr)
        result=subprocess.run([str(binary)],capture_output=True,text=True,timeout=5)
        self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(result.stdout.strip(),'pure receiver gate passed')
        self.assertNotIn('PRIVATE-FIXTURE',result.stdout+result.stderr)
        self.assertLess(text.index('if args == ["--self-test"]'),text.index('NSApplication.shared'))
        for forbidden in ('clearContents','setString(','readObjects','pbcopy','pbpaste'):
            self.assertNotIn(forbidden,text)

if __name__=='__main__':unittest.main()
