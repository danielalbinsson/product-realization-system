#!/usr/bin/env python3
"""Independent evidence-only authority tests; synthetic subprocesses, no native API."""
from __future__ import annotations
import copy
import http.client
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.dashboard import DashboardServer
from delivery.host_verification import HostVerification
from delivery.work import WorkError,source_fingerprint
import test_evidence_first_dashboard as fixtures

HELPER='''import json,sys
from pathlib import Path
out=Path(sys.argv[1]);mode=sys.argv[2]
(out/'proof.txt').write_text('Synthetic subprocess evidence only; no native UI/clipboard was observed.\\n')
status='passed' if mode=='passed' else 'failed'
(out/'report.json').write_text(json.dumps(dict(status=status,summary='Controlled evidence-only protocol fixture.',observations=[dict(id='fixture-observation',status=status,evidence='Synthetic protocol observation, not native product proof.')],artifacts=[dict(path='proof.txt',description='Synthetic subprocess artifact')])) )
raise SystemExit(0 if status=='passed' else 1)
'''


class NativeEvidenceHandoffTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.EvidenceFirstDashboardTests('test_current_recorded_qa_gap_prioritizes_setup_and_readonly_packet_over_capacity')
        self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.state=self.case.seed();self.work=self.case.work;self.target=self.case.target;self.executor=self.case.executor
        self.host=HostVerification(self.work)
        self.helper=self.target.parent/'synthetic-evidence.py';self.helper.write_text(HELPER)
        self.server=None

    def register(self,mode='passed'):
        return self.host.register(dict(schema_version=1,id='synthetic-evidence-only',title='Synthetic protocol verifier; not native proof',description='Only a disposable Python subprocess; no clipboard, window or native app.',effects=['Write controlled synthetic evidence in protected fixture metadata.'],checks=[dict(id='fixture-observation',title='Controlled protocol observation')],argv=[sys.executable,'{recipe_root}/helper.py','{output}',mode],files=[dict(source=str(self.helper),path='helper.py')],timeout_seconds=10),'Synthetic recipe reviewer')

    def perform(self,mode='passed'):
        value=self.register(mode);self.host.reserve(value['recipe_hash'],value['candidate'],'Synthetic evidence actor');return self.host.perform()

    def serve(self):
        self.server=DashboardServer({'Fixture':self.target},port=0,executor_factory=None)
        thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.01},daemon=True);thread.start()
        def cleanup():self.server.shutdown();thread.join(2);self.server.server_close()
        self.addCleanup(cleanup)

    def request(self,body=None,token=True,origin=True,path=None):
        headers={'Content-Type':'application/json'}
        if token:headers['X-Delivery-Token']=self.server.token
        if origin:headers['Origin']=self.server.origin
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        try:
            connection.request('POST' if body is not None else 'GET',path or '/api/projects/project-1/runs/evidence-fixture/actions',body=json.dumps(body) if body is not None else None,headers=headers)
            response=connection.getresponse();return response.status,json.loads(response.read())
        finally:connection.close()

    def test_seven_call_run_can_register_perform_record_without_spending_or_resuming_qa(self):
        original=self.work.state_path.read_bytes();calls=list(self.executor.calls);source=source_fingerprint(self.target)
        passed=self.perform();self.assertEqual(self.work.state_path.read_bytes(),original)
        self.assertTrue(passed['evidence_only']);self.assertTrue(passed['can_record']);self.assertFalse(passed['can_continue'])
        before=self.work.load();qa_file=self.work.directory/'reports/07-qa.json';qa_bytes=qa_file.read_bytes()
        view=self.work.record_verification_receipt(passed['receipt_hash'],passed['candidate'],'Synthetic recorder')
        self.assertEqual(view['status'],'recorded');self.assertFalse(view['can_continue']);self.assertFalse(view['can_record'])
        after=self.work.load()
        for key in ('status','phase','blocked_kind','limit_pending','attempts','fix_rounds','definition','approval','reports','check_results','expected_fingerprint'):
            self.assertEqual(after.get(key),before.get(key),key)
        self.assertEqual(len(after['attempts']),7);self.assertEqual(qa_file.read_bytes(),qa_bytes)
        self.assertEqual(self.executor.calls,calls);self.assertEqual(source_fingerprint(self.target),source)
        self.assertEqual(self.host.context(after)['receipt_hash'],passed['receipt_hash'])
        self.work.resume('Recorded observations do not authorize a new QA call.')
        self.assertEqual(self.executor.calls,calls);self.assertEqual(len(self.work.load()['attempts']),7)
        saved=self.work.state_path.read_bytes()
        with self.assertRaises(WorkError):self.host.record(passed['receipt_hash'],passed['candidate'],'Synthetic recorder')
        self.assertEqual(self.work.state_path.read_bytes(),saved)

    def test_wrong_phase_stale_qa_failed_criteria_active_or_integrity_states_are_not_evidence_only(self):
        for update in ({'phase':'engineer'},{'blocked_kind':'integrity'},{'inflight':dict(role='qa')},{'status':'running'},{'expected_fingerprint':'0'*64},{'limit_pending':dict(action='fix',phase='qa')},{'limit_pending':dict(action='role',role='engineer',phase='engineer')}):
            value=copy.deepcopy(self.state);value.update(update)
            with self.subTest(update=update):self.assertFalse(self.host.evidence_only(value))
        value=copy.deepcopy(self.state);value['reports']['qa']['acceptance'][0]['verdict']='fail'
        self.assertFalse(self.host.evidence_only(value))
        value=copy.deepcopy(self.state);value['attempts'].append(dict(number=99,role='engineer'))
        self.assertFalse(self.host.evidence_only(value))

    def test_source_and_artifact_tampering_refuse_recording_without_rewriting_run(self):
        passed=self.perform();saved=self.work.state_path.read_bytes();calls=list(self.executor.calls)
        changed=self.target/'unexpected.txt';changed.write_text('Unadopted source drift\n')
        with self.assertRaises(WorkError):self.host.record(passed['receipt_hash'],passed['candidate'],'Synthetic recorder')
        changed.unlink()
        proof=self.host._attempt(passed['attempt_id'])/'proof.txt';proof.chmod(0o600);proof.write_text('Tampered synthetic artifact')
        with self.assertRaises(WorkError):self.host.record(passed['receipt_hash'],passed['candidate'],'Synthetic recorder')
        self.assertEqual(self.work.state_path.read_bytes(),saved);self.assertEqual(self.executor.calls,calls)
        self.assertFalse(self.host.view()['can_record'])

    def test_failed_or_wrong_receipt_cannot_be_recorded(self):
        value=self.perform('failed');self.assertFalse(value.get('can_record',False))
        saved=self.work.state_path.read_bytes()
        with self.assertRaises(WorkError):self.host.record('0'*64,self.state['expected_fingerprint'],'Synthetic recorder')
        self.assertEqual(self.work.state_path.read_bytes(),saved)

    def test_later_separate_capacity_approval_keeps_attachment_valid_and_still_starts_no_qa(self):
        passed=self.perform();self.host.record(passed['receipt_hash'],passed['candidate'],'Synthetic recorder')
        recorded=self.work.load();attachments=copy.deepcopy(recorded['host_verification_attachments']);calls=list(self.executor.calls)
        proposed=self.work.extend(max_invocations=8,fix_limit=1,reason='Synthetic separately reviewed QA capacity decision; no evidence waiver.')
        approved=self.work.approve_extension(self.work.extension_digest(proposed),'Synthetic capacity actor')
        self.assertEqual(self.executor.calls,calls);self.assertEqual(len(approved['attempts']),7)
        self.assertEqual(approved['host_verification_attachments'],attachments)
        self.assertEqual(self.host.context(approved)['receipt_hash'],passed['receipt_hash'])
        altered=copy.deepcopy(approved);altered['events'][0]['detail']['tampered']='changed'
        with self.assertRaises(WorkError):self.host.context(altered)

    def test_record_http_auth_strict_input_busy_and_inert_reads_without_executor(self):
        passed=self.perform();self.serve();saved=self.work.state_path.read_bytes();calls=list(self.executor.calls)
        body=dict(action='record-verification',receipt_hash=passed['receipt_hash'],candidate=passed['candidate'],actor='Synthetic HTTP recorder')
        for _ in range(2):
            code,detail=self.request(path='/api/projects/project-1/runs/evidence-fixture');self.assertEqual(code,200)
            self.assertTrue(detail['run']['verification_task']['can_record']);self.assertFalse(detail['run']['verification_task']['can_continue'])
        self.assertEqual(self.request(body,token=False)[0],401);self.assertEqual(self.request(body,origin=False)[0],403)
        self.assertEqual(self.request(dict(body,unexpected='not authorized'))[0],409)
        future=mock.Mock();future.done.return_value=False;self.server.dashboard._future=future;self.server.dashboard._job=dict(id='busy',status='running')
        self.assertEqual(self.request(body)[0],409);self.server.dashboard._future=None;self.server.dashboard._job=None
        self.assertEqual(self.work.state_path.read_bytes(),saved);self.assertEqual(self.executor.calls,calls)
        self.assertEqual(self.request(body)[0],202)
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            _,value=self.request(path='/api/job')
            if value.get('job') and value['job']['status']!='running':break
            time.sleep(.01)
        else:self.fail('Evidence recording did not finish in three seconds')
        self.assertEqual(value['job']['status'],'completed');self.assertEqual(self.executor.calls,calls)
        after=self.work.load();self.assertEqual(len(after['attempts']),7);self.assertEqual(after['limit_pending'],self.state['limit_pending'])
        _,detail=self.request(path='/api/projects/project-1/runs/evidence-fixture')
        self.assertEqual(detail['run']['verification_task']['status'],'recorded');self.assertFalse(detail['run']['verification_task']['can_continue'])

    def test_record_cli_ignores_broken_ai_config_and_cannot_spend_an_eighth_call(self):
        passed=self.perform();bad=self.target.parent/'broken-execution.json';bad.write_text('{ not valid settings')
        calls=list(self.executor.calls)
        result=subprocess.run([sys.executable,'-m','delivery.cli','work','record-verification','--target',str(self.target),'--id',self.work.run_id,'--execution-config',str(bad),'--receipt-hash',passed['receipt_hash'],'--candidate',passed['candidate'],'--actor','Synthetic CLI recorder'],cwd=ROOT,capture_output=True,text=True,timeout=5)
        self.assertEqual(result.returncode,0,result.stderr)
        after=self.work.load();self.assertEqual(after['status'],'blocked');self.assertEqual(len(after['attempts']),7)
        self.assertEqual(self.executor.calls,calls);self.assertTrue(after.get('host_verification_receipt'))

if __name__=='__main__':unittest.main()
