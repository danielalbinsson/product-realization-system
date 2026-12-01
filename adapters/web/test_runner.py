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


class BrowserObservationTests(unittest.TestCase):
    def test_missing_measurements_are_null_even_after_semantic_pass(self):
        from adapters.web.runner import case_evidence, observe_dom
        from unittest.mock import Mock
        page = Mock()
        page.evaluate.side_effect = RuntimeError('Page unavailable')
        metrics = observe_dom(page)
        self.assertIsNone(metrics['no_horizontal_overflow'])
        self.assertIsNone(metrics['buttons'])
        self.assertIsNone(metrics['active_button'])
        evidence = case_evidence('counter', [], True)
        self.assertEqual(evidence, 'semantic=passed; narrow: metrics=null; desktop: metrics=null')

    def test_numeric_observations_fit_qa_context_and_keep_320_values(self):
        from adapters.web.runner import case_evidence
        metrics = {'viewport_width': 320, 'viewport_height': 844, 'document_width': 337,
                   'no_horizontal_overflow': False,
                   'buttons': [{'name': name, 'width': 44, 'height': 42} for name in ['Decrease', 'Reset', 'Increase']],
                   'keyboard_focus': [{'step': 0, 'active_button': {'name': 'Increase', 'focus_visible': True,
                       'outline_width': '2px', 'outline_style': 'solid', 'outline_color': 'rgb(0, 0, 0)'}}]}
        evidence = case_evidence('counter', [{'name': 'narrow', 'metrics': {'counter': metrics}}], True)
        self.assertLessEqual(len(evidence), 500)
        self.assertIn('narrow:320x844 doc=337 noOverflow=False', evidence)
        self.assertIn('Increase:44x42', evidence)
        self.assertIn('Increase:fv=True outline=2px/solid', evidence)
        self.assertIn('desktop: metrics=null', evidence)

    def test_observer_uses_only_fixed_code(self):
        from adapters.web.runner import DOM_OBSERVATION, observe_dom
        from unittest.mock import Mock
        page = Mock()
        page.evaluate.return_value = {'buttons': []}
        self.assertEqual(observe_dom(page), {'buttons': []})
        page.evaluate.assert_called_once_with(DOM_OBSERVATION)
        self.assertIn('.slice(0, 16)', DOM_OBSERVATION)


if __name__ == '__main__':
    unittest.main()
