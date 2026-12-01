#!/usr/bin/env python3
"""Durable discovery conversations with labelled fixture replies; no real model calls."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from delivery.execution.port import ExecutionResult
from delivery.project_tasks import TaskStore
from delivery.task_discussions import CALL_LIMIT, DiscussionStore
from delivery.work import WorkError

FIELDS = {'title': 'Explain stopped servers', 'problem': 'The saved fixture records show a missing explanation.',
          'outcome': 'A user sees why a server stopped.', 'priority': 'normal'}
REPORT = {'reply': 'The recorded limitation suggests explaining stopped servers. Should we focus on the task view?',
          'suggestions': [{key: value for key, value in FIELDS.items() if key != 'priority'} |
                          {'evidence': 'Fixture recorded limitation: missing stop explanation.',
                           'assumptions': 'Assumes the task view is the most useful place.'}], 'draft': FIELDS}


class ReplyFixture:
    def __init__(self, report=None, status='completed', error=None):
        self.report = copy.deepcopy(REPORT if report is None else report)
        self.status = status
        self.error = error
        self.calls = []

    def execute(self, request):
        self.calls.append(request)
        return ExecutionResult(status=self.status, report=self.report, returncode=0, thread_id='fixture-thread',
                               stdout_path=request.output_dir / 'stdout.jsonl', stderr_path=request.output_dir / 'stderr.log',
                               report_path=request.output_dir / 'report.json', error=self.error)


class DiscussionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name).resolve() / 'product'
        self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target / 'README.md').write_text('Original fixture source\n')
        self.store = DiscussionStore(self.target)
        self.context = {'project': 'Fixture', 'recorded_limitations': ['Missing stop explanation']}
        self.executor = ReplyFixture()

    def reserve(self, value=None, message='What could we build next?', context=None):
        value = value or self.store.create()
        return self.store.reserve(value['id'], value['revision'], message, context or self.context)

    def completed(self):
        value = self.reserve()
        return self.store.perform(value['id'], self.executor)

    def test_reads_create_and_list_are_durable_and_never_invoke_model(self):
        self.assertEqual(self.store.list(), [])
        value = self.store.create()
        before = self.store._path(value['id']).read_bytes()
        self.assertEqual(DiscussionStore(self.target).get(value['id'])['messages'], [])
        self.assertEqual(self.store.list()[0]['id'], value['id'])
        self.assertEqual(self.store._path(value['id']).read_bytes(), before)
        self.assertEqual(self.executor.calls, [])
        self.assertEqual(list((self.target / '.git').glob('delivery-work/*/state.json')), [])

    def test_each_explicit_turn_is_read_only_and_uses_frozen_context(self):
        value = self.reserve()
        self.context['recorded_limitations'][0] = 'Changed after reservation'
        result = self.store.perform(value['id'], self.executor)
        self.assertEqual(result['status'], 'ready')
        self.assertEqual(result['revision'], 3)
        self.assertEqual(result['messages'][-1]['draft'], FIELDS)
        request = self.executor.calls[0]
        self.assertEqual(request.role, 'product_lead')
        self.assertEqual(request.timeout_seconds, 180)
        self.assertIn('Missing stop explanation', request.prompt)
        self.assertNotIn('Changed after reservation', request.prompt)
        self.assertIn('No tools, source-file reads', request.prompt)
        self.assertIn('.discussion-evidence', str(request.output_dir))
        self.assertEqual((self.target / 'README.md').read_text(), 'Original fixture source\n')
        self.assertEqual(TaskStore(self.target).list(), [])
        next_turn = self.reserve(result, 'Yes, explain that in the task view.')
        self.store.perform(next_turn['id'], self.executor)
        self.assertEqual(len(self.executor.calls), 2)
        self.assertIn(REPORT['reply'], self.executor.calls[-1].prompt)

    def test_stale_and_overlapping_sends_refused_and_interruption_never_replayed(self):
        value = self.store.create()
        current = self.reserve(value)
        with self.assertRaises(WorkError):
            self.store.reserve(value['id'], value['revision'], 'Stale', self.context)
        with self.assertRaises(WorkError):
            self.store.reserve(current['id'], current['revision'], 'Overlap', self.context)
        before = self.store._path(value['id']).read_bytes()
        restarted = DiscussionStore(self.target)
        self.assertEqual(restarted.get(value['id'])['status'], 'interrupted')
        self.assertEqual(restarted.get(value['id'], active=True)['status'], 'running')
        self.assertEqual(self.store._path(value['id']).read_bytes(), before)
        with self.assertRaises(WorkError):
            restarted.save_task(current['id'], current['revision'], FIELDS)
        self.assertEqual(self.executor.calls, [])

    def test_perform_is_exactly_once_even_after_completed_or_saved_started_turn(self):
        value = self.completed()
        with self.assertRaises(WorkError):
            self.store.perform(value['id'], self.executor)
        reserved = self.reserve()
        raw = self.store._load(reserved['id'])
        raw['turn']['started'] = True
        self.store._save(raw)
        with self.assertRaises(WorkError):
            self.store.perform(reserved['id'], self.executor)
        self.assertEqual(len(self.executor.calls), 1)

    def test_failed_adapter_preserves_message_and_hides_raw_error(self):
        value = self.reserve()
        result = self.store.perform(value['id'], ReplyFixture(status='failed', error='SECRET credential /private/path'))
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['calls_used'], 1)
        self.assertEqual(len(result['messages']), 1)
        self.assertNotIn('SECRET', json.dumps(result))
        self.assertNotIn('/private/path', json.dumps(result))
        followup = self.reserve(result, 'Please help me narrow this down.')
        self.assertEqual(followup['calls_used'], 2)
        self.store.perform(followup['id'], self.executor)

    def test_invalid_proposals_never_become_assistant_messages(self):
        cases = [dict(REPORT, unexpected='unsafe'), dict(REPORT, reply='x' * 6001),
                 dict(REPORT, reply='\0'), dict(REPORT, draft=dict(FIELDS, title=' ')),
                 dict(REPORT, suggestions=REPORT['suggestions'] * 4),
                 dict(REPORT, suggestions=[dict(REPORT['suggestions'][0], evidence=' ')])]
        for report in cases:
            with self.subTest(report=repr(report)[:100]):
                value = self.reserve()
                result = self.store.perform(value['id'], ReplyFixture(report))
                self.assertEqual(result['status'], 'failed')
                self.assertEqual(len(result['messages']), 1)
                self.assertIsNone(result['task_id'])

    def test_explicit_save_is_idempotent_and_never_starts_planning(self):
        value = self.completed()
        task = self.store.save_task(value['id'], value['revision'], FIELDS)
        repeated = self.store.save_task(value['id'], value['revision'], dict(FIELDS, title='Different retry'))
        self.assertEqual(task['id'], repeated['id'])
        self.assertEqual(repeated['fields'], FIELDS)
        self.assertEqual(len(TaskStore(self.target).list()), 1)
        self.assertIsNone(task['canonical_run_id'])
        self.assertEqual(len(self.executor.calls), 1)
        self.assertEqual(self.store.get(value['id'])['status'], 'saved')

    def test_post_task_write_crash_retry_recovers_same_task(self):
        value = self.completed()
        with mock.patch.object(self.store, '_save', side_effect=OSError('Synthetic crash after task write')):
            with self.assertRaises(OSError):
                self.store.save_task(value['id'], value['revision'], FIELDS)
        self.assertEqual(len(TaskStore(self.target).list()), 1)
        result = DiscussionStore(self.target).save_task(value['id'], value['revision'], FIELDS)
        self.assertEqual(len(TaskStore(self.target).list()), 1)
        self.assertEqual(result['source_discussion'], value['id'])

    def test_call_budget_and_input_bounds_are_checked_before_dispatch(self):
        value = self.store.create()
        for message, context in [('', self.context), ('x' * 4001, self.context), ('hello', {'large': 'x' * 40_001})]:
            with self.assertRaises(WorkError):
                self.store.reserve(value['id'], value['revision'], message, context)
        for _ in range(CALL_LIMIT):
            value = self.reserve(value)
            value = self.store.perform(value['id'], self.executor)
        self.assertEqual(len(value['messages']), 24)
        self.assertEqual(len(self.executor.calls), CALL_LIMIT)
        with self.assertRaises(WorkError):
            self.reserve(value)

    def test_cross_project_and_symlink_metadata_are_refused(self):
        value = self.store.create()
        other = self.target.parent / 'other'
        other.mkdir()
        subprocess.run(['git', 'init', '-q', str(other)], check=True)
        second = DiscussionStore(other)
        second._root(True)
        second._path(value['id']).write_bytes(self.store._path(value['id']).read_bytes())
        with self.assertRaises(WorkError):
            second.get(value['id'])
        path = self.store._path(value['id'])
        original = path.with_suffix('.original')
        path.rename(original)
        path.symlink_to(original)
        with self.assertRaises((WorkError, OSError)):
            self.store.get(value['id'])

    def test_unicode_history_is_saved_but_execution_prompt_is_bounded(self):
        executor = ReplyFixture(dict(REPORT, reply='é' * 6000))
        value = self.store.create()
        for _ in range(8):
            value = self.reserve(value, '😀' * 4000)
            value = self.store.perform(value['id'], executor)
        self.assertEqual(len(value['messages']), 16)
        self.assertEqual(len(value['messages'][0]['content']), 4000)
        self.assertIn('Earlier messages omitted', executor.calls[-1].prompt)
        self.assertLess(len(executor.calls[-1].prompt.encode()), 107_000)

    def test_unsafe_turn_path_and_oversized_serialized_reply_are_refused(self):
        value = self.reserve()
        raw = self.store._load(value['id'])
        raw['turn']['id'] = '../../outside'
        self.store._save(raw)
        with self.assertRaises(WorkError):
            self.store.perform(value['id'], self.executor)
        report = dict(REPORT, reply='😀' * 6000)
        other = self.reserve()
        result = self.store.perform(other['id'], ReplyFixture(report))
        self.assertEqual(result['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
