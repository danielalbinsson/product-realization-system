#!/usr/bin/env python3
"""Independent evidence-first projections over real disposable run/HTTP records."""
from __future__ import annotations
import copy
import hashlib
import http.client
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.dashboard import DashboardServer
from delivery.host_verification import HostVerification
from delivery.verification_needs import current_qa_evidence_gap,verification_needs
from delivery.work import Coordinator,source_fingerprint
from test_work_coordinator import FixtureExecutor,LEAD,QA

CRITERIA=['AC1: Observe paste of the copied fixture PID through the native clipboard.',
          'AC2: Source behavior is consistent with the fixture.',
          'AC3: The approved automated check passes.',
          'AC4: Observe native visible confirmation for the specified fixture.',
          'AC5: The other scoped fixture behavior is unchanged.']
WHY='No native observation exists. <img src=x onerror="window.__qaInjection=1"> is untrusted report text.'


def files(target):
    return {str(path.relative_to(target)):hashlib.sha256(path.read_bytes()).hexdigest()
            for path in target.rglob('*') if path.is_file() and not path.is_symlink()}


class EvidenceFirstDashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.target=Path(self.temp.name).resolve()/'product';self.target.mkdir()
        subprocess.run(['git','init','-q',str(self.target)],check=True)
        (self.target/'README.md').write_text('Disposable evidence-first fixture\n')
        self.executor=FixtureExecutor(self.target)
        self.executor.overrides['product_lead']=dict(LEAD,acceptance_criteria=list(CRITERIA))
        self.executor.overrides['qa']=dict(QA,verdict='blocked',summary='Three fixture criteria passed; native observations remain unverified.',findings=[],blockers=['Native evidence is missing.'],acceptance=[dict(criterion=criterion,verdict='blocked' if i in (0,3) else 'pass',evidence=WHY if i in (0,3) else 'Controlled QA fixture pass; not native product proof.') for i,criterion in enumerate(CRITERIA)])
        self.work=Coordinator(self.target,'evidence-fixture',self.executor)
        self.check=[sys.executable,'-c',"from pathlib import Path; Path('.git/check-observed.txt').write_text('actual fixture check');assert Path('feature.txt').read_text()=='implemented'"]
        self.server=None

    def seed(self,exhausted=True):
        state=self.work.create('Observe the bounded fixture.',[self.check],max_invocations=7,fix_limit=1)
        if exhausted:
            state=self.work.approve(self.work.scope_digest(state),'Synthetic scope actor')
            for _ in range(5):state=self.work.resume('Synthetic prerequisite inspection; no native pass is claimed.')
            self.assertEqual(len(state['attempts']),7);self.assertEqual(state['blocked_kind'],'limit')
            self.assertEqual(state['limit_pending']['role'],'qa')
        return state

    def serve(self):
        self.server=DashboardServer({'Evidence fixture':self.target},port=0,executor_factory=lambda target:self.executor)
        thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.01},daemon=True);thread.start()
        def cleanup():self.server.shutdown();thread.join(2);self.server.server_close()
        self.addCleanup(cleanup)
        return self.server

    def request(self,path,body=None,token=True,origin=True,host=None):
        headers={}
        if token:headers['X-Delivery-Token']=self.server.token
        if origin:headers['Origin']=self.server.origin
        if body is not None:headers['Content-Type']='application/json'
        if host is not None:headers['Host']=host
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        try:
            connection.request('POST' if body is not None else 'GET',path,body=json.dumps(body) if body is not None else None,headers=headers)
            response=connection.getresponse();return response.status,json.loads(response.read())
        finally:connection.close()

    def test_current_recorded_qa_gap_prioritizes_setup_and_readonly_packet_over_capacity(self):
        state=self.seed();self.serve();before=files(self.target);calls=list(self.executor.calls)
        for _ in range(2):
            code,detail=self.request('/api/projects/project-1/runs/evidence-fixture')
            self.assertEqual(code,200);run=detail['run'];needs=run['verification_needs']
            self.assertEqual(needs['status'],'setup_needed');self.assertTrue(needs['capacity_paused'])
            self.assertEqual([item['criterion'] for item in needs['missing']],[CRITERIA[0],CRITERIA[3]])
            self.assertEqual(len(needs['passing']),3);self.assertEqual(needs['candidate'],state['expected_fingerprint'])
            self.assertEqual(run['presentation']['guidance']['action'],'Review verification setup')
            self.assertEqual(run['presentation']['guidance']['target'],'evidence')
            self.assertFalse(needs['verification']['can_run']);self.assertFalse(needs['verification']['can_continue'])
            code,packet=self.request('/api/projects/project-1/runs/evidence-fixture/verification-setup')
            self.assertEqual(code,200);request=packet['request']
            self.assertEqual(request['request_type'],'verification_setup_review')
            self.assertEqual(request['candidate'],state['expected_fingerprint']);self.assertEqual(request['missing'],needs['missing'])
            argv=request['registration_reference']['argv_template']
            self.assertIn('TARGET',argv);self.assertIn('REVIEWED_RECIPE.json',argv)
            self.assertNotIn(str(self.target),argv)
            self.assertIn('no executable helper',' '.join(request['requirements']))
        self.assertEqual(self.executor.calls,calls);self.assertEqual(files(self.target),before)
        self.assertEqual(self.work.load()['status'],'blocked');self.assertFalse(self.work.load().get('acceptance'))

    def test_stale_malformed_or_non_evidence_qa_cannot_be_attributed_to_current_candidate(self):
        state=self.seed();before=copy.deepcopy(state)
        cases=[]
        changed=copy.deepcopy(state);changed['expected_fingerprint']='0'*64;cases.append(changed)
        changed=copy.deepcopy(state);changed['attempts'][-1]['source_after']='0'*64;cases.append(changed)
        changed=copy.deepcopy(state);changed['attempts'][-1]['status']='failed';cases.append(changed)
        changed=copy.deepcopy(state);changed['reports']['qa']['findings']=[dict(severity='major',description='Real implementation defect',path='feature.txt')];cases.append(changed)
        changed=copy.deepcopy(state);changed['reports']['qa']['acceptance'][0]['verdict']='fail';cases.append(changed)
        changed=copy.deepcopy(state);changed['reports']['qa']['acceptance'][0]['criterion']='Unapproved criterion';cases.append(changed)
        changed=copy.deepcopy(state);changed['reports']['qa']['acceptance'].append(changed['reports']['qa']['acceptance'][0]);cases.append(changed)
        changed=copy.deepcopy(state);changed['events']=[event for event in changed['events'] if event['event']!='report.recorded'];cases.append(changed)
        for status in ('running','accepted','closed_not_accepted'):
            changed=copy.deepcopy(state);changed['status']=status;cases.append(changed)
        for changed in cases:
            with self.subTest(changed=changed.get('status')):self.assertIsNone(current_qa_evidence_gap(changed))
        self.assertEqual(state,before)

    def test_configured_controls_require_existing_exact_flags_not_case_declarations_or_prose(self):
        state=self.seed();candidate=state['expected_fingerprint'];before=copy.deepcopy(state)
        for host in ({'configured':False,'candidate':candidate,'can_run':True,'status':'review'},
                     {'configured':True,'candidate':'0'*64,'can_run':True,'status':'review'},
                     {'configured':True,'candidate':candidate,'can_run':'yes','status':'review'},
                     {'configured':True,'candidate':candidate,'can_run':False,'status':'passed','can_continue':True,'receipt_hash':'not-a-receipt'}):
            view=verification_needs(state,host=host,browser={'available':True,'can_review':True,'cases':[dict(title='Browser clipboard proves native paste')]})
            self.assertFalse(view['verification']['can_run']);self.assertFalse(view['verification']['can_continue'])
            self.assertEqual(len(view['missing']),2)
        view=verification_needs(state,host=dict(configured=True,candidate=candidate,can_run=True,status='review'))
        self.assertTrue(view['verification']['can_run']);self.assertEqual(view['status'],'evidence_needed')
        self.assertEqual(len(view['missing']),2)
        ready=verification_needs(state,host=dict(configured=True,candidate=candidate,can_run=False,can_continue=True,status='passed',receipt_hash='a'*64))
        self.assertEqual(ready['status'],'ready_for_review');self.assertEqual(len(ready['missing']),2)
        self.assertFalse(ready.get('accepted',False));self.assertEqual(state,before)

    def test_packet_authentication_strict_routes_and_missing_setup_actions_are_inert(self):
        self.seed();self.serve();before=files(self.target);calls=list(self.executor.calls)
        path='/api/projects/project-1/runs/evidence-fixture/verification-setup'
        self.assertEqual(self.request(path,token=False)[0],401)
        self.assertEqual(self.request(path,host='evil.invalid')[0],403)
        self.assertIn(self.request(path+'/extra')[0],(404,409))
        self.assertIn(self.request(path.replace('project-1','unknown'))[0],(404,409))
        self.assertIn(self.request(path,body={'action':'run'})[0],(404,409))
        self.assertEqual(files(self.target),before)
        saved=self.work.state_path.read_bytes();source=source_fingerprint(self.target)
        self.assertEqual(self.request('/api/projects/project-1/runs/evidence-fixture/actions',body=dict(action='verify',recipe_hash='0'*64,candidate=self.work.load()['expected_fingerprint'],actor='Synthetic verifier'))[0],409)
        # A rejected mutating verify request may create its existing empty lock,
        # but cannot create a recipe, evidence, attempt or execution authority.
        self.assertEqual(self.executor.calls,calls);self.assertEqual(self.work.state_path.read_bytes(),saved)
        self.assertEqual(source_fingerprint(self.target),source)
        self.assertFalse(HostVerification(self.work).configured)

    def test_active_configured_host_progress_keeps_live_instructions_over_setup(self):
        state=self.seed();state['blocked_kind']='prerequisite';self.work.save(state,'fixture.current_host_step')
        self.serve();before=files(self.target);calls=list(self.executor.calls)
        host=dict(configured=True,required=True,candidate=state['expected_fingerprint'],status='running',can_run=False,can_continue=False,
            progress=dict(status='action_required',label='Follow the actual configured step',instructions='Controlled live verifier instruction; do not replace with setup.'),checks=[],title='Configured fixture verifier')
        with mock.patch.object(HostVerification,'view',return_value=host):
            code,value=self.request('/api/projects/project-1/runs/evidence-fixture')
        self.assertEqual(code,200)
        self.assertNotEqual(value['run']['presentation']['guidance']['action'],'Review verification setup')
        self.assertIn('Controlled live verifier instruction',json.dumps(value['run']['presentation']))
        self.assertTrue(value['run']['verification_task']['configured'])
        self.assertEqual(files(self.target),before);self.assertEqual(self.executor.calls,calls)

    def test_historical_closed_run_does_not_inherit_current_evidence_setup_guidance(self):
        state=self.seed();self.work.close_not_accepted(state['expected_fingerprint'],'Synthetic closer','No remaining approved capacity; keep the unresolved evidence.')
        self.serve();before=files(self.target)
        code,value=self.request('/api/projects/project-1/runs/evidence-fixture')
        self.assertEqual(code,200);self.assertIsNone(value['run']['verification_needs'])
        self.assertEqual(value['run']['status'],'closed_not_accepted')
        self.assertEqual(self.request('/api/projects/project-1/runs/evidence-fixture/verification-setup')[0],409)
        self.assertEqual(files(self.target),before)

    def test_successful_background_operation_records_blocked_evidence_outcome_not_acceptance(self):
        state=self.seed(exhausted=False);self.serve()
        body=dict(action='approve',scope_hash=self.work.scope_digest(state),actor='Synthetic scope actor')
        code,_=self.request('/api/projects/project-1/runs/evidence-fixture/actions',body)
        self.assertEqual(code,202)
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            _,value=self.request('/api/job')
            if value.get('job') and value['job']['status']!='running':break
            time.sleep(.01)
        else:self.fail('Fixture background operation did not finish in three seconds')
        job=value['job'];self.assertEqual(job['status'],'completed')
        self.assertEqual(job['outcome']['status'],'blocked');self.assertTrue(job['outcome']['verification_needed'])
        self.assertFalse(self.work.load().get('acceptance'))
        self.assertEqual((self.target/'.git/check-observed.txt').read_text(),'actual fixture check')

    def test_ephemeral_projection_failure_does_not_strand_completed_worker(self):
        state=self.seed(exhausted=False);self.serve()
        with mock.patch('delivery.verification_needs.current_qa_evidence_gap',side_effect=RuntimeError('Controlled presentation-only failure')):
            code,_=self.request('/api/projects/project-1/runs/evidence-fixture/actions',dict(action='approve',scope_hash=self.work.scope_digest(state),actor='Synthetic actor'))
            self.assertEqual(code,202)
            deadline=time.monotonic()+3
            while time.monotonic()<deadline:
                _,value=self.request('/api/job')
                if value.get('job') and value['job']['status']!='running':break
                time.sleep(.01)
            else:self.fail('Presentation exception stranded the completed worker')
        self.assertEqual(value['job']['status'],'completed');self.assertIsNone(value['job']['outcome'])
        self.assertIsNone(value['job']['error']);self.assertEqual(self.work.load()['status'],'blocked')
        self.assertFalse(self.work.load().get('acceptance'))

if __name__=='__main__':unittest.main()
