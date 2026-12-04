"""Portable contract tests for the guided native host adapter; no GUI-pass claim."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import signal
import socket
import sys
import tempfile
import time
import unittest
from unittest import mock

from adapters.native.port_filter import (
    Cancelled, GuidedPortVerification, VerificationBlocked, atomic, has_pid,
    observed_empty, observed_filters, observed_owner, observation_feedback,
)


class GuidedNativeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.args = argparse.Namespace(output=self.root / "output", target=self.root,
                                       binary="target/debug/inspector", capture_helper=self.root / "capture.swift",
                                       build_argv_json=None, timeout_seconds=30)
        self.run = GuidedPortVerification(self.args)
        self.addCleanup(lambda: self.run.finish("blocked", "Test fixture teardown"))

    def test_observation_predicates_require_exact_owner_port_and_live_state(self):
        owner = "Processes\nRuntime: All\nPurpose: All\nPort\n3000\npython · PID 12345\nTCP 3000\nLive refresh paused"
        self.assertTrue(observed_owner(owner, 12345, 3000, 45678, paused=True))
        for changed in [owner.replace("12345", "123456"), owner.replace("3000", "13000"),
                        owner + "\ncontrol PID 45678", owner.replace("Live refresh paused", "Live · updates every 3s")]:
            self.assertFalse(observed_owner(changed, 12345, 3000, 45678, paused=True))
        empty = "Port 3000\nNo matching TCP listeners on port 3000.\nLive refresh paused"
        self.assertTrue(observed_empty(empty, 12345, 3000, paused=True))
        self.assertFalse(observed_empty(empty + "\nPID 12345", 12345, 3000, paused=True))
        self.assertFalse(observed_empty(empty.replace("3000", "13000"), 12345, 3000, paused=True))
        self.assertTrue(observed_empty(empty, 3000, 3000, paused=True), "a PID numerically equal to the port is not a visible PID label")
        self.assertFalse(observed_empty("Port 3000\nPID 33333\nNo process selected\nLive refresh paused", 12345, 3000, paused=True))
        self.assertFalse(has_pid("Port 12345", 12345))

    def test_changing_query_runtime_purpose_or_port_cannot_satisfy_refresh(self):
        controls = "Runtime: All\nPurpose: All\nPort 3000\nLive refresh paused"
        self.assertTrue(observed_filters(controls, ["vf-copper"], "vf-copper", 3000))
        for text, query in [(controls, ["vf-copper hidden"]), (controls, []),
                            (controls.replace("Runtime: All", "Runtime: Node"), ["vf-copper"]),
                            (controls.replace("Purpose: All", "Purpose: Watcher"), ["vf-copper"]),
                            (controls.replace("3000", "13000"), ["vf-copper"])]:
            self.assertFalse(observed_filters(text, query, "vf-copper", 3000))
        self.assertFalse(observed_filters(controls.replace("Port 3000", "Port 12345") + "\nNo TCP listeners match port 3000", ["vf-copper"], "vf-copper", 3000))
        self.assertTrue(observed_filters(controls.replace("Port 3000", "Port 3000 Clear port"), ["vf-copper"], "vf-copper", 3000))

    def test_feedback_names_live_and_manual_refresh_without_weakening_proof(self):
        text = "Runtime: All\nPurpose: All\nPort 3000\nPython PID 12345\nLive · updates every 3s"
        feedback = observation_feedback("native-owner-match", text, ["verify-coral-pine"], "verify-coral-pine", 3000, 12345, 45678)
        self.assertIn("Uncheck Live", feedback)
        self.assertNotIn("Search", feedback)
        self.assertFalse(observed_owner(text, 12345, 3000, 45678, paused=True))
        paused = text.replace("Live · updates every 3s", "Live refresh paused")
        feedback = observation_feedback("manual-refresh", paused, ["verify-coral-pine"], "verify-coral-pine", 3000, 12345, 45678)
        self.assertIn("Click Refresh", feedback)
        self.assertFalse(observed_empty(paused, 12345, 3000, paused=True))
        self.assertFalse(observed_filters(paused, ["Q verify-coral-pine"], "verify-coral-pine", 3000))

    def test_control_sequence_is_monotonic_and_cancel_is_terminal(self):
        atomic(self.run.output / "control.json", {"sequence": 2, "step": "one", "action": "capture"})
        self.assertEqual(self.run.checkpoint()["action"], "capture")
        self.assertIsNone(self.run.checkpoint())
        atomic(self.run.output / "control.json", {"sequence": 1, "step": "one", "action": "cancel"})
        self.assertIsNone(self.run.checkpoint(), "old controls cannot replay")
        atomic(self.run.output / "control.json", {"sequence": 3, "step": "one", "action": "cancel"})
        with self.assertRaises(Cancelled):
            self.run.checkpoint()

    def test_owned_listener_identity_control_and_bounded_cleanup(self):
        target, port = self.run.server()
        self.run.control, self.run.control_port = self.run.server()
        self.assertNotEqual(target.pid, self.run.control.pid)
        self.run.control_alive()
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass
        self.run.stop(target)
        self.assertIsNotNone(target.poll())
        self.run.control_alive()
        replacement, replacement_port = self.run.server(port)
        self.assertEqual(replacement_port, port)
        self.assertNotEqual(replacement.pid, target.pid)
        self.run.finish("blocked", "Fixture completed")
        self.assertTrue(all(p.poll() is not None for p in self.run.children))
        report = json.loads((self.run.output / "report.json").read_text())
        self.assertEqual(report["status"], "blocked")
        self.assertTrue(all(row["status"] == "blocked" for row in report["observations"]))

    def test_wrong_or_unobserved_capture_never_passes_and_cancel_reaps_owned_child(self):
        child, _port = self.run.server()
        commands = iter([{"sequence": 1, "step": "native-owner-match", "action": "capture"}, Cancelled("fixture cancel")])
        def checkpoint():
            value = next(commands)
            if isinstance(value, Exception):
                raise value
            return value
        with mock.patch.object(self.run, "checkpoint", side_effect=checkpoint), mock.patch.object(self.run, "capture", return_value="unrelated visible content"), mock.patch.object(self.run, "filters_match", return_value=False), mock.patch("time.sleep"):
            with self.assertRaises(Cancelled):
                self.run.guided("native-owner-match", "Observe", "Do the native action", lambda _text: True)
        self.assertEqual(self.run.observations, [])
        self.run.finish("blocked", "Cancelled fixture")
        self.assertIsNotNone(child.poll())

    def test_missing_screen_permission_blocks_before_fixture_or_app(self):
        with mock.patch("sys.platform", "darwin"), mock.patch.object(self.run, "command"), mock.patch.object(self.run, "helper", return_value={"screen_capture": False}):
            with self.assertRaisesRegex(VerificationBlocked, "Screen"):
                self.run.preflight()
        self.assertEqual(self.run.children, [])

    def test_deadline_cannot_be_overridden_by_capture_text(self):
        self.run.deadline = time.monotonic() - 1
        atomic(self.run.output / "control.json", {"sequence": 1, "step": "native-owner-match", "action": "capture"})
        with self.assertRaisesRegex(VerificationBlocked, "time limit"):
            self.run.checkpoint()

    def test_native_run_cannot_use_an_existing_binary_without_reviewed_build(self):
        path = self.args.target / self.args.binary
        path.parent.mkdir(parents=True)
        path.write_text("unverified cached artifact")
        path.chmod(0o700)
        with self.assertRaisesRegex(VerificationBlocked, "current-candidate build"):
            self.run.build()
        self.assertEqual(self.run.children, [])


class QueryRegionRegressionTests(unittest.TestCase):
    """Saved-case geometry only; no private image or native API is used."""

    def test_toolbar_region_contains_the_entire_leading_glyph_and_excludes_result_row(self):
        import re
        source = Path(__file__).with_name("macos_capture.swift").read_text()
        found = re.search(r"query\.regionOfInterest\s*=\s*CGRect\(x:\s*([0-9.]+),\s*y:\s*([0-9.]+),\s*width:\s*([0-9.]+),\s*height:\s*([0-9.]+)\)", source)
        self.assertIsNotNone(found)
        region = tuple(map(float, found.groups()))
        # Normalized Vision bounds from the approved saved image; image stays private.
        toolbar = (.23982558211253224, .9071729963616387, .0886627878461565, .016877636390646544)
        result_row = (.22383721052408653, .5738396629579818, .09447674070085796, .016877636390646544)
        def contains(box, text):
            x, y, width, height = box
            left, bottom, text_width, text_height = text
            return x <= left and y <= bottom and x + width >= left + text_width and y + height >= bottom + text_height
        self.assertTrue(contains(region, toolbar))
        self.assertFalse(contains((.246, .875, .606, .08), toolbar), "The previous crop cuts the first glyph")
        self.assertFalse(contains(region, result_row), "A process-row match cannot substitute for the toolbar")
        self.assertAlmostEqual(region[0] + region[2], .852)
        self.assertEqual(region[1], .875); self.assertEqual(region[3], .08)

    def test_query_prefix_or_suffix_is_not_accepted_even_when_full_marker_is_elsewhere(self):
        marker = "verify-coral-pine"
        text = "Runtime: All\nPurpose: All\nPort 45678\n" + marker + " PID 12345\nLive refresh paused"
        self.assertTrue(observed_filters(text, [marker], marker, 45678))
        for query in ("erify-coral-pine", "‹ " + marker, "x" + marker, marker + " extra"):
            with self.subTest(query=query):
                self.assertFalse(observed_filters(text, [query], marker, 45678))


if __name__ == "__main__":
    unittest.main()
