#!/usr/bin/env python3
"""Observed overview and verification contracts; all roles are synthetic fixtures."""
from __future__ import annotations
import copy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.project_overview import present_run, present_task, project_groups, verification, run_guidance
from delivery.work import Coordinator
from test_work_coordinator import FixtureExecutor


class OverviewTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.target = Path(self.temporary.name).resolve() / 'product'
        self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target / 'README.md').write_text('Fixture source\n')
        self.executor = FixtureExecutor(self.target)
        self.work = Coordinator(self.target, 'feature-1', self.executor)
        self.checks = [[sys.executable, '-c', "from pathlib import Path; assert Path('feature.txt').read_text() == 'implemented'"]]

    def planned(self):
        return self.work.create('Task: Find development servers by exact port', self.checks)

    def accepted(self):
        state = self.planned()
        state = self.work.approve(self.work.scope_digest(state), 'fixture-only')
        self.work.accept(state['expected_fingerprint'], 'fixture-only')
        return self.work.load()

    def test_planning_gate_has_human_title_and_exact_consequence(self):
        state = self.planned()
        result = present_run(state)
        self.assertEqual(result['title'], 'Find development servers by exact port')
        self.assertEqual(result['section'], 'needs_decision')
        self.assertEqual(result['next_action'], 'Review scope')
        self.assertIn('implementation', result['consequence'])
        self.assertEqual(verification(state)['checks']['status'], 'not_run')
        task = {'fields': {'title': 'An operator title'}}
        self.assertEqual(present_run(state, task=task)['title'], 'An operator title')

    def test_accepted_outcome_uses_observed_check_counts_and_reported_changes(self):
        state = self.accepted()
        state['reports']['engineer']['summary'] = 'Reported implementation; 9000 tests claimed here.'
        observed = verification(state)
        self.assertEqual(observed['checks']['passed'], 1)
        self.assertEqual(observed['checks']['total'], 1)
        self.assertEqual(observed['qa']['status'], 'passed')
        self.assertEqual(observed['acceptance']['status'], 'accepted')
        self.assertNotIn('9000', observed['summary'])
        self.assertEqual(observed['changes']['source'], 'engineer_report')
        self.assertIn('feature.txt', observed['changes']['files'])
        self.assertTrue(observed['changes']['limitations'])
        self.assertEqual(present_run(state)['section'], 'done')

    def test_wrong_candidate_and_prior_fix_round_cannot_be_green(self):
        state = self.accepted()
        wrong = copy.deepcopy(state)
        wrong['expected_fingerprint'] = 'different-candidate'
        result = verification(wrong)
        self.assertNotEqual(result['checks']['status'], 'passed')
        self.assertNotEqual(result['qa']['status'], 'passed')
        self.assertNotEqual(result['acceptance']['status'], 'accepted')
        fixed = copy.deepcopy(state)
        fixed.update(status='running', phase='engineer', acceptance=None, inflight={'role': 'engineer'})
        fixed['events'].append({'event': 'fix.requested', 'detail': {'round': 1}})
        result = verification(fixed, True)
        self.assertEqual(result['checks']['status'], 'not_run')
        self.assertEqual(result['qa']['status'], 'not_run')
        self.assertEqual(result['changes']['files'], [])
        self.assertEqual(present_run(fixed, live=True)['section'], 'in_progress')

    def test_verified_candidate_uses_current_qa_outcome_and_preserves_engineer_report(self):
        state = self.accepted()
        state['reports']['engineer']['summary'] = 'Implementation submitted; checks and independent QA are pending.'
        state['reports']['qa']['summary'] = 'The candidate satisfies the approved criteria and observed checks.'
        for status in ('accepted', 'awaiting_acceptance'):
            candidate = copy.deepcopy(state)
            candidate['status'] = status
            result = present_run(candidate)
            self.assertEqual(result['summary'], state['reports']['qa']['summary'])
            self.assertEqual(result['summary_source'], 'qa_report')
            self.assertNotIn('pending', result['summary'])
            self.assertEqual(verification(candidate)['changes']['summary'], state['reports']['engineer']['summary'])

    def test_checkpoint_candidate_is_required_even_when_check_record_matches(self):
        state = self.accepted()
        for event in state['events']:
            if event['event'] in {'checks.passed', 'handoff.ready'}:
                event['detail']['candidate'] = 'stale-candidate'
        result = verification(state)
        self.assertNotEqual(result['checks']['status'], 'passed')
        self.assertNotEqual(result['qa']['status'], 'passed')

    def test_saved_inflight_and_ready_runs_require_decision(self):
        state = self.planned()
        state.update(status='running', inflight={'role': 'product_lead'})
        self.assertEqual(present_run(state)['section'], 'needs_decision')
        self.assertIn('cannot confirm', present_run(state)['current_activity'])
        self.assertEqual(present_run(state, live=True)['section'], 'in_progress')
        state.update(status='ready', inflight=None)
        result = present_run(state)
        self.assertEqual(result['section'], 'needs_decision')
        self.assertEqual(result['next_action'], 'Resume run')

    def test_current_check_is_running_before_result_is_appended(self):
        state = self.planned()
        state.update(status='running', phase='checks', inflight={'role': 'checks', 'directory': 'checks/0010-0'})
        result = verification(state, True)
        self.assertEqual(result['checks']['status'], 'running')
        self.assertEqual(result['checks']['items'][0]['status'], 'running')
        self.assertEqual(result['checks']['passed'], 0)

    def test_missing_reports_are_not_invented_and_saved_ideas_stay_separate(self):
        state = self.accepted()
        state['reports'] = {}
        result = verification(state)
        self.assertNotEqual(result['qa']['status'], 'passed')
        self.assertEqual(result['changes']['files'], [])
        task = {'id': 'task-1', 'fields': {'title': 'Future work', 'problem': 'A real problem', 'outcome': 'Desired, not delivered'},
                'canonical_run_id': None, 'next_action': 'Plan task'}
        task['presentation'] = present_task(task)
        groups = project_groups([task], [], None)['groups']
        self.assertEqual(len(groups[2]['items']), 1)
        self.assertEqual(groups[2]['items'][0]['summary'], 'A real problem')
        self.assertEqual(groups[3]['items'], [])

    def test_accepted_guidance_does_not_infer_commit_or_release(self):
        state = self.accepted()
        guide = run_guidance(state, present_run(state))
        self.assertEqual(guide['state'], 'Accepted locally')
        self.assertEqual(guide['target'], 'project')
        self.assertEqual([record['status'] for record in guide['delivery']],
                         ['Recorded', 'Not tracked by the factory', 'Not tracked by the factory'])
        state['expected_fingerprint'] = 'different'
        guide = run_guidance(state, present_run(state))
        self.assertEqual(guide['target'], 'verification')
        self.assertEqual(guide['delivery'], [])
        self.assertNotEqual(guide['state'], 'Accepted locally')

    def test_guidance_distinguishes_confirmed_worker_and_saved_execution(self):
        state = self.planned()
        state.update(status='running', phase='engineer', inflight={'role': 'engineer'})
        guide = run_guidance(state, present_run(state))
        self.assertEqual(guide['owner'], 'You')
        self.assertEqual(guide['target'], 'history')
        guide = run_guidance(state, present_run(state, live=True), live=True)
        self.assertEqual(guide['owner'], 'Factory')
        self.assertEqual(guide['target'], 'activity')

    def test_guided_verification_feedback_and_receipt_wait_are_explicit(self):
        state = self.planned()
        state.update(status='blocked', blocked_kind='prerequisite')
        host = {'configured': True, 'status': 'running',
                'progress': {'status': 'action_required', 'details': {'last_check': 'Uncheck Live.'}}}
        guide = run_guidance(state, present_run(state), host=host)
        self.assertEqual(guide['owner'], 'You')
        self.assertEqual(guide['happened'], 'Uncheck Live.')
        self.assertEqual(guide['target'], 'host')
        host['progress']['status'] = 'running'
        self.assertEqual(run_guidance(state, present_run(state), host=host)['owner'], 'Factory')
        host.update(status='passed', can_continue=True)
        guide = run_guidance(state, present_run(state), host=host, job_active=True)
        self.assertEqual(guide['owner'], 'Factory')
        self.assertIn('Wait', guide['consequence'])
        guide = run_guidance(state, present_run(state), host=host)
        self.assertEqual(guide['action'], 'Continue to QA')
        host.update(status='unavailable', can_continue=False, error='Candidate changed')
        guide = run_guidance(state, present_run(state), host=host)
        self.assertEqual(guide['action'], 'Inspect verification')
        self.assertEqual(guide['happened'], 'Candidate changed')

    def test_review_guidance_does_not_invent_missing_qa(self):
        state = self.accepted()
        state['status'] = 'awaiting_acceptance'
        guide = run_guidance(state, present_run(state))
        self.assertIn('QA approved', guide['happened'])
        state['reports'] = {}
        guide = run_guidance(state, present_run(state))
        self.assertNotIn('QA approved', guide['happened'])
        self.assertIn('Inspect', guide['happened'])

    def test_recommendation_attention_then_worker_then_priority_then_add(self):
        def task(identifier, section, action='Plan task'):
            return {'id': identifier, 'presentation': {'section': section, 'title': identifier, 'next_action': action}}
        tasks = [task('high', 'up_next'), task('low', 'up_next'), task('working', 'in_progress'), task('decision', 'needs_decision')]
        result = project_groups(tasks, [], None)
        self.assertEqual(result['recommendation']['id'], 'decision')
        self.assertIn('attention', result['recommendation']['reason'])
        result = project_groups(tasks[:-1], [], None)
        self.assertEqual(result['recommendation']['id'], 'working')
        self.assertEqual(result['recommendation']['owner'], 'Factory')
        result = project_groups(tasks[:2], [], None)
        self.assertEqual(result['recommendation']['id'], 'high')
        self.assertIn('priority', result['recommendation']['reason'])
        result = project_groups([task('done', 'done')], [], None)
        self.assertEqual(result['recommendation']['kind'], 'add_task')
        self.assertIn('starts no agents', result['recommendation']['consequence'])
        self.assertEqual(project_groups(tasks, [], {'fresh': False})['recommendation']['kind'], 'profile')

    def test_saved_idea_guidance_respects_profile_gate(self):
        task = {'fields': {'title': 'Next feature'}, 'next_action': 'Review check profile'}
        guide = present_task(task)['guidance']
        self.assertEqual(guide['target'], 'profile')
        self.assertIn('No agent', guide['happened'])
        task['next_action'] = 'Plan task'
        self.assertEqual(present_task(task)['guidance']['target'], 'plan')


class CompletedOrderingTests(unittest.TestCase):
    def item(self, identifier, stamp=None, *, section='done', completed=None):
        return {'id': identifier, 'presentation': {'section': section, 'title': identifier,
            'updated_at': stamp, 'completed_at': completed, 'next_action': 'Open'}}

    def test_completed_merges_linked_tasks_and_unlinked_runs_newest_first(self):
        tasks = [self.item('old', '2026-11-01T10:00:00+00:00'),
                 self.item('latest', '2026-12-04T10:00:00+00:00'), self.item('unknown')]
        runs = [self.item('middle', '2026-12-01T10:00:00+00:00')]
        done = next(g for g in project_groups(tasks, runs, None)['groups'] if g['id'] == 'done')
        self.assertEqual([x['id'] for x in done['items']], ['latest', 'middle', 'old', 'unknown'])

    def test_acceptance_time_beats_later_maintenance_and_compares_timezone_offsets(self):
        tasks = [self.item('older-maintained', '2026-12-09T10:00:00Z', completed='2026-12-04T12:00:00+02:00'),
                 self.item('newer', '2026-12-04T10:30:00Z', completed='2026-12-04T10:30:00Z'),
                 self.item('invalid', 'not-a-date')]
        done = next(g for g in project_groups(tasks, [], None)['groups'] if g['id'] == 'done')
        self.assertEqual([x['id'] for x in done['items']], ['newer', 'older-maintained', 'invalid'])

    def test_pending_priority_order_is_preserved_and_equal_history_is_stable(self):
        tasks = [self.item('priority-first', '2026-01-01', section='up_next'),
                 self.item('priority-second', '2026-12-01', section='up_next'),
                 self.item('tie-first', '2026-12-04T12:00:00Z'), self.item('tie-second', '2026-12-04T12:00:00Z')]
        result = project_groups(tasks, [], None)
        self.assertEqual(result['recommendation']['id'], 'priority-first')
        groups = {g['id']: g for g in result['groups']}
        self.assertEqual([x['id'] for x in groups['up_next']['items']], ['priority-first', 'priority-second'])
        self.assertEqual([x['id'] for x in groups['done']['items']], ['tie-first', 'tie-second'])


if __name__ == '__main__':
    unittest.main()
