#!/usr/bin/env python3
"""Owned preview lifecycle fixtures. Transparent sandbox fixture is not production sandbox proof."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.project_preview import PreviewManager
from delivery.project_setup import FactoryStore
from delivery.work import Coordinator, WorkError, source_fingerprint
from delivery.browser_verification import source_files


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.target = self.base / 'source'
        self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        store = FactoryStore(self.base / 'setup')
        fields = {'name': 'Preview fixture', 'slug': 'preview-fixture', 'problem': 'Fixture only', 'users': 'Tests', 'feature': 'Serve local content'}
        _, files, recipe = store._starter(fields)
        for name, data in files.items():
            destination = self.target / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        metadata = self.target / '.git/delivery-starter'
        metadata.mkdir()
        (metadata / 'recipe.py').write_bytes(recipe)
        (metadata / 'manifest.json').write_text(json.dumps({'setup_hash': 'a' * 64, 'recipe_hash': hashlib.sha256(recipe).hexdigest()}))
        self.candidate = source_fingerprint(self.target)
        self.snapshot = {'target': str(self.target), 'candidate': self.candidate, 'source_fingerprint': self.candidate, 'files': source_files(self.target)}
        self.authorizations = []

        def authorize(project, run, candidate):
            self.authorizations.append((project, run, candidate))
            if candidate != self.candidate or source_fingerprint(self.target) != self.candidate:
                raise WorkError('Fixture candidate drift')
            return self.snapshot.copy()

        self.manager = PreviewManager(self.base / 'previews', authorize)
        self.addCleanup(self.manager.close)
        self.wrapper = self.base / 'fixture-supervisor.py'
        self.wrapper.write_text("import sys,runpy\nfrom pathlib import Path\nsys.path.insert(0," + repr(str(ROOT)) + ")\nfrom adapters.web import runner\ndef fixture(argv,workspace,marker,protected):\n marker.touch();return argv\nrunner.sandbox=fixture\nrunpy.run_path(" + repr(str(ROOT / 'adapters/web/preview.py')) + ",run_name='__main__')\n")
        original = subprocess.Popen

        def launch(argv, *args, **kwargs):
            if isinstance(argv, list) and len(argv) > 3 and argv[3] == str(ROOT / 'adapters/web/preview.py'):
                argv = argv.copy()
                argv[3] = str(self.wrapper)
            return original(argv, *args, **kwargs)

        self.patch = mock.patch('delivery.project_preview.subprocess.Popen', side_effect=launch)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def wait(self, statuses, timeout=20):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            record = self.manager.status('project', 'accepted-feature')
            if record and record['status'] in statuses:
                return record
            time.sleep(.025)
        self.fail('Owned fixture preview did not reach expected state: ' + str(record))

    def start(self):
        self.manager.start('project', 'accepted-feature', self.candidate)
        value = self.wait({'ready', 'failed'})
        self.assertEqual(value['status'], 'ready', value)
        return value

    def closed(self, url):
        port = int(url.split(':')[-1].strip('/'))
        with socket.socket() as connection:
            connection.settimeout(.2)
            self.assertNotEqual(connection.connect_ex(('127.0.0.1', port)), 0)

    def test_explicit_real_python_copy_health_stop_and_project_lock(self):
        private = self.target / '.local'
        private.mkdir()
        (private / 'private-data').write_text('ORIGINAL_USER_DATA')
        before = source_fingerprint(self.target)
        value = self.start()
        self.assertTrue(value['url'].startswith('http://127.0.0.1:'))
        self.assertEqual(len(self.authorizations), 2)
        with self.assertRaises(WorkError):
            with Coordinator(self.target, 'other').locked():
                pass
        self.assertNotIn('ORIGINAL_USER_DATA', json.dumps(value))
        self.assertEqual((private / 'private-data').read_text(), 'ORIGINAL_USER_DATA')
        self.assertEqual(source_fingerprint(self.target), before)
        stopped = self.manager.stop('project', 'accepted-feature', self.candidate)
        self.assertEqual(stopped['status'], 'stopped', stopped)
        self.closed(value['url'])
        with Coordinator(self.target, 'other').locked():
            pass
        again = self.manager.restart('project', 'accepted-feature', self.candidate)
        self.assertEqual(again['status'], 'preparing')
        self.wait({'ready'})

    def test_stale_candidate_recipe_and_unsupported_profiles_refuse(self):
        (self.target / 'README.md').write_text('Changed after acceptance')
        with self.assertRaises(WorkError):
            self.manager.start('project', 'accepted-feature', self.candidate)
        self.assertFalse((self.base / 'previews').exists())
        recipe = self.target / '.git/delivery-starter/recipe.py'
        recipe.write_text('raise RuntimeError("untrusted")')
        value = self.manager.availability('project', 'run', self.candidate, self.target)
        self.assertEqual(value['status'], 'unsupported')
        self.assertIsNone(self.manager.status('project'))

    def test_get_and_restart_never_replay_persisted_worker_or_pid(self):
        value = self.start()
        count = len(self.authorizations)
        other = PreviewManager(self.base / 'previews', self.manager.authorize)
        try:
            persisted = other.status('project')
            self.assertEqual(persisted['status'], 'interrupted')
            self.assertIsNone(persisted['url'])
            with self.assertRaises(WorkError):
                other.stop('project', 'accepted-feature', self.candidate)
            self.assertEqual(len(self.authorizations), count)
            self.assertEqual(self.manager.status('project')['status'], 'ready')
        finally:
            other.close()
        self.manager.stop('project', 'accepted-feature', self.candidate)
        self.closed(value['url'])

    def test_ownership_pipe_eof_reaps_child_and_listener(self):
        value = self.start()
        item = self.manager._owned['project']
        item['process'].stdin.close()  # same EOF produced by controller death
        stopped = self.wait({'stopped', 'failed'})
        self.assertEqual(stopped['status'], 'stopped', stopped)
        self.closed(value['url'])
        item['future'].result(timeout=5)
        self.assertEqual(item['process'].poll(), 0)

    def test_source_privacy_bound_and_duplicate_start(self):
        from delivery.project_preview import validate_snapshot
        for path in ('.env', '.ssh/id_rsa', '.local/data.json', '../outside', 'secret.pem'):
            with self.assertRaises(WorkError):
                validate_snapshot({'files': [{'path': path, 'bytes': 1, 'sha256': 'a' * 64}]})
        value = self.start()
        with self.assertRaises(WorkError):
            self.manager.start('project', 'accepted-feature', self.candidate)
        with self.assertRaises(WorkError):
            self.manager.stop('project', 'foreign-run', self.candidate)
        self.assertEqual(self.manager.status('project')['url'], value['url'])
        self.manager.close()
        self.closed(value['url'])


if __name__ == '__main__':
    unittest.main()
