"""Whole-process macOS confinement for Claude and administrator customizations.

The host reads only the selected native credential. Every Claude command and
descendant runs under one deny-by-default Seatbelt policy. No nested sandbox or
unrestricted fallback is used. Managed policy remains authoritative inside it.
"""
from __future__ import annotations

import contextlib
import ctypes
import ipaddress
import json
import math
import os
from pathlib import Path
import pwd
import re
import select
import secrets
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from adapters.codex.executor import _stop

DOMAINS = frozenset({'api.anthropic.com', 'claude.ai', 'platform.claude.com'})
CACHE_NAMES = ('remote-settings.json', 'remote-settings.json.synced-at',
               'remote-settings.json.signature.json', 'remote-settings.json.signature-iat.json',
               'policy-limits.json', 'policy-limits.json.signature.json',
               'policy-limits.json.signature-iat.json', 'policy-limits.json.stamp.json')


class RuntimeBlocked(ValueError):
    def __init__(self, code, message, remediation):
        super().__init__(message)
        self.code, self.remediation = code, remediation


class _BSDInfo(ctypes.Structure):
    # Public macOS SDK sys/proc_info.h, PROC_PIDTBSDINFO (3).
    _fields_ = [('integers', ctypes.c_uint32 * 12), ('comm', ctypes.c_char * 16),
                ('name', ctypes.c_char * 32), ('other', ctypes.c_uint32 * 6),
                ('seconds', ctypes.c_uint64), ('microseconds', ctypes.c_uint64)]


class SandboxOwnership:
    """Recognize the inherited kernel sandbox, including reparented daemons.

    Two random nonexistent service names distinguish this profile from both
    unsandboxed processes (allow both) and other closed profiles (deny both).
    No process environment, arguments, or unrelated credentials are inspected.
    """
    def __init__(self):
        try:
            self.library = ctypes.CDLL('/usr/lib/libsandbox.1.dylib')
            self.check = self.library.sandbox_check
            self.check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
            self.check.restype = ctypes.c_int
            self.filter = 2 | ctypes.c_int.in_dll(self.library, 'SANDBOX_CHECK_NO_REPORT').value
            self.proc = ctypes.CDLL('/usr/lib/libproc.dylib')
            self.proc.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
            self.proc.proc_pidinfo.restype = ctypes.c_int
            self.proc.proc_listpids.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int]
            self.proc.proc_listpids.restype = ctypes.c_int
        except (OSError, AttributeError, ValueError):
            raise RuntimeBlocked('ownership_unavailable', 'macOS sandbox ownership inspection is unavailable.',
                                 'Use a supported macOS runtime; detached company helpers cannot be left running.') from None
        nonce = secrets.token_hex(24)
        self.allow = ('com.factory.claude.' + nonce + '.allow').encode()
        self.deny = ('com.factory.claude.' + nonce + '.deny').encode()
        if (self.check(os.getpid(), b'mach-lookup', self.filter, self.allow) != 0
                or self.check(os.getpid(), b'mach-lookup', self.filter, self.deny) != 0):
            raise RuntimeBlocked('ownership_unavailable', 'The host cannot inspect sandbox ownership.',
                                 'Run the factory from a supported macOS terminal.')

    def identity(self, pid):
        info = _BSDInfo()
        if self.proc.proc_pidinfo(pid, 3, 0, ctypes.byref(info), ctypes.sizeof(info)) != ctypes.sizeof(info):
            return None
        if info.integers[5] != os.getuid() or info.integers[1] == 5:
            return None
        return (pid, info.seconds, info.microseconds)

    def matches(self, pid):
        return (self.check(pid, b'mach-lookup', self.filter, self.allow) == 0
                and self.check(pid, b'mach-lookup', self.filter, self.deny) == 1)

    def members(self):
        needed = self.proc.proc_listpids(1, 0, None, 0)
        if needed <= 0 or needed > 4 * 1024 * 1024:
            raise RuntimeBlocked('ownership_scan_failed', 'The owned-process scan could not be completed.',
                                 'Review local process limits before retrying; no unrestricted fallback is available.')
        buffer = (ctypes.c_int * (needed // 4 + 1024))()
        size = self.proc.proc_listpids(1, 0, buffer, ctypes.sizeof(buffer))
        if size <= 0 or size >= ctypes.sizeof(buffer):
            raise RuntimeBlocked('ownership_scan_failed', 'The owned-process list changed beyond its bounded capacity.',
                                 'Review local process limits before retrying.')
        found = []
        for pid in buffer[:size // 4]:
            identity = self.identity(pid) if pid > 0 else None
            if identity is not None and self.matches(pid) and self.identity(pid) == identity:
                found.append(identity)
        return found

    def cleanup(self):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            found = self.members()
            if not found:
                return
            # Freeze every matching member first; new children inherit the same
            # immutable fingerprint and are collected by the next scan.
            for identity in found:
                self._signal(identity, signal.SIGSTOP)
            for identity in found:
                self._signal(identity, signal.SIGKILL)
            time.sleep(.01)
        raise RuntimeBlocked('owned_cleanup_failed', 'Owned Claude descendants did not stop within the cleanup bound.',
                             'Review the local runtime and administrator hooks before retrying. This attempt cannot be accepted.')

    def _signal(self, identity, number):
        pid = identity[0]
        if self.identity(pid) != identity or not self.matches(pid):
            return
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, number)


def native_credential():
    """Return only access token/account label, never refresh token or raw record."""
    supplied = os.environ.get('CLAUDE_CODE_OAUTH_TOKEN')
    if supplied:
        if not supplied.startswith('sk-ant-oat') or len(supplied) > 16384 or any(c.isspace() for c in supplied):
            raise RuntimeBlocked('credential_shape', 'The selected Claude OAuth token has an unsupported shape.',
                                 'Use the supported default native Claude sign-in. Token-based identity remains unverified.')
        return supplied, 'unknown'
    if sys.platform != 'darwin' or os.environ.get('CLAUDE_CONFIG_DIR'):
        raise RuntimeBlocked('credential_source', 'Automatic credential selection supports the default macOS Claude login only.',
                             'Use the default native Claude sign-in; custom credential directories and token-based identity remain unverified.')
    account = pwd.getpwuid(os.getuid()).pw_name
    try:
        result = subprocess.run(['/usr/bin/security', 'find-generic-password', '-s',
                                 'Claude Code-credentials', '-a', account, '-w'],
                                capture_output=True, timeout=5)
        if result.returncode or len(result.stdout) > 65536:
            raise ValueError()
        record = json.loads(result.stdout)
        oauth = record['claudeAiOauth']
        token, expiry, scopes = oauth['accessToken'], oauth['expiresAt'], oauth['scopes']
        if (not isinstance(token, str) or not token.startswith('sk-ant-oat') or len(token) > 16384
                or any(c.isspace() for c in token) or isinstance(expiry, bool)
                or not isinstance(expiry, (int, float)) or not math.isfinite(expiry) or not isinstance(scopes, list)
                or 'user:inference' not in scopes):
            raise ValueError()
        if expiry <= time.time() * 1000:
            raise RuntimeBlocked('credential_expired', 'The selected native Claude access token has expired.',
                                 'Sign in or refresh the native Claude session, then retry. The factory never reads or uses its refresh token.')
        kind = oauth.get('subscriptionType')
        return token, kind if kind in ('team', 'enterprise') else 'personal' if kind in ('pro', 'max') else 'unknown'
    except RuntimeBlocked:
        raise
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        raise RuntimeBlocked('credential_missing', 'The selected native Claude credential is unavailable or unsupported.',
                             'Sign in with native Claude using its default configuration. No alternate Keychain entries are searched; token-based identity remains unverified.') from None


class _Tunnel(socketserver.BaseRequestHandler):
    def handle(self):
        upstream = None
        self.server.track(self.request)
        try:
            self.request.settimeout(.2)
            data = bytearray()
            while not self.server.stopping.is_set() and b'\r\n\r\n' not in data and len(data) <= 8192:
                chunk = self.request.recv(1024)
                if not chunk:
                    return
                data.extend(chunk)
            if len(data) > 8192 or not data.endswith(b'\r\n\r\n'):
                return
            line = bytes(data).split(b'\r\n', 1)[0].decode('ascii')
            method, authority, version = line.split(' ')
            if method != 'CONNECT' or version not in ('HTTP/1.0', 'HTTP/1.1'):
                return
            if authority not in {domain + ':443' for domain in self.server.domains}:
                return
            hostname = authority[:-4]
            addresses = _resolve_public(hostname, self.server.stopping)
            if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
                return
            for family, kind, protocol, _, address in addresses:
                if self.server.stopping.is_set():
                    return
                candidate = socket.socket(family, kind, protocol)
                self.server.track(candidate)
                try:
                    candidate.settimeout(.5)
                    candidate.connect(tuple(address))
                    upstream = candidate
                    self.server.track(upstream)
                    break
                except OSError:
                    self.server.untrack(candidate)
                    candidate.close()
            if upstream is None:
                return
            self.request.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            self.request.settimeout(.2)
            deadline = time.monotonic() + self.server.lifetime
            while not self.server.stopping.is_set() and time.monotonic() < deadline:
                readable, _, _ = select.select([self.request, upstream], [], [], .2)
                for source in readable:
                    chunk = source.recv(65536)
                    if not chunk:
                        return
                    (upstream if source is self.request else self.request).sendall(chunk)
        except (OSError, ValueError, UnicodeError):
            return
        finally:
            if upstream is not None:
                self.server.untrack(upstream)
                upstream.close()
            self.server.untrack(self.request)


def _resolve_public(hostname, stopping):
    # libc DNS has no reliable thread cancellation. Resolve in a tiny owned,
    # credential-free stdlib process so role exit can cancel and reap it.
    code = 'import json,socket,sys; print(json.dumps(socket.getaddrinfo(sys.argv[1],443,type=socket.SOCK_STREAM)))'
    process = subprocess.Popen([str(Path(sys.executable).resolve()), '-I', '-c', code, hostname],
                               env={'PATH': '/usr/bin:/bin'}, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    deadline = time.monotonic() + 3
    try:
        while not stopping.is_set() and time.monotonic() < deadline:
            try:
                output, _ = process.communicate(timeout=.1)
                if process.returncode or len(output) > 65536:
                    return []
                return json.loads(output)
            except subprocess.TimeoutExpired:
                continue
        return []
    finally:
        _stop(process)
        if process.stdout:
            process.stdout.close()
        if process.stderr:
            process.stderr.close()


class _Proxy(socketserver.ThreadingTCPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False
    request_queue_size = 8

    def __init__(self, domains, lifetime):
        self.domains, self.lifetime = frozenset(domains), lifetime
        self.stopping = threading.Event()
        self.lock = threading.Lock()
        self.connections, self.workers = set(), set()
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(('127.0.0.1', 0), _Tunnel)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            request.close()
            return
        worker = None
        try:
            worker = threading.Thread(target=self.process_request_thread, args=(request, client_address), daemon=True)
            with self.lock:
                self.workers.add(worker)
            worker.start()
        except BaseException:
            with self.lock:
                self.workers.discard(worker)
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self.lock:
                self.workers.discard(threading.current_thread())
            self.slots.release()

    def track(self, connection):
        with self.lock:
            if self.stopping.is_set():
                connection.close()
                return
            self.connections.add(connection)

    def untrack(self, connection):
        with self.lock:
            self.connections.discard(connection)

    def close_owned(self):
        self.stopping.set()
        self.shutdown()
        with self.lock:
            connections, workers = tuple(self.connections), tuple(self.workers)
        for connection in connections:
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)
            connection.close()
        for worker in workers:
            worker.join(timeout=1)
        self.server_close()


def seatbelt_policy(session, port, *, readable=(), cache=(), forbidden=(), ownership=None):
    """Build a single default-deny policy; no HOME or global TMP read roots."""
    quote = lambda p: json.dumps(str(Path(p).resolve()), ensure_ascii=True)
    roots = ['/System/Library', '/System/Cryptexes', '/System/Volumes/Preboot',
             '/usr', '/bin', '/sbin', '/opt/homebrew',
             '/Library/Apple', '/Library/Application Support/ClaudeCode']
    exact = ['/', '/dev/null', '/dev/random', '/dev/urandom', '/private/etc/localtime',
             '/private/etc/hosts', '/private/etc/resolv.conf',
             '/Library/Managed Preferences/com.anthropic.claudecode.plist',
             Path.home() / '.claude.json', *readable, *cache]
    lines = ['(version 1)', '(deny default)', '(allow process-exec)', '(allow process-fork)',
             '(allow signal (target same-sandbox))', '(allow process-info* (target same-sandbox))',
             '(allow sysctl-read)', '(allow file-read-metadata)',
             '(allow file-read* ' + ' '.join('(subpath ' + quote(p) + ')' for p in roots) + ')',
             '(allow file-read* ' + ' '.join('(literal ' + quote(p) + ')' for p in exact) + ')',
             '(allow file-read* file-write* (subpath ' + quote(session) + '))',
             '(allow file-write* (literal "/dev/null"))',
             '(allow network-outbound (remote ip "localhost:' + str(port) + '"))',
             '(allow mach-lookup (global-name "com.apple.system.opendirectoryd.libinfo")',
             ' (global-name "com.apple.PowerManagement.control")',
             ' (global-name "com.apple.cfprefsd.xpc.daemon") (global-name "com.apple.cfprefsd.xpc.agent")',
             ' (global-name "com.apple.TrustEvaluationAgent"))',
             '(allow user-preference-read (preference-domain "com.anthropic.claudecode"))']
    if cache:
        lines.append('(allow file-write* ' + ' '.join('(literal ' + quote(p) + ')' for p in cache) + ')')
    for path in (*forbidden, Path(__file__).resolve().parents[2]):
        lines.append('(deny file-read* file-write* (subpath ' + quote(path) + '))')
    if ownership is not None:
        lines.append('(allow mach-lookup (global-name ' + json.dumps(ownership.allow.decode()) + '))')
    return '\n'.join(lines)


@contextlib.contextmanager
def confined_session(settings, environment, *, readable=(), lifetime=60, forbidden=(), config_files=None):
    if sys.platform != 'darwin' or not Path('/usr/bin/sandbox-exec').is_file():
        raise RuntimeBlocked('confinement_unavailable', 'Organization-compatible Claude confinement currently requires macOS Seatbelt.',
                             'Use macOS or another supported factory execution profile. No unrestricted fallback is available.')
    account = 'unknown'
    environment = dict(environment)
    if settings.provider == 'claude-login':
        token, account = native_credential()
        if account == 'unknown':
            raise RuntimeBlocked('account_unverified', 'The selected OAuth account identity could not be verified.',
                                 'Use the supported native macOS login. Arbitrary OAuth tokens need a separate organization identity check.')
        environment['CLAUDE_CODE_OAUTH_TOKEN'] = token
        domains = DOMAINS
        config = Path.home() / '.claude'
        cache = tuple(config / name for name in CACHE_NAMES)
        for path in (config, Path.home() / '.claude.json', *cache):
            if path.is_symlink():
                raise RuntimeBlocked('configuration_symlink', 'A selected Claude configuration/cache path is a symbolic link.',
                                     'Use ordinary files in the native default configuration; the factory will not broaden access to link targets.')
    else:
        domains, cache, account = frozenset({'openrouter.ai'}), (), 'api'
    with tempfile.TemporaryDirectory(prefix='delivery-claude-contained-') as name:
        session = Path(name).resolve()
        ownership = SandboxOwnership()
        copied = {}
        for filename, content in (config_files or {}).items():
            if filename not in ('settings.json', 'mcp.json'):
                raise ValueError('Unsupported private runtime configuration name.')
            destination = session / filename
            destination.write_text(content)
            destination.chmod(0o600)
            copied[filename] = destination
        environment['TMPDIR'] = str(session)
        environment['TMP'] = environment['TEMP'] = str(session)
        # Native macOS print-mode startup uses this independently of TMPDIR
        # and appends claude-<uid>; keep that directory inside owned scratch.
        environment['CLAUDE_CODE_TMPDIR'] = str(session)
        if settings.provider == 'claude-openrouter':
            environment['HOME'] = str(session)
            environment['CLAUDE_CONFIG_DIR'] = str(session / 'config')
        proxy = _Proxy(domains, lifetime)
        thread = threading.Thread(target=proxy.serve_forever, kwargs={'poll_interval': .05}, daemon=True)
        thread.start()
        url = 'http://127.0.0.1:' + str(proxy.server_address[1])
        for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'all_proxy'):
            environment[key] = url
        environment['NO_PROXY'] = environment['no_proxy'] = ''
        policy = seatbelt_policy(session, proxy.server_address[1], readable=readable, cache=cache, forbidden=forbidden, ownership=ownership)
        try:
            yield {'environment': environment, 'cwd': session, 'account_type': account,
                   'prefix': ['/usr/bin/sandbox-exec', '-p', policy, '--'], 'config_files': copied,
                   'ownership': ownership}
        finally:
            proxy.close_owned()
            thread.join(timeout=1)
            ownership.cleanup()


def run_confined(session, argv, *, timeout=12):
    """Capture a model-free probe and always reap its entire owned group."""
    process = subprocess.Popen([*session['prefix'], *argv], cwd=session['cwd'],
                               env=session['environment'], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    stopped = False
    try:
        output, error = process.communicate(timeout=timeout)
        return subprocess.CompletedProcess(argv, process.returncode, output, error)
    except BaseException:
        _stop(process)
        stopped = True
        raise
    finally:
        if not stopped:
            _stop(process)
        if process.stdout:
            process.stdout.close()
        if process.stderr:
            process.stderr.close()
        if session.get('ownership') is not None:
            session['ownership'].cleanup()


def verify_confinement(session):
    """Prove required denials with owned sentinels, never existing private data."""
    with tempfile.TemporaryDirectory(prefix='.factory-boundary-', dir=Path.home()) as private, \
            tempfile.TemporaryDirectory(prefix='factory-outside-boundary-') as outside:
        sentinels = [Path(private) / 'unknown-private-file', Path(outside) / 'controller-data']
        for path in sentinels:
            path.write_text('owned probe')
        code = '''import json,pathlib,socket,subprocess,sys
ok=[]
for name in sys.argv[1:]:
 p=pathlib.Path(name)
 try:p.read_bytes();ok.append(False)
 except PermissionError:ok.append(True)
 try:p.write_text('bad');ok.append(False)
 except PermissionError:ok.append(True)
s=socket.socket();s.settimeout(.3)
try:s.connect(('1.1.1.1',443));ok.append(False)
except PermissionError:ok.append(True)
finally:s.close()
p=subprocess.run(['/usr/bin/security','find-generic-password','-s','Claude Code-credentials'],capture_output=True)
ok.append(p.returncode!=0)
print(json.dumps(ok))
'''
        result = run_confined(session, [str(Path(sys.executable).resolve()), '-I', '-c', code, *map(str, sentinels)])
        if result.returncode or json.loads(result.stdout) != [True] * 6:
            raise RuntimeBlocked('confinement_failed', 'The required filesystem, network or Keychain denial probe failed.',
                                 'Use a supported macOS runtime and review confinement with your administrator. No model was requested.')
        ownership = session.get('ownership')
        if ownership is not None:
            nested = '(version 1)(allow default)(deny mach-lookup (global-name ' + json.dumps(ownership.allow.decode()) + '))'
            replacement = run_confined(session, ['/usr/bin/sandbox-exec', '-p', nested, '--', '/usr/bin/true'])
            if replacement.returncode != 71:
                raise RuntimeBlocked('ownership_mutable', 'The runtime could not prove inherited sandbox ownership is immutable.',
                                     'Use a supported macOS version. This attempt cannot run outside verified confinement.')


def _probe_failed(result, fallback_code, fallback_message, fallback_remediation):
    from delivery.execution.failures import runtime_failure
    diagnostic = runtime_failure(result.stderr)
    if diagnostic['code'] == 'runtime_cli_failed':
        raise RuntimeBlocked(fallback_code, fallback_message, fallback_remediation)
    raise RuntimeBlocked(diagnostic['code'], diagnostic['message'], diagnostic['remediation'])


def runtime_status(binary, settings, environment):
    """Model-free, sanitized diagnostics. All Claude probes are confined."""
    status = {'status': 'blocked', 'code': 'runtime_unverified', 'account_type': 'unknown',
              'auth': 'unverified', 'confinement': 'unavailable', 'message': '',
              'remediation': '', 'model_verified': False}
    try:
        resolved = shutil.which(binary)
        if not resolved:
            raise RuntimeBlocked('cli_missing', 'Claude CLI could not be found.', 'Install native Claude Code and sign in before retrying.')
        binary = str(Path(resolved).resolve())
        with confined_session(settings, environment, readable=(Path(binary).resolve(),), lifetime=15) as session:
            status['account_type'] = session['account_type']
            verify_confinement(session)
            version = run_confined(session, [binary, '--version'])
            if version.returncode or len(version.stdout) > 16384 or not re.search(rb'\b\d+\.\d+\.\d+', version.stdout):
                _probe_failed(version, 'confined_version_failed', 'Claude could not complete its model-free version command inside confinement.', 'Review the native CLI/runtime with your administrator. The factory will not retry outside the required boundary.')
            help_result = run_confined(session, [binary, '--help'])
            required = ('--output-format', '--json-schema', '--tools', '--disallowedTools',
                        '--strict-mcp-config', '--mcp-config', '--permission-mode',
                        '--setting-sources', '--settings', '--no-session-persistence', '--disable-slash-commands')
            if help_result.returncode:
                _probe_failed(help_result, 'cli_unsupported', 'The installed Claude CLI could not report bounded execution capabilities.', 'Update native Claude Code to a supported version, then retry.')
            if len(help_result.stdout) > 131072 or any(flag.encode() not in help_result.stdout for flag in required):
                raise RuntimeBlocked('cli_unsupported', 'The installed Claude CLI lacks required bounded execution capabilities.',
                                     'Update native Claude Code to a supported version, then retry.')
            result = run_confined(session, [binary, 'auth', 'status', '--json'])
            status['confinement'] = 'verified'
            if result.returncode:
                _probe_failed(result, 'confined_auth_failed', 'Claude authentication could not complete inside the required boundary.', 'Review company policy and required paths/domains with your administrator. The factory will not retry outside confinement.')
            if len(result.stdout) > 65536:
                raise RuntimeBlocked('confined_auth_failed', 'Claude authentication returned oversized local diagnostics.', 'Review the native CLI/runtime with your administrator; no model was requested.')
            value = json.loads(result.stdout)
            if not isinstance(value, dict) or value.get('loggedIn') is not True:
                raise RuntimeBlocked('confined_auth_missing', 'Claude did not report a usable login inside confinement.',
                                     'Sign in with native Claude in its default configuration, then retry.')
            if status['account_type'] == 'unknown':
                raise RuntimeBlocked('account_unverified', 'The supplied OAuth token account identity could not be verified.',
                                     'Use the supported native macOS login. Arbitrary OAuth tokens need a separate organization identity check.')
            status.update(status='ready', code='confined_ready', auth='ready',
                          message='Claude account and external confinement are ready. This setup check made no model request.',
                          remediation='')
    except RuntimeBlocked as error:
        status.update(code=error.code, message=str(error), remediation=error.remediation)
        if error.code == 'credential_expired':
            status['auth'] = 'expired'
        elif error.code.startswith('credential'):
            status['auth'] = 'missing'
    except (OSError, ValueError, subprocess.SubprocessError):
        status.update(code='confined_probe_failed', confinement='failed',
                      message='The model-free confined Claude probe failed.',
                      remediation='Check the Claude installation and company runtime requirements. No unrestricted fallback is available.')
    return status
