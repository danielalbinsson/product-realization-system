#!/usr/bin/env python3
"""Core preview authority/storage boundaries; platform lifecycle tests live in its adapter."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from delivery.project_preview import PreviewManager, validate_snapshot
from delivery.work import WorkError, atomic_json, digest


class PreviewCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.calls = []

        def no_authority(*args):
            self.calls.append(args)
            raise WorkError('Candidate not accepted')

        self.manager = PreviewManager(self.root / 'previews', no_authority)
        self.addCleanup(self.manager.close)

    def test_listing_missing_state_is_inert_and_does_not_authorize(self):
        self.assertIsNone(self.manager.status('registered-project'))
        self.assertEqual(self.calls, [])
        self.assertFalse((self.root / 'previews').exists())

    def test_unaccepted_start_and_unowned_stop_refuse_without_worker(self):
        with mock.patch('delivery.project_preview.subprocess.Popen') as launch:
            with self.assertRaises(WorkError):
                self.manager.start('project', 'run', 'candidate')
            with self.assertRaises(WorkError):
                self.manager.stop('project', 'run', 'candidate')
            launch.assert_not_called()
        self.assertFalse((self.root / 'previews').exists())

    def test_private_paths_bounds_and_duplicate_source_refuse(self):
        for path in ('.env', '.ssh/id_rsa', '.local/data.json', '../outside', 'secret.pem', '.npmrc', '.git/config'):
            with self.assertRaises(WorkError):
                validate_snapshot({'files': [{'path': path, 'bytes': 1, 'sha256': 'a' * 64}]})
        entry = {'path': 'app.py', 'bytes': 1, 'sha256': 'a' * 64}
        with self.assertRaises(WorkError):
            validate_snapshot({'files': [entry, entry]})
        with self.assertRaises(WorkError):
            validate_snapshot({'files': [dict(entry, bytes=8 * 1024 * 1024 + 1)]})
        with self.assertRaises(WorkError):
            validate_snapshot({'files': []})
        validate_snapshot({'files': [entry]})

    def test_persisted_live_record_is_unconfirmed_and_never_adopted(self):
        self.manager.directory.mkdir()
        record = {'project_id': 'project', 'run_id': 'accepted-run', 'candidate': 'a' * 64,
                  'preview_id': 'fixture', 'status': 'ready', 'url': 'http://127.0.0.1:12345/', 'pid': 1}
        atomic_json(self.manager.directory / (digest('project') + '.json'), record)
        with mock.patch('delivery.project_preview.subprocess.Popen') as launch:
            result = self.manager.status('project', 'accepted-run')
            self.assertEqual(result['status'], 'interrupted')
            self.assertIsNone(result['url'])
            self.assertIsNone(self.manager.status('project', 'different-run'))
            with self.assertRaises(WorkError):
                self.manager.stop('project', 'accepted-run', 'a' * 64)
            launch.assert_not_called()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.manager._owned, {})

    def test_symlink_state_refused_and_wrong_record_identity_refused(self):
        outside = self.root / 'outside.json'
        outside.write_text('{}')
        self.manager.directory.mkdir()
        record = self.manager._record_path('project')
        record.symlink_to(outside)
        with self.assertRaises((WorkError, OSError)):
            self.manager.status('project')
        record.unlink()
        atomic_json(record, {'project_id': 'foreign'})
        with self.assertRaises(WorkError):
            self.manager.status('project')


if __name__ == '__main__':
    unittest.main()
