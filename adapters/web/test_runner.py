"""Adapter-local owned subprocess cleanup regressions."""
from __future__ import annotations
import subprocess
import sys
import unittest
from unittest.mock import patch


class BrowserCleanupTests(unittest.TestCase):
    def test_reaped_group_and_duplicate_cleanup_do_not_signal(self):
        from adapters.web import runner
        process = subprocess.Popen([sys.executable, '-c', 'pass'], start_new_session=True)
        process.wait(timeout=3)
        with patch.object(runner.os, 'killpg') as kill:
            runner.stop(process)
            runner.stop(process)
        kill.assert_not_called()
        self.assertIsNotNone(process.returncode)

    def test_live_child_permission_error_is_not_hidden(self):
        from adapters.web import runner
        from unittest.mock import Mock
        process = Mock(pid=123, spec=['pid', 'poll', 'wait'])
        process.poll.return_value = 0
        with patch.object(runner, '_group_alive', return_value=True), \
             patch.object(runner.os, 'killpg', side_effect=PermissionError('live child')):
            with self.assertRaises(PermissionError):
                runner.stop(process)

    def test_exited_group_permission_race_is_checked(self):
        from adapters.web import runner
        from unittest.mock import Mock
        process = Mock(pid=123, spec=['pid', 'poll', 'wait'])
        process.poll.return_value = 0
        with patch.object(runner, '_group_alive', side_effect=[True, False, False, False]), \
             patch.object(runner.os, 'killpg', side_effect=PermissionError('already exited')):
            runner.stop(process)
        self.assertTrue(process._delivery_stopped)


if __name__ == '__main__':
    unittest.main()
