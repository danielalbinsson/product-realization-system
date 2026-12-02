#!/usr/bin/env python3
"""HTTP/CLI dependency authority contracts; installer and role replies are fixtures.

No registry is contacted. These tests establish dispatch/gate behavior, not npm
archive, transaction or real-package correctness covered by separate checks.
"""
from __future__ import annotations

import copy
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import http.client
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]

from delivery import cli
from delivery.dashboard import DashboardServer, MAX_BODY
from delivery.dependency_updates import DependencyUpdates, requests_valid
from delivery.work import Coordinator, WorkError, digest, source_fingerprint
from test_work_coordinator import FixtureExecutor, LEAD


REQUESTS = [{'name': 'uplot', 'version': '1.6.32', 'kind': 'runtime',
             'reason': 'Render the requested local chart.'}]


class DependencyDashboardTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.target = self.base / 'project'
        self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target / 'README.md').write_text('HTTP/CLI dependency fixture\n')
        (self.target / 'package.json').write_text('{"dependencies":{}}\n')
        metadata = self.target / '.git/delivery-starter'
        metadata.mkdir()
        (metadata / 'manifest.json').write_text('{"starter_id":"react-ts-v1"}\n')
        self.executor = FixtureExecutor(self.target)
        self.executor.overrides['product_lead'] = dict(LEAD, dependency_changes=copy.deepcopy(REQUESTS))
        self.work = Coordinator(self.target, 'dependency-fixture', self.executor)
        self.work.create('Display the declared chart', [[sys.executable, '-c', 'pass']])
        self.operations = []
        self.prepare_entered = threading.Event()
        self.prepare_release = threading.Event()
        self.prepare_release.set()
        outer = self

        class FixtureService(DependencyUpdates):
            """Keep the real bounded status reader; replace effects with local fixtures."""
            def prepare(self, requests):
                requests = requests_valid(requests)
                if requests != REQUESTS:
                    raise WorkError('Fixture scope declares a different dependency request.')
                outer.operations.append('prepare')
                outer.prepare_entered.set()
                if not outer.prepare_release.wait(5):
                    raise WorkError('Fixture preparation deadline reached.')
                state = self.work.load()
                binding = {'requests': requests, 'declared_requests': copy.deepcopy(REQUESTS),
                           'target': str(self.target), 'run_id': self.work.run_id,
                           'source_before': source_fingerprint(self.target),
                           'scope_hash': self.work.scope_digest(state),
                           'definition_digest': state['definition_digest'],
                           'proposal_digest': digest(state['proposal'])}
                value = {'status': 'review', 'binding': binding, 'review_hash': digest(binding),
                         'approval': None, 'created_at': '2026-12-02T00:00:00+00:00', 'error': None}
                self._save(self.path, value)
                return self.status()

            def approve_apply(self, review_hash, actor):
                self._review(review_hash)
                old = self._record(self.receipt_path)
                if old and old['review_hash'] == review_hash:
                    return copy.deepcopy(old)
                state = self.work.load()
                before = source_fingerprint(self.target)
                outer.operations.append('install')
                (self.target / 'package.json').write_text('{"dependencies":{"uplot":"1.6.32"}}\n')
                receipt = {'status': 'applied', 'review_hash': review_hash, 'actor': actor,
                           'target': str(self.target), 'run_id': self.work.run_id,
                           'source_before': before, 'source_after': source_fingerprint(self.target),
                           'definition_digest': state['definition_digest'],
                           'proposal_digest': digest(state['proposal']),
                           'scope_hash': state['approval']['scope_hash'],
                           'requests': copy.deepcopy(REQUESTS)}
                self._save(self.receipt_path, receipt)
                return copy.deepcopy(receipt)

            def read_receipt(self, review_hash, **kwargs):
                receipt = self._record(self.receipt_path)
                if not receipt or receipt.get('review_hash') != review_hash:
                    raise WorkError('No matching fixture receipt.')
                return copy.deepcopy(receipt)

            def recover(self, review_hash, actor):
                self._review(review_hash)
                outer.operations.append('recover')
                value = {'status': 'rolled_back', 'review_hash': review_hash, 'actor': actor}
                self._save(self.intent_path, value)
                return value

        self.service_class = FixtureService
        for target in ('delivery.dependency_updates.DependencyUpdates', 'delivery.dashboard.DependencyUpdates'):
            patch = mock.patch(target, FixtureService)
            patch.start()
            self.addCleanup(patch.stop)
        self.no_helper = mock.patch.object(DependencyUpdates, '_helper', side_effect=AssertionError('Registry worker is forbidden in HTTP/CLI fixtures'))
        self.no_helper.start()
        self.addCleanup(self.no_helper.stop)
        self.factory = mock.Mock(side_effect=AssertionError('Dependency actions must not construct an executor'))
        self.server = DashboardServer({'Fixture': self.target}, port=0, executor_factory=self.factory)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        self.addCleanup(self.prepare_release.set)

    def close_server(self):
        self.server.shutdown()
        self.thread.join(timeout=3)
        self.server.server_close()

    def request(self, path=None, body=None, *, token=True, origin=True, headers=None):
        path = path or '/api/projects/project-1/runs/dependency-fixture'
        head = {'X-Delivery-Token': self.server.token} if token else {}
        data = None
        if body is not None:
            head['Content-Type'] = 'application/json'
            if origin:
                head['Origin'] = self.server.origin
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
        head.update(headers or {})
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)
        try:
            connection.request('POST' if data is not None else 'GET', path, body=data, headers=head)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def action(self, body, **kwargs):
        return self.request('/api/projects/project-1/runs/dependency-fixture/actions', body, **kwargs)

    def wait_job(self):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            code, result = self.request('/api/job')
            self.assertEqual(code, 200)
            if result['job'] and result['job']['status'] != 'running':
                return result['job']
            time.sleep(.01)
        self.fail('Fixture dependency job did not finish within five seconds.')

    def detail(self):
        code, result = self.request()
        self.assertEqual(code, 200, result)
        return result['run']

    def approve_scope(self):
        state = self.work.load()
        result = self.work.approve(self.work.scope_digest(state), 'fixture scope actor')
        self.assertEqual(result['status'], 'awaiting_dependencies')
        return result

    def prepare(self):
        code, result = self.action({'action': 'dependencies-prepare', 'requests': copy.deepcopy(REQUESTS)})
        self.assertEqual(code, 202, result)
        self.assertEqual(self.wait_job()['status'], 'completed')
        return self.detail()['dependency_update']['state']['review_hash']

    def assert_no_model(self):
        self.factory.assert_not_called()
        self.assertEqual(self.executor.calls, ['product_lead'])

    def disk(self):
        return {str(p.relative_to(self.target)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.target.rglob('*') if p.is_file() and not p.is_symlink()}

    def invoke_cli(self, action, *options):
        output, error = io.StringIO(), io.StringIO()
        with mock.patch('delivery.cli.make_executor', side_effect=AssertionError('No AI connection allowed')) as factory, \
             mock.patch('delivery.execution.settings.load_settings', side_effect=AssertionError('Dependency CLI must not load AI settings')) as settings, \
             redirect_stdout(output), redirect_stderr(error):
            code = cli.main(['work', action, '--target', str(self.target), '--id', self.work.run_id,
                             '--execution-config', str(self.base / 'nonexistent-ai-config.json'), *options])
        factory.assert_not_called()
        settings.assert_not_called()
        return code, output.getvalue(), error.getvalue()

    def test_reads_have_no_network_executor_or_disk_mutation(self):
        before = self.disk()
        with mock.patch('urllib.request.urlopen', side_effect=AssertionError('GET must not contact a registry')) as network:
            for path in ('/api/projects', '/api/projects/project-1/runs',
                         '/api/projects/project-1/tasks', '/api/projects/project-1/runs/dependency-fixture', '/api/job'):
                self.assertEqual(self.request(path)[0], 200)
            network.assert_not_called()
        self.assertEqual(self.disk(), before)
        self.assertEqual(self.operations, [])
        self.assert_no_model()

    def test_exact_http_payload_and_local_capability_guards(self):
        valid = {'action': 'dependencies-prepare', 'requests': copy.deepcopy(REQUESTS)}
        self.assertEqual(self.action(valid, token=False)[0], 401)
        self.assertEqual(self.action(valid, origin=False)[0], 403)
        self.assertEqual(self.action(valid, headers={'Origin': 'http://evil.example'})[0], 403)
        self.assertEqual(self.action(valid, headers={'Host': 'evil.example'})[0], 403)
        bodies = [dict(valid, argv=['npm', 'install']), {'action': 'dependencies-prepare'},
                  {'action': 'dependencies-prepare', 'requests': []},
                  {'action': 'dependencies-prepare', 'requests': REQUESTS * 5}]
        for name in ('dependencies-install', 'dependencies-recover', 'dependencies-record'):
            body = {'action': name, 'review_hash': 'a' * 64}
            if name != 'dependencies-record':
                body['actor'] = 'fixture actor'
            bodies.extend([dict(body, command=['unsafe']), dict(body, review_hash='../../receipt'),
                           dict(body, review_hash=12)])
            if name != 'dependencies-record':
                bodies.extend([{k: v for k, v in body.items() if k != 'actor'},
                               dict(body, actor=' '), dict(body, actor=12), dict(body, actor='x' * 201)])
        for body in bodies:
            self.assertEqual(self.action(body)[0], 409, body)
        self.assertEqual(self.action(b'not-json')[0], 409)
        self.assertEqual(self.action(b'x' * (MAX_BODY + 1))[0], 409)
        self.assertEqual(self.request('/api/projects/not-registered/runs/dependency-fixture/actions', valid)[0], 409)
        self.assertEqual(self.operations, [])
        self.assert_no_model()

    def test_scope_and_exact_install_gate_preserve_budget_and_require_resume(self):
        review_hash = self.prepare()
        view = self.detail()['dependency_update']
        self.assertTrue(view['can_prepare'])
        self.assertFalse(view['scope_approved'])
        self.assertFalse(view['can_install'])
        body = {'action': 'dependencies-install', 'review_hash': review_hash, 'actor': 'fixture installer'}
        self.assertEqual(self.action(body)[0], 202)
        self.assertEqual(self.wait_job()['status'], 'failed')
        self.assertNotIn('install', self.operations)
        approved = self.approve_scope()
        detail = self.detail()
        self.assertTrue(detail['dependency_update']['can_install'])
        self.assertEqual(detail['presentation']['guidance']['target'], 'dependencies')
        self.assertEqual(detail['presentation']['section'], 'needs_decision')
        before = {key: copy.deepcopy(approved[key]) for key in ('definition', 'definition_digest', 'proposal', 'approval', 'attempts', 'fix_rounds')}
        self.assertEqual(self.action(dict(body, review_hash='b' * 64))[0], 202)
        self.assertEqual(self.wait_job()['status'], 'failed')
        self.assertNotIn('install', self.operations)
        self.assertEqual(self.action(body)[0], 202)
        self.assertEqual(self.wait_job()['status'], 'completed')
        state = self.work.load()
        self.assertEqual(state['status'], 'ready')
        self.assertEqual(state['expected_fingerprint'], source_fingerprint(self.target))
        self.assertEqual(before, {key: state[key] for key in before})
        view = self.detail()['dependency_update']
        self.assertTrue(view['recorded'])
        self.assertTrue(view['can_resume'])
        self.assertFalse(view['can_install'])
        self.assertEqual(self.action(body)[0], 202)
        self.assertEqual(self.wait_job()['status'], 'completed')
        self.assertEqual(self.operations.count('install'), 1)
        self.assert_no_model()

    def test_unrecorded_receipt_flags_and_explicit_recovery(self):
        self.approve_scope()
        review_hash = self.prepare()
        service = self.service_class(self.work)
        service._save(service.intent_path, {'status': 'uncertain', 'review_hash': review_hash})
        view = self.detail()['dependency_update']
        self.assertTrue(view['can_recover'])
        self.assertFalse(view['can_prepare'])
        self.assertFalse(view['can_install'])
        self.assertEqual(self.action({'action': 'dependencies-recover', 'review_hash': review_hash, 'actor': 'fixture recovery actor'})[0], 202)
        self.assertEqual(self.wait_job()['status'], 'completed')
        self.assertEqual(self.operations, ['prepare', 'recover'])
        service.approve_apply(review_hash, 'fixture prior install actor')
        view = self.detail()['dependency_update']
        self.assertTrue(view['can_record'])
        self.assertFalse(view['can_install'])
        self.assertEqual(self.action({'action': 'dependencies-record', 'review_hash': review_hash})[0], 202)
        self.assertEqual(self.wait_job()['status'], 'completed')
        self.assertTrue(self.detail()['dependency_update']['recorded'])
        self.assertEqual(self.operations.count('install'), 1)
        self.assert_no_model()

    def test_busy_and_preview_conflicts_do_not_dispatch_dependency_work(self):
        body = {'action': 'dependencies-prepare', 'requests': copy.deepcopy(REQUESTS)}
        with mock.patch.object(self.server.dashboard, '_preview_busy', return_value=True):
            self.assertEqual(self.action(body)[0], 409)
        self.assertEqual(self.operations, [])
        self.prepare_release.clear()
        try:
            self.assertEqual(self.action(body)[0], 202)
            self.assertTrue(self.prepare_entered.wait(2))
            self.assertEqual(self.action(body)[0], 409)
            self.assertEqual(self.request('/api/job')[1]['job']['status'], 'running')
        finally:
            self.prepare_release.set()
        self.assertEqual(self.wait_job()['status'], 'completed')
        self.assertEqual(self.operations, ['prepare'])
        self.assert_no_model()

    def test_malformed_declared_requests_fail_without_install_or_role_dispatch(self):
        before = source_fingerprint(self.target)
        for value in (None, {}, {'name': 'uplot'}, dict(REQUESTS[0], version='latest'),
                      dict(REQUESTS[0], name='https://evil.example/package')):
            self.assertEqual(self.action({'action': 'dependencies-prepare', 'requests': [value]})[0], 202)
            self.assertEqual(self.wait_job()['status'], 'failed')
        self.assertEqual(self.operations, [])
        self.assertEqual(source_fingerprint(self.target), before)
        self.assert_no_model()

    def test_cli_status_prepare_and_install_bypass_ai_settings(self):
        before = self.disk()
        code, output, error = self.invoke_cli('dependencies-status')
        self.assertEqual(code, 0, error)
        self.assertFalse(json.loads(output)['recorded'])
        self.assertEqual(self.disk(), before)
        requests_path = self.base / 'requests.json'
        requests_path.write_text(json.dumps(REQUESTS))
        code, output, error = self.invoke_cli('dependencies-prepare', '--requests-file', str(requests_path))
        self.assertEqual(code, 0, error)
        review_hash = json.loads(output)['update']['review_hash']
        code, _, error = self.invoke_cli('dependencies-install', '--review-hash', review_hash, '--actor', 'fixture CLI installer')
        self.assertEqual(code, 3, error)
        self.assertNotIn('install', self.operations)
        self.approve_scope()
        code, output, error = self.invoke_cli('dependencies-install', '--review-hash', review_hash, '--actor', 'fixture CLI installer')
        self.assertEqual(code, 0, error)
        self.assertTrue(json.loads(output)['recorded'])
        self.assertEqual(self.operations.count('install'), 1)
        self.assert_no_model()

    def test_cli_record_recover_and_malformed_inputs_preserve_authority(self):
        self.approve_scope()
        review_hash = self.prepare()
        service = self.service_class(self.work)
        service._save(service.intent_path, {'status': 'uncertain', 'review_hash': review_hash})
        code, _, error = self.invoke_cli('dependencies-recover', '--review-hash', review_hash, '--actor', 'fixture CLI recovery')
        self.assertEqual(code, 0, error)
        for value in ('../../receipt', 'B' * 64):
            code, _, error = self.invoke_cli('dependencies-record', '--review-hash', value)
            self.assertEqual(code, 3, error)
        malformed = self.base / 'malformed.json'
        malformed.write_text('{bad JSON')
        code, _, error = self.invoke_cli('dependencies-prepare', '--requests-file', str(malformed))
        self.assertEqual(code, 3, error)
        service.approve_apply(review_hash, 'fixture prior install actor')
        code, output, error = self.invoke_cli('dependencies-record', '--review-hash', review_hash)
        self.assertEqual(code, 0, error)
        self.assertTrue(json.loads(output)['recorded'])
        self.assertEqual(self.operations.count('install'), 1)
        self.assert_no_model()


if __name__ == '__main__':
    unittest.main()
