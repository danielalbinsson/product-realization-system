"""Model-free CLI startup diagnostics and unchanged whole-process confinement."""
from __future__ import annotations
import contextlib
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from adapters.claude import runtime
from adapters.claude.executor import ClaudeExecutor,_environment
from delivery.execution.settings import ExecutionSettings
from delivery.work import Coordinator

HELP=b'--output-format --json-schema --tools --disallowedTools --strict-mcp-config --mcp-config --permission-mode --setting-sources --settings --no-session-persistence --disable-slash-commands'


class ReadinessContracts(unittest.TestCase):
    @contextlib.contextmanager
    def session(self,*args,**kwargs):
        yield {'account_type':'team','environment':{},'prefix':[],'cwd':Path('/fixture')}

    def test_confined_version_failure_classified_before_auth_or_model(self):
        settings=ExecutionSettings(provider='claude-login')
        for stderr,code in [(b'Bun panic(main thread) PRIVATE_SECRET','bun_seatbelt_crash'),(b'/private/etc/ssl/openssl.cnf: Operation not permitted PRIVATE_SECRET','tls_configuration_denied'),(b'curl: (56) Proxy CONNECT aborted PRIVATE_SECRET','proxy_connect_aborted')]:
            with self.subTest(code=code),mock.patch.object(runtime.shutil,'which',return_value='/fixture/claude'),mock.patch.object(runtime,'confined_session',self.session),mock.patch.object(runtime,'verify_confinement'),mock.patch.object(runtime,'run_confined',return_value=subprocess.CompletedProcess([], -5,b'',stderr)) as probe:
                value=runtime.runtime_status('/fixture/claude',settings,{})
                self.assertEqual(value['status'],'blocked');self.assertEqual(value['code'],code);self.assertFalse(value['model_verified']);self.assertNotIn('PRIVATE_SECRET',json.dumps(value));self.assertEqual(probe.call_count,1);self.assertEqual(probe.call_args.args[1],['/fixture/claude','--version'])

    def test_successful_probe_is_only_version_help_and_auth_not_model(self):
        def result(session,argv,**kwargs):
            output=b'2.1.999 (Claude Code)\n' if argv[-1]=='--version' else HELP if argv[-1]=='--help' else b'{"loggedIn":true}'
            return subprocess.CompletedProcess(argv,0,output,b'')
        with mock.patch.object(runtime.shutil,'which',return_value='/fixture/claude'),mock.patch.object(runtime,'confined_session',self.session),mock.patch.object(runtime,'verify_confinement'),mock.patch.object(runtime,'run_confined',side_effect=result) as probe:
            value=runtime.runtime_status('/fixture/claude',ExecutionSettings(provider='claude-login'),{})
            self.assertEqual(value['status'],'ready');self.assertFalse(value['model_verified']);self.assertEqual([call.args[1] for call in probe.call_args_list],[['/fixture/claude','--version'],['/fixture/claude','--help'],['/fixture/claude','auth','status','--json']])

    def test_checks_only_uses_same_owned_check_executor_without_claude_auth(self):
        check=mock.Mock();check.preflight.return_value={'ready':True,'code':'ready','message':'Fixture check runtime ready','remediation':'','model_verified':False}
        executor=ClaudeExecutor(check_executor=check)
        with mock.patch('adapters.claude.executor.runtime_status',side_effect=AssertionError('No model runtime/auth probe for host checks')):
            self.assertTrue(executor.preflight(checks_only=True)['ready'])
        check.preflight.assert_called_once_with(checks_only=True)
        argv=['python','-c','pass'];target=Path('/fixture');marker=Path('/fixture/marker');executor.check_command(argv,target,marker,network_mode='none');check.check_command.assert_called_once_with(argv,target,marker,network_mode='none')


@unittest.skipUnless(sys.platform=='darwin' and Path('/usr/bin/sandbox-exec').exists(),'Actual macOS Seatbelt evidence only')
class NativeReadiness(unittest.TestCase):
    def test_bad_version_inside_exact_boundary_blocks_before_first_role(self):
        with tempfile.TemporaryDirectory(prefix='factory-preflight-') as name:
            base=Path(name).resolve();home=base/'home';home.mkdir();target=base/'product';target.mkdir();subprocess.run(['git','init','-q',str(target)],check=True);(target/'README.md').write_text('Unchanged source')
            binary=base/'fixture-claude';binary.write_text('#!'+str(Path(sys.executable).resolve())+'\nimport os,signal,sys\nif sys.argv[1:]==["--version"]:\n sys.stderr.write("Bun v1.4.4 panic(main thread) PRIVATE_RUNTIME_SENTINEL\\n");sys.stderr.flush();os.kill(os.getpid(),signal.SIGTRAP)\nraise SystemExit("No role/model command is allowed in this fixture")\n');binary.chmod(0o755)
            with mock.patch.object(runtime,'native_credential',return_value=('FAKE_NATIVE_FIXTURE_TOKEN','team')),mock.patch.object(Path,'home',return_value=home),mock.patch.object(runtime,'run_confined',wraps=runtime.run_confined) as probe:
                executor=ClaudeExecutor(str(binary));work=Coordinator(target,'runtime-fixture',executor);state=work.create('No-model failure fixture',[[sys.executable,'-c','pass']])
                self.assertEqual(state['status'],'blocked',state);self.assertEqual(state['blocked_kind'],'execution_readiness');self.assertEqual(state['attempts'],[]);self.assertEqual(state['execution_readiness']['code'],'bun_seatbelt_crash');self.assertNotIn('PRIVATE_RUNTIME_SENTINEL',json.dumps(state));self.assertNotIn('FAKE_NATIVE_FIXTURE_TOKEN',json.dumps(state))
                claude_calls=[call.args[1] for call in probe.call_args_list if call.args[1][0]==str(binary)]
                self.assertEqual(claude_calls,[[str(binary),'--version']]);self.assertEqual((target/'README.md').read_text(),'Unchanged source')


if __name__=='__main__':unittest.main()
