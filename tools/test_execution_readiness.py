#!/usr/bin/env python3
"""Credential-free routing and pre-dispatch readiness; model roles are fixtures."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.execution.port import ExecutionNotStarted
from delivery.execution.readiness import check_execution,execution_binding
from delivery.execution.settings import ExecutionSettings
from delivery.execution.failures import runtime_failure
from delivery.work import Coordinator,atomic_json,digest
from delivery.dashboard import Dashboard
from test_work_coordinator import FixtureExecutor


class HookedFixture(FixtureExecutor):
    def __init__(self,target,settings=None):
        super().__init__(target);self.settings=settings or ExecutionSettings(provider='claude-login');self.probes=[];self.execution_explicit=False;self.ready=True
    def execution_binding(self):return self.settings.binding_view()
    def preflight(self,*,checks_only=False):
        self.probes.append(checks_only)
        return {'ready':self.ready,'code':'ready' if self.ready else 'bun_seatbelt_crash','message':'Fixture startup passed.' if self.ready else 'Bun crashed under the required macOS Seatbelt boundary. No model request was made.','remediation':'' if self.ready else 'Review the native runtime.','model_verified':False}


class ExecutionReadinessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.target=Path(self.temp.name).resolve()/'product';self.target.mkdir()
        subprocess.run(['git','init','-q',str(self.target)],check=True);(self.target/'README.md').write_text('Preserve source')
        self.executor=HookedFixture(self.target);self.work=Coordinator(self.target,'fixture',self.executor)

    def test_binding_contains_route_names_not_credential_values(self):
        with mock.patch.dict(os.environ,{'TEAM_PROVIDER_TOKEN':'PRIVATE_SELECTED_VALUE'}):
            value=ExecutionSettings(provider='claude-openrouter',model='test/model',api_key_env='TEAM_PROVIDER_TOKEN').binding_view()
            self.assertEqual(value['api_key_env'],'TEAM_PROVIDER_TOKEN');self.assertNotIn('PRIVATE_SELECTED_VALUE',json.dumps(value));self.assertNotIn('credential',value)
        self.assertEqual(execution_binding(self.executor),self.executor.settings.binding_view())

    def test_route_mismatch_refused_before_any_runtime_probe(self):
        expected=self.executor.settings.binding_view();other=HookedFixture(self.target,ExecutionSettings())
        with self.assertRaises(ExecutionNotStarted) as error:check_execution(other,expected)
        self.assertEqual(error.exception.code,'execution_profile_mismatch');self.assertEqual(other.probes,[]);self.assertEqual(other.calls,[])

    def test_legacy_requires_explicit_route_without_rewriting_binding(self):
        with self.assertRaises(ExecutionNotStarted) as error:check_execution(self.executor,legacy=True)
        self.assertEqual(error.exception.code,'execution_profile_unbound')
        self.executor.execution_explicit=True;result=check_execution(self.executor,legacy=True)
        self.assertTrue(result['legacy_unbound']);self.assertFalse(result['diagnostic']['model_verified'])
        legacy=FixtureExecutor(self.target);self.assertIsNone(check_execution(legacy,legacy=True)['binding'])

    def test_new_run_pins_profile_and_failed_preflight_reserves_no_attempt(self):
        self.executor.ready=False;state=self.work.create('Fixture request',[[sys.executable,'-c','pass']])
        self.assertEqual(state['definition']['execution_profile'],self.executor.settings.binding_view())
        self.assertEqual(state['definition_digest'],digest(state['definition']))
        self.assertEqual(state['status'],'blocked');self.assertEqual(state['blocked_kind'],'execution_readiness')
        self.assertEqual(state['attempts'],[]);self.assertEqual(self.executor.calls,[])
        self.executor.ready=True;state=self.work.resume();self.assertEqual(state['status'],'awaiting_scope');self.assertEqual(self.executor.calls,['product_lead'])

    def test_pinned_resume_refuses_silent_claude_to_codex_switch(self):
        state=self.work.create('Fixture request',[[sys.executable,'-c','pass']]);self.assertEqual(state['status'],'awaiting_scope')
        before=json.loads(json.dumps(state['definition']));other=HookedFixture(self.target,ExecutionSettings());self.work.executor=other
        state=self.work.approve(self.work.scope_digest(state),'fixture-only')
        self.assertEqual(state['status'],'blocked');self.assertEqual(state['blocked_kind'],'execution_readiness');self.assertEqual(state['definition'],before)
        self.assertEqual(other.calls,[]);self.assertEqual(len(state['attempts']),1)

    def test_dashboard_resume_checks_uses_configured_executor_without_reason(self):
        (self.target/'feature.txt').write_text('implemented')
        state=self.work.create('Fixture request',[[sys.executable,'-c','pass']])
        state['reports']['engineer']={'status':'implemented','summary':'Fixture engineer complete','changed_files':['feature.txt'],'blockers':[]}
        state.update(status='ready',phase='checks',approval={'actor':'fixture-only','scope_hash':self.work.scope_digest(state),'proposal_digest':digest(state['proposal']),'definition_digest':state['definition_digest']})
        atomic_json(self.work.state_path,state)
        dashboard=Dashboard({'Fixture':self.target},executor_factory=lambda target:self.executor,execution_info=self.executor.settings.public_view())
        try:
            dashboard.submit('project-1','fixture',{'action':'resume'});dashboard._future.result(timeout=5)
            result=self.work.load();self.assertEqual(result['status'],'awaiting_acceptance',result)
            self.assertIn(True,self.executor.probes);self.assertEqual(self.executor.check_modes,['none']);self.assertEqual(self.executor.calls,['product_lead','qa'])
            self.assertTrue(self.executor.execution_explicit)
            self.assertEqual(Dashboard.allowed_actions(dict(result,status='blocked',blocked_kind='execution_readiness',inflight=None)),['resume'])
        finally:dashboard.close()

    def test_stale_startup_diagnostic_does_not_permanently_block_repaired_factory(self):
        dashboard=Dashboard({'Fixture':self.target},executor_factory=lambda target:self.executor,execution_info={'runtime':{'status':'blocked'}})
        try:self.assertIs(dashboard.executor_factory(self.target),self.executor)
        finally:dashboard.close()

    def test_stderr_classification_never_exposes_raw_private_values(self):
        for signature,expected in [('Bun v1 panic(main thread) PRIVATE_SECRET','bun_seatbelt_crash'),('/private/etc/ssl/openssl.cnf: Operation not permitted PRIVATE_SECRET','tls_configuration_denied'),('curl: (56) Proxy CONNECT aborted PRIVATE_SECRET','proxy_connect_aborted'),('failed to connect to Responses WebSocket PRIVATE_SECRET','provider_transport_failed')]:
            value=runtime_failure(signature.encode());self.assertEqual(value['code'],expected);self.assertNotIn('PRIVATE_SECRET',json.dumps(value));self.assertIn('No model request',value['message'])
            self.assertNotIn('No model request',runtime_failure(signature,model_started=True)['message'])


if __name__=='__main__':unittest.main()
