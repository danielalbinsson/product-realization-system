#!/usr/bin/env python3
"""Deterministic local-tool fixtures; no installations, models or network."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from delivery import project_prerequisites as checks


STUB = '''import json,os,pathlib,subprocess,sys,time,signal
root=pathlib.Path(ROOT)
name=pathlib.Path(sys.argv[0]).name
with (root/'calls.jsonl').open('a') as log:
 log.write(json.dumps({'name':name,'args':sys.argv[1:],'cwd':os.getcwd(),'env':dict(os.environ)})+'\\n')
control=json.loads((root/'control.json').read_text())
value=control.get(name,'')
if value=='hang':
 code="import pathlib,signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);pathlib.Path("+repr(str(root/'helper-ready'))+").write_text('ready');time.sleep(.6);pathlib.Path("+repr(str(root/'helper-survived'))+").write_text('bad')"
 subprocess.Popen([sys.executable,'-c',code])
 while not (root/'helper-ready').exists():time.sleep(.005)
 time.sleep(20)
if value=='flood':print('PRIVATE-SECRET-'*20000);raise SystemExit(0)
if name=='cargo' and sys.argv[1:]==['clippy','--version']:value=control.get('clippy','')
if name=='xcode-select':value=control.get('developer','')
if value is None:raise SystemExit(1)
print(value)
'''


class PrerequisiteTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.bin = self.root / 'bin'; self.bin.mkdir()
        self.control = {'rustc': 'rustc 1.85.0 (abc123 2025-02-20)',
                        'cargo': 'cargo 1.85.0 (abc123 2025-02-20)',
                        'rustfmt': 'rustfmt 1.8.0-stable (abc123 2025-02-20)',
                        'clippy': 'clippy 0.1.85 (abc123 2025-02-20)',
                        'node': 'v22.12.0', 'npm': '10.9.0'}
        self.save()
        self.directory_patch = mock.patch.object(checks, '_standard_directories', return_value=[])
        self.directory_patch.start(); self.addCleanup(self.directory_patch.stop)
        self.environment = mock.patch.dict(os.environ, {'PATH': str(self.bin)}, clear=True)
        self.environment.start(); self.addCleanup(self.environment.stop)
        self.platform = mock.patch.object(checks.sys, 'platform', 'linux')
        self.platform.start(); self.addCleanup(self.platform.stop)

    def save(self):
        (self.root / 'control.json').write_text(json.dumps(self.control))

    def install(self, *names, directory=None):
        directory = directory or self.bin
        directory.mkdir(parents=True, exist_ok=True)
        for name in names:
            path = directory / name
            path.write_text('#!' + str(Path(sys.executable).resolve()) + '\n' + STUB.replace('ROOT', repr(str(self.root))))
            path.chmod(0o755)

    def calls(self):
        path = self.root / 'calls.jsonl'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_requirements_are_fixed_fresh_and_legacy_uses_factory_runtime(self):
        self.assertEqual(checks.requirement_specs('local-web-v1'), [])
        self.assertTrue(checks.check_prerequisites('local-web-v1')['ready'])
        self.assertEqual(self.calls(), [])
        first = checks.requirement_specs('react-ts-v1'); first[0]['name'] = 'changed'
        self.assertEqual(checks.requirement_specs('react-ts-v1')[0]['name'], 'Node.js')
        with self.assertRaises(ValueError):
            checks.check_prerequisites('caller-controlled-tool')

    def test_node_minimum_missing_old_malformed_and_prerelease(self):
        missing = checks.check_prerequisites('react-ts-v1')
        self.assertFalse(missing['ready'])
        self.assertTrue(all(item['status'] == 'missing' for item in missing['requirements']))
        self.install('node', 'npm')
        for version in ('v20.19.0', 'v21.99.0', 'v22.11.9', 'v22.12.0-nightly', 'PRIVATE-SECRET v99.0.0'):
            with self.subTest(version=version):
                self.control['node'] = version; self.save()
                result = checks.check_prerequisites('react-ts-v1')
                self.assertFalse(result['ready'])
                self.assertEqual(result['requirements'][0]['status'], 'incompatible')
                self.assertNotIn('PRIVATE-SECRET', json.dumps(result))
        self.control['node'] = 'v22.12.0'; self.save()
        self.assertTrue(checks.check_prerequisites('react-ts-v1')['ready'])
        self.control['npm'] = '9.9.9'; self.save()
        self.assertFalse(checks.check_prerequisites('react-ts-v1')['ready'])

    def test_rust_edition_minimum_and_required_formatter_clippy(self):
        self.install('rustc', 'cargo', 'rustfmt')
        self.assertTrue(checks.check_prerequisites('rust-cli-v1')['ready'])
        self.control['rustc'] = 'rustc 1.84.0 (abc123 2025-01-01)'; self.save()
        self.assertFalse(checks.check_prerequisites('rust-cli-v1')['ready'])
        self.control['rustc'] = 'rustc 1.85.0 (abc123 2025-02-20)'
        self.control['clippy'] = None; self.save()
        result = checks.check_prerequisites('rust-cli-v1')
        self.assertFalse(result['ready'])
        self.assertEqual(next(item for item in result['requirements'] if item['id']=='clippy')['status'], 'incompatible')
        self.assertIn(['clippy', '--version'], [entry['args'] for entry in self.calls()])

    def test_probes_use_empty_trusted_cwd_and_scrub_secrets_and_config_hooks(self):
        self.install('node', 'npm')
        hostile = {'OPENROUTER_API_KEY':'PRIVATE-SECRET', 'NODE_OPTIONS':'--require=evil.js',
                   'npm_config_script_shell':'evil', 'RUSTUP_TOOLCHAIN':'nightly', 'RUSTFLAGS':'evil'}
        with mock.patch.dict(os.environ, hostile):
            result = checks.check_prerequisites('node-api-ts-v1')
        self.assertTrue(result['ready'])
        for entry in self.calls():
            self.assertEqual(entry['args'], ['--version'])
            self.assertNotEqual(entry['cwd'], str(ROOT))
            self.assertFalse(Path(entry['cwd']).exists())
            self.assertTrue(set(hostile).isdisjoint(entry['env']))
            self.assertEqual(entry['env']['RUSTUP_AUTO_INSTALL'], '0')
            self.assertEqual(entry['env']['CARGO_NET_OFFLINE'], 'true')
            self.assertEqual(entry['env']['NPM_CONFIG_OFFLINE'], 'true')
            self.assertEqual(entry['env']['NPM_CONFIG_IGNORE_SCRIPTS'], 'true')
        self.assertNotIn('PRIVATE-SECRET', json.dumps(result))

    def test_check_again_discovers_new_standard_install_despite_stale_path(self):
        standard = self.root / 'new-install'
        with mock.patch.object(checks, '_standard_directories', return_value=[str(standard)]):
            self.assertFalse(checks.check_prerequisites('next-ts-v1')['ready'])
            self.install('node','npm',directory=standard)
            result = checks.check_prerequisites('next-ts-v1')
            self.assertTrue(result['ready'])
            self.assertEqual(checks.resolved_tools(result)['node'], str(standard/'node'))
            self.assertEqual(checks.normalized_tool_path(result).split(os.pathsep)[0], str(standard))

    def test_old_path_tool_does_not_hide_new_compatible_standard_install(self):
        standard = self.root / 'standard'; self.install('node', 'npm', directory=standard)
        old = self.bin / 'node'; old.write_text('#!' + str(Path(sys.executable).resolve()) + '\nprint("v18.0.0")\n');old.chmod(0o755)
        with mock.patch.object(checks, '_standard_directories', return_value=[str(standard)]):
            result = checks.check_prerequisites('react-ts-v1')
        self.assertTrue(result['ready'])
        self.assertEqual(checks.resolved_tools(result)['node'], str(standard/'node'))

    def test_timeout_and_oversized_output_are_bounded_and_helper_is_stopped(self):
        self.install('node', 'npm')
        self.control['node'] = 'hang'; self.save()
        with mock.patch.object(checks, 'PROBE_TIMEOUT', .15):
            result = checks.check_prerequisites('react-ts-v1')
        self.assertFalse(result['ready'])
        time.sleep(.65)
        self.assertFalse((self.root/'helper-survived').exists())
        self.control['node'] = 'flood'; self.save()
        result = checks.check_prerequisites('react-ts-v1')
        self.assertFalse(result['ready'])
        self.assertNotIn('PRIVATE-SECRET', json.dumps(result))

    def test_cleanup_failure_cannot_be_reported_as_installed(self):
        self.install('node','npm')
        original = checks._stop
        def cleanup(process):
            original(process)
            raise OSError('PRIVATE-SECRET')
        with mock.patch.object(checks, '_stop', side_effect=cleanup):
            result = checks.check_prerequisites('react-ts-v1')
        self.assertFalse(result['ready'])
        self.assertNotIn('PRIVATE-SECRET', json.dumps(result))

    def test_mac_selection_checks_existing_linker_compiler_and_sdk_only(self):
        directory = self.root/'Xcode.app/Contents/Developer'
        tools = directory/'Toolchains/XcodeDefault.xctoolchain/usr/bin'
        sdk = directory/'Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk'
        tools.mkdir(parents=True);sdk.mkdir(parents=True)
        for file in (tools/'ld', tools/'clang', sdk/'SDKSettings.json'):
            file.write_text('fixture')
        spec = next(item for item in checks.requirement_specs('rust-cli-v1') if item['id']=='mac-build-tools')
        original_is_file = Path.is_file
        def is_file(path):
            return True if path == Path('/usr/bin/xcode-select') else original_is_file(path)
        with mock.patch.object(Path, 'is_file', is_file), mock.patch.object(checks, '_probe', return_value=str(directory)) as probe:
            result = checks._mac_build_tools(spec, self.root, {})
            self.assertEqual(result['status'], 'installed')
            self.assertEqual(probe.call_args.args[0], ['/usr/bin/xcode-select', '--print-path'])
            (tools/'ld').unlink()
            self.assertEqual(checks._mac_build_tools(spec,self.root,{})['status'], 'incompatible')


if __name__ == '__main__':
    unittest.main()
