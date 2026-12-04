#!/usr/bin/env python3
"""Fresh candidate-bound fixture and live Copy PID proof; never reuse old passes."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import signal
import subprocess

if __package__:
    from .copy_pid import CopyPIDVerification, classify
    from .live_copy_pid import LiveCopyPIDVerification, digest, read_regular, source_fingerprint, CHECKS
    from .port_filter import VerificationBlocked, Cancelled, atomic, sha256
else:
    from copy_pid import CopyPIDVerification, classify
    from live_copy_pid import LiveCopyPIDVerification, digest, read_regular, source_fingerprint, CHECKS
    from port_filter import VerificationBlocked, Cancelled, atomic, sha256

ROOT = Path(__file__).resolve().parent


def validate_binding(binding, target):
    fields = {'schema_version', 'target', 'run_id', 'candidate', 'definition_digest'}
    if not isinstance(binding, dict) or set(binding) != fields or binding['schema_version'] != 1:
        raise VerificationBlocked('Supply the exact fresh-candidate verification binding.')
    if binding['target'] != str(target.resolve()) or source_fingerprint(target) != binding['candidate']:
        raise VerificationBlocked('Fresh verification binding does not match the current candidate.')
    if not isinstance(binding['run_id'], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}', binding['run_id']):
        raise VerificationBlocked('Fresh verification run identity is invalid.')
    git = Path(subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-C', str(target),
        'rev-parse', '--path-format=absolute', '--git-dir'], timeout=10).decode().strip())
    directory = git/'delivery-work'/binding['run_id']
    state = json.loads(read_regular(directory/'state.json', 1024*1024))
    if (state.get('target') != binding['target'] or state.get('run_id') != binding['run_id']
            or state.get('expected_fingerprint') != binding['candidate']
            or state.get('definition_digest') != binding['definition_digest']
            or digest(state.get('definition')) != binding['definition_digest']
            or state.get('status') != 'blocked' or state.get('blocked_kind') != 'prerequisite'
            or state.get('phase') != 'qa' or state.get('inflight')):
        raise VerificationBlocked('Fresh verification is not bound to the paused current QA candidate.')
    return directory/'verification'


class RefreshCopyPIDVerification(LiveCopyPIDVerification):
    fixture_mode = False

    def load_binding(self):
        self.binding = json.loads(read_regular(self.args.prior_binding, 1024*1024))
        self.verification_directory = validate_binding(self.binding, self.args.target)
        # Explicit absence of carried proof: both fixture checks must execute again.
        self.prior = dict(receipt_hash=None, recipe_hash=None)

    def prepare(self):
        self.load_binding()
        CopyPIDVerification.prepare(self)
        self.fixture_provenance = dict(self.provenance)
        LiveCopyPIDVerification.prepare(self)
        # Both stages use the final shared helpers; attribute their actual bytes.
        self.fixture_provenance.update(receiver_sha256=sha256(self.receiver_binary),
            capture_sha256=sha256(self.capture_binary))
        atomic(self.output/'build-provenance.json', self.fixture_provenance)
        self.provenance['fresh_fixture'] = self.fixture_provenance
        self.provenance['evidence_mode'] = 'fresh_fixture_and_live_same_candidate'
        atomic(self.output/'live-build-provenance.json', self.provenance)

    def begin_native(self):
        directory = validate_binding(self.binding, self.args.target)
        if self.output.parent != directory/'attempts' or not re.fullmatch(r'[a-f0-9]{24}', self.output.name):
            raise VerificationBlocked('Fresh native execution requires its protected verification attempt.')
        record = json.loads(read_regular(directory/'recipe.json', 1024*1024))
        definition = record['definition']
        journal = json.loads(read_regular(self.output/'journal.json', 1024*1024))
        if (digest(definition) != record['recipe_hash'] or definition.get('id') != 'native-refresh-copy-pid'
                or definition.get('candidate') != self.binding['candidate']
                or definition.get('definition_digest') != self.binding['definition_digest']
                or definition.get('files', {}).get('fresh_binding.json') != sha256(self.args.prior_binding)
                or journal.get('status') != 'running' or journal.get('attempt_id') != self.output.name
                or journal.get('recipe_hash') != record['recipe_hash']
                or journal.get('candidate') != self.binding['candidate']
                or journal.get('blocker_hash') != definition.get('blocker_hash')):
            raise VerificationBlocked('Fresh native execution does not match the registered running recipe.')
        bundle = directory/'bundles'/record['recipe_hash']
        if (Path(__file__).resolve().parent != bundle.resolve()
                or any(sha256(bundle/name) != expected for name, expected in definition['files'].items())
                or sha256(Path(definition['executable']['path'])) != definition['executable']['sha256']):
            raise VerificationBlocked('Frozen fresh verification helper or executable changed.')
        self.fixture_mode = True
        self.feedback_step, self.feedback_prefix = 'native-feedback', 'fixture'
        self.feedback_subject = 'Synthetic fixture row'
        try:
            CopyPIDVerification.execute_native(self)
        finally:
            if self.app:
                self.stop(self.app)
            self.fixture_mode = False
            self.feedback_step, self.feedback_prefix = 'live-native-feedback', 'live'
            self.feedback_subject = 'Owned live row'
        passed = {item['id'] for item in self.observations if item['status'] == 'passed'}
        if not {'native-paste', 'native-feedback'} <= passed:
            raise VerificationBlocked('Fresh fixture proof must pass before starting live verification.')

    def feedback_pid(self):
        return 991102 if self.fixture_mode else super().feedback_pid()

    def feedback_identity(self):
        if self.fixture_mode:
            return dict(fixture_pid=991102, fixture_app_pid=self.app.pid, synthetic=True, assigned_port=3000)
        return super().feedback_identity()

    def live_identity(self):
        if self.fixture_mode:
            if not self.app or self.app.poll() is not None:
                raise VerificationBlocked('The owned fixture application exited.')
            return
        return super().live_identity()

    def classify_feedback(self, ocr):
        if self.fixture_mode:
            return classify(ocr['lines'], feedback=True)
        return super().classify_feedback(ocr)

    def wait_timed_feedback(self, take):
        if not self.fixture_mode:
            return super().wait_timed_feedback(take)
        self.progress(self.feedback_step, f'Start fixture feedback recording ({take["number"]}/3)',
            'Start recording, wait for the click-now message, then click Copy PID on fixture row 991102 once. '
            'Leave the second matching row alone; it must keep Copy PID. No paste or countdown is needed.',
            extra=self._timing_details(take))
        while True:
            command = self.checkpoint()
            self.live_identity()
            if command and command.get('step') == self.feedback_step and command.get('action') == 'capture':
                return
            import time
            time.sleep(.10)

    def verify_fixture_feedback(self):
        self.verify_live_feedback()

    def finish(self, status, summary):
        if hasattr(self, 'fixture_provenance'):
            try:
                if sha256(self.fixture_binary) != self.fixture_provenance['fixture_binary_sha256']:
                    status, summary = 'blocked', 'Prepared fixture executable changed.'
            except OSError:
                status, summary = 'blocked', 'Prepared fixture executable could not be verified.'
        return super().finish(status, summary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cargo', required=True)
    parser.add_argument('--binding', type=Path, required=True)
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--timeout-seconds', type=int, default=1500)
    args = parser.parse_args(argv)
    if not 60 <= args.timeout_seconds <= 1500:
        parser.error('Timeout must be 60–1500 seconds.')
    args.prior_binding = args.binding
    run = RefreshCopyPIDVerification(args)
    def stopped(_number, _frame):
        raise Cancelled('Fresh verification cancelled; owned resources are closing.')
    previous = {number: signal.signal(number, stopped) for number in (signal.SIGTERM, signal.SIGINT)}
    try:
        try:
            run.prepare()
            if args.prepare_only:
                atomic(run.output/'preparation.json', dict(status='prepared_not_verified', provenance=run.provenance))
                return run.finish('blocked', 'Preparation only; no native app, listener, capture or clipboard action executed.')
            run.execute_native()
            return run.finish('passed', 'Fresh fixture and actual live-process paste and feedback verified for the updated candidate. QA remains separate.')
        except Cancelled as error:
            return run.finish('cancelled', str(error))
        except (VerificationBlocked, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            return run.finish('blocked', str(error)[:1500])
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


if __name__ == '__main__':
    raise SystemExit(main())
