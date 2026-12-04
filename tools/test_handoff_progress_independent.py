#!/usr/bin/env python3
"""Independent live-worker presentation QA; local Git, paused fakes, no network."""
from concurrent.futures import Future
import copy
import http.client
import json
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
import test_github_handoff_independent as publication_fixtures
import test_github_sync_independent as sync_fixtures
import test_dashboard as dashboard_fixtures
from delivery.accepted_handoff import AcceptedHandoff
from delivery.dashboard import DashboardServer
from delivery.github_handoff import GitHubHandoff
from delivery.work import WorkError, source_fingerprint


class PausedForge(publication_fixtures.IndependentForge):
    def __init__(self, base):
        super().__init__(base)
        self.entered={name:threading.Event() for name in ('push','create','verify')}
        self.release={name:threading.Event() for name in ('push','create','verify')}
    def pause(self,name):
        self.entered[name].set()
        if not self.release[name].wait(15):raise WorkError('Owned QA gate expired')
    def release_all(self):
        for gate in self.release.values():gate.set()
    def push(self,*args):self.pause('push');return super().push(*args)
    def create_pull(self,*args):self.pause('create');return super().create_pull(*args)
    def pull(self,*args):self.pause('verify');return super().pull(*args)


class HandoffProgressIndependentTests(unittest.TestCase):
    def setup_publication(self):
        self.fixture=publication_fixtures.GitHubIndependentTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.work=self.fixture.work;self.target=self.fixture.target
        self.forge=PausedForge(self.fixture.base)
        self.service=GitHubHandoff(self.work,self.forge)
        self.proposal=self.service.review('upstream/inspector','daniel/inspector','main','factory/progress-independent',
            'Independent publication progress','Paused local fake provider stages')['review']
        patch=mock.patch('delivery.dashboard.GitHubHandoff',lambda work:GitHubHandoff(work,self.forge));patch.start();self.addCleanup(patch.stop)
        self.server=DashboardServer({'Independent progress':self.target},port=0)
        self.start_server()
        self.addCleanup(self.forge.release_all)
    def start_server(self):
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.close_server)
        self.path='/api/projects/project-1/runs/'+self.work.run_id
    def close_server(self):
        self.server.shutdown();self.thread.join(timeout=3);self.server.server_close()
    def request(self,path,body=None):
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        headers={'X-Delivery-Token':self.server.token,'Origin':self.server.origin}
        if body is not None:headers['Content-Type']='application/json'
        try:
            connection.request('POST' if body is not None else 'GET',path,json.dumps(body).encode() if body is not None else None,headers)
            response=connection.getresponse();data=json.loads(response.read());return response.status,data
        finally:connection.close()
    def handoff(self):
        status,body=self.request(self.path);self.assertEqual(status,200,body);return body['run']['accepted_handoff']
    def action(self,body):return self.request(self.path+'/actions',body)
    def wait_job(self):
        end=time.monotonic()+10
        while time.monotonic()<end:
            _,value=self.request('/api/job');job=value['job']
            if job and job['status']!='running':return job
            time.sleep(.02)
        self.fail('Owned fake worker did not finish')
    def publish_body(self):
        return dict(action='publish-github',review_hash=self.proposal['review_hash'],candidate=self.proposal['candidate'],actor='Independent actor')
    def assert_working(self,value,action):
        self.assertEqual(value['status'],'working',value)
        self.assertTrue(value['operation']['active']);self.assertEqual(value['operation']['action'],action)
        self.assertTrue(value['operation']['label']);self.assertIsNone(value.get('reason'))
        for key in ('can_review','can_publish','can_reconcile','can_update'):
            if key in value:self.assertFalse(value[key],key)
    def test_publication_stays_neutral_through_push_create_and_unverified_receipt(self):
        self.setup_publication();before=self.work.state_path.read_bytes();source=source_fingerprint(self.target)
        self.assertEqual(self.action(self.publish_body())[0],202)
        for phase in ('push','create','verify'):
            self.assertTrue(self.forge.entered[phase].wait(5),phase)
            handoff=self.handoff();value=handoff['github'];self.assert_working(value,'publish-github');self.assertIsNone(value.get('receipt'))
            self.assertEqual(handoff['github_sync']['status'],'waiting')
            self.assertIsNone(handoff['github_sync'].get('reason'));self.assertFalse(handoff['github_sync']['can_reconcile'])
            self.assertEqual(self.action(self.publish_body())[0],409)
            self.forge.release[phase].set()
        self.assertEqual(self.wait_job()['status'],'completed')
        self.assertEqual(self.handoff()['github']['status'],'published')
        self.assertEqual(len(self.forge.effects),2)
        self.assertEqual(self.work.state_path.read_bytes(),before);self.assertEqual(source_fingerprint(self.target),source)
    def test_finished_failure_and_stale_saved_intent_are_inspection_not_working(self):
        self.setup_publication();self.forge.fail_after_push=True
        for name in ('create','verify'):self.forge.release[name].set()
        self.assertEqual(self.action(self.publish_body())[0],202);self.assertTrue(self.forge.entered['push'].wait(5))
        self.assert_working(self.handoff()['github'],'publish-github');self.forge.release['push'].set()
        self.assertEqual(self.wait_job()['status'],'failed')
        value=self.handoff()['github'];self.assertNotEqual(value['status'],'working');self.assertTrue(value['can_reconcile'])
        self.assertIsNone(value.get('receipt'));self.assertFalse(value.get('operation',{}).get('active'))
        self.server.dashboard._future=None;self.server.dashboard._job=None
        value=self.handoff()['github'];self.assertNotEqual(value['status'],'working');self.assertTrue(value['can_reconcile'])
    def test_saved_job_without_live_future_or_foreign_job_does_not_mask_interruption(self):
        self.setup_publication()
        self.service._save(self.service.intent_path,dict(status='uncertain',phase='push_started',review_hash=self.proposal['review_hash'],
            candidate=self.proposal['candidate'],commit=self.proposal['commit'],actor='Synthetic interrupted actor',at='2020-01-01T00:00:00Z'))
        dashboard=self.server.dashboard
        dashboard._job=dict(id='old-job',project_id='project-1',run_id=self.work.run_id,action='publish-github',status='running',started_at='2020-01-01T00:00:00Z')
        for future,project in [(None,'project-1'),(Future(),'another-project')]:
            dashboard._future=future;dashboard._job['project_id']=project
            value=self.handoff()['github'];self.assertNotEqual(value['status'],'working');self.assertTrue(value['can_reconcile'])
            if future:future.set_result(None)
        future=Future();future.set_result(None);dashboard._future=future;dashboard._job['project_id']='project-1'
        value=self.handoff()['github'];self.assertNotEqual(value['status'],'working');self.assertTrue(value['can_reconcile'])
    def test_local_commit_saved_intent_is_working_only_for_owned_running_commit(self):
        fixture=dashboard_fixtures.DashboardTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        state=fixture.start();state=fixture.work.approve(fixture.work.scope_digest(state),'Synthetic scope');fixture.work.accept(state['expected_fingerprint'],'Synthetic accept')
        self.work=fixture.work;self.target=fixture.target;self.server=fixture.server;self.thread=fixture.thread
        self.path='/api/projects/project-1/runs/'+self.work.run_id
        local=AcceptedHandoff(self.work);proposal=local.review('Save local accepted result','Independent QA','qa@example.test')
        entered,release=threading.Event(),threading.Event();original=AcceptedHandoff._save
        def pause_intent(service,path,value):
            result=original(service,path,value)
            if path==service.intent_path and value.get('status')!='complete':
                entered.set()
                if not release.wait(15):raise WorkError('Owned local commit gate expired')
            return result
        before=self.work.state_path.read_bytes()
        with mock.patch.object(AcceptedHandoff,'_save',pause_intent):
            try:
                self.assertEqual(self.action(dict(action='create-commit',review_hash=proposal['review_hash'],candidate=proposal['candidate'],actor='Independent actor'))[0],202)
                self.assertTrue(entered.wait(5));self.assert_working(self.handoff(),'create-commit')
            finally:release.set()
            self.assertEqual(self.wait_job()['status'],'completed')
        self.assertEqual(self.work.state_path.read_bytes(),before);self.assertEqual(self.handoff()['status'],'committed')
    def test_sync_saved_transition_is_neutral_until_owned_update_finishes(self):
        fixture=sync_fixtures.GitHubSyncIndependentTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        self.work=fixture.work;self.target=fixture.target
        fixture.sync.check();proposal=fixture.sync.review()['review']
        entered,release=threading.Event(),threading.Event();original=fixture.sync._save
        def pause_transition(path,value):
            result=original(path,value)
            if path==fixture.sync.intent_path and value.get('phase')=='writing_files' and value.get('status')!='needs_inspection':
                entered.set()
                if not release.wait(15):raise WorkError('Owned sync gate expired')
            return result
        fixture.sync._save=pause_transition
        patch=mock.patch('delivery.dashboard.GitHubSync',lambda work:fixture.sync);patch.start();self.addCleanup(patch.stop)
        self.server=DashboardServer({'Independent sync progress':self.target},port=0);self.start_server();self.addCleanup(release.set)
        before=self.work.state_path.read_bytes()
        self.assertEqual(self.action(dict(action='update-github-sync',review_hash=proposal['review_hash'],actor='Independent sync actor'))[0],202)
        self.assertTrue(entered.wait(5));self.assert_working(self.handoff()['github_sync'],'update-github-sync')
        self.assertIsNone(self.handoff()['github_sync'].get('receipt'))
        release.set();self.assertEqual(self.wait_job()['status'],'completed')
        self.assertEqual(self.handoff()['github_sync']['receipt']['new_head'],fixture.incoming)
        self.assertEqual(self.work.state_path.read_bytes(),before)


if __name__=='__main__':unittest.main()
