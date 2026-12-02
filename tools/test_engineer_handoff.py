#!/usr/bin/env python3
"""Independent engineer/verification handoff tests; role reports are fixtures."""
from __future__ import annotations

import copy
import json
import http.client
import threading
import time
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
import jsonschema
from delivery.work import Coordinator,WorkError,ENGINEER_SCHEMA,ENGINEER_HANDOFF_SCHEMA,digest
from delivery.host_verification import HostVerification
from test_work_coordinator import FixtureExecutor,ENGINEER,QA,CRITERION

PENDING=[{'kind':'frozen_checks','detail':'Formatting, lint and tests remain for coordinator-owned execution.'},
         {'kind':'host_verification','detail':'Native clipboard behavior has not been observed.'},
         {'kind':'independent_qa','detail':'Acceptance criteria remain subject to independent review.'}]


def implemented():
    return dict(copy.deepcopy(ENGINEER),verification_pending=copy.deepcopy(PENDING))


class HandoffExecutor(FixtureExecutor):
    def __init__(self,target):
        super().__init__(target);self.requests=[]
    def execute(self,request):
        self.requests.append(request)
        return super().execute(request)


class EngineerHandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.target=Path(self.temp.name).resolve()/'product';self.target.mkdir()
        subprocess.run(['git','init','-q',str(self.target)],check=True)
        (self.target/'README.md').write_text('Disposable engineer handoff fixture\n')
        self.executor=HandoffExecutor(self.target)
        self.work=Coordinator(self.target,'engineer-handoff',self.executor)
        self.sentinel=self.target/'.git/observed-check.txt'
        self.check=[sys.executable,'-c',"from pathlib import Path; Path('.git/observed-check.txt').write_text('actual subprocess check'); assert Path('feature.txt').read_text() == 'implemented'"]

    def start(self,report=None,**limits):
        if report is not None:self.executor.overrides['engineer']=copy.deepcopy(report)
        state=self.work.create('Implement the bounded fixture.',[self.check],**limits)
        return self.work.approve(self.work.scope_digest(state),'Synthetic scope actor')

    def test_strict_new_schema_and_unchanged_legacy_shape(self):
        self.assertEqual(set(ENGINEER_SCHEMA['properties']),{'status','summary','changed_files','blockers'})
        self.assertEqual(set(ENGINEER_HANDOFF_SCHEMA['required']),set(ENGINEER_HANDOFF_SCHEMA['properties']))
        jsonschema.validate(implemented(),ENGINEER_HANDOFF_SCHEMA)
        legacy=copy.deepcopy(ENGINEER);before=digest(legacy)
        jsonschema.validate(legacy,ENGINEER_SCHEMA);self.assertEqual(digest(legacy),before)
        invalid=[legacy,dict(implemented(),verification_pending=None),dict(implemented(),verification_pending=['text']),
            dict(implemented(),verification_pending=[dict(kind='unknown',detail='Invalid kind')]),
            dict(implemented(),verification_pending=[dict(kind='frozen_checks',detail='x',unexpected=True)]),
            dict(implemented(),verification_pending=[dict(kind='frozen_checks',detail='x'*2001)]),
            dict(implemented(),verification_pending=PENDING*9),dict(implemented(),unexpected='No extra authority')]
        for report in invalid:
            with self.subTest(report=report),self.assertRaises(jsonschema.ValidationError):jsonschema.validate(report,ENGINEER_HANDOFF_SCHEMA)

    def test_implemented_pending_runs_real_checks_and_qa_sees_unverified_metadata(self):
        report=implemented()
        def observe(request):
            if request.role=='qa':self.assertEqual(self.sentinel.read_text(),'actual subprocess check')
        self.executor.on_role=observe
        state=self.start(report)
        self.assertEqual(self.executor.calls,['product_lead','engineer','qa'])
        self.assertEqual(state['status'],'awaiting_acceptance');self.assertFalse(state.get('acceptance'))
        self.assertEqual(state['check_results'][0]['returncode'],0)
        self.assertEqual(state['reports']['engineer'],report)
        engineer=next(request for request in self.executor.requests if request.role=='engineer')
        self.assertEqual(engineer.output_schema,ENGINEER_HANDOFF_SCHEMA)
        qa=next(request.prompt for request in self.executor.requests if request.role=='qa')
        self.assertIn('verification_pending',qa)
        self.assertIn('Native clipboard behavior has not been observed.',qa)
        self.assertIn('observed_check_results',qa)
        raw=engineer.output_dir/'report.json';original=raw.read_bytes()
        self.work.load();self.assertEqual(raw.read_bytes(),original)
        self.assertEqual(json.loads(original),report)

    def test_pending_cannot_override_failed_check_or_configured_host_gate(self):
        self.executor.write_feature=False
        state=self.start(implemented(),fix_limit=0)
        self.assertEqual(self.sentinel.read_text(),'actual subprocess check')
        self.assertNotEqual(state['check_results'][0]['returncode'],0)
        self.assertNotIn('qa',self.executor.calls)
        self.assertNotEqual(state['status'],'awaiting_acceptance')
        # A separate disposable run exercises the configured gate after real checks.
        self.executor.write_feature=True
        work=Coordinator(self.target,'host-gated-handoff',self.executor)
        state=work.create('Implement another fixture.',[self.check])
        with mock.patch.object(HostVerification,'required',new_callable=mock.PropertyMock,return_value=True):
            before=self.executor.calls.count('qa')
            state=work.approve(work.scope_digest(state),'Synthetic scope actor')
        self.assertEqual(state['blocked_kind'],'prerequisite')
        self.assertEqual(self.executor.calls.count('qa'),before)
        self.assertEqual(state['reports']['engineer']['verification_pending'],PENDING)
        self.assertFalse(state.get('acceptance'))

    def test_genuine_and_contradictory_blockers_stop_before_checks_without_automatic_loop(self):
        for run,report in [('genuine',dict(implemented(),status='blocked',blockers=['Necessary implementation access is missing.'])),
                           ('contradictory',dict(implemented(),blockers=['Native verification has not run.'])),
                           ('blank',dict(implemented(),verification_pending=[dict(kind='frozen_checks',detail='   ')])),
                           ('empty-blocker',dict(implemented(),status='blocked',blockers=[]))]:
            with self.subTest(run=run):
                self.sentinel.unlink(missing_ok=True)
                self.executor.overrides['engineer']=report
                work=Coordinator(self.target,'blocked-'+run,self.executor)
                state=work.create('Implement a controlled blocker fixture.',[self.check]);before=len(self.executor.calls)
                state=work.approve(work.scope_digest(state),'Synthetic scope actor')
                self.assertEqual(self.executor.calls[before:],['engineer'])
                self.assertEqual(state['status'],'blocked');self.assertEqual(state['phase'],'engineer')
                self.assertEqual(state['fix_rounds'],0);self.assertFalse(self.sentinel.exists())
                self.assertEqual(len(state['attempts']),2)
                self.assertEqual(state['reports']['engineer'],report)

    def test_reviewed_retry_is_explicit_keeps_scope_capacity_and_old_report_bytes(self):
        state=self.start(dict(implemented(),blockers=['Pending native clipboard observation.']),max_invocations=5)
        calls=list(self.executor.calls);scope=copy.deepcopy(state['approval']);definition=copy.deepcopy(state['definition'])
        prior=next(request for request in self.executor.requests if request.role=='engineer');raw=prior.output_dir/'report.json';original=raw.read_bytes()
        try:self.work.resume()
        except WorkError:pass
        self.assertEqual(self.executor.calls,calls)
        self.executor.overrides['engineer']=implemented()
        state=self.work.resume('Reviewed contradictory handoff: implementation is complete; run the unchanged frozen host checks, preserve native verification as pending.')
        self.assertEqual(self.executor.calls,['product_lead','engineer','engineer','qa'])
        self.assertEqual(state['status'],'awaiting_acceptance')
        self.assertEqual(state['approval'],scope);self.assertEqual(state['definition'],definition)
        self.assertEqual(raw.read_bytes(),original)
        self.assertEqual(len(state['attempts']),4)
        prompt=[request.prompt for request in self.executor.requests if request.role=='engineer'][-1]
        self.assertIn('operator_resolution',prompt)
        self.assertIn('Untrusted',prompt)

    def test_approved_capacity_explanation_reaches_engineer_without_rewriting_original_budget(self):
        report=dict(implemented(),status='blocked',blockers=['Necessary implementation decision is unresolved.'])
        state=self.start(report,max_invocations=2)
        state=self.work.resume('Synthetic operator reviewed the implementation prerequisite.')
        self.assertEqual(state['blocked_kind'],'limit');self.assertEqual(len(state['attempts']),2)
        original_definition=copy.deepcopy(state['definition']);original_attempts=copy.deepcopy(state['attempts'])
        state=self.work.extend(max_invocations=4,fix_limit=2,reason='Clarify implemented handoff, then run unchanged checks and independent QA.')
        before=list(self.executor.calls)
        state=self.work.approve_extension(self.work.extension_digest(state),'Synthetic capacity actor')
        self.assertEqual(self.executor.calls,before);self.assertEqual(state['attempts'],original_attempts)
        self.executor.overrides['engineer']=implemented()
        state=self.work.resume('Reviewed implementation prerequisite; verification remains separate.')
        self.assertEqual(state['status'],'awaiting_acceptance')
        self.assertEqual(state['definition'],original_definition)
        self.assertEqual(self.work.effective_limits(state)['max_invocations'],4)
        self.assertEqual(len(state['attempts']),4)
        prompt=[request.prompt for request in self.executor.requests if request.role=='engineer'][-1]
        self.assertIn('approved_capacity_context',prompt)
        self.assertIn('Clarify implemented handoff, then run unchanged checks and independent QA.',prompt)
        self.assertIn('Untrusted',prompt)

    def test_http_correction_requires_reason_reads_are_inert_and_approved_attempts_remain_charged(self):
        from delivery.dashboard import DashboardServer
        state=self.start(dict(implemented(),blockers=['Native verification has not yet run.']),max_invocations=5)
        self.assertEqual(state['blocked_kind'],'handoff')
        server=DashboardServer({'Fixture':self.target},port=0,executor_factory=lambda target:self.executor)
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True);thread.start()
        def cleanup():server.shutdown();thread.join(2);server.server_close()
        self.addCleanup(cleanup)
        def request(body=None,path=None):
            connection=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
            headers={'X-Delivery-Token':server.token,'Origin':server.origin,'Content-Type':'application/json'}
            try:
                connection.request('POST' if body is not None else 'GET',path or '/api/projects/project-1/runs/engineer-handoff/actions',body=json.dumps(body) if body is not None else None,headers=headers)
                response=connection.getresponse();return response.status,json.loads(response.read())
            finally:connection.close()
        original=self.work.state_path.read_bytes();attempts=copy.deepcopy(state['attempts']);calls=list(self.executor.calls)
        for _ in range(2):
            code,detail=request(path='/api/projects/project-1/runs/engineer-handoff')
            self.assertEqual(code,200);self.assertIn('resume',detail['run']['actions'])
        for body in ({'action':'resume'},{'action':'resume','unblock_reason':'   '}):
            self.assertEqual(request(body)[0],409)
        self.assertEqual(self.work.state_path.read_bytes(),original);self.assertEqual(self.executor.calls,calls)
        self.executor.overrides['engineer']=implemented()
        self.assertEqual(request({'action':'resume','unblock_reason':'Correct the handoff; preserve pending native observation and unchanged checks.'})[0],202)
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            _,value=request(path='/api/job')
            if value.get('job') and value['job']['status']!='running':break
            time.sleep(.01)
        else:self.fail('HTTP correction did not finish in three seconds')
        self.assertEqual(value['job']['status'],'completed')
        final=self.work.load();self.assertEqual(final['status'],'awaiting_acceptance')
        self.assertEqual(final['attempts'][:2],attempts)
        self.assertEqual(len(final['attempts']),4);self.assertEqual(final['fix_rounds'],0)
        self.assertEqual(final['definition'],state['definition']);self.assertEqual(final['approval'],state['approval'])

    def test_legacy_report_bytes_and_exhausted_attempts_are_never_rewritten(self):
        state=self.start(copy.deepcopy(ENGINEER),max_invocations=2)
        self.assertEqual(state['blocked_kind'],'limit')
        self.assertEqual(self.executor.calls,['product_lead','engineer'])
        report_path=next(request.output_dir/'report.json' for request in self.executor.requests if request.role=='engineer')
        original=report_path.read_bytes();attempts=copy.deepcopy(state['attempts']);definition=copy.deepcopy(state['definition'])
        self.assertNotIn('verification_pending',state['reports']['engineer'])
        self.work.resume('Capacity still cannot be exceeded.')
        loaded=self.work.load()
        self.assertEqual(loaded['attempts'],attempts);self.assertEqual(loaded['definition'],definition)
        self.assertEqual(report_path.read_bytes(),original)
        self.assertNotIn('verification_pending',json.loads(original))
        self.assertEqual(self.executor.calls,['product_lead','engineer'])

if __name__=='__main__':unittest.main()
