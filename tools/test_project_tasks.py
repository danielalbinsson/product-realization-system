#!/usr/bin/env python3
"""Backlog contracts against real coordinator state with labelled fixture roles."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from delivery.project_tasks import TaskStore
from delivery.work import Coordinator, WorkError
from test_work_coordinator import FixtureExecutor


class ProjectTaskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name).resolve()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target / 'README.md').write_text('Original fixture source\n')
        self.executor = FixtureExecutor(self.target)
        self.store = TaskStore(self.target)
        self.fields = {'title': 'Find next thing', 'problem': 'Existing work is unclear', 'outcome': 'The next action is visible'}

    def accepted(self, run_id='baseline'):
        work = Coordinator(self.target, run_id, self.executor)
        state = work.create('Build fixture feature.', [[sys.executable, '-c', "from pathlib import Path; assert Path('feature.txt').read_text() == 'implemented'"]])
        state = work.approve(work.scope_digest(state), 'fixture-operator')
        self.assertEqual(state['status'], 'awaiting_acceptance')
        work.accept(state['expected_fingerprint'], 'fixture-operator')
        return work

    def adopted(self):
        self.accepted()
        profile = self.store.propose_profile('baseline')
        return self.store.approve_profile(profile['profile_hash'], 'fixture-operator')

    def test_save_edit_restart_no_executor_stable_priority(self):
        first = self.store.save(self.fields)
        high = self.store.save(dict(self.fields, title='Urgent fixture', priority='high'))
        self.assertEqual(first['fields']['priority'], 'normal')
        self.assertEqual(self.executor.calls, [])
        self.assertEqual(TaskStore(self.target).list()[0]['id'], high['id'])
        updated = self.store.save(dict(self.fields, title='Clear title'), first['id'], 1)
        self.assertEqual(updated['revision'], 2)
        with self.assertRaises(WorkError):
            self.store.save(self.fields, first['id'], 1)
        self.assertEqual(updated['section'], 'up_next')
        self.assertEqual(updated['next_action'], 'Review check profile')

    def test_profile_adoption_then_explicit_plan_only_lead(self):
        self.accepted()
        task = self.store.save(self.fields)
        profile = self.store.propose_profile('baseline')
        before = list(self.executor.calls)
        self.assertFalse(profile['approval'])
        with self.assertRaises(WorkError):
            self.store.reserve_plan(task['id'], 1, profile['profile_hash'])
        with self.assertRaises(WorkError):
            self.store.approve_profile('changed', 'fixture-operator')
        profile = self.store.approve_profile(profile['profile_hash'], 'fixture-operator')
        self.assertEqual(before, self.executor.calls)
        reserved = self.store.reserve_plan(task['id'], 1, profile['profile_hash'])
        self.assertEqual(before, self.executor.calls)
        planned = self.store.perform_plan(task['id'], lambda target: self.executor)
        self.assertEqual(self.executor.calls[len(before):], ['product_lead'])
        self.assertEqual(planned['section'], 'needs_decision')
        self.assertEqual(planned['next_action'], 'Review scope')
        self.assertEqual(planned['run_id'], reserved['run_id'])
        with self.assertRaises(WorkError):
            self.store.reserve_plan(task['id'], 1, profile['profile_hash'])
        with self.assertRaises(WorkError):
            self.store.perform_plan(task['id'], lambda target: self.executor)
        self.assertEqual(self.executor.calls[len(before):], ['product_lead'])

    def test_interruption_persists_started_journal_never_replays(self):
        profile = self.adopted()
        task = self.store.save(self.fields)
        self.store.reserve_plan(task['id'], 1, profile['profile_hash'])
        with mock.patch.object(Coordinator, 'create', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.store.perform_plan(task['id'], lambda target: self.executor)
        restarted = TaskStore(self.target)
        self.assertEqual(restarted.get(task['id'])['planning']['status'], 'started')
        with self.assertRaises(WorkError):
            restarted.perform_plan(task['id'], lambda target: self.executor)
        self.assertEqual(restarted.get(task['id'])['section'], 'needs_decision')

    def test_immutable_linked_history_and_genuine_canonical_completion(self):
        accepted = self.accepted()
        attempt = Coordinator(self.target, 'older-attempt', self.executor)
        attempt.create('Older attempt fixture.', [[sys.executable, '-c', 'pass']])
        paths = [accepted.state_path, attempt.state_path]
        before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        task = self.store.save(self.fields)
        with self.assertRaises(WorkError):
            self.store.link_history(task['id'], 1, ['older-attempt'], 'older-attempt')
        linked = self.store.link_history(task['id'], 1, ['older-attempt', 'baseline'], 'baseline')
        self.assertEqual(linked['section'], 'done')
        self.assertEqual(before, [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths])
        second = self.store.save(self.fields)
        with self.assertRaises(WorkError):
            self.store.link_history(second['id'], 1, ['baseline'], 'baseline')

    def test_unaccepted_profile_and_mutated_protected_recipe_refused(self):
        work = Coordinator(self.target, 'not-accepted', self.executor)
        work.create('Pending scope fixture', [[sys.executable, '-c', 'pass']])
        with self.assertRaises(WorkError):
            self.store.propose_profile('not-accepted')
        recipe = self.target / '.git' / 'recipe.py'
        recipe.write_text('pass\n')
        work = Coordinator(self.target, 'script-baseline', self.executor)
        state = work.create('Fixture script check', [[sys.executable, str(recipe)]])
        state = work.approve(work.scope_digest(state), 'fixture-operator')
        work.accept(state['expected_fingerprint'], 'fixture-operator')
        profile = self.store.propose_profile('script-baseline')
        profile = self.store.approve_profile(profile['profile_hash'], 'fixture-operator')
        task = self.store.save(self.fields)
        recipe.write_text('raise SystemExit(0)\n')
        self.assertFalse(self.store.profile()['fresh'])
        with self.assertRaises(WorkError):
            self.store.reserve_plan(task['id'], 1, profile['profile_hash'])

    def test_reviewed_factory_recipe_can_be_adopted_before_first_acceptance(self):
        from delivery.project_setup import FactoryStore
        workspace = self.target / 'workspace'
        workspace.mkdir()
        factory = FactoryStore(self.target / '.git' / 'operator-state', workspace)
        fields = {'name': 'Factory fixture', 'slug': 'factory-fixture', 'problem': 'Fixture need',
                  'users': 'Synthetic fixture', 'feature': 'One notes feature'}
        intake = factory.save(fields)
        intake = factory.review(intake['id'])
        factory.approve(intake['id'], intake['setup_hash'], 'fixture-operator')
        executors = []
        def executor(target):
            result = FixtureExecutor(target)
            executors.append(result)
            return result
        completed = factory.perform(intake['id'], executor)
        target = workspace / fields['slug']
        self.assertEqual(Coordinator(target, 'first-feature').load()['status'], 'awaiting_scope')
        store = TaskStore(target, factory_store=factory)
        profile = store.propose_profile('first-feature')
        self.assertEqual(profile['source']['kind'], 'reviewed_setup')
        self.assertIsNone(profile['approval'])
        self.assertEqual(executors[0].calls, ['product_lead'])
        profile = store.approve_profile(profile['profile_hash'], 'fixture-operator')
        task = store.save(self.fields)
        store.reserve_plan(task['id'], 1, profile['profile_hash'])
        recipe = target / '.git' / 'delivery-starter' / 'recipe.py'
        recipe.chmod(0o600)
        recipe.write_text('raise SystemExit(0)\n')
        before = len(executors)
        with self.assertRaises(WorkError):
            store.perform_plan(task['id'], executor)
        self.assertEqual(len(executors), before)
        self.assertFalse(store.profile()['fresh'])
        self.assertEqual(store.get(task['id'])['section'], 'needs_decision')

    def test_pending_plan_keeps_frozen_profile_and_refuses_recipe_mutation(self):
        profile = self.adopted()
        task = self.store.save(self.fields)
        reserved = self.store.reserve_plan(task['id'], 1, profile['profile_hash'])
        with self.assertRaises(WorkError):
            self.store.save(dict(self.fields, title='Changed'), task['id'], 1)
        self.store.propose_profile('baseline')  # replacement is unadopted, but frozen approved request persists
        self.store.perform_plan(task['id'], lambda target: self.executor)
        state = Coordinator(self.target, reserved['run_id']).load()
        self.assertEqual(state['definition'], reserved['planning']['definition'])


if __name__ == '__main__':
    unittest.main()
