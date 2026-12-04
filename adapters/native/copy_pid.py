#!/usr/bin/env python3
"""Bounded native fixture verification; preparation never opens an app/clipboard.

The compiled fixture includes candidate GUI bytes verbatim. It supplies test data,
not an OS process named 991102. Actual execution requires reviewed native effects.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

if __package__:
    from .port_filter import GuidedPortVerification, VerificationBlocked, Cancelled, atomic, sha256
else:
    from port_filter import GuidedPortVerification, VerificationBlocked, Cancelled, atomic, sha256

CHECKS = ('native-paste', 'native-feedback')
ROOT = Path(__file__).resolve().parent


def snapshot(*, feedback=False):
    """The candidate's port_fixture data; feedback adds its second matching row."""
    rows = [(991101, 'npm', None, []), (991102, 'custom-server', 991101, [3000, 8080]),
            (991103, 'helper', 991101, []), (991104, 'node', None, [3000 if feedback else 13000]),
            (991105, 'node', None, [5173]), (3000, 'node', None, []),
            (991106, 'node', None, []), (991107, 'node', None, [])]
    processes = []
    for pid, name, parent, ports in rows:
        processes.append(dict(identity=dict(pid=pid, started=100, executable=f'/test/{name}',
            command=[name] + (['3000'] if pid == 991107 else []), uid=501), name=name,
            cwd='/workspace/3000' if pid == 991106 else '/workspace/café-web', parent=parent,
            ancestors=[dict(pid=50, name='codex')], agent='Codex',
            listeners=[dict(address=f'127.0.0.1:{port}', port=port) for port in ports],
            development=name != 'custom-server', memory_bytes=10485760, age_seconds=95))
    return dict(processes=processes, warnings=[], scanned_at=200)


def classify(lines, *, feedback):
    """Exact labels plus PID/row geometry, never just a matching prose string."""
    if not isinstance(lines, list) or len(lines) > 160:
        raise VerificationBlocked('Native OCR rows are missing or oversized.')
    rows = [r for r in lines if isinstance(r, dict) and isinstance(r.get('text'), str)
            and type(r.get('confidence')) in (int, float) and .85 <= r['confidence'] <= 1
            and all(type(r.get(key)) in (int, float) and math.isfinite(r[key]) and 0 <= r[key] <= 1
                    for key in ('x', 'y', 'width', 'height')) and r['height'] > 0]
    text = '\n'.join(r['text'] for r in rows)
    if not re.search(r'(?i)\bport\s*:?\s*3000\b', text):
        raise VerificationBlocked('The observed native Port 3000 control is missing.')
    owners = [r for r in rows if re.search(r'\b991102\b', r['text'])]
    copied = [r for r in rows if r['text'].strip() == 'Copied']
    normal = [r for r in rows if r['text'].strip() == 'Copy PID']
    if not owners or len(copied) > 1:
        raise VerificationBlocked('The exact fixture owner or unique copied row was not observed.')
    if copied:
        label = copied[0]
        if not any(owner['x'] < label['x'] and abs(owner['y'] - label['y'])
                   <= max(owner['height'], label['height']) * 1.5 for owner in owners):
            raise VerificationBlocked('Copied was not observed on fixture row 991102.')
        if len(normal) != (1 if feedback else 0):
            raise VerificationBlocked('Other native copy controls changed or were not observed.')
        return 'copied'
    if len(normal) != (2 if feedback else 1):
        raise VerificationBlocked('Native fixture Copy PID controls were not observed.')
    return 'normal'


def feedback_interval(samples):
    """Bracket actual capture times; reject ambiguity rather than infer a timer."""
    if not isinstance(samples, list) or not 4 <= len(samples) <= 80:
        raise VerificationBlocked('A bounded native frame sequence is required.')
    for i, sample in enumerate(samples):
        if not isinstance(sample, dict) or not {'before', 'after', 'state'} <= sample.keys():
            raise VerificationBlocked('Native capture sample fields are incomplete.')
        a, b = sample['before'], sample['after']
        if (type(a) not in (int, float) or type(b) not in (int, float)
                or not math.isfinite(a) or not math.isfinite(b) or a > b or b-a > .45
                or sample['state'] not in {'normal', 'copied'}
                or (i and (a < samples[i-1]['after'] or b-samples[i-1]['before'] > .65))):
            raise VerificationBlocked('Native capture timing is missing, slow or discontinuous.')
    indexes = [i for i, s in enumerate(samples) if s['state'] == 'copied']
    if not indexes or indexes != list(range(indexes[0], indexes[-1]+1)):
        raise VerificationBlocked('One uninterrupted native Copied interval was not observed.')
    first, last = indexes[0], indexes[-1]
    if first == 0 or last == len(samples)-1:
        raise VerificationBlocked('Both native label transitions must be captured.')
    lower = samples[last]['before'] - samples[first]['after']
    upper = samples[last+1]['after'] - samples[first-1]['before']
    if not (1.5 <= lower <= 2 <= upper <= 2.5 and upper-lower <= .8):
        raise VerificationBlocked('The captured label interval does not tightly bracket two seconds.')
    return dict(lower_seconds=lower, upper_seconds=upper,
                frames=[first-1, first, last, last+1], sample_count=len(samples))


class CopyPIDVerification(GuidedPortVerification):
    command_poll_interval = 0.02
    def prepare(self):
        if sys.platform != 'darwin':
            raise VerificationBlocked('Native fixture compilation requires macOS.')
        self.progress('prepare', 'Preparing reviewed native verification',
                      'Offline compilation only; no native window or clipboard access yet.', running=True)
        self.build_root = self.output / 'fixture-build'
        self.build_root.mkdir()
        source = self.args.target.resolve()
        inputs = [source/'Cargo.toml', source/'Cargo.lock'] + sorted((source/'src').rglob('*'))
        files = [p for p in inputs if p.is_file()]
        if (source/'src').is_symlink() or any(p.is_symlink() for p in inputs) or not (source/'src/gui.rs').is_file():
            raise VerificationBlocked('Candidate build inputs must be ordinary source files.')
        if len(files) > 1000 or sum(p.stat().st_size for p in files) > 20*1024*1024:
            raise VerificationBlocked('Candidate fixture source exceeds the reviewed copy bound.')
        hashes = {str(p.relative_to(source)): sha256(p) for p in files}
        shutil.copytree(source/'src', self.build_root/'src')
        for name in ('Cargo.toml', 'Cargo.lock'):
            shutil.copyfile(source/name, self.build_root/name)
        original_manifest = (self.build_root/'Cargo.toml').read_text()
        (self.build_root/'Cargo.toml').write_text(original_manifest + '\n[[bin]]\nname = "native-copy-pid-fixture"\npath = "fixture.rs"\n')
        shutil.copyfile(ROOT/'copy_pid_fixture.rs', self.build_root/'fixture.rs')
        self.fixture_binary = self.build_root/'target/debug/native-copy-pid-fixture'
        argv = [self.args.cargo, 'build', '--locked', '--offline', '--bin', 'native-copy-pid-fixture']
        self.command(argv, cwd=self.build_root, timeout=420, output=self.output/'fixture-build.txt')
        if any(sha256(source/name) != value or sha256(self.build_root/name) != value
               for name, value in hashes.items() if name != 'Cargo.toml'):
            raise VerificationBlocked('Candidate source changed during fixture preparation.')
        if sha256(source/'Cargo.toml') != hashes['Cargo.toml']:
            raise VerificationBlocked('Candidate manifest changed during fixture preparation.')
        self.receiver_binary = self.output/'copy-pid-receiver'
        self.command(['/usr/bin/swiftc', '-module-cache-path', str(self.output/'swift-cache'),
                      str(ROOT/'copy_pid_receiver.swift'), '-o', str(self.receiver_binary)],
                     timeout=180, output=self.output/'receiver-build.txt')
        self.command([str(self.receiver_binary), '--self-test'], timeout=10,
                     output=self.output/'receiver-self-test.txt')
        self.capture_binary = self.output/'native-capture'
        self.command(['/usr/bin/swiftc', '-module-cache-path', str(self.output/'swift-cache'),
                      str(ROOT/'macos_capture.swift'), '-o', str(self.capture_binary)],
                     timeout=180, output=self.output/'capture-build.txt')
        self.provenance = dict(candidate_inputs=hashes, wrapper_sha256=sha256(ROOT/'copy_pid_fixture.rs'),
            fixture_binary_sha256=sha256(self.fixture_binary), receiver_sha256=sha256(self.receiver_binary),
            capture_sha256=sha256(self.capture_binary), build_argv=argv,
            fixture_manifest_sha256=sha256(self.build_root/'Cargo.toml'),
            attribution='Native synthetic-fixture harness; candidate GUI included byte for byte. Not live OS PID discovery.')
        for feedback in (False, True):
            atomic(self.output/('feedback-fixture.json' if feedback else 'paste-fixture.json'), snapshot(feedback=feedback))
        atomic(self.output/'build-provenance.json', self.provenance)
        for name in ('build-provenance.json', 'paste-fixture.json', 'feedback-fixture.json', 'receiver-self-test.txt'):
            self.artifact(self.output/name, 'Reviewed fixture build/data attribution; no native behavior observed during preparation')

    def launch(self, argv):
        log = (self.output/'owned-process-output.txt').open('ab')
        try:
            process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        finally:
            log.close()
        self.children.append(process)
        return process

    def window(self, process):
        limit = time.monotonic()+15
        while time.monotonic() < limit:
            self.checkpoint()
            if process.poll() is not None:
                raise VerificationBlocked('An owned native window exited.')
            value = self.helper('window', process.pid)
            if value.get('available') and value.get('owner_pid') == process.pid:
                return value
            time.sleep(.15)
        raise VerificationBlocked('The owned native window was not found.')

    def frame(self, name, window):
        if window.get('owner_pid') != self.app.pid or self.app.poll() is not None:
            raise VerificationBlocked('The owned fixture application exited.')
        current = self.helper('window', self.app.pid)
        if current.get('owner_pid') != self.app.pid or current.get('window_id') != window['window_id']:
            raise VerificationBlocked('Owned fixture window identity changed; no capture is allowed.')
        image = self.output/(name+'.png')
        before = time.monotonic()
        self.command(['/usr/sbin/screencapture', '-x', '-o', '-l', str(window['window_id']), str(image)],
                     timeout=2, output=self.output/'capture-command.txt')
        after = time.monotonic()
        current = self.helper('window', self.app.pid)
        if (self.app.poll() is not None or current.get('owner_pid') != self.app.pid
                or current.get('window_id') != window['window_id']):
            image.unlink(missing_ok=True)
            raise VerificationBlocked('Owned fixture window changed during capture; the frame was discarded.')
        return dict(before=before, after=after, path=image.name, sha256=sha256(image))

    def wait_check(self, step, title, instruction):
        self.progress(step, title, instruction)
        while True:
            command = self.checkpoint()
            if command and command.get('step') == step and command.get('action') in {'capture', 'next'}:
                return
            if self.app and self.app.poll() is not None:
                raise VerificationBlocked('The owned fixture application exited.')
            time.sleep(.1)

    def execute_native(self):
        capabilities = self.helper('preflight')
        if not capabilities.get('screen_capture'):
            raise VerificationBlocked('Screenshot permission is missing. No permission is requested automatically; review macOS recording permission and retry.')
        self.receiver = self.launch([str(self.receiver_binary), str(self.output/'paste-decision.json')])
        self.window(self.receiver)  # Baseline metadata was read before user copies.
        self.app = self.launch([str(self.fixture_binary), str(self.output/'paste-fixture.json')])
        owned = self.window(self.app)
        first = self.frame('paste-owner-before', owned)
        ocr = self.helper('ocr', self.output/first['path'])
        if classify(ocr['lines'], feedback=False) != 'normal':
            raise VerificationBlocked('The original fixture was not ready before copying.')
        self.artifact(self.output/first['path'], 'Owned native fixture before Copy PID, owner 991102 and port 3000')
        last_paste_check = ''
        while True:
            self.wait_check('native-paste', 'Copy and paste the fixture PID',
                'In COPY PID VERIFICATION FIXTURE, click Copy PID on row 991102. This replaces your clipboard with fixture text. In the dedicated paste destination, press Command-V or Paste copied PID. Then Check this step here. Do not copy elsewhere or operate stop/refresh controls. Unexpected text is discarded, never displayed or saved.' + last_paste_check)
            if self.receiver.poll() is not None:
                raise VerificationBlocked('The dedicated paste destination exited. Retry verification with fresh owned windows.')
            receiver_window = self.helper('window', self.receiver.pid)
            if not receiver_window.get('available') or receiver_window.get('owner_pid') != self.receiver.pid:
                raise VerificationBlocked('The dedicated paste destination window closed. Retry with fresh owned windows.')
            path = self.output/'paste-decision.json'
            decision = json.loads(path.read_text()) if path.exists() else {}
            if decision.get('status') == 'matched' and decision.get('user_paste') is True and decision.get('expected_utf8') == [57,57,49,49,48,50]:
                break
            last_paste_check = ' Last check: no exact guarded native paste was recorded. Click Copy PID again in the fixture, paste in the dedicated destination, then Check this step.'
        self.stop(self.receiver)
        path = self.output/'native-paste-observation.json'
        atomic(path, dict(decision=decision, fixture_owner_pid=self.app.pid,
                         fixture_binary_sha256=sha256(self.fixture_binary),
                         receiver_sha256=sha256(self.receiver_binary)))
        self.artifact(path, 'Guarded user-initiated native paste matched exact six fixture bytes; no unexpected text retained')
        self.observations.append(dict(id='native-paste', status='passed', evidence='User-initiated native paste from the unmodified candidate GUI fixture produced exactly six UTF-8 bytes for 991102, with no prefix/space/newline. Native synthetic fixture, not an OS process with that PID.'))
        self.stop(self.app)
        self.app = self.launch([str(self.fixture_binary), str(self.output/'feedback-fixture.json')])
        self.verify_fixture_feedback()

    def verify_fixture_feedback(self):
        owned = self.window(self.app)
        last_feedback_check = ''
        while True:
            self.wait_check('native-feedback', 'Observe the native two-second feedback',
                'Check this step starts an eight-second owned-window capture. Then switch to the fixture, wait one second, and click Copy PID on row 991102 ONCE. Leave both rows visible and wait. Do not click the other row, refresh or change filters. Only the fixture window is captured, never the paste destination or desktop.' + last_feedback_check)
            self.progress('native-feedback', 'Capturing the native label transitions', 'Switch to the fixture now; wait one second, click Copy PID on 991102 once, and leave the window visible.', running=True)
            samples = []; until = time.monotonic()+8
            while time.monotonic() < until and len(samples) < 80:
                self.checkpoint()
                sample = self.frame(f'feedback-{len(samples):02}', owned); samples.append(sample)
                time.sleep(.08)
            try:
                for sample in samples:
                    ocr = self.helper('ocr', self.output/sample['path'])
                    sample['lines'] = ocr['lines']
                    sample['state'] = classify(ocr['lines'], feedback=True)
                result = feedback_interval(samples)
            except VerificationBlocked:
                # Retry only on explicit Check; no interval is invented.
                last_feedback_check = ' Last check: the native frames did not prove both transitions tightly around two seconds. Check again to start a fresh capture, wait one second and click row 991102 once.'
                continue
            break
        atomic(self.output/'feedback-observations.json', dict(samples=samples, interval=result))
        self.artifact(self.output/'feedback-observations.json', 'Timestamped native OCR/frame hashes and bounded interval uncertainty')
        for index in result['frames']:
            self.artifact(self.output/samples[index]['path'], 'Owned native frame bracketing the observed two-second feedback')
        self.observations.append(dict(id='native-feedback', status='passed', evidence=f"Owned native frames show only row 991102 Copied, other matching row Copy PID, then both Copy PID. Observed duration bracket {result['lower_seconds']:.3f}–{result['upper_seconds']:.3f}s contains two seconds; no test clock or repaint override."))

    def finish(self, status, summary):
        errors = []
        for child in reversed(self.children):
            try:
                self.stop(child)
            except (OSError, subprocess.TimeoutExpired):
                errors.append('Owned process teardown not confirmed')
        if errors:
            status, summary = 'blocked', 'Owned process cleanup needs operator review.'
        present = {row['id'] for row in self.observations}
        for check in CHECKS:
            if check not in present:
                self.observations.append(dict(id=check, status='blocked', evidence=summary))
        atomic(self.output/'native-copy-provenance.json', dict(provenance=self.provenance, cleanup=self.cleanup, errors=errors))
        self.artifact(self.output/'native-copy-provenance.json', 'Build attribution and checked owned process teardown')
        atomic(self.output/'report.json', dict(status=status, summary=summary, observations=self.observations, artifacts=self.artifacts,
            permission_help='Actual verification uses the macOS desktop and existing screenshot permission. User Copy PID changes the clipboard; only an explicit guarded paste is read. No Accessibility input or permission grant is performed.'))
        self.progress('finished', 'Verification finished', summary, running=True)
        return 0 if status == 'passed' else 2


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--target', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--cargo', required=True)
    p.add_argument('--prepare-only', action='store_true')
    p.add_argument('--timeout-seconds', type=int, default=1200)
    args = p.parse_args(argv)
    if not 60 <= args.timeout_seconds <= 1500:
        p.error('Timeout must be 60–1500 seconds')
    run = CopyPIDVerification(args)
    status, summary = 'blocked', 'Native verification did not finish.'
    try:
        run.prepare()
        if args.prepare_only:
            atomic(run.output/'preparation.json', dict(status='prepared', native_executed=False, provenance=run.provenance))
            # Preparation cannot become a native verification pass.
            return run.finish('blocked', 'Preparation passed; native behaviors are not yet observed. Review helper effects before execution.')
        run.execute_native()
        status, summary = 'passed', 'Exact native fixture paste and captured two-second row feedback observed; independent QA and acceptance remain separate.'
    except Cancelled:
        status, summary = 'cancelled', 'Native verification cancelled; owned processes closed.'
    except (VerificationBlocked, OSError, ValueError, KeyError, TypeError) as error:
        summary = str(error)[:1500]
    return run.finish(status, summary)


if __name__ == '__main__':
    raise SystemExit(main())
