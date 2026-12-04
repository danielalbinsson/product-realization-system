"""Independent adversarial timing checks. All images and clocks are synthetic."""
import copy
import hashlib
import json
import unittest
from unittest import mock

from adapters.native import test_feedback_timing as fixtures
from adapters.native import live_copy_pid as live
from adapters.native.port_filter import GuidedPortVerification


class IndependentFeedbackTimingTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.FeedbackTimingTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.run = self.fixture.run
        self.prior = copy.deepcopy(self.run.observations)

    def test_exact_oracle_and_adverse_sequences(self):
        frames = fixtures.samples()
        result = live.feedback_diagnosis(frames)
        self.assertEqual(result['category'], 'passed')
        self.assertAlmostEqual(result['interval']['lower_seconds'], 1.88)
        self.assertAlmostEqual(result['interval']['upper_seconds'], 2.12)
        for duration in (.5, 3.):
            result = live.feedback_diagnosis(fixtures.samples(duration))
            self.assertEqual(result['category'], 'observed_nonmatching_duration')
            self.assertFalse(result['retry'])
        variants = []
        for field, value in [('before', True), ('after', float('nan')), ('after', float('inf'))]:
            bad = copy.deepcopy(frames); bad[10][field] = value; variants.append(bad)
        bad = copy.deepcopy(frames); bad[10]['before'] = bad[9]['before']; variants.append(bad)
        bad = copy.deepcopy(frames); bad[10]['after'] += 1.; variants.append(bad)
        bad = copy.deepcopy(frames); del bad[10]['after']; variants.append(bad)
        bad = copy.deepcopy(frames); bad[20]['state'] = 'normal'; variants.append(bad)
        variants.extend([frames[10:], frames[:30]])
        for bad in variants:
            with self.subTest(bad=bad[0]):
                self.assertNotEqual(live.feedback_diagnosis(bad)['category'], 'passed')

    def test_honest_late_frame_is_retained_and_cannot_pass(self):
        frames = fixtures.samples()
        frames.append(dict(before=7.84, after=8.12, state='normal'))
        original = copy.deepcopy(frames)
        result = live.feedback_diagnosis(frames, started=0., deadline=8.)
        self.assertEqual(result['category'], 'measurement_uncertainty')
        self.assertTrue(result['retry'])
        self.assertEqual(frames, original)

    def test_ocr_failure_retains_all_captured_identities(self):
        helper = self.run.helper
        def malformed(operation, path):
            value = helper(operation, path)
            if not path.name.endswith('-setup.png'):
                value = copy.deepcopy(value)
                value['lines'][0]['confidence'] = 0.
            return value
        self.run.helper = malformed
        with self.assertRaises(live.VerificationBlocked):
            self.run.verify_live_feedback()
        attempt = self.fixture.diagnostics()['attempts'][0]
        self.assertEqual(attempt['status'], 'interrupted')
        self.assertGreater(len(attempt['samples']), 4)
        for sample in attempt['samples']:
            self.assertTrue({'before', 'after', 'path', 'sha256'} <= sample.keys())
            self.assertLessEqual(sample['before'], sample['after'])
        sample = attempt['samples'][0]
        self.assertIn('raw_sha256', sample['ocr'])
        self.assertEqual(self.run.observations, self.prior)

    def test_real_global_checkpoint_deadline_retains_partial_attempt(self):
        self.run.deadline = self.fixture.clock.now + 3.
        self.run.checkpoint = GuidedPortVerification.checkpoint.__get__(self.run)
        with self.assertRaises(live.VerificationBlocked):
            self.run.verify_live_feedback()
        data = self.fixture.diagnostics()
        self.assertEqual(len(data['attempts']), 1)
        attempt = data['attempts'][0]
        self.assertEqual(attempt['status'], 'interrupted')
        self.assertGreater(len(attempt['samples']), 0)
        self.assertEqual(self.run.observations, self.prior)

    def test_retakes_keep_paste_and_owner_without_relaunch_or_paste(self):
        self.fixture.costs = [.28, .02]
        decision = self.run.output / 'sealed-paste.json'
        decision.write_bytes(b'{"synthetic_prior_paste":true}')
        digest = hashlib.sha256(decision.read_bytes()).hexdigest()
        with mock.patch.object(self.run, 'launch_owned', side_effect=AssertionError('relaunch')), \
             mock.patch.object(self.run, 'server', side_effect=AssertionError('new server')), \
             mock.patch.object(live, 'matched_paste', side_effect=AssertionError('paste')):
            self.run.verify_live_feedback()
        data = self.fixture.diagnostics()
        self.assertEqual(data['owned_pid'], 12345)
        self.assertEqual(data['assigned_port'], 45678)
        self.assertEqual(data['selected_attempt'], 2)
        self.assertEqual(self.run.observations[:2], self.prior)
        self.assertEqual(hashlib.sha256(decision.read_bytes()).hexdigest(), digest)
        self.run.stop.assert_not_called()
        self.assertEqual(self.run.wait_timed_feedback.call_count, 2)
        for attempt in data['attempts']:
            self.assertLessEqual(1 + len(attempt['samples']), 80)
            self.assertTrue(all(attempt['started'] <= item['before'] <= item['after'] <= attempt['started']+8
                                for item in attempt['samples']))

    def test_explicit_capture_command_required(self):
        commands = [None, dict(step='other', action='capture'),
                    dict(step='live-native-feedback', action='next'),
                    dict(step='live-native-feedback', action='capture')]
        self.run.checkpoint.side_effect = commands
        with mock.patch.object(self.run, 'frame', side_effect=AssertionError('premature capture')):
            live.LiveCopyPIDVerification.wait_timed_feedback(self.run, dict(number=2))
        self.assertEqual(self.run.checkpoint.call_count, 4)
        details = self.run.progress.call_args.kwargs['extra']
        self.assertEqual(details['capture_mode'], 'timed')
        self.assertEqual(details['take'], 2)
        self.assertIn('retained', details['retained_checks'])

    def test_full_ocr_is_classified_even_when_diagnostic_is_compacted(self):
        raw = fixtures.ocr()
        raw['lines'] += [dict(raw['lines'][0], text='x'*1000) for _ in range(170)]
        # A conflicting owner beyond the compacted 160 rows must still block.
        raw['lines'].append(dict(raw['lines'][3], text='python PID 55555'))
        self.run.helper = lambda *args: raw
        sample = dict(path='synthetic.png')
        with self.assertRaises(live.VerificationBlocked):
            self.run._feedback_ocr(sample)
        self.assertTrue(sample['ocr']['truncated'])
        expected = hashlib.sha256(json.dumps(raw, ensure_ascii=False).encode()).hexdigest()
        self.assertEqual(sample['ocr']['raw_sha256'], expected)
        self.assertLessEqual(len(json.dumps(sample['ocr'], ensure_ascii=False).encode()), live.MAX_FRAME_OCR)
        self.assertNotIn('state', sample)


if __name__ == '__main__':
    unittest.main()
