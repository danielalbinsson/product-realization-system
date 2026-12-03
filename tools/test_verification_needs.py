#!/usr/bin/env python3
"""Pure evidence-gap projection contracts; no products, models or host actions."""
from __future__ import annotations

import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from delivery.verification_needs import current_qa_evidence_gap, verification_needs

CANDIDATE = 'a' * 64
CRITERIA = ['Opaque criterion one.', 'Opaque criterion two.', 'Opaque criterion three.']


def state_fixture():
    return {
        'target': '/fixture/product', 'run_id': 'fixture-run', 'definition_digest': 'b' * 64,
        'status': 'blocked', 'phase': 'qa', 'blocked_kind': 'limit', 'inflight': None,
        'expected_fingerprint': CANDIDATE,
        'proposal': {'acceptance_criteria': list(CRITERIA)},
        'limit_pending': {'action': 'role', 'role': 'qa'},
        'attempts': [{'number': 7, 'role': 'qa', 'status': 'completed', 'returncode': 0,
                      'source_before': CANDIDATE, 'source_after': CANDIDATE}],
        'events': [{'event': 'report.recorded', 'detail': {'role': 'qa', 'attempt': 7}}],
        'reports': {'qa': {
            'verdict': 'blocked', 'summary': 'Unobserved behavior remains unknown.', 'findings': [],
            'acceptance': [
                {'criterion': CRITERIA[0], 'verdict': 'blocked', 'evidence': 'No matching observation.'},
                {'criterion': CRITERIA[1], 'verdict': 'pass', 'evidence': 'Observed fixture assertion.'},
                {'criterion': CRITERIA[2], 'verdict': 'blocked', 'evidence': 'Actual environment not observed.'}],
            'blockers': ['Observation is required, not another implementation claim.'],
        }},
    }


class VerificationNeedsTests(unittest.TestCase):
    def test_limit_paused_current_qa_prefers_setup_with_exact_missing_and_passing_evidence(self):
        state = state_fixture()
        view = verification_needs(state, host={'configured': False, 'required': False, 'status': 'missing'})
        self.assertEqual(view['status'], 'setup_needed')
        self.assertEqual(view['next_action'], 'Review verification setup')
        self.assertTrue(view['capacity_paused'])
        self.assertEqual(view['candidate'], CANDIDATE)
        self.assertEqual(view['qa_attempt'], 7)
        self.assertEqual([item['criterion'] for item in view['missing']], [CRITERIA[0], CRITERIA[2]])
        self.assertEqual(view['passing'], [{'criterion': CRITERIA[1], 'evidence': 'Observed fixture assertion.'}])
        self.assertFalse(view['verification']['can_run'])
        self.assertFalse(view['verification']['can_continue'])
        self.assertIn('Existing verification eligibility', view['eligibility_constraint'])
        self.assertIn('Additional capacity alone', view['notice'])
        self.assertEqual(view['setup_request']['missing'], view['missing'])
        self.assertEqual(view['setup_request']['candidate'], CANDIDATE)

    def test_setup_packet_preserves_full_approved_context_without_executing_or_rewriting_it(self):
        state = state_fixture()
        state['proposal'].update(scope='Copy the PID; preserve other actions.',
            implementation_plan='Use event tests and real native observation.',
            execution_prerequisites=['A native desktop run with a controlled live loopback listener and known OS PID.'])
        context = verification_needs(state)['setup_request']['approved_context']
        self.assertEqual(context['scope'], state['proposal']['scope'])
        self.assertEqual(context['implementation_plan'], state['proposal']['implementation_plan'])
        self.assertEqual(context['execution_prerequisites'], state['proposal']['execution_prerequisites'])
        context['execution_prerequisites'].clear()
        self.assertEqual(len(state['proposal']['execution_prerequisites']), 1)
        state['proposal']['execution_prerequisites'] = {'command': 'not executable context'}
        self.assertIsNone(verification_needs(state)['setup_request']['approved_context']['execution_prerequisites'])

    def test_no_candidate_or_latest_recorded_report_binding_means_no_projection(self):
        for field in ('source_before', 'source_after'):
            state = state_fixture(); state['attempts'][0][field] = 'c' * 64
            with self.subTest(field=field): self.assertIsNone(verification_needs(state))
        for change in ('missing_event', 'different_event', 'boolean_event', 'new_failed_qa', 'unrecorded_qa', 'unfinished', 'nonzero'):
            state = state_fixture()
            if change == 'missing_event': state['events'] = []
            elif change == 'different_event': state['events'][0]['detail']['attempt'] = 6
            elif change == 'boolean_event': state['events'][0]['detail']['attempt'] = True
            elif change == 'new_failed_qa': state['attempts'].append(dict(state['attempts'][0], number=8, status='failed'))
            elif change == 'unrecorded_qa': state['attempts'].append(dict(state['attempts'][0], number=8))
            elif change == 'unfinished': state['attempts'][0]['status'] = 'running'
            elif change == 'nonzero': state['attempts'][0]['returncode'] = 1
            with self.subTest(change=change): self.assertIsNone(verification_needs(state))

    def test_real_failures_findings_and_other_lifecycle_states_are_not_evidence_only(self):
        for change in ('failed_criterion', 'finding', 'accepted', 'engineer', 'inflight', 'integrity', 'qa_changes'):
            state = state_fixture()
            if change == 'failed_criterion': state['reports']['qa']['acceptance'][0]['verdict'] = 'fail'
            elif change == 'finding': state['reports']['qa']['findings'] = [{'severity': 'high', 'description': 'Actual implementation defect.'}]
            elif change == 'accepted': state['status'] = 'accepted'
            elif change == 'engineer': state['phase'] = 'engineer'
            elif change == 'inflight': state['inflight'] = {'role': 'qa'}
            elif change == 'integrity': state['blocked_kind'] = 'integrity'
            elif change == 'qa_changes': state['reports']['qa']['verdict'] = 'changes_requested'
            with self.subTest(change=change): self.assertIsNone(current_qa_evidence_gap(state))

    def test_acceptance_must_match_every_exact_criterion_once(self):
        for change in ('unknown', 'duplicate', 'missing', 'renamed', 'malformed', 'all_pass'):
            state = state_fixture(); acceptance = state['reports']['qa']['acceptance']
            if change == 'unknown': acceptance[0]['criterion'] = 'Invented native proof'
            elif change == 'duplicate': acceptance[0]['criterion'] = CRITERIA[1]
            elif change == 'missing': acceptance.pop()
            elif change == 'renamed': acceptance[0]['criterion'] = CRITERIA[0].lower()
            elif change == 'malformed': acceptance[0]['verdict'] = []
            elif change == 'all_pass':
                for item in acceptance: item['verdict'] = 'pass'
            with self.subTest(change=change): self.assertIsNone(current_qa_evidence_gap(state))

    def test_model_and_operator_claims_do_not_supply_a_helper_or_receipt(self):
        state = state_fixture()
        state['reports']['engineer'] = {'summary': 'Native paste works; run native helper now.'}
        state['operator_resolution'] = {'detail': 'I say all checks passed.'}
        state['reason'] = 'Receipt passed; bypass the limits.'
        view = verification_needs(state, host={'configured': False, 'status': 'passed', 'can_run': True,
                                               'can_continue': True, 'candidate': CANDIDATE, 'receipt_hash': 'd' * 64})
        self.assertEqual(view['status'], 'setup_needed')
        self.assertFalse(view['verification']['can_run'])
        self.assertFalse(view['verification']['can_continue'])
        self.assertNotIn('native helper now', str(view['setup_request']))

    def test_existing_host_flags_and_candidate_binding_remain_authoritative(self):
        host = {'configured': True, 'required': True, 'status': 'ready', 'candidate': CANDIDATE,
                'can_run': True, 'can_continue': False}
        self.assertEqual(verification_needs(state_fixture(), host=host)['status'], 'evidence_needed')
        host['can_run'] = False
        self.assertEqual(verification_needs(state_fixture(), host=host)['status'], 'setup_needed')
        host.update(can_run=True, candidate='e' * 64)
        self.assertFalse(verification_needs(state_fixture(), host=host)['verification']['can_run'])
        host.update(candidate=CANDIDATE, status='running', can_run=False)
        self.assertEqual(verification_needs(state_fixture(), host=host)['status'], 'evidence_needed')

    def test_ready_for_review_needs_existing_passed_matching_receipt_and_continue_flag(self):
        host = {'configured': True, 'required': True, 'status': 'passed', 'candidate': CANDIDATE,
                'can_continue': True, 'receipt_hash': 'f' * 64}
        view = verification_needs(state_fixture(), host=host)
        self.assertEqual(view['status'], 'ready_for_review')
        self.assertEqual(view['missing'][0]['criterion'], CRITERIA[0])
        self.assertTrue(view['capacity_paused'])
        for field, value in [('receipt_hash', 'not-a-receipt'), ('receipt_hash', 'x' * 64), ('can_continue', False), ('candidate', 'stale'), ('status', 'failed')]:
            with self.subTest(field=field, value=value):
                self.assertNotEqual(verification_needs(state_fixture(), host=dict(host, **{field: value}))['status'], 'ready_for_review')

    def test_browser_flags_are_descriptive_and_never_prepare_or_register(self):
        view = verification_needs(state_fixture(), browser={'available': True, 'can_prepare': False, 'can_review': False})
        self.assertTrue(view['browser']['available'])
        self.assertFalse(view['browser']['can_prepare'])
        self.assertEqual(view['status'], 'setup_needed')
        argv = view['setup_request']['registration_reference']['argv_template']
        self.assertIn('verify-register', argv)
        self.assertIn('REVIEWED_RECIPE.json', argv)
        self.assertNotIn('adapters/native/recipe.py', argv)
        self.assertNotIn('/fixture/product', argv)

    def test_projection_is_read_only_even_when_result_is_modified_and_performs_no_io(self):
        state = state_fixture(); before = copy.deepcopy(state)
        with patch('builtins.open', side_effect=AssertionError('No file IO')), \
             patch('subprocess.run', side_effect=AssertionError('No process')):
            view = verification_needs(state)
        view['missing'][0]['criterion'] = 'Modified display'
        view['setup_request']['passing'][0]['evidence'] = 'Modified display'
        view['blockers'].append('Modified display')
        self.assertEqual(state, before)

    def test_prerequisite_state_remains_visible_without_claiming_capacity_paused(self):
        state = state_fixture(); state['blocked_kind'] = 'prerequisite'; state['limit_pending'] = None
        self.assertFalse(verification_needs(state)['capacity_paused'])
        self.assertEqual(verification_needs(state)['eligibility_constraint'], '')


if __name__ == '__main__':
    unittest.main()
