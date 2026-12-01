#!/usr/bin/env python3
"""Readiness and bootstrap contracts with local labelled executable fixtures."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from delivery.execution.settings import load_settings, ExecutionSettings
from delivery.onboarding import doctor, _probe


STUB = r'''#!/usr/bin/env python3
import json,os,pathlib,sys
root=pathlib.Path(__file__).parent
control=json.loads((root/'control.json').read_text())
args=sys.argv[1:]
with (root/'calls.jsonl').open('a') as log:
 log.write(json.dumps({'args':args,'secret_present':any('API_KEY' in k or k=='PRIVATE_TEST_SECRET' for k in os.environ)})+'\n')
if args==['--version']:
 print('private-stub-secret codex-cli 0.172.0');sys.exit(0)
if args==['exec','--help']:
 print('--ignore-user-config --output-schema --json --sandbox' if control.get('caps',True) else '--json');sys.exit(0)
if args==['sandbox','--help']:
 print('--permission-profile --enable');sys.exit(0)
if args==['features','list']:
 print('network_proxy experimental false');sys.exit(0)
if args==['login','status']:
 print('private-stub-secret');sys.exit(0 if control.get('login',True) else 1)
if args and args[0]=='sandbox':
 command=args[args.index('--')+1:]
 pathlib.Path(command[3]).write_bytes(b'started')
 print('delivery-readiness-ok');sys.exit(0 if control.get('sandbox',True) else 1)
sys.exit(9)
'''


class FixtureCheckRunner:
    """Protocol fixture; real sandbox behavior is verified separately by QA."""
    def __init__(self, binary):
        self.binary = str(binary)

    def check_command(self, argv, target, started_marker, *, network_mode='none'):
        if network_mode != 'loopback':
            raise ValueError('This fixture expects the explicit loopback probe.')
        return [self.binary, 'sandbox', '--enable', 'network_proxy', '--permission-profile', 'fixture-checks',
                '--', sys.executable, '-c', 'fixture guest shim', str(started_marker), *argv]


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.workspace = self.base / 'workspace'
        self.workspace.mkdir()
        self.binary = self.base / 'codex-fixture'
        self.binary.write_text(STUB)
        self.binary.chmod(0o755)
        self.control = self.base / 'control.json'
        self.control.write_text('{}')
        self.system = mock.patch('delivery.onboarding.platform.system', return_value='Darwin')
        self.system.start()
        self.addCleanup(self.system.stop)

    def check(self, **kwargs):
        settings = load_settings()
        if kwargs.get('check_sandbox'):
            kwargs.setdefault('check_executor', FixtureCheckRunner(self.binary))
        return doctor(settings, self.workspace, port=0, binary=str(self.binary), **kwargs)

    def calls(self):
        return [json.loads(line) for line in (self.base / 'calls.jsonl').read_text().splitlines()]

    def test_ready_read_only_checks_never_invoke_model_or_echo_cli_output(self):
        with mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'private-stub-secret', 'PRIVATE_TEST_SECRET': 'also-secret'}):
            result = self.check()
        self.assertTrue(result['ready'])
        self.assertFalse(result['model_called'])
        self.assertFalse(result['provider_connection_verified'])
        self.assertFalse(result['sandbox_verified'])
        self.assertNotIn('private-stub-secret', json.dumps(result))
        self.assertFalse(any(call['secret_present'] for call in self.calls()))
        self.assertFalse(any(call['args'] and call['args'][0] == 'exec' and '--help' not in call['args'] for call in self.calls()))
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_capability_or_login_failure_has_safe_remediation(self):
        self.control.write_text(json.dumps({'caps': False, 'login': False}))
        result = self.check()
        self.assertFalse(result['ready'])
        failed = {check['id']: check for check in result['checks'] if check['status'] == 'failed'}
        self.assertIn('capabilities', failed)
        self.assertIn('credentials', failed)
        self.assertIn('codex login', failed['credentials']['remediation'])
        self.assertNotIn('private-stub-secret', json.dumps(result))

    def test_api_presence_check_does_not_run_login_or_claim_provider_verified(self):
        settings = ExecutionSettings(provider='openai-api')
        with mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'private-stub-secret'}):
            result = doctor(settings, self.workspace, port=0, binary=str(self.binary))
        self.assertTrue(result['ready'])
        self.assertFalse(result['provider_connection_verified'])
        self.assertNotIn(['login', 'status'], [call['args'] for call in self.calls()])
        self.assertFalse(any(call['secret_present'] for call in self.calls()))

    def test_claude_policy_refusal_prevents_ready_without_exposing_details(self):
        settings = ExecutionSettings(provider='claude-openrouter', model='provider/model')
        original = _probe
        def probe(argv, **kwargs):
            if argv[0] == '/fixture/claude':
                return 0, '--json-schema --tools --setting-sources --no-session-persistence --strict-mcp-config'
            return original(argv, **kwargs)
        boundary = mock.Mock(side_effect=ValueError('private-policy-details'))
        original_which = shutil.which
        with mock.patch.dict(os.environ, {'OPENROUTER_API_KEY': 'private-stub-secret'}), mock.patch(
                'delivery.onboarding.shutil.which', side_effect=lambda name: '/fixture/claude' if name == 'claude' else original_which(name)), mock.patch(
                'delivery.onboarding._probe', side_effect=probe):
            result = doctor(settings, self.workspace, port=0, binary=str(self.binary), runtime_preflight=boundary)
        boundary.assert_called_once_with('/fixture/claude', settings)
        self.assertFalse(result['ready'])
        self.assertFalse(result['model_called'])
        self.assertEqual(next(check['status'] for check in result['checks'] if check['id'] == 'credentials'), 'failed')
        self.assertNotIn('private-policy-details', json.dumps(result))
        self.assertNotIn('private-stub-secret', json.dumps(result))

    def test_team_readiness_uses_injected_confined_probe_and_never_raw_claude(self):
        settings = ExecutionSettings(provider='claude-login')
        ready = dict(status='ready', code='ready', account_type='team', auth='ready',
                     confinement='verified', message='Work account is available in the external sandbox.',
                     remediation='', model_verified=False, private_policy='must-not-be-published')
        boundary = mock.Mock(return_value=ready)
        original_which = shutil.which
        with mock.patch('delivery.onboarding.shutil.which', side_effect=lambda name: '/fixture/claude' if name == 'claude' else original_which(name)):
            result = doctor(settings, self.workspace, port=0, binary=str(self.binary), runtime_preflight=boundary)
        self.assertTrue(result['ready'])
        boundary.assert_called_once_with('/fixture/claude', settings)
        self.assertEqual(result['execution']['runtime']['account_type'], 'team')
        self.assertFalse(result['model_called'])
        self.assertNotIn('private_policy', result['execution']['runtime'])
        self.assertNotIn('must-not-be-published', json.dumps(result))
        self.assertFalse(any(call['args'] == ['auth', 'status', '--json'] for call in self.calls()))
        ready['confinement'] = 'unavailable'
        with mock.patch('delivery.onboarding.shutil.which', side_effect=lambda name: '/fixture/claude' if name == 'claude' else original_which(name)):
            refused = doctor(settings, self.workspace, port=0, binary=str(self.binary), runtime_preflight=boundary)
        self.assertFalse(refused['ready'])
        self.assertEqual(refused['execution']['runtime']['code'], 'runtime_unverified')

    def test_optional_sandbox_uses_checked_guest_marker_and_is_model_free(self):
        result = self.check(check_sandbox=True)
        self.assertTrue(result['ready'])
        self.assertTrue(result['sandbox_verified'])
        sandbox = next(call for call in self.calls() if call['args'][0] == 'sandbox' and '--help' not in call['args'])
        self.assertIn('--permission-profile', sandbox['args'])
        self.assertIn('network_proxy', sandbox['args'])
        self.assertIn('Git metadata', next(check['message'] for check in result['checks'] if check['id'] == 'sandbox'))
        self.control.write_text(json.dumps({'sandbox': False}))
        self.assertFalse(self.check(check_sandbox=True)['ready'])

    def test_occupied_port_and_symlink_workspace_are_not_repaired_implicitly(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            result = doctor(load_settings(), self.workspace, port=listener.getsockname()[1], binary=str(self.binary))
        self.assertEqual(next(check['status'] for check in result['checks'] if check['id'] == 'port'), 'failed')
        alias = self.base / 'alias'
        alias.symlink_to(self.workspace, target_is_directory=True)
        result = doctor(load_settings(), alias, port=0, binary=str(self.binary))
        self.assertEqual(next(check['status'] for check in result['checks'] if check['id'] == 'workspace'), 'failed')
        self.assertTrue(alias.is_symlink())

    def test_linux_is_limited_and_unsupported_python_is_not_ready(self):
        with mock.patch('delivery.onboarding.platform.system', return_value='Linux'):
            result = self.check()
        self.assertEqual(result['status'], 'limited')
        self.assertFalse(result['ready'])
        with mock.patch('delivery.onboarding.sys.version_info', (3, 10, 0)):
            result = self.check()
        self.assertEqual(next(check['status'] for check in result['checks'] if check['id'] == 'python'), 'failed')

    def test_probe_timeout_is_bounded_and_output_is_not_exposed(self):
        code, output = _probe([sys.executable, '-c', "import time;print('secret',flush=True);time.sleep(30)"], timeout=.2)
        self.assertIsNone(code)
        self.assertEqual(output, '')

    def test_explicit_sandbox_probe_requires_injected_check_runner(self):
        result = doctor(load_settings(), self.workspace, True, port=0, binary=str(self.binary))
        self.assertFalse(result['sandbox_verified'])
        self.assertIn('No protected check runner', next(check['message'] for check in result['checks'] if check['id'] == 'sandbox'))


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / 'checkout with spaces'
        self.root.mkdir()
        shutil.copy2(ROOT / 'start', self.root / 'start')
        (self.root / 'requirements.txt').write_text('PyYAML>=6.0\njsonschema>=4.17\n')
        (self.root / 'requirements-browser.txt').write_text('-r requirements.txt\nplaywright>=1.58,<2\n')
        self.workspace = self.base / 'workspace with spaces'
        self.workspace.mkdir()
        self.caller = self.base / 'caller'
        self.caller.mkdir()
        profiles = self.root / 'examples/execution'
        profiles.mkdir(parents=True)
        for name in ('codex-login.json', 'claude-login.example.json', 'openai-api.json'):
            shutil.copy2(ROOT / 'examples/execution' / name, profiles / name)
        self.env = dict(os.environ, DELIVERY_PYTHON=sys.executable)

    def run_start(self, *args):
        return subprocess.run([str(self.root / 'start'), *args], cwd=self.caller, env=self.env,
                              capture_output=True, text=True, timeout=20)

    def virtual_python(self, *, doctor_exit=0):
        location = self.root / '.venv/bin'
        location.mkdir(parents=True)
        program = f'''#!/usr/bin/env python3
import json,pathlib,sys,os
root=pathlib.Path({str(self.root)!r})
args=sys.argv[1:]
with (root/'capture.jsonl').open('a') as log:log.write(json.dumps({{'args':args,'cwd':os.getcwd()}})+'\\n')
if 'doctor' in args:sys.exit({doctor_exit})
sys.exit(0)
'''
        path = location / 'python'
        path.write_text(program)
        path.chmod(0o755)
        return path

    def test_help_makes_no_environment_or_workspace(self):
        result = self.run_start('--help')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('No model is called', result.stdout)
        self.assertFalse((self.root / '.venv').exists())

    def test_paths_are_quoted_and_install_is_skipped_when_current(self):
        self.virtual_python()
        requirements = (self.root / 'requirements.txt').read_bytes()
        (self.root / '.venv/.delivery-requirements.sha256').write_text(hashlib.sha256(requirements).hexdigest())
        config = self.caller / 'model profile.json'
        config.write_text('{}')
        result = self.run_start('--workspace', str(self.workspace), '--port', '0', '--execution-config', config.name, '--no-open', '--no-browser')
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = [json.loads(line) for line in (self.root / 'capture.jsonl').read_text().splitlines()]
        self.assertFalse(any('pip' in call['args'] for call in calls))
        doctor = next(call for call in calls if 'doctor' in call['args'])
        self.assertIn('--check-sandbox', doctor['args'])
        self.assertIn(str(config), doctor['args'])
        dashboard = next(call for call in calls if 'dashboard' in call['args'])
        self.assertIn(str(self.workspace), dashboard['args'])
        self.assertNotIn('--open', dashboard['args'])
        self.assertEqual(dashboard['cwd'], str(self.root))

    def test_install_once_and_refuse_launch_after_failed_readiness(self):
        self.virtual_python(doctor_exit=2)
        result = self.run_start('--workspace', str(self.workspace), '--port', '0')
        self.assertEqual(result.returncode, 2)
        calls = [json.loads(line) for line in (self.root / 'capture.jsonl').read_text().splitlines()]
        self.assertEqual(sum('pip' in call['args'] for call in calls), 1)
        self.assertFalse(any('dashboard' in call['args'] for call in calls))

    def test_default_bootstrap_installs_browser_before_checked_launch(self):
        self.virtual_python()
        result = self.run_start('--workspace', str(self.workspace), '--port', '0', '--no-open')
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = [json.loads(line) for line in (self.root / 'capture.jsonl').read_text().splitlines()]
        install = next(call for call in calls if 'pip' in call['args'])
        self.assertIn(str(self.root / 'requirements-browser.txt'), install['args'])
        browser_index = next(index for index, call in enumerate(calls) if 'delivery.browser_toolkit' in call['args'])
        doctor_index = next(index for index, call in enumerate(calls) if 'doctor' in call['args'])
        self.assertLess(browser_index, doctor_index)
        self.assertIn('--check-browser', calls[doctor_index]['args'])

    def test_builtin_ai_profiles_resolve_from_checkout_not_caller(self):
        self.virtual_python()
        for selected, filename in (('codex', 'codex-login.json'), ('claude', 'claude-login.example.json'),
                                   ('openai-api', 'openai-api.json')):
            with self.subTest(selected=selected):
                result = self.run_start('--ai', selected, '--workspace', str(self.workspace), '--port', '0', '--no-browser', '--no-open')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('AI connection: ' + selected, result.stdout)
                calls = [json.loads(line) for line in (self.root / 'capture.jsonl').read_text().splitlines()]
                dashboard = [call for call in calls if 'dashboard' in call['args']][-1]
                self.assertIn(str(self.root / 'examples/execution' / filename), dashboard['args'])
                doctor = [call for call in calls if 'doctor' in call['args']][-1]
                self.assertIn(str(self.root / 'examples/execution' / filename), doctor['args'])

    def test_ambiguous_or_missing_profile_fails_before_environment_changes(self):
        config = self.caller / 'custom.json'
        config.write_text('{}')
        for args in (('--ai', 'codex', '--execution-config', str(config)),
                     ('--ai', 'unknown'), ('--execution-config', str(self.caller / 'missing.json'))):
            with self.subTest(args=args):
                result = self.run_start(*args, '--workspace', str(self.workspace))
                self.assertEqual(result.returncode, 2)
                self.assertFalse((self.root / '.venv').exists())
                self.assertFalse((self.root / 'capture.jsonl').exists())

    def test_existing_broken_environment_is_preserved(self):
        environment = self.root / '.venv'
        environment.mkdir()
        marker = environment / 'keep-me'
        marker.write_text('operator data')
        result = self.run_start('--workspace', str(self.workspace))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(marker.read_text(), 'operator data')
        self.assertFalse((environment / 'bin/python').exists())


if __name__ == '__main__':
    unittest.main()
