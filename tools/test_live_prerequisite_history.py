#!/usr/bin/env python3
"""Independent historical receipt and newer QA prerequisite contracts; no native API."""
from __future__ import annotations
import copy
import http.client
import json
from pathlib import Path
import sys
import threading
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.dashboard import DashboardServer
from delivery.work import WorkError
import test_native_evidence_handoff as prior

LIVE='Original prerequisite: observe the controlled live loopback listener and known OS PID in native clipboard/paste and visible feedback.'


class LivePrerequisiteHistoryTests(unittest.TestCase):
    def setUp(self):
        self.case=prior.NativeEvidenceHandoffTests('test_seven_call_run_can_register_perform_record_without_spending_or_resuming_qa')
        self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.work=self.case.work;self.host=self.case.host;self.executor=self.case.executor;self.target=self.case.target
        self.old=self.case.perform();self.host.record(self.old['receipt_hash'],self.old['candidate'],'Synthetic fixture recorder')
        proposal=self.work.extend(max_invocations=8,fix_limit=1,reason='Synthetic separately approved QA review of existing evidence.')
        self.work.approve_extension(self.work.extension_digest(proposal),'Synthetic capacity actor')
        report=copy.deepcopy(self.executor.overrides['qa']);report.update(verdict='blocked',summary='All five rows pass; original live prerequisite still needs observation.',blockers=[LIVE])
        for row in report['acceptance']:row.update(verdict='pass',evidence='Controlled fixture pass; not evidence of live native execution.')
        self.executor.overrides['qa']=report
        self.state=self.work.resume()
        self.assertEqual(self.state['status'],'blocked');self.assertEqual(self.state['blocked_kind'],'prerequisite')
        self.assertEqual(len(self.state['attempts']),8);self.assertEqual(self.state['attempts'][-1]['role'],'qa')
        self.server=None

    def serve(self):
        self.server=DashboardServer({'Fixture':self.target},port=0,executor_factory=lambda target:self.executor)
        thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.01},daemon=True);thread.start()
        def cleanup():self.server.shutdown();thread.join(2);self.server.server_close()
        self.addCleanup(cleanup)

    def request(self,body=None,path=None):
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        try:
            connection.request('POST' if body is not None else 'GET',path or '/api/projects/project-1/runs/evidence-fixture/actions',body=json.dumps(body) if body is not None else None,headers={'X-Delivery-Token':self.server.token,'Origin':self.server.origin,'Content-Type':'application/json'})
            response=connection.getresponse();return response.status,json.loads(response.read())
        finally:connection.close()

    def wait(self):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            _,value=self.request(path='/api/job')
            if value.get('job') and value['job']['status']!='running':return value['job']
            time.sleep(.01)
        self.fail('Disposable verification operation did not finish in three seconds')

    def fresh_passed(self):
        text=self.case.helper.read_text().replace('Controlled evidence-only protocol fixture.','Distinct newer requirement observation.').replace('Synthetic protocol observation, not native product proof.','New synthetic observation for the later requirement; no native API.')
        self.case.helper.write_text(text)
        return self.case.perform()  # New observed fixture content, not only a new receipt/hash.

    def test_valid_fixture_receipt_remains_historical_and_new_global_prerequisite_is_explicit(self):
        original=self.work.state_path.read_bytes();calls=list(self.executor.calls)
        for _ in range(2):
            view=self.host.view();context=self.host.context(self.work.load())
            self.assertEqual(view['status'],'additional_required')
            self.assertEqual(context['receipt_hash'],self.old['receipt_hash'])
            self.assertEqual(view['report']['status'],'passed')
            self.assertEqual(view['additional_requirements'],[self.state['reason']])
            for key in ('can_run','can_continue','can_record'):self.assertFalse(view[key],key)
        self.serve();code,value=self.request(path='/api/projects/project-1/runs/evidence-fixture')
        self.assertEqual(code,200);self.assertEqual(value['run']['verification_task']['status'],'additional_required')
        self.assertIn(LIVE,json.dumps(value['run']))
        self.assertEqual(self.work.state_path.read_bytes(),original);self.assertEqual(self.executor.calls,calls)

    def test_old_receipt_cannot_clear_a_newer_prerequisite_through_http_or_direct_resume(self):
        self.serve();original=self.work.state_path.read_bytes();calls=list(self.executor.calls)
        code,_=self.request(dict(action='continue-verified',receipt_hash=self.old['receipt_hash']))
        if code==202:self.wait()
        self.assertEqual(code,409)
        self.assertEqual(self.work.state_path.read_bytes(),original)
        with self.assertRaises(WorkError):self.work.resume(verification_receipt=self.old['receipt_hash'])
        self.assertEqual(self.work.state_path.read_bytes(),original);self.assertEqual(self.executor.calls,calls)

    def test_source_helper_and_artifact_drift_do_not_become_valid_current_evidence(self):
        original=self.work.state_path.read_bytes()
        source=self.target/'unadopted.txt';source.write_text('Source drift')
        self.assertNotEqual(self.host.view()['status'],'additional_required');source.unlink()
        bundle=self.host.directory/'bundles'/self.old['recipe_hash']/'helper.py';data=bundle.read_bytes();mode=bundle.stat().st_mode
        bundle.chmod(0o600);bundle.write_text('Tampered helper')
        self.assertNotEqual(self.host.view()['status'],'additional_required')
        with self.assertRaises(WorkError):self.host.context(self.work.load())
        bundle.write_bytes(data);bundle.chmod(mode)
        artifact=self.host._attempt(self.old['attempt_id'])/'proof.txt';artifact.chmod(0o600);artifact.write_text('Tampered proof')
        self.assertNotEqual(self.host.view()['status'],'additional_required')
        with self.assertRaises(WorkError):self.host.context(self.work.load())
        self.assertEqual(self.work.state_path.read_bytes(),original)

    def test_a_fresh_same_blocker_result_records_at_capacity_without_a_ninth_qa_call(self):
        fresh=self.fresh_passed();self.assertTrue(fresh['can_continue'])
        self.assertEqual(len(self.work.load()['attempts']),8)
        before=self.work.load();calls=list(self.executor.calls);self.serve()
        code,_=self.request(dict(action='continue-verified',receipt_hash=fresh['receipt_hash']))
        self.assertEqual(code,202);self.assertEqual(self.wait()['status'],'completed')
        after=self.work.load();self.assertEqual(self.executor.calls,calls);self.assertEqual(len(after['attempts']),8)
        self.assertEqual(after['host_verification_receipt'],fresh['receipt_hash'])
        self.assertEqual(after['reports'],before['reports']);self.assertEqual(after['definition'],before['definition'])
        self.assertEqual(after['approval'],before['approval']);self.assertEqual(after['limit_pending']['role'],'qa')
        self.assertEqual(after['blocked_kind'],'limit')

if __name__=='__main__':unittest.main()
