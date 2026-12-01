#!/usr/bin/env python3
"""Immutable explicit provider profiles; no execution adapter is imported here."""
from __future__ import annotations

from dataclasses import FrozenInstanceError
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from delivery.execution.settings import ExecutionSettings, SettingsError, load_settings


class ExecutionSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def profile(self, value):
        path = self.root / 'execution.json'
        path.write_text(json.dumps(value))
        return path







    def test_loaded_snapshot_cannot_be_retargeted_or_mutated(self):
        path = self.profile({'schema_version': 1, 'provider': 'openrouter', 'model': 'example/model'})
        settings = load_settings(path)
        path.write_text(json.dumps({'schema_version': 1, 'provider': 'codex-login'}))
        self.assertEqual(settings.provider, 'openrouter')
        with self.assertRaises(FrozenInstanceError):
            settings.provider = 'codex-login'
        public = settings.public_view()
        public['provider'] = 'another'
        self.assertEqual(settings.public_view()['provider'], 'openrouter')

    def test_strict_profiles_reject_secrets_runtime_envs_and_toml_fragments(self):
        invalid = [None, [], {}, {'schema_version': True, 'provider': 'codex-login'},
                   {'schema_version': 2, 'provider': 'codex-login'},
                   {'schema_version': 1, 'provider': 'other'},
                   {'schema_version': 1, 'provider': 'openrouter'},
                   {'schema_version': 1, 'provider': 'codex-login', 'api_key': 'PRIVATE-SENTINEL'},
                   {'schema_version': 1, 'provider': 'openai-api', 'base_url': 'https://unreviewed.invalid'},
                   {'schema_version': 1, 'provider': 'codex-login', 'api_key_env': 'TEAM_API_KEY'}]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(SettingsError) as error:
                load_settings(self.profile(value))
            self.assertNotIn('PRIVATE-SENTINEL', str(error.exception))
        for name in ['PATH', 'HOME', 'CODEX_HOME', 'BASH_ENV', 'LD_PRELOAD', 'DYLD_INSERT_LIBRARIES',
                     'PYTHONSTARTUP', 'NODE_PATH', 'XDG_CONFIG_HOME', 'HTTP_PROXY', 'key=value', 'lower_case']:
            with self.subTest(name=name), self.assertRaises(SettingsError):
                ExecutionSettings(provider='openai-api', api_key_env=name)
        for model in ['abc\nmodel="injected"', 'model name', '-c', '', 'x' * 201, {'bad': 'type'}]:
            with self.subTest(model=model), self.assertRaises(SettingsError):
                ExecutionSettings(model=model)

    def test_duplicate_oversized_unsafe_and_invalid_json_fail_safely(self):
        path = self.root / 'execution.json'
        for content in ['{', '{"schema_version":1,"provider":"codex-login","provider":"openai-api"}', ' ' * 16_385]:
            path.write_text(content)
            with self.assertRaises(SettingsError):
                load_settings(path)
        path.unlink()
        real = self.root / 'real.json'
        real.write_text('{"schema_version":1,"provider":"codex-login"}')
        path.symlink_to(real)
        with self.assertRaises(SettingsError):
            load_settings(path)
        with self.assertRaises(SettingsError):
            load_settings(self.root)

    def test_key_presence_is_not_auth_or_model_verification(self):
        settings = ExecutionSettings(provider='openrouter', model='example/model')
        with mock.patch.dict(os.environ, {'OPENROUTER_API_KEY': 'private-key'}):
            status = settings.preflight()
        self.assertTrue(status['ready'])
        self.assertFalse(status['verified'])
        self.assertNotIn('private-key', json.dumps(status))
        self.assertIn('unverified', status['message'])



if __name__ == '__main__':
    unittest.main()
