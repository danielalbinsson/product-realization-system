"""Synthetic clock/frame tests only; no native capture, clipboard, socket or app."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from adapters.native import live_copy_pid as live


class Clock:
    def __init__(self): self.now=100.; self.sleeps=[]
    def monotonic(self): return self.now
    def sleep(self, seconds): self.sleeps.append(seconds); self.now+=seconds


def samples(duration=2.):
    return [dict(before=index*.1, after=index*.1+.02,
                 state='copied' if 1 <= index*.1 < 1+duration else 'normal') for index in range(60)]


def ocr(copied=False):
    def row(text,y=.1,x=.1): return dict(text=text,confidence=.99,x=x,y=y,width=.1,height=.03)
    return dict(lines=[row('Port 45678'),row('Runtime: All',.15),row('Purpose: All',.2),
        row('python PID 12345',.4,.2),row('Copied' if copied else 'Copy PID',.4,.8),row('Live refresh paused',.8)],
        query_lines=['verify-marker'])


class FeedbackTimingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.clock=Clock()
        self.run=live.LiveCopyPIDVerification(argparse.Namespace(target=self.root,output=self.root/'output',timeout_seconds=60))
        self.run.target=mock.Mock(pid=12345);self.run.target_port=45678
        self.run.control=mock.Mock(pid=55555);self.run.query_marker='verify-marker'
        self.run.app=mock.Mock(pid=777);self.run.app.poll.return_value=None
        self.run.observations=[dict(id='live-owner-match',status='passed'),dict(id='live-native-paste',status='passed')]
        self.run.live_identity=mock.Mock();self.run.checkpoint=mock.Mock();self.run.stop=mock.Mock()
        self.run.window=mock.Mock(return_value=dict(owner_pid=777,window_id=7))
        self.run.progress=mock.Mock();self.run.wait_timed_feedback=mock.Mock()
        self.frames={};self.first={};self.costs=[.02];self.duration=2.
        def frame(name,_owned):
            take=int(name.split('-a')[1].split('-')[0]);setup=name.endswith('-setup')
            if not setup:self.first.setdefault(take,self.clock.now)
            before=self.clock.now;relative=0 if setup else before-self.first[take]
            self.clock.now+=self.costs[min(take-1,len(self.costs)-1)]
            path=self.run.output/(name+'.png');data=b'Synthetic frame, not native evidence';path.write_bytes(data)
            self.frames[name+'.png']=ocr(1 <= relative < 1+self.duration)
            return dict(path=path.name,sha256=hashlib.sha256(data).hexdigest(),before=before,after=self.clock.now)
        self.run.frame=frame
        self.run.helper=lambda operation,path:self.frames[Path(path).name]
        self.patches=[mock.patch.object(live.time,'monotonic',self.clock.monotonic),mock.patch.object(live.time,'sleep',self.clock.sleep)]
        for patch in self.patches:patch.start();self.addCleanup(patch.stop)

    def diagnostics(self): return json.loads((self.run.output/'live-feedback-observations.json').read_text())

    def test_exact_acceptance_unchanged_and_tight_wrong_duration_is_not_uncertainty(self):
        self.assertEqual(live.feedback_diagnosis(samples())['category'],'passed')
        wrong=live.feedback_diagnosis(samples(3.))
        self.assertEqual(wrong['category'],'observed_nonmatching_duration');self.assertFalse(wrong['retry'])
        self.assertNotEqual(live.feedback_diagnosis(samples(.5))['category'],'passed')
        self.assertEqual(live.feedback_diagnosis([dict(item,state='normal') for item in samples()])['category'],'user_action_unobserved')

    def test_scheduler_counts_capture_cost_without_extra_fixed_sleep_and_keeps_all_diagnostics(self):
        self.costs=[.28,.02]
        prior=copy.deepcopy(self.run.observations)
        self.run.verify_live_feedback()
        data=self.diagnostics();self.assertEqual(len(data['attempts']),2)
        first=data['attempts'][0]
        self.assertEqual(first['decision']['category'],'measurement_uncertainty')
        self.assertIn('lower_seconds',first['decision']['interval'])
        delta=first['samples'][1]['before']-first['samples'][0]['before']
        self.assertAlmostEqual(delta,.28)  # .28 capture cost, not .28+.08 sleep.
        self.assertEqual(data['selected_attempt'],2)
        self.assertEqual(self.run.observations[:2],prior)
        self.run.stop.assert_not_called();self.assertEqual(self.run.wait_timed_feedback.call_count,2)
        for take in data['attempts']:
            self.assertLessEqual(len(take['samples']),80)
            self.assertTrue(all({'before','after','sha256','path','ocr','state'}<=set(item) for item in take['samples']))

    def test_normal_baseline_is_saved_before_click_now_instruction(self):
        baseline=[]
        def progress(_step,label,_instructions,**_kwargs):
            if label=='Recording — click Copy PID now':
                take=self.diagnostics()['attempts'][-1]
                self.assertEqual(take['setup_sample']['state'],'normal')
                sample=take['samples'][0]
                self.assertEqual(sample['ocr_status'],'pending')
                baseline.append(sample)
        self.run.progress.side_effect=progress;self.run.verify_live_feedback()
        self.assertIn('sha256',baseline[0]);self.assertEqual(len(baseline),1)

    def test_saved_diagnostics_exist_before_acceptance_function_and_cover_failure(self):
        original=live.feedback_diagnosis;seen=[]
        def decision(frames, **bounds):
            data=self.diagnostics()['attempts'][-1]
            self.assertEqual(data['samples'],frames)
            self.assertTrue(all('ocr' in item for item in data['samples']))
            seen.append(True);return original(frames, **bounds)
        with mock.patch.object(live,'feedback_diagnosis',side_effect=decision):self.run.verify_live_feedback()
        self.assertEqual(seen,[True])

    def test_tight_nonmatching_duration_blocks_without_retry_and_is_saved(self):
        self.duration=3.
        with self.assertRaisesRegex(live.VerificationBlocked,'tightly observed'):self.run.verify_live_feedback()
        data=self.diagnostics();self.assertEqual(len(data['attempts']),1)
        self.assertEqual(data['attempts'][0]['decision']['category'],'observed_nonmatching_duration')
        self.assertEqual(len(self.run.observations),2);self.run.stop.assert_not_called()

    def test_three_explicit_uncertain_takes_are_bounded_and_do_not_repeat_paste(self):
        self.costs=[.28]
        with self.assertRaisesRegex(live.VerificationBlocked,'Three explicit'):self.run.verify_live_feedback()
        data=self.diagnostics();self.assertEqual(len(data['attempts']),3)
        self.assertEqual(self.run.wait_timed_feedback.call_count,3)
        self.assertEqual(len(self.run.observations),2);self.run.stop.assert_not_called()
        self.assertLess((self.run.output/'live-feedback-observations.json').stat().st_size,live.MAX_FEEDBACK_JSON)

    def test_cancelled_capture_keeps_actual_partial_times_hashes_and_pending_ocr(self):
        def checkpoint():
            if len(self.frames)>=4:raise live.Cancelled('Synthetic cancellation')
        self.run.checkpoint.side_effect=checkpoint
        with self.assertRaises(live.Cancelled):self.run.verify_live_feedback()
        take=self.diagnostics()['attempts'][0]
        self.assertEqual(take['status'],'interrupted');self.assertEqual(len(take['samples']),3)
        self.assertTrue(all({'before','after','path','sha256'}<=set(item) for item in take['samples']))
        self.assertEqual(take['samples'][1]['ocr_status'],'pending')

    def test_large_ocr_is_classified_from_full_data_but_diagnostics_are_explicitly_bounded(self):
        raw=ocr();raw['lines'] += [dict(raw['lines'][0],text='x'*1000) for _ in range(154)]
        self.run.helper=lambda *_args:raw
        sample=dict(path='synthetic.png');self.run._feedback_ocr(sample)
        self.assertEqual(sample['state'],'normal');self.assertTrue(sample['ocr']['truncated'])
        self.assertLessEqual(len(json.dumps(sample['ocr'],ensure_ascii=False).encode()),live.MAX_FRAME_OCR)

    def test_deadline_reserve_avoids_known_slow_final_cycle_and_overrun_data_never_pass(self):
        self.costs=[.28,.02]
        self.run.verify_live_feedback()
        first=self.diagnostics()['attempts'][0]
        self.assertTrue(all(sample['after'] <= first['started']+8 for sample in first['samples']))
        trace=samples();trace[-1].update(before=7.84,after=8.12)
        result=live.feedback_diagnosis(trace,started=0.,deadline=8.)
        self.assertEqual(result['category'],'measurement_uncertainty')
        self.assertEqual(result['outside_window'],[len(trace)-1])
        self.assertEqual(trace[-1]['before'],7.84);self.assertEqual(trace[-1]['after'],8.12)

    def test_unexpected_final_capture_overrun_is_persisted_without_backfill_or_pass(self):
        frame=self.run.frame
        def delayed(name,owned):
            value=frame(name,owned)
            if not name.endswith('-setup'):
                take=int(name.split('-a')[1].split('-')[0]);start=self.first[take]
                if value['before']-start >= 7.:
                    value.update(before=start+7.84,after=start+8.12)
                    self.clock.now=start+8.12
            return value
        self.run.frame=delayed
        with self.assertRaisesRegex(live.VerificationBlocked,'Three explicit'):self.run.verify_live_feedback()
        for take in self.diagnostics()['attempts']:
            self.assertAlmostEqual(take['samples'][-1]['before']-take['started'],7.84)
            self.assertAlmostEqual(take['samples'][-1]['after']-take['started'],8.12)
            self.assertEqual(take['decision']['category'],'measurement_uncertainty')
            self.assertTrue(take['decision']['outside_window'])
        self.assertEqual(len(self.run.observations),2)

    def test_slow_setup_ocr_precedes_timed_clock_and_no_ocr_runs_during_sampling(self):
        helper=self.run.helper;calls=[]
        def slow(operation,path):
            name=Path(path).name
            calls.append(name)
            if name.endswith('-setup.png'):self.clock.now+=7.
            else:
                self.assertEqual(self.diagnostics()['attempts'][-1]['status'],'reading_frames')
            return helper(operation,path)
        self.run.helper=slow;self.run.verify_live_feedback()
        take=self.diagnostics()['attempts'][0]
        self.assertGreaterEqual(take['started']-take['setup_sample']['after'],7.)
        self.assertEqual(take['decision']['category'],'passed')
        self.assertLessEqual(len(take['samples'])+1,80)
        gaps=[take['samples'][i]['after']-take['samples'][i-1]['before'] for i in range(1,len(take['samples']))]
        self.assertLess(max(gaps),.65)

    def test_timing_control_details_are_explicit_and_terminal_progress_cannot_capture_or_cancel(self):
        del self.run.wait_timed_feedback
        self.run.checkpoint.return_value=dict(step='live-native-feedback',action='capture')
        self.run.wait_timed_feedback(dict(number=2,retry_explanation='Synthetic uncertain frame cadence'))
        details=self.run.progress.call_args.kwargs['extra']
        self.assertEqual(details['capture_mode'],'timed');self.assertEqual(details['take'],2);self.assertEqual(details['max_takes'],3)
        self.assertIn('exact native paste',details['retained_checks'])
        self.run.finish('blocked','Synthetic terminal state')
        terminal=json.loads((self.run.output/'progress.json').read_text())
        self.assertFalse(terminal['can_capture']);self.assertFalse(terminal['can_next']);self.assertFalse(terminal['can_cancel'])


if __name__=='__main__':unittest.main()
