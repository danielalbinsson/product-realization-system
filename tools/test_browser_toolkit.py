#!/usr/bin/env python3
"""Fast browser readiness never spawns a driver or reads personal browser data."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from delivery.browser_toolkit import toolkit_status


class ToolkitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / 'managed'
        self.root.mkdir()
        self.binary = self.root / 'chromium'
        self.binary.write_text('fixture, not an actual browser')
        self.binary.chmod(0o700)
        self.marker = self.root / 'installation.json'
        self.marker.write_text(json.dumps({'version': 'fixture', 'executable': str(self.binary)}))

    def status(self):
        with patch('delivery.browser_toolkit.browser_root', return_value=self.root), patch('delivery.browser_toolkit.importlib.metadata.version', return_value='fixture'), patch('delivery.browser_toolkit.subprocess.Popen', side_effect=AssertionError('A GET must not start a browser')):
            return toolkit_status()

    def test_installed_is_read_only_availability_not_a_live_pass(self):
        before = self.marker.read_bytes()
        value = self.status()
        self.assertTrue(value['available'])
        self.assertFalse(value['verified'])
        self.assertEqual(self.marker.read_bytes(), before)

    def test_missing_stale_or_outside_binary_is_not_ready(self):
        for value in [{'version': 'old', 'executable': str(self.binary)}, {'version': 'fixture', 'executable': sys.executable}]:
            self.marker.write_text(json.dumps(value))
            self.assertFalse(self.status()['available'])
        self.marker.unlink()
        self.assertFalse(self.status()['available'])

    def test_unsafe_marker_cannot_redirect_browser_lookup(self):
        self.marker.unlink()
        self.marker.symlink_to(self.binary)
        self.assertFalse(self.status()['available'])


if __name__ == '__main__':
    unittest.main()
