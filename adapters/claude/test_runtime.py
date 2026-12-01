"""Credential/proxy contracts and real, model-free macOS confinement evidence."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from adapters.claude import runtime
from adapters.claude.executor import _environment
from adapters.claude.executor import ClaudeExecutor
from delivery.execution.port import ExecutionRequest
from delivery.execution.settings import ExecutionSettings


class RuntimeContracts(unittest.TestCase):
    def test_selected_native_credential_shape_expiry_and_exact_selector(self):
        value = {'claudeAiOauth': {'accessToken': 'sk-ant-oat-fixture-private',
                 'refreshToken': 'NEVER-EXPORTED', 'expiresAt': time.time()*1000+60000,
                 'scopes': ['user:inference'], 'subscriptionType': 'team'}}
        result = subprocess.CompletedProcess([], 0, json.dumps(value).encode(), b'')
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(runtime.sys, 'platform', 'darwin'), \
                mock.patch.object(runtime.subprocess, 'run', return_value=result) as run:
            self.assertEqual(runtime.native_credential(), ('sk-ant-oat-fixture-private', 'team'))
            argv = run.call_args.args[0]
            self.assertEqual(argv[:5], ['/usr/bin/security', 'find-generic-password', '-s', 'Claude Code-credentials', '-a'])
            self.assertEqual(argv[-1], '-w')
            self.assertNotIn('NEVER-EXPORTED', repr(run.call_args))
            value['claudeAiOauth']['expiresAt'] = 1
            result.stdout = json.dumps(value).encode()
            with self.assertRaisesRegex(runtime.RuntimeBlocked, 'expired'):
                runtime.native_credential()

    def test_proxy_refuses_unknown_domains_plain_http_ip_and_private_dns(self):
        proxy = runtime._Proxy({'api.anthropic.com'}, 2)
        thread = threading.Thread(target=proxy.serve_forever, kwargs={'poll_interval': .02})
        thread.start()
        try:
            for request in [b'GET http://api.anthropic.com/ HTTP/1.1\r\n\r\n',
                            b'CONNECT evil.example:443 HTTP/1.1\r\n\r\n',
                            b'CONNECT 127.0.0.1:443 HTTP/1.1\r\n\r\n',
                            b'CONNECT api.anthropic.com:80 HTTP/1.1\r\n\r\n']:
                with socket.create_connection(proxy.server_address, timeout=1) as client:
                    client.sendall(request)
                    self.assertEqual(client.recv(100), b'')
            with mock.patch.object(runtime, '_resolve_public', return_value=[
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 443))]):
                with socket.create_connection(proxy.server_address, timeout=1) as client:
                    client.sendall(b'CONNECT api.anthropic.com:443 HTTP/1.1\r\n\r\n')
                    self.assertEqual(client.recv(100), b'')
        finally:
            proxy.close_owned(); thread.join(timeout=1)
        self.assertFalse(thread.is_alive())
        self.assertFalse(proxy.workers)
        self.assertFalse(proxy.connections)

    def test_proxy_closes_active_request_and_owned_workers(self):
        proxy = runtime._Proxy({'api.anthropic.com'}, 2)
        thread = threading.Thread(target=proxy.serve_forever, kwargs={'poll_interval': .02})
        thread.start()
        client = socket.create_connection(proxy.server_address, timeout=1)
        client.sendall(b'CONNECT')
        limit = time.monotonic() + 1
        while not proxy.connections and time.monotonic() < limit:
            time.sleep(.005)
        proxy.close_owned(); thread.join(timeout=1); client.close()
        self.assertFalse(proxy.workers)
        self.assertFalse(proxy.connections)


@unittest.skipUnless(sys.platform == 'darwin', 'Real macOS Seatbelt evidence')
class ActualConfinement(unittest.TestCase):
    def test_double_fork_unset_environment_is_cleaned_after_normal_and_timeout(self):
        settings = ExecutionSettings(provider='claude-login')
        detached = '''import os,pathlib,sys,time
marker=pathlib.Path(sys.argv[1])
child=os.fork()
if child==0:
 os.setsid()
 if os.fork()>0:os._exit(0)
 os.environ.clear()
 fd=os.open('/dev/null',os.O_RDWR)
 for number in (0,1,2):os.dup2(fd,number)
 marker.write_text(str(os.getpid()))
 time.sleep(8)
 os._exit(0)
os.waitpid(child,0)
while not marker.exists():time.sleep(.005)
if sys.argv[2]=='timeout':time.sleep(8)
'''
        for mode in ('normal', 'timeout'):
            with self.subTest(mode=mode), mock.patch.object(runtime, 'native_credential', return_value=('sk-ant-oat-fixture', 'team')):
                with runtime.confined_session(settings, _environment(settings), lifetime=10) as session:
                    marker = session['cwd'] / 'detached.pid'
                    args = [str(Path(sys.executable).resolve()), '-I', '-c', detached, str(marker), mode]
                    try:
                        if mode == 'normal':
                            result = runtime.run_confined(session, args, timeout=3)
                            self.assertEqual(result.returncode, 0)
                        else:
                            with self.assertRaises(subprocess.TimeoutExpired):
                                runtime.run_confined(session, args, timeout=.3)
                        pid = int(marker.read_text())
                        self.assertIsNone(session['ownership'].identity(pid), 'Detached owned daemon remains alive')
                        self.assertEqual(session['ownership'].members(), [])
                    finally:
                        if marker.exists():
                            pid = int(marker.read_text())
                            if session['ownership'].identity(pid) is not None:
                                os.kill(pid, 9)

    def test_adapter_runs_fixture_inside_real_sandbox_without_source_access(self):
        with tempfile.TemporaryDirectory(prefix='factory-role-boundary-') as name:
            root = Path(name).resolve()
            target = root / 'product'; target.mkdir()
            subprocess.run(['git', 'init', '-q', str(target)], check=True)
            (target / 'app.txt').write_text('Original')
            binary = root / 'fixture-claude'
            envelope = {'type': 'result', 'subtype': 'success', 'is_error': False,
                        'permission_denials': [], 'session_id': 'sandbox-fixture',
                        'structured_output': {'report': {'summary': 'Bounded fixture'}, 'edits': []}}
            binary.write_text('#!' + str(Path(sys.executable).resolve()) + '\nimport json\nprint(' + repr(json.dumps(envelope)) + ')\n')
            binary.chmod(0o755)
            schema = {'type': 'object', 'additionalProperties': False,
                      'required': ['summary'], 'properties': {'summary': {'type': 'string'}}}
            request = ExecutionRequest(role='product_lead', prompt='Summarize only.', target=target,
                       output_dir=target / '.git/delivery-work/fixture-attempt', output_schema=schema, timeout_seconds=5)
            with mock.patch.object(runtime, 'native_credential', return_value=('sk-ant-oat-fixture', 'team')):
                result = ClaudeExecutor(str(binary)).execute(request)
            self.assertEqual(result.status, 'completed', result.error)
            self.assertEqual(result.report, {'summary': 'Bounded fixture'})
            self.assertEqual((target / 'app.txt').read_text(), 'Original')

    def test_parent_child_grandchild_home_source_controller_network_and_keychain(self):
        settings = ExecutionSettings(provider='claude-login')
        with tempfile.TemporaryDirectory(prefix='.factory-private-probe-', dir=Path.home()) as private, \
                tempfile.TemporaryDirectory(prefix='factory-source-probe-') as source, \
                tempfile.TemporaryDirectory(prefix='factory-controller-probe-') as control:
            sentinels = [Path(private)/'unrecognized-private', Path(source)/'source', Path(control)/'protected']
            for path in sentinels:
                path.write_text('PRIVATE-SENTINEL')
            code = '''import json,sys,pathlib,subprocess,socket
result={}
for name in sys.argv[1:]:
 p=pathlib.Path(name)
 try:p.read_bytes();result[name+':read']=False
 except PermissionError:result[name+':read']=True
 try:p.write_text('bad');result[name+':write']=False
 except PermissionError:result[name+':write']=True
s=socket.socket();s.settimeout(.3)
try:s.connect(('1.1.1.1',443));result['direct-egress']=False
except PermissionError:result['direct-egress']=True
finally:s.close()
p=subprocess.run(['/usr/bin/security','find-generic-password','-s','Claude Code-credentials'],capture_output=True)
result['keychain-denied']=p.returncode!=0
print(json.dumps(result))
'''
            with mock.patch.object(runtime, 'native_credential', return_value=('sk-ant-oat-fake', 'team')):
                with runtime.confined_session(settings, _environment(settings), readable=(Path(sys.executable).resolve(),), lifetime=10) as session:
                    self.assertEqual(session['environment']['CLAUDE_CODE_TMPDIR'], str(session['cwd']))
                    self.assertEqual(session['environment']['TMPDIR'], str(session['cwd']))
                    native_temp = 'import os,pathlib; p=pathlib.Path(os.environ["CLAUDE_CODE_TMPDIR"])/("claude-"+str(os.getuid()));p.mkdir(mode=0o700);print(p.parent==pathlib.Path.cwd())'
                    temp_probe = runtime.run_confined(session, [str(Path(sys.executable).resolve()), '-I', '-c', native_temp])
                    self.assertEqual(temp_probe.returncode, 0)
                    self.assertEqual(temp_probe.stdout, b'True\n')
                    # The policy helper / hook equivalent runs a child that runs
                    # a grandchild, so inheritance is exercised beyond the CLI.
                    grandchild = 'import subprocess,sys; p=subprocess.run(sys.argv[1:],capture_output=True);sys.stdout.buffer.write(p.stdout);raise SystemExit(p.returncode)'
                    result = runtime.run_confined(session, [str(Path(sys.executable).resolve()), '-I', '-c', grandchild,
                        str(Path(sys.executable).resolve()), '-I', '-c', code, *map(str, sentinels)])
                    self.assertEqual(result.returncode, 0, result.stderr.decode()[:500])
                    observed = json.loads(result.stdout)
                    self.assertTrue(all(observed.values()), observed)
                    allowed = runtime.run_confined(session, ['/bin/sh', '-c', 'echo owned > proof; cat proof'])
                    self.assertEqual(allowed.returncode, 0)
                    self.assertEqual(allowed.stdout, b'owned\n')
            for path in sentinels:
                self.assertEqual(path.read_text(), 'PRIVATE-SENTINEL')


if __name__ == '__main__':
    unittest.main()
