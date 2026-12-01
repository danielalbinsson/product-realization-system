"""Claude contract tests use a local executable fixture, never a live model."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from adapters.claude import executor as implementation
from adapters.claude.executor import ClaudeExecutor
from adapters.codex.executor import CodexExecutor
from delivery.execution.port import ExecutionRequest
from delivery.execution.settings import ExecutionSettings
from delivery.work import ENGINEER_SCHEMA, source_fingerprint

READ_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['summary'],
               'properties': {'summary': {'type': 'string'}}}
FIXTURE = '''import json,os,pathlib,subprocess,sys,time,signal
if sys.argv[1:]==['auth','status','--json']:
 print(json.dumps({'loggedIn':True,'authMethod':'claude.ai','apiProvider':'firstParty','subscriptionType':'pro'}));raise SystemExit(0)
response_path=pathlib.Path(RESPONSE_PATH)
capture_path=pathlib.Path(CAPTURE_PATH)
value=json.loads(response_path.read_text())
scenario=value.pop('_fixture',None)
prompt=sys.stdin.read()
capture_path.write_text(json.dumps({'argv':sys.argv[1:],'cwd':os.getcwd(),'prompt':prompt,'env':dict(os.environ)}))
if scenario=='change-source':pathlib.Path(TARGET_PATH,'app.py').write_text('Concurrent user edit\\n')
if scenario=='timeout':
 code="import pathlib,signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);pathlib.Path("+repr(str(response_path.parent/'child-ready'))+").write_text('ready');time.sleep(1.0);pathlib.Path("+repr(str(response_path.parent/'child-survived'))+").write_text('bad')"
 subprocess.Popen([sys.executable,'-c',code])
 while not (response_path.parent/'child-ready').exists():time.sleep(.005)
 time.sleep(20)
if scenario=='bad-exit':sys.stderr.write('PRIVATE-ERROR-SENTINEL');raise SystemExit(4)
print(json.dumps(value))
'''


class ClaudeContractTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.target = self.root / 'product with spaces;literal'
        self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target / 'app.py').write_text('Original source\n')
        (self.target / 'README.md').write_text('Original readme\n')
        (self.target / '.gitignore').write_text('.local/\n__pycache__/\n')
        self.response = self.root / 'response.json'
        self.capture = self.root / 'capture.json'
        self.binary = self.root / 'fixture-claude'
        stub = FIXTURE.replace('RESPONSE_PATH', repr(str(self.response))).replace('CAPTURE_PATH', repr(str(self.capture))).replace('TARGET_PATH', repr(str(self.target)))
        # A shell/Python polyglot avoids spaces in a virtualenv shebang.
        self.binary.write_text('#!/bin/sh\n\'\'\'exec\' ' + shlex.quote(sys.executable) + ' "$0" "$@"\n\' \'\'\'\n' + stub)
        self.binary.chmod(0o755)
        self.number = 0
        self.platform = mock.patch.object(implementation, '_PLATFORM', 'linux')
        self.platform.start(); self.addCleanup(self.platform.stop)
        self.managed = mock.patch.object(implementation, '_MANAGED_POLICIES', ())
        self.managed.start(); self.addCleanup(self.managed.stop)
        self.executor = ClaudeExecutor(binary=str(self.binary))

    def envelope(self, report=None, edits=None, **extra):
        return {'type': 'result', 'subtype': 'success', 'is_error': False,
                'session_id': 'fixture-session', 'structured_output': {'report': report or {'summary': 'Fixture report'},
                                                                    'edits': edits or []}, **extra}

    def request(self, role='product_lead', schema=READ_SCHEMA, timeout=5):
        self.number += 1
        return ExecutionRequest(role=role, prompt='Act only on the supplied fixture.', target=self.target,
                                output_schema=schema, output_dir=self.root / f'evidence-{self.number}', timeout_seconds=timeout)

    def run_response(self, value=None, role='product_lead', schema=READ_SCHEMA, timeout=5):
        self.response.write_text(json.dumps(value if value is not None else self.envelope()))
        request = self.request(role, schema, timeout)
        return self.executor.execute(request), request

    @staticmethod
    def engineer(edits, status='implemented'):
        return {'status': status, 'summary': 'Fixture text changes',
                'changed_files': [edit['path'] for edit in edits], 'blockers': []}

    def test_runtime_rejects_managed_account_unknown_and_allows_only_personal(self):
        environment = implementation._environment(ExecutionSettings(provider='claude-login'))
        for subscription in ['team', 'enterprise', None, 'future-plan', 'pro', 'max']:
            with self.subTest(subscription=subscription):
                auth = subprocess.CompletedProcess([], 0, json.dumps({'loggedIn': True,
                    'authMethod': 'claude.ai', 'apiProvider': 'firstParty',
                    'subscriptionType': subscription}).encode(), b'')
                with mock.patch.object(implementation.subprocess, 'run', return_value=auth):
                    if subscription in ('pro', 'max'):
                        implementation._runtime_boundary('fixture', self.executor.settings, environment)
                    else:
                        with self.assertRaisesRegex(ValueError, 'personal Pro/Max'):
                            implementation._runtime_boundary('fixture', self.executor.settings, environment)

    def test_managed_dropin_and_broken_symlink_are_refused(self):
        policy = self.root / 'management'; policy.mkdir()
        for name in ['managed-settings.d', 'managed-settings.json', 'managed-mcp.json', 'CLAUDE.md']:
            path = policy / name
            path.symlink_to(policy / 'missing')
            with mock.patch.object(implementation, '_MANAGED_POLICIES', (policy,)):
                with self.assertRaisesRegex(ValueError, 'Managed Claude policy'):
                    implementation._runtime_boundary('fixture', self.executor.settings, {})
            path.unlink()

    def test_macos_effective_mdm_domain_must_be_absent(self):
        openrouter = ExecutionSettings(provider='claude-openrouter', model='test/model')
        with mock.patch.object(implementation, '_PLATFORM', 'darwin'):
            for code, stderr, allowed in [(0, b'', False), (1, b'other error', False),
                                          (1, b'Domain com.anthropic.claudecode does not exist', True)]:
                with mock.patch.object(implementation.subprocess, 'run', return_value=
                        subprocess.CompletedProcess([], code, b'PRIVATE-POLICY', stderr)):
                    if allowed:
                        implementation._runtime_boundary('fixture', openrouter, {})
                    else:
                        with self.assertRaisesRegex(ValueError, 'macOS management'):
                            implementation._runtime_boundary('fixture', openrouter, {})

    def test_read_only_request_is_isolated_and_never_uses_tools(self):
        before = source_fingerprint(self.target)
        result, request = self.run_response()
        self.assertEqual(result.status, 'completed', result.error)
        self.assertEqual(result.report, {'summary': 'Fixture report'})
        self.assertEqual(source_fingerprint(self.target), before)
        capture = json.loads(self.capture.read_text()); argv = capture['argv']
        for flag, value in [('--tools', ''), ('--disallowedTools', 'mcp__*'), ('--permission-mode', 'dontAsk'), ('--setting-sources', '')]:
            self.assertEqual(argv[argv.index(flag) + 1], value)
        for flag in ['--strict-mcp-config', '--no-session-persistence', '--disable-slash-commands']:
            self.assertIn(flag, argv)
        self.assertNotIn('--bare', argv)
        self.assertNotEqual(capture['cwd'], str(self.target))
        self.assertFalse(Path(capture['cwd']).exists())
        settings = json.loads(Path(argv[argv.index('--settings') + 1]).read_text())
        self.assertTrue(settings['disableAllHooks'])
        self.assertFalse(settings['autoMemoryEnabled'])
        self.assertIn('/**', settings['claudeMdExcludes'])
        self.assertEqual(json.loads(Path(argv[argv.index('--mcp-config') + 1]).read_text()), {'mcpServers': {}})
        self.assertIn('Original source', capture['prompt'])
        self.assertEqual(request.output_dir.stat().st_mode & 0o777, 0o700)
        self.assertEqual(result.stdout_path.stat().st_mode & 0o777, 0o600)

    def test_valid_engineer_edits_create_write_delete_and_preserve_mode(self):
        (self.target / 'app.py').chmod(0o755)
        edits = [{'path': 'app.py', 'operation': 'write', 'content': 'Updated source\n'},
                 {'path': 'static/page.txt', 'operation': 'write', 'content': 'New text\n'},
                 {'path': 'README.md', 'operation': 'delete', 'content': ''}]
        result, _ = self.run_response(self.envelope(self.engineer(edits), edits), 'engineer', ENGINEER_SCHEMA)
        self.assertEqual(result.status, 'completed', result.error)
        self.assertEqual((self.target / 'app.py').read_text(), 'Updated source\n')
        self.assertEqual((self.target / 'app.py').stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.target / 'static/page.txt').read_text(), 'New text\n')
        self.assertFalse((self.target / 'README.md').exists())

    def test_all_paths_and_report_are_validated_before_any_edit(self):
        for path in ['../escape.py', '/absolute.py', '.git/config', '.GIT/config', '.claude/settings.json',
                     '.codex/config.toml', '.agents/rules.md', '.local/notes.json', '.env', '.env.example', '.gitignore']:
            with self.subTest(path=path):
                before = source_fingerprint(self.target)
                edits = [{'path': 'app.py', 'operation': 'write', 'content': 'Must not apply'},
                         {'path': path, 'operation': 'write', 'content': 'Unsafe'}]
                result, _ = self.run_response(self.envelope(self.engineer(edits), edits), 'engineer', ENGINEER_SCHEMA)
                self.assertEqual(result.status, 'failed')
                self.assertEqual(source_fingerprint(self.target), before)
        edits = [{'path': 'app.py', 'operation': 'write', 'content': 'Must not apply'}]
        report = self.engineer(edits); report['changed_files'] = []
        result, _ = self.run_response(self.envelope(report, edits), 'engineer', ENGINEER_SCHEMA)
        self.assertEqual(result.status, 'failed')
        self.assertEqual((self.target / 'app.py').read_text(), 'Original source\n')

    def test_read_only_and_blocked_roles_cannot_apply_edits(self):
        edits = [{'path': 'app.py', 'operation': 'write', 'content': 'No write'}]
        for role, schema, report in [('product_lead', READ_SCHEMA, {'summary': 'No edit'}),
                                     ('qa', READ_SCHEMA, {'summary': 'No edit'}),
                                     ('engineer', ENGINEER_SCHEMA, self.engineer(edits, status='blocked'))]:
            with self.subTest(role=role):
                result, _ = self.run_response(self.envelope(report, edits), role, schema)
                self.assertEqual(result.status, 'failed')
                self.assertEqual((self.target / 'app.py').read_text(), 'Original source\n')

    def test_symlink_or_ignored_destinations_never_escape(self):
        outside = self.root / 'outside'; outside.mkdir(); (outside / 'keep.txt').write_text('Keep')
        (self.target / 'linked').symlink_to(outside, target_is_directory=True)
        # Ignored symlink is deliberately not in the model snapshot.
        (self.target / '.gitignore').write_text('.local/\nlinked/\n')
        for path in ['linked/keep.txt', '.local/private.txt']:
            result, _ = self.run_response(self.envelope(self.engineer([{'path': path, 'operation': 'write', 'content': 'Bad'}]),
                                                     [{'path': path, 'operation': 'write', 'content': 'Bad'}]), 'engineer', ENGINEER_SCHEMA)
            self.assertNotEqual(result.status, 'completed')
            self.assertEqual((outside / 'keep.txt').read_text(), 'Keep')

    def test_concurrent_source_change_is_preserved_and_proposals_not_applied(self):
        edits = [{'path': 'new.py', 'operation': 'write', 'content': 'Not applied'}]
        result, _ = self.run_response(self.envelope(self.engineer(edits), edits, _fixture='change-source'), 'engineer', ENGINEER_SCHEMA)
        self.assertEqual(result.status, 'failed')
        self.assertFalse((self.target / 'new.py').exists())
        self.assertEqual((self.target / 'app.py').read_text(), 'Concurrent user edit\n')

    def test_mid_apply_failure_rolls_back_existing_and_new_files(self):
        edits = [{'path': 'app.py', 'operation': 'write', 'content': 'Temporary change'},
                 {'path': 'new/note.txt', 'operation': 'write', 'content': 'Not applied'}]
        actual = implementation._write_at; calls = []
        def fail_second(*args):
            calls.append(args)
            if len(calls) == 2:
                raise OSError('Fixture write failure')
            return actual(*args)
        before = source_fingerprint(self.target)
        with mock.patch.object(implementation, '_write_at', side_effect=fail_second):
            result, _ = self.run_response(self.envelope(self.engineer(edits), edits), 'engineer', ENGINEER_SCHEMA)
        self.assertEqual(result.status, 'failed')
        self.assertEqual(source_fingerprint(self.target), before)
        self.assertFalse((self.target / 'new').exists())
        self.assertFalse(list(self.target.rglob('.delivery-claude-*.tmp')))

    def test_private_evidence_failure_happens_before_source_edits(self):
        edits = [{'path': 'app.py', 'operation': 'write', 'content': 'Must not apply'}]
        actual = implementation._private_write
        def fail_protocol(path, content):
            if path.name == 'stdout.jsonl':
                raise OSError('Fixture evidence failure')
            return actual(path, content)
        before = source_fingerprint(self.target)
        with mock.patch.object(implementation, '_private_write', side_effect=fail_protocol):
            result, _ = self.run_response(self.envelope(self.engineer(edits), edits), 'engineer', ENGINEER_SCHEMA)
        self.assertEqual(result.status, 'failed')
        self.assertEqual(source_fingerprint(self.target), before)

    def test_tracked_deletion_and_relative_schema_references(self):
        subprocess.run(['git', '-C', str(self.target), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.target), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', 'commit', '-qm', 'Fixture baseline'], check=True)
        edits = [{'path': 'README.md', 'operation': 'delete', 'content': ''}]
        result, _ = self.run_response(self.envelope(self.engineer(edits), edits), 'engineer', ENGINEER_SCHEMA)
        self.assertEqual(result.status, 'completed', result.error)
        schema = {'type': 'object', '$defs': {'text': {'type': 'string'}}, 'properties': {'summary': {'$ref': '#/$defs/text'}},
                  'required': ['summary'], 'additionalProperties': False}
        result, _ = self.run_response(schema=schema)
        self.assertEqual(result.status, 'completed', result.error)

    def test_private_binary_oversized_and_unsafe_source_refused_before_launch(self):
        for name, content in [('asset.bin', b'\0\xff'), ('.env', b'SECRET-SENTINEL'), ('large.txt', b'x' * (implementation.MAX_FILE_BYTES + 1))]:
            with self.subTest(name=name):
                path = self.target / name; path.write_bytes(content)
                result, request = self.run_response()
                self.assertEqual(result.status, 'blocked')
                self.assertFalse(request.output_dir.exists())
                self.assertFalse(self.capture.exists())
                path.unlink()

    def test_managed_policy_refused_without_loading_it(self):
        policy = self.root / 'managed'; policy.mkdir(); (policy / 'managed-settings.json').write_text('PRIVATE-POLICY')
        with mock.patch.object(implementation, '_MANAGED_POLICIES', (policy,)):
            result, request = self.run_response()
        self.assertEqual(result.status, 'blocked')
        self.assertFalse(request.output_dir.exists())
        self.assertNotIn('PRIVATE-POLICY', result.error)

    def test_selected_router_key_only_native_mapping_and_no_public_leak(self):
        settings = ExecutionSettings(provider='claude-openrouter', model='example/model', api_key_env='TEAM_ROUTER_TOKEN')
        self.executor = ClaudeExecutor(str(self.binary), settings=settings)
        with mock.patch.dict(os.environ, {'TEAM_ROUTER_TOKEN': 'PRIVATE-SELECTED-KEY', 'OPENAI_API_KEY': 'OTHER-KEY',
                                        'ANTHROPIC_API_KEY': 'OTHER-ANTHROPIC', 'CLAUDE_CODE_OAUTH_TOKEN': 'OTHER-OAUTH'}):
            result, request = self.run_response()
        self.assertEqual(result.status, 'completed', result.error)
        capture = json.loads(self.capture.read_text()); env = capture['env']
        self.assertEqual(env['ANTHROPIC_BASE_URL'], 'https://openrouter.ai/api')
        self.assertEqual(env['ANTHROPIC_AUTH_TOKEN'], 'PRIVATE-SELECTED-KEY')
        self.assertEqual(env['ANTHROPIC_API_KEY'], '')
        self.assertNotEqual(env['HOME'], str(Path.home()))
        self.assertEqual(Path(env['CLAUDE_CONFIG_DIR']).parent, Path(env['HOME']))
        self.assertFalse(Path(env['HOME']).exists())
        for name in ['OPENAI_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN', 'TEAM_ROUTER_TOKEN']:
            self.assertNotIn(name, env)
        public = json.dumps(settings.public_view()) + request.output_dir.joinpath('command.json').read_text() + request.output_dir.joinpath('prompt.txt').read_text() + str(result.error)
        self.assertNotIn('PRIVATE-SELECTED-KEY', public)
        self.assertNotIn('OTHER-ANTHROPIC', public)

    def test_missing_router_key_blocks_before_output_or_launch(self):
        settings = ExecutionSettings(provider='claude-openrouter', model='example/model', api_key_env='MISSING_ROUTER_KEY')
        self.executor = ClaudeExecutor(str(self.binary), settings=settings)
        with mock.patch.dict(os.environ, {}, clear=True):
            result, request = self.run_response()
        self.assertEqual(result.status, 'blocked')
        self.assertFalse(request.output_dir.exists())
        self.assertFalse(self.capture.exists())

    def test_timeout_and_bad_protocol_never_apply_edits(self):
        result, _ = self.run_response(self.envelope(_fixture='timeout'), timeout=.3)
        self.assertEqual(result.status, 'timed_out')
        time.sleep(1.1)
        self.assertFalse((self.root / 'child-survived').exists())
        for value in [self.envelope(is_error=True), self.envelope(subtype='error'), self.envelope(_fixture='bad-exit'),
                      self.envelope(structured_output={'report': {'summary': 'No edits'}, 'edits': [], 'unexpected': True})]:
            with self.subTest(value=value):
                result, _ = self.run_response(value)
                self.assertEqual(result.status, 'failed')
                self.assertNotIn('PRIVATE-ERROR-SENTINEL', result.error)
        self.assertEqual((self.target / 'app.py').read_text(), 'Original source\n')

    def test_check_runner_never_receives_model_provider(self):
        runner = mock.Mock()
        runner.check_command.return_value = ['protected', 'check']
        executor = ClaudeExecutor(str(self.binary), ExecutionSettings(provider='claude-openrouter', model='example/model'), runner)
        marker = self.root / 'guest.started'
        self.assertEqual(executor.check_command(['python', 'test.py'], self.target, marker, network_mode='loopback'), ['protected', 'check'])
        runner.check_command.assert_called_once_with(['python', 'test.py'], self.target, marker, network_mode='loopback')
        result = CodexExecutor(settings=ExecutionSettings(provider='claude-login')).execute(self.request())
        self.assertEqual(result.status, 'blocked')


if __name__ == '__main__':
    unittest.main()
