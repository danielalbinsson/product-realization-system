#!/usr/bin/env python3
"""Coordinator-only dependency authority; synthetic roles/installer, no network."""
from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.work import Coordinator, WorkError, source_fingerprint, digest, LEAD_SCHEMA, LEAD_DEPENDENCY_SCHEMA
from test_work_coordinator import FixtureExecutor, LEAD, QA

DECL=[{'name':'uplot','version':'1.6.32','kind':'runtime','reason':'Display the requested chart.'}]
HASH='a'*64
class Capture(FixtureExecutor):
    def __init__(self,target):super().__init__(target);self.schemas=[]
    def execute(self,request):self.schemas.append(copy.deepcopy(request.output_schema));return super().execute(request)

class DependencyGateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.target=Path(self.temp.name).resolve()/'project';self.target.mkdir()
        subprocess.run(['git','init','-q',str(self.target)],check=True)
        (self.target/'README.md').write_text('Synthetic dependency gate fixture\n');(self.target/'package.json').write_text('{"dependencies":{}}\n')
        meta=self.target/'.git/delivery-starter';meta.mkdir();(meta/'manifest.json').write_text(json.dumps({'starter_id':'react-ts-v1'}))
        self.executor=Capture(self.target);self.executor.overrides['product_lead']=dict(LEAD,dependency_changes=copy.deepcopy(DECL))
        self.work=Coordinator(self.target,'dependency-fixture',self.executor)
    def start(self):return self.work.create('Show a small chart',[[sys.executable,'-c','pass']])
    def approve(self,state):return self.work.approve(self.work.scope_digest(state),'synthetic scope actor')
    def fake_service(self):
        outer=self
        class Installer:
            receipt=None;install_calls=0
            def __init__(self,work):self.work=work
            def status(self):return {'receipt':copy.deepcopy(type(self).receipt)}
            def approve_apply(self,review_hash,actor):
                state=self.work.load();before=source_fingerprint(outer.target)
                (outer.target/'package.json').write_text('{"dependencies":{"uplot":"1.6.32"}}\n')
                type(self).install_calls+=1
                type(self).receipt={'status':'applied','review_hash':review_hash,'actor':actor,'target':str(outer.target),'run_id':self.work.run_id,
                    'source_before':before,'source_after':source_fingerprint(outer.target),'definition_digest':state['definition_digest'],
                    'proposal_digest':digest(state['proposal']),'scope_hash':state['approval']['scope_hash'],'requests':copy.deepcopy(DECL)}
                return copy.deepcopy(type(self).receipt)
            def read_receipt(self,review_hash):
                assert type(self).receipt and type(self).receipt['review_hash']==review_hash
                return copy.deepcopy(type(self).receipt)
        return Installer
    def test_strict_new_schema_and_legacy_reports_preserve_original_shape(self):
        self.assertEqual(set(LEAD_DEPENDENCY_SCHEMA['required']),set(LEAD_DEPENDENCY_SCHEMA['properties']))
        self.executor.overrides.clear();state=self.start();self.assertNotIn('dependency_changes',state['proposal']);self.assertNotIn('scope_source',state)
        self.assertIn('dependency_changes',self.executor.schemas[0]['properties']);self.assertNotIn('dependency_changes',LEAD_SCHEMA['properties'])
        state=self.approve(state);self.assertEqual(state['status'],'awaiting_acceptance');self.assertEqual(self.executor.calls,['product_lead','engineer','qa'])
    def test_scope_approval_stops_before_engineer_without_install_authority(self):
        state=self.start();self.assertEqual(state['status'],'awaiting_scope');before=source_fingerprint(self.target)
        state=self.approve(state);self.assertEqual(state['status'],'awaiting_dependencies');self.assertEqual(self.executor.calls,['product_lead'])
        self.assertEqual(state['expected_fingerprint'],before);self.assertEqual(state['scope_source'],before)
        self.work.resume();self.assertEqual(self.executor.calls,['product_lead'])
    def test_exact_recorded_transition_preserves_scope_definition_and_budget(self):
        state=self.approve(self.start());proposal=copy.deepcopy(state['proposal']);definition=copy.deepcopy(state['definition']);scope_hash=state['approval']['scope_hash']
        artifacts={p.name:p.read_bytes() for p in self.work.directory.iterdir() if p.name in {'scope.md','scope.json','brief.md','plan.md'}}
        installer=self.fake_service()
        with patch('delivery.dependency_updates.DependencyUpdates',installer):
            state=self.work.install_dependencies(HASH,'synthetic installer actor');self.assertEqual(state['status'],'ready');self.assertEqual(self.executor.calls,['product_lead'])
            self.assertEqual(state['proposal'],proposal);self.assertEqual(state['definition'],definition);self.assertEqual(self.work.scope_digest(state),scope_hash)
            self.work._assert_proposal_artifacts(state);self.assertEqual(state['expected_fingerprint'],source_fingerprint(self.target))
            self.work.install_dependencies(HASH,'synthetic duplicate');self.assertEqual(installer.install_calls,1)
            state=self.work.resume();self.assertEqual(state['status'],'awaiting_acceptance');self.assertEqual(self.executor.calls,['product_lead','engineer','qa'])
            self.assertEqual(len(state['dependency_updates']),1);self.assertEqual(state['fix_rounds'],0)
        self.assertEqual(artifacts,{p.name:p.read_bytes() for p in self.work.directory.iterdir() if p.name in artifacts})
    def test_explicit_record_after_lost_install_response_does_not_repeat_install(self):
        self.approve(self.start());installer=self.fake_service()
        with patch('delivery.dependency_updates.DependencyUpdates',installer):
            installer(self.work).approve_apply(HASH,'synthetic already-approved actor')
            state=self.work.record_dependencies(HASH);self.assertEqual(state['status'],'ready');self.assertEqual(installer.install_calls,1)
            self.work.record_dependencies(HASH);self.assertEqual(installer.install_calls,1);self.assertEqual(self.executor.calls,['product_lead'])
    def test_wrong_receipt_cannot_advance_authority(self):
        state=self.approve(self.start());before=state['expected_fingerprint'];installer=self.fake_service()
        with patch('delivery.dependency_updates.DependencyUpdates',installer):
            installer(self.work).approve_apply(HASH,'synthetic');installer.receipt['definition_digest']='wrong'
            with self.assertRaises(WorkError):self.work.record_dependencies(HASH)
        state=self.work.load();self.assertEqual(state['expected_fingerprint'],before);self.assertFalse(state.get('dependency_updates'));self.assertEqual(self.executor.calls,['product_lead'])
    def test_approval_is_required_and_invalid_input_does_not_mutate_run(self):
        self.start();before=self.work.state_path.read_bytes()
        with self.assertRaises(WorkError):self.work.install_dependencies(HASH,'actor')
        with self.assertRaises(WorkError):self.work.install_dependencies('../../receipt','actor')
        with self.assertRaises(WorkError):self.work.install_dependencies(HASH,'')
        self.assertEqual(before,self.work.state_path.read_bytes())
    def test_duplicate_declarations_are_blocked_before_scope(self):
        self.executor.overrides['product_lead']=dict(LEAD,dependency_changes=DECL+DECL)
        state=self.start();self.assertEqual(state['status'],'blocked');self.assertIsNone(state['proposal']);self.assertEqual(len(state['attempts']),1)

if __name__=='__main__':unittest.main()
