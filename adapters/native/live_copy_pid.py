#!/usr/bin/env python3
"""Guided live Copy PID prerequisite over an unchanged candidate and owned OS PID.

Preparation compiles only. Native execution requires separately reviewed effects:
user Copy PID replaces clipboard; only user-triggered guarded paste is read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import socket
import stat
import subprocess
import sys
import time

if __package__:
    from .copy_pid import CopyPIDVerification, feedback_interval
    from .port_filter import VerificationBlocked, Cancelled, atomic, sha256, has_pid, observed_filters, observed_owner
else:
    from copy_pid import CopyPIDVerification, feedback_interval
    from port_filter import VerificationBlocked, Cancelled, atomic, sha256, has_pid, observed_filters, observed_owner

ROOT = Path(__file__).resolve().parent
CHECKS = ('native-paste', 'native-feedback', 'live-owner-match', 'live-native-paste', 'live-native-feedback')
MAX_FILE = 20 * 1024 * 1024
MAX_PRIOR_BYTES = 100 * 1024 * 1024


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read_regular(path, maximum=MAX_FILE):
    path = Path(path).absolute()
    descriptor = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            os.close(descriptor); descriptor = child
        file_descriptor = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
        with os.fdopen(file_descriptor, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
                raise VerificationBlocked('Verification input is not a bounded regular file.')
            return stream.read(maximum + 1)
    finally:
        os.close(descriptor)


def source_fingerprint(target):
    # Same reviewed identity contract as delivery.work; no configured fsmonitor.
    prefix = ['git', '-c', 'core.fsmonitor=false', '-C', str(target)]
    head = subprocess.run([*prefix, 'rev-parse', '--verify', 'HEAD'], capture_output=True, timeout=10)
    value = hashlib.sha256(head.stdout.strip() if head.returncode == 0 else b'UNBORN')
    names = subprocess.check_output([*prefix, 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], timeout=10)
    for name in sorted(set(names.split(b'\0')) - {b''}):
        path = target / os.fsdecode(name); value.update(name + b'\0')
        if not path.exists() and not path.is_symlink():
            value.update(b'deleted\0'); continue
        value.update(str(stat.S_IMODE(path.lstat().st_mode)).encode() + b'\0')
        if path.is_symlink():
            value.update(b'symlink\0' + os.fsencode(os.readlink(path)))
        elif path.is_file():
            with path.open('rb') as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b''): value.update(block)
        else:
            raise VerificationBlocked('Unsupported candidate source entry.')
        value.update(b'\0')
    return value.hexdigest()


def relative_path(value):
    if not isinstance(value, str) or not value or '\0' in value:
        raise VerificationBlocked('Prior evidence path is invalid.')
    path = Path(value)
    if path.is_absolute() or any(part in {'.', '..'} for part in path.parts) or str(path) != value:
        raise VerificationBlocked('Prior evidence path escapes its protected attempt.')
    return path


def validate_prior(binding, target, *, copy_to=None):
    required = {'schema_version', 'target', 'run_id', 'candidate', 'definition_digest',
                'recipe_record', 'receipt_record', 'attempt_directory', 'bundle_directory'}
    if not isinstance(binding, dict) or set(binding) != required or binding['schema_version'] != 1:
        raise VerificationBlocked('Supply the exact reviewed prior-evidence binding.')
    target = target.resolve()
    if binding['target'] != str(target) or source_fingerprint(target) != binding['candidate']:
        raise VerificationBlocked('Prior evidence does not belong to this unchanged candidate.')
    run_id = binding['run_id']
    if not isinstance(run_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}', run_id):
        raise VerificationBlocked('Prior run identity is invalid.')
    recipe_record, receipt_record = binding['recipe_record'], binding['receipt_record']
    recipe, receipt = recipe_record['definition'], receipt_record['receipt']
    if (digest(recipe) != recipe_record['recipe_hash'] or digest(receipt) != receipt_record['receipt_hash']
            or receipt['recipe_hash'] != recipe_record['recipe_hash']
            or recipe['candidate'] != binding['candidate'] or receipt['candidate'] != binding['candidate']
            or recipe['definition_digest'] != binding['definition_digest'] or receipt['definition_digest'] != binding['definition_digest']
            or recipe['blocker_hash'] != receipt['blocker_hash'] or receipt['report']['status'] != 'passed'):
        raise VerificationBlocked('Prior recipe, receipt or candidate identity changed.')
    observed = receipt['report']['observations']
    if (not isinstance(observed, list) or len(observed) != 2 or {item['id'] for item in observed} != set(CHECKS[:2])
            or any(item['status'] != 'passed' for item in observed)):
        raise VerificationBlocked('Both original native fixture observations must remain passed.')
    attempt_id = receipt['attempt_id']
    if not isinstance(attempt_id, str) or not re.fullmatch(r'[a-f0-9]{24}', attempt_id):
        raise VerificationBlocked('Prior attempt identity is invalid.')
    git_dir = Path(subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-C', str(target),
                                          'rev-parse', '--path-format=absolute', '--git-dir'], text=True, timeout=10).strip())
    directory = git_dir / 'delivery-work' / run_id / 'verification'
    current = json.loads(read_regular(directory.parent/'state.json', 1024 * 1024))
    if (current.get('target') != binding['target'] or current.get('run_id') != run_id
            or current.get('expected_fingerprint') != binding['candidate']
            or current.get('definition_digest') != binding['definition_digest']
            or digest(current.get('definition')) != binding['definition_digest']):
        raise VerificationBlocked('Current protected run definition or candidate does not match the prior binding.')
    attempt, bundle = directory/'attempts'/attempt_id, directory/'bundles'/recipe_record['recipe_hash']
    if binding['attempt_directory'] != str(attempt) or binding['bundle_directory'] != str(bundle):
        raise VerificationBlocked('Prior evidence is not in this run’s protected attempt and bundle.')
    if json.loads(read_regular(attempt/'receipt.json', 1024 * 1024)) != receipt_record:
        raise VerificationBlocked('Protected prior receipt changed.')
    # Validate the frozen recipe bytes and interpreter, not current mutable source helpers.
    executable = recipe['executable']
    if hashlib.sha256(read_regular(Path(executable['path']))).hexdigest() != executable['sha256']:
        raise VerificationBlocked('Prior verification executable changed.')
    for name, expected in recipe['files'].items():
        if hashlib.sha256(read_regular(bundle/relative_path(name))).hexdigest() != expected:
            raise VerificationBlocked('A frozen prior helper changed.')
    artifacts = receipt['report']['artifacts']
    if not isinstance(artifacts, list) or not 1 <= len(artifacts) <= 12:
        raise VerificationBlocked('Prior evidence exceeds the twelve-artifact carry-forward bound.')
    results, total, names = [], 0, set()
    for item in artifacts:
        relative = relative_path(item['path'])
        if str(relative) in names:
            raise VerificationBlocked('Duplicate prior evidence artifact.')
        names.add(str(relative)); data = read_regular(attempt/relative); total += len(data)
        if total > MAX_PRIOR_BYTES or hashlib.sha256(data).hexdigest() != item['sha256']:
            raise VerificationBlocked('Prior evidence bytes changed or exceed the copy bound.')
        destination = Path('prior')/relative
        if copy_to is not None:
            path = copy_to/destination; path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as stream: stream.write(data)
            path.chmod(0o400)
        results.append(dict(path=str(destination), sha256=item['sha256'], description='Preserved prior native fixture evidence: '+item['description']))
    return dict(observations=[dict(item) for item in observed], artifacts=results,
                receipt_hash=receipt_record['receipt_hash'], recipe_hash=recipe_record['recipe_hash'],
                candidate=binding['candidate'], definition_digest=binding['definition_digest'])


def matched_paste(decision, expected_pid):
    if type(expected_pid) is not int or expected_pid <= 0 or not isinstance(decision, dict):
        return None
    at = decision.get('at')
    expected = list(str(expected_pid).encode())
    if (decision.get('status') != 'matched' or decision.get('user_paste') is not True
            or decision.get('expected_utf8') != expected or type(at) not in (int, float) or not math.isfinite(at)):
        return None
    # Persist only trusted expected bytes and the validated decision fields.
    return dict(status='matched', user_paste=True, expected_utf8=expected, at=at)


def classify_live(lines, *, pid, port, control_pid, marker, query_lines):
    if (type(pid) is not int or pid <= 0 or type(port) is not int or not 1 <= port <= 65535
            or type(control_pid) is not int or control_pid <= 0 or pid == control_pid
            or not isinstance(lines, list) or len(lines) > 160):
        raise VerificationBlocked('Live native ownership inputs are invalid.')
    rows = [row for row in lines if isinstance(row, dict) and isinstance(row.get('text'), str)
            and type(row.get('confidence')) in (int, float) and .8 <= row['confidence'] <= 1
            and all(type(row.get(key)) in (int, float) and math.isfinite(row[key]) and 0 <= row[key] <= 1
                    for key in ('x', 'y', 'width', 'height')) and row['height'] > 0]
    text = '\n'.join(row['text'] for row in rows)
    if (not observed_filters(text, query_lines, marker, port)
            or not observed_owner(text, pid, port, control_pid, paused=True)):
        raise VerificationBlocked('Exact query/port, paused Live and owned OS PID were not observed together.')
    owners = [row for row in rows if has_pid(row['text'], pid)]
    normal = [row for row in rows if row['text'] == 'Copy PID']
    copied = [row for row in rows if row['text'] == 'Copied']
    if len(owners) != 1 or len(normal) + len(copied) != 1:
        raise VerificationBlocked('One exact owned live row and Copy PID control must be observed.')
    button = (copied or normal)[0]; owner = owners[0]
    if not (button['x'] > owner['x'] and abs(button['y']-owner['y']) <= 1.5*max(button['height'], owner['height'])):
        raise VerificationBlocked('Native Copy PID feedback is not on the owned live row.')
    return 'copied' if copied else 'normal'


FEEDBACK_TAKES = 3
FEEDBACK_SECONDS = 8
FEEDBACK_FRAMES = 80
FEEDBACK_PERIOD = .10
MAX_FEEDBACK_JSON = 8 * 1024 * 1024
MAX_FRAME_OCR = 24 * 1024


def feedback_diagnosis(samples, *, started=None, deadline=None):
    """Explain an unchanged acceptance predicate; diagnostics cannot grant pass."""
    if started is not None:
        outside = [index for index, sample in enumerate(samples) if isinstance(sample, dict)
                   and type(sample.get('before')) in (int, float) and type(sample.get('after')) in (int, float)
                   and (sample['before'] < started or sample['after'] > deadline)]
        if outside:
            timing = feedback_diagnosis(samples)
            return dict(category='measurement_uncertainty', retry=True, interval=timing.get('interval'),
                        timing_category=timing['category'], outside_window=outside,
                        error='An actual capture crossed the eight-second measurement window. All real timestamps and images were retained; this take cannot pass.')
    try:
        interval = feedback_interval(samples)
        return dict(category='passed', retry=False, interval=interval, error='')
    except VerificationBlocked as error:
        reason = str(error)
    quality = isinstance(samples, list) and 4 <= len(samples) <= 80
    if quality:
        for index, sample in enumerate(samples):
            if not isinstance(sample, dict): quality = False; break
            before, after = sample.get('before'), sample.get('after')
            if (type(before) not in (int, float) or type(after) not in (int, float)
                    or not math.isfinite(before) or not math.isfinite(after) or before > after or after-before > .45
                    or sample.get('state') not in {'normal', 'copied'}
                    or (index and (before < samples[index-1]['after'] or after-samples[index-1]['before'] > .65))):
                quality = False; break
    result = dict(category='measurement_uncertainty', retry=True, interval=None, error=reason)
    if quality:
        copied = [index for index, sample in enumerate(samples) if sample['state'] == 'copied']
        if not copied:
            result['category'] = 'user_action_unobserved'
        elif copied == list(range(copied[0], copied[-1]+1)) and copied[0] > 0 and copied[-1] < len(samples)-1:
            lower = samples[copied[-1]]['before']-samples[copied[0]]['after']
            upper = samples[copied[-1]+1]['after']-samples[copied[0]-1]['before']
            result['interval'] = dict(lower_seconds=lower, upper_seconds=upper)
            if upper-lower <= .8 and not lower <= 2 <= upper:
                result.update(category='observed_nonmatching_duration', retry=False)
        else:
            result['category'] = 'user_action_ambiguous'
    return result


class LiveCopyPIDVerification(CopyPIDVerification):
    feedback_step = 'live-native-feedback'
    feedback_prefix = 'live'
    feedback_subject = 'Owned live row'

    def load_binding(self):
        self.binding = json.loads(read_regular(self.args.prior_binding, 1024 * 1024))
        self.prior = validate_prior(self.binding, self.args.target)

    def feedback_pid(self):
        return self.target.pid

    def feedback_identity(self):
        return dict(owned_pid=self.target.pid, assigned_port=self.target_port)

    def classify_feedback(self, ocr):
        return classify_live(ocr['lines'], pid=self.target.pid, port=self.target_port,
            control_pid=self.control.pid, marker=self.query_marker, query_lines=ocr['query_lines'])

    def prepare(self):
        if sys.platform != 'darwin': raise VerificationBlocked('Native preparation requires macOS.')
        self.load_binding()
        self.build_root = self.output/'live-build'; self.build_root.mkdir()
        source = self.args.target.resolve()
        entries = [source/'Cargo.toml', source/'Cargo.lock', *sorted((source/'src').rglob('*'))]
        if len(entries) > 1000 or any(path.is_symlink() for path in entries):
            raise VerificationBlocked('Candidate build inputs must be bounded ordinary source files.')
        inputs, total = {}, 0
        for path in entries:
            if path.is_dir(): continue
            data = read_regular(path); total += len(data)
            if total > 20*1024*1024: raise VerificationBlocked('Candidate build inputs exceed twenty megabytes.')
            relative = path.relative_to(source); destination = self.build_root/relative
            destination.parent.mkdir(parents=True, exist_ok=True); destination.write_bytes(data)
            destination.chmod(stat.S_IMODE(path.lstat().st_mode)); inputs[str(relative)] = hashlib.sha256(data).hexdigest()
        argv = [self.args.cargo, 'build', '--locked', '--offline', '--bin', 'sherlock']
        env = os.environ.copy(); env['CARGO_TARGET_DIR'] = str(self.build_root/'target')
        self.command(argv, cwd=self.build_root, env=env, timeout=600, output=self.output/'live-candidate-build.txt')
        self.binary = self.build_root/'target/debug/sherlock'
        if not self.binary.is_file() or source_fingerprint(source) != self.binding['candidate']:
            raise VerificationBlocked('The unchanged live candidate was not built successfully.')
        for relative, expected in inputs.items():
            if sha256(self.build_root/relative) != expected or sha256(source/relative) != expected:
                raise VerificationBlocked('Candidate build inputs changed during preparation.')
        self.receiver_binary = self.output/'live-copy-pid-receiver'
        self.capture_binary = self.output/'native-capture'
        for name, binary in [('copy_pid_receiver.swift', self.receiver_binary), ('macos_capture.swift', self.capture_binary)]:
            self.command(['/usr/bin/swiftc', '-module-cache-path', str(self.output/'swift-cache'), str(ROOT/name), '-o', str(binary)],
                         timeout=180, output=self.output/(name+'.build.txt'))
        self.command([str(self.receiver_binary), '--self-test'], timeout=10, output=self.output/'receiver-self-test.txt')
        self.provenance = dict(candidate=self.binding['candidate'], definition_digest=self.binding['definition_digest'],
            candidate_inputs=inputs, build_argv=argv, binary_sha256=sha256(self.binary), receiver_sha256=sha256(self.receiver_binary),
            capture_sha256=sha256(self.capture_binary), prior_receipt_hash=self.prior['receipt_hash'], prior_recipe_hash=self.prior['recipe_hash'],
            attribution='Unmodified actual sherlock entrypoint compiled from exact candidate inputs. No synthetic App wrapper; runtime PID comes from an owned OS listener.')
        atomic(self.output/'live-build-provenance.json', self.provenance)

    def launch_owned(self, argv, *, env=None):
        with (self.output/'owned-process-output.txt').open('ab') as log:
            process = subprocess.Popen(argv, cwd=self.build_root, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        self.children.append(process); return process

    def live_identity(self):
        if self.target is None or self.target.poll() is not None: raise VerificationBlocked('The owned target process exited.')
        self.control_alive()
        try:
            with socket.create_connection(('127.0.0.1', self.target_port), timeout=1):
                pass
        except OSError as error:
            raise VerificationBlocked('The owned target listener is no longer listening on its assigned loopback port.') from error

    def capture(self, name):
        self.live_identity()
        owned = self.window(self.app)
        frame = self.frame(name, owned)
        ocr = self.helper('ocr', self.output/frame['path'])
        atomic(self.output/(name+'.json'), dict(window=owned, ocr=ocr, frame=frame,
                                               captured_at=time.time(), app_pid=self.app.pid))
        self.last_observation = '\n'.join(item.get('text', '') for item in ocr.get('lines', []))
        self.query_lines = ocr.get('query_lines', [])
        return self.last_observation

    def begin_native(self):
        expected = Path(self.binding['attempt_directory']).parent
        if self.output.parent != expected or not re.fullmatch(r'[a-f0-9]{24}', self.output.name):
            raise VerificationBlocked('Native execution requires this run’s protected reviewed verification attempt.')
        if self.output == Path(self.binding['attempt_directory']):
            raise VerificationBlocked('The original passed attempt cannot be reused or modified.')
        recipe_record = json.loads(read_regular(expected.parent/'recipe.json', 1024 * 1024))
        definition = recipe_record['definition']
        journal = json.loads(read_regular(self.output/'journal.json', 1024 * 1024))
        if (digest(definition) != recipe_record['recipe_hash'] or definition.get('id') != 'native-live-copy-pid'
                or definition.get('candidate') != self.binding['candidate']
                or definition.get('definition_digest') != self.binding['definition_digest']
                or definition.get('files', {}).get('prior_binding.json') != hashlib.sha256(read_regular(self.args.prior_binding, 1024 * 1024)).hexdigest()
                or journal.get('status') != 'running' or journal.get('attempt_id') != self.output.name
                or journal.get('recipe_hash') != recipe_record['recipe_hash']
                or journal.get('candidate') != self.binding['candidate']
                or journal.get('blocker_hash') != definition.get('blocker_hash')):
            raise VerificationBlocked('Native execution is not bound to the current reviewed live recipe and running attempt.')
        carried = validate_prior(self.binding, self.args.target, copy_to=self.output)
        self.observations.extend(carried['observations'])
        self.artifacts.extend(dict(path=item['path'], description=item['description']) for item in carried['artifacts'])
    def execute_native(self):
        self.begin_native()
        capabilities = self.helper('preflight'); self.provenance['desktop_capabilities'] = capabilities
        if not capabilities.get('screen_capture'): raise VerificationBlocked('Existing macOS screenshot permission is required; no permission is requested or granted.')
        self.target, self.target_port = self.server(); self.control, self.control_port = self.server()
        expected = str(self.target.pid)
        env = os.environ.copy(); env.update(SHERLOCK_UI_TEST_QUERY=self.query_marker, SHERLOCK_UI_TEST_SIZE='1120x740')
        self.app = self.launch_owned([str(self.binary), 'gui'], env=env)
        self.provenance.update(app_pid=self.app.pid, target_pid=self.target.pid, target_port=self.target_port,
                               control_pid=self.control.pid, control_port=self.control_port, query_marker=self.query_marker)
        self.cli(self.binary, self.target.pid)
        self.guided('live-owner-match', 'Observe actual controlled live owner',
            f'In the actual process-inspector app choose Processes view, keep search {self.query_marker}, Runtime All, Purpose All, set Port {self.target_port} and uncheck Live. '
            f'The single target row must show owned OS PID {self.target.pid}; control PID {self.control.pid} must be absent. Do not stop or refresh fixtures. Check step.',
            lambda text: observed_owner(text, self.target.pid, self.target_port, self.control.pid, paused=True))
        self.live_identity()
        self.observations.append(dict(id='live-owner-match', status='passed', evidence=f'Unmodified candidate GUI and CLI observed owned OS PID {self.target.pid} on assigned loopback port {self.target_port}; control {self.control.pid} excluded.'))
        self.receiver = self.launch_owned([str(self.receiver_binary), str(self.output/'live-paste-decision.json'), '--expected-pid', expected])
        self.window(self.receiver)  # Metadata baseline exists before deliberate copying.
        last = ''
        while True:
            self.wait_check('live-native-paste', 'Copy actual owned OS PID and paste',
                f'Click Copy PID on owned live row {expected}. This deliberately replaces the clipboard. In the dedicated destination press Command-V or Paste copied PID, then Check step. No other clipboard is read, restored or displayed. '+last)
            self.live_identity(); self.window(self.receiver)
            decision = json.loads(read_regular(self.output/'live-paste-decision.json', 4096)) if (self.output/'live-paste-decision.json').exists() else {}
            matched = matched_paste(decision, self.target.pid)
            if matched is not None:
                decision = matched
                break
            last = 'No exact guarded live PID paste has been recorded. Repeat the deliberate Copy PID and paste; unexpected payload is discarded.'
        self.stop(self.receiver)
        path = self.output/'live-native-paste.json'
        atomic(path, dict(decision=decision, owned_pid=self.target.pid, assigned_port=self.target_port, app_pid=self.app.pid,
                         binary_sha256=sha256(self.binary), receiver_sha256=sha256(self.receiver_binary)))
        self.artifact(path, 'Guarded explicit native paste of known owned OS PID; no unexpected text persisted')
        self.observations.append(dict(id='live-native-paste', status='passed', evidence=f'Explicit guarded native paste matched exact UTF-8 bytes of owned OS PID {expected}, while its listener remained alive on {self.target_port}.'))
        self.verify_live_feedback()

    def _save_feedback(self, diagnostics):
        data = json.dumps(diagnostics, ensure_ascii=False, indent=2).encode() + b'\n'
        if len(data) > MAX_FEEDBACK_JSON:
            # Keep all frame identity/time fields even on an internal size error.
            for take in diagnostics['attempts']:
                for sample in take['samples']:
                    sample.pop('ocr', None)
            diagnostics['diagnostic_error'] = 'OCR exceeded the bounded diagnostic size; no passing timing decision is permitted.'
            atomic(self.output/(self.feedback_prefix+'-feedback-observations.json'), diagnostics)
            raise VerificationBlocked(diagnostics['diagnostic_error'])
        atomic(self.output/(self.feedback_prefix+'-feedback-observations.json'), diagnostics)

    def _feedback_ocr(self, sample):
        raw = self.helper('ocr', self.output/sample['path'])
        ocr = dict(lines=raw.get('lines', []), query_lines=raw.get('query_lines', []))
        raw_bytes = json.dumps(ocr, ensure_ascii=False).encode()
        diagnostic = dict(ocr, raw_sha256=hashlib.sha256(raw_bytes).hexdigest(), truncated=False)
        if len(json.dumps(diagnostic, ensure_ascii=False).encode()) > MAX_FRAME_OCR:
            diagnostic = dict(lines=[dict(row, text=str(row.get('text',''))[:120]) for row in ocr['lines'][:160] if isinstance(row,dict)],
                query_lines=[str(value)[:200] for value in ocr['query_lines'][:8]],
                raw_sha256=hashlib.sha256(raw_bytes).hexdigest(), truncated=True, original_bytes=len(raw_bytes))
            while len(json.dumps(diagnostic, ensure_ascii=False).encode()) > MAX_FRAME_OCR and diagnostic['lines']:
                diagnostic['lines'].pop()
        sample['ocr'] = diagnostic
        sample['ocr_status'] = 'recorded'
        sample['state'] = self.classify_feedback(ocr)

    def _timing_details(self, take):
        details = {'capture_mode':'timed', 'take':take['number'], 'max_takes':FEEDBACK_TAKES,
                   'last_check':take.get('retry_explanation','')[:300]}
        passed = {item.get('id') for item in self.observations if item.get('status') == 'passed'}
        if {'live-owner-match', 'live-native-paste'} <= passed:
            details['retained_checks'] = 'Live owner and exact native paste are retained; no repeated paste is required.'
        return details

    def wait_timed_feedback(self, take):
        expected = str(self.feedback_pid())
        self.progress(self.feedback_step, f'{"Start" if take["number"] == 1 else "Retry"} feedback recording ({take["number"]}/{FEEDBACK_TAKES})',
            f'When ready, start timing recording. The recorder confirms Copy PID is ready, then tells you to click Copy PID on owned row {expected} once. '
            'No countdown or paste step is needed. Leave Processes view, filters and window unchanged.',
            extra=self._timing_details(take))
        while True:
            command = self.checkpoint()
            if command and command.get('step') == self.feedback_step and command.get('action') == 'capture':
                return
            if self.app and self.app.poll() is not None:
                raise VerificationBlocked('The owned application exited before timing recording.')
            time.sleep(.10)

    def _feedback_take(self, take, diagnostics):
        expected = str(self.feedback_pid())
        try:
            # Let the already-verified paste feedback settle automatically, before
            # offering Start. This wait reads no clipboard and captures no frame.
            self.progress(self.feedback_step, 'Preparing the feedback recorder',
                'Previously completed checks are retained. Letting the previous label settle before recording.', running=True, extra=self._timing_details(take))
            take['settle_before'] = time.monotonic()
            until = take['settle_before'] + 2.1
            while time.monotonic() < until:
                self.checkpoint(); time.sleep(min(.10, max(0, until-time.monotonic())))
            take['settle_after'] = time.monotonic(); self.live_identity()
            owned = self.window(self.app)
            setup = self.frame(f'{self.feedback_prefix}-feedback-a{take["number"]:02}-setup', owned)
            setup['ocr_status'] = 'pending'; take['setup_sample'] = setup
            self._save_feedback(diagnostics)
            self._feedback_ocr(setup); self._save_feedback(diagnostics)
            if setup['state'] != 'normal':
                result = dict(category='user_action_ambiguous', retry=True, interval=None,
                              error='The pre-recording baseline was still Copied; the next take will settle and check it again.')
                take.update(status='review', decision=result); return result
            self.wait_timed_feedback(take)
            owned = self.window(self.app)
            started = time.monotonic(); next_due = started; largest_cycle = .5; take.update(status='capturing', started=started)
            self._save_feedback(diagnostics)
            while len(take['samples']) < FEEDBACK_FRAMES-1 and time.monotonic()-started < FEEDBACK_SECONDS:
                remaining = next_due-time.monotonic()
                if remaining > 0:
                    self.checkpoint(); time.sleep(min(remaining, max(0, FEEDBACK_SECONDS-(time.monotonic()-started))))
                if started+FEEDBACK_SECONDS-time.monotonic() < largest_cycle: break
                cycle_started = time.monotonic()
                self.checkpoint(); self.live_identity()
                sample = self.frame(f'{self.feedback_prefix}-feedback-a{take["number"]:02}-f{len(take["samples"]):02}', owned)
                sample['ocr_status'] = 'pending'
                take['samples'].append(sample); next_due = cycle_started + FEEDBACK_PERIOD
                self._save_feedback(diagnostics)
                largest_cycle = max(largest_cycle, time.monotonic()-cycle_started)
                take['largest_observed_cycle_seconds'] = largest_cycle
                if len(take['samples']) == 1:
                    # No Vision/OCR process runs inside the timed sampler. The
                    # separate confirmed-normal setup and this fresh captured
                    # baseline both precede the click-now instruction.
                    self.progress(self.feedback_step, 'Recording — click Copy PID now',
                        f'Recording {take["number"]}/{FEEDBACK_TAKES} is already running. Click Copy PID on {expected} once now, then leave the app visible. Do not paste or click again.', running=True, extra=self._timing_details(take))
            take['captured_until'] = time.monotonic(); take['status'] = 'reading_frames'
            self._save_feedback(diagnostics)
            for sample in take['samples']:
                if 'state' not in sample:
                    self._feedback_ocr(sample)
                    self._save_feedback(diagnostics)
            # All timestamps, hashes and OCR survive even when validation fails.
            self._save_feedback(diagnostics)
            result = feedback_diagnosis(take['samples'], started=started, deadline=started+FEEDBACK_SECONDS)
            take.update(status='passed' if result['category'] == 'passed' else 'review', decision=result)
            self._save_feedback(diagnostics)
            return result
        except BaseException as error:
            take.update(status='interrupted', error=str(error)[:1500])
            raise
        finally:
            self._save_feedback(diagnostics)

    def verify_live_feedback(self):
        diagnostics = dict(schema_version=1, **self.feedback_identity(),
            contract=dict(seconds=FEEDBACK_SECONDS, max_frames=FEEDBACK_FRAMES, setup_frames=1, max_timed_frames=FEEDBACK_FRAMES-1, period_seconds=FEEDBACK_PERIOD, end_reserve_floor_seconds=.5,
                          max_explicit_takes=FEEDBACK_TAKES, acceptance='Original feedback_interval predicate, unchanged'), attempts=[])
        path = self.output/(self.feedback_prefix+'-feedback-observations.json')
        self.artifact(path, 'All bounded feedback takes: actual capture times, frame hashes, OCR and unchanged timing decisions')
        self._save_feedback(diagnostics)
        for number in range(1, FEEDBACK_TAKES+1):
            self.checkpoint(); self.live_identity()
            take = dict(number=number, status='preparing', samples=[])
            if diagnostics['attempts']:
                previous = diagnostics['attempts'][-1].get('decision', {})
                take['retry_explanation'] = 'Previous take: '+previous.get('error', '')+' The verified owner and paste remain retained.'
            diagnostics['attempts'].append(take); self._save_feedback(diagnostics)
            result = self._feedback_take(take, diagnostics)
            if result['category'] == 'passed':
                interval = result['interval']; self.live_identity()
                diagnostics['selected_attempt'] = number; self._save_feedback(diagnostics)
                for index in interval['frames']:
                    self.artifact(self.output/take['samples'][index]['path'], f'Observed {self.feedback_subject.lower()} Copy PID label transition')
                self.observations.append(dict(id=self.feedback_step, status='passed', evidence=
                    f'{self.feedback_subject} {self.feedback_pid()} changed Copy PID → Copied → Copy PID. Capture bounds bracket two seconds: '
                    f'{interval["lower_seconds"]:.3f}–{interval["upper_seconds"]:.3f}s on explicit take {number}; unchanged timing predicate, no synthetic clock proof.'))
                return
            if not result['retry']:
                interval = result.get('interval') or {}
                raise VerificationBlocked('A tightly observed feedback interval does not match the required two seconds; review the saved native diagnostics. '
                    f'Bounds: {interval.get("lower_seconds")}–{interval.get("upper_seconds")} seconds. No threshold was relaxed.')
            if number < FEEDBACK_TAKES:
                self.progress(self.feedback_step, 'Timing needs another explicit take',
                    f'Take {number} did not provide a complete precise timing observation. The same app, listeners and verified owner/paste remain available. '
                    f'Choose Retry timing recording for another take; {FEEDBACK_TAKES-number} takes remain. No automatic retry, paste or clipboard read occurs.',
                    running=True, extra={'last_check': result['error']})
        raise VerificationBlocked('Three explicit feedback takes did not establish the unchanged timing requirement. Diagnostics are saved; no timing pass was inferred.')

    def finish(self, status, summary):
        errors = []
        for child in reversed(self.children):
            try: self.stop(child)
            except (OSError, subprocess.TimeoutExpired): errors.append('Owned process cleanup could not be confirmed.')
        try:
            if hasattr(self, 'binding') and source_fingerprint(self.args.target) != self.binding['candidate']:
                errors.append('Original candidate source changed.')
            for name, key in [('binary', 'binary_sha256'), ('receiver_binary', 'receiver_sha256'), ('capture_binary', 'capture_sha256')]:
                if hasattr(self, name) and self.provenance.get(key) and sha256(getattr(self, name)) != self.provenance[key]:
                    errors.append('Prepared executable identity changed.')
        except (OSError, subprocess.SubprocessError): errors.append('Candidate/executable identity could not be confirmed.')
        if errors: status, summary = 'blocked', 'Live verification identity or cleanup needs review.'
        present = {item['id'] for item in self.observations}
        for check in CHECKS:
            if check not in present: self.observations.append(dict(id=check, status='blocked', evidence=summary))
        path = self.output/'live-native-provenance.json'
        atomic(path, dict(provenance=self.provenance, cleanup=self.cleanup, errors=errors)); self.artifact(path, 'Actual candidate/build/owned OS PID attribution and confirmed cleanup')
        if len(self.artifacts) > 24:
            status, summary = 'blocked', 'Artifact bound exceeded; no evidence was silently dropped.'
        atomic(self.output/'report.json', dict(status=status, summary=summary, observations=self.observations, artifacts=self.artifacts,
            permission_help='Actual execution uses owned live loopback fixtures, native GUI and existing screenshot permission. User Copy PID changes clipboard; only explicit guarded paste is read. No Accessibility input, clipboard backup/restore or permission grant.'))
        atomic(self.output/'progress.json', dict(status='completed' if status == 'passed' else 'cancelled' if status == 'cancelled' else 'blocked', step='finished', label=summary, instructions='', details={}, can_capture=False, can_next=False, can_cancel=False))
        print('Live verification finished', flush=True)
        return 0 if status == 'passed' else 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cargo', required=True); parser.add_argument('--prior-binding', type=Path, required=True)
    parser.add_argument('--prepare-only', action='store_true'); parser.add_argument('--timeout-seconds', type=int, default=1200)
    args = parser.parse_args(argv)
    if not 60 <= args.timeout_seconds <= 1500: parser.error('Timeout must be 60–1500 seconds.')
    run = LiveCopyPIDVerification(args)
    def stopped(_number, _frame): raise Cancelled('Live verification cancelled; owned resources are closing.')
    previous = {number: signal.signal(number, stopped) for number in (signal.SIGTERM, signal.SIGINT)}
    try:
        try:
            run.prepare()
            if args.prepare_only:
                atomic(run.output/'preparation.json', dict(status='prepared_not_verified', provenance=run.provenance))
                return run.finish('blocked', 'Preparation only. No native app, listener, capture or clipboard action was executed.')
            run.execute_native()
            return run.finish('passed', 'Prior exact-fixture native proof preserved; actual candidate live owned-PID paste and feedback observed. QA and capacity decisions remain separate.')
        except Cancelled as error: return run.finish('cancelled', str(error))
        except (VerificationBlocked, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            return run.finish('blocked', str(error)[:1500])
    finally:
        for number, handler in previous.items(): signal.signal(number, handler)


if __name__ == '__main__': raise SystemExit(main())
