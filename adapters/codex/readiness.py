"""Bounded model-free Codex startup, login and protected check-runtime probes."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile

from delivery.execution.failures import runtime_failure


def probe(argv, environment, cwd, timeout=12):
    # A finite local CLI command, never `exec` with a prompt/model request.
    process = None
    with tempfile.TemporaryFile() as output:
        try:
            process = subprocess.Popen(argv, cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
                                       stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
            process.wait(timeout=timeout)
            output.seek(0)
            data = output.read(131073)
            return process.returncode, data if len(data) <= 131072 else b''
        except (OSError, subprocess.SubprocessError):
            return None, b''
        finally:
            if process is not None:
                for number in (signal.SIGTERM, signal.SIGKILL):
                    try:os.killpg(process.pid, number)
                    except ProcessLookupError:pass
                process.wait(timeout=3)


def runtime_preflight(executor, *, checks_only=False):
    from adapters.codex.executor import _environment
    settings = executor.settings
    binary = shutil.which(executor.binary)
    if settings.harness != 'codex':
        return {'ready': False, 'code': 'execution_profile_mismatch', 'message': 'The selected profile requires a different execution harness.', 'remediation': 'Restart with the matching execution profile.', 'model_verified': False}
    if not binary:
        return {'ready': False, 'code': 'codex_cli_missing', 'message': 'The protected Codex CLI/check runner is unavailable. No model request was made.', 'remediation': 'Install a supported Codex CLI and run delivery doctor before retrying.', 'model_verified': False}
    env = _environment()
    try:
        with tempfile.TemporaryDirectory(prefix='factory-codex-preflight-') as name:
            target = Path(name).resolve();empty = target/'.empty-template';empty.mkdir()
            code, _ = probe(['git','init','-q',f'--template={empty}',str(target)],env,target)
            if code != 0:return runtime_failure(b'',default='check_runtime_unavailable')
            for argv, tokens in (([binary,'exec','--help'],(b'--ignore-user-config',b'--output-schema')),([binary,'sandbox','--help'],(b'--permission-profile',))):
                code, output = probe(argv,env,target)
                if code != 0 or any(token not in output for token in tokens):
                    return {'ready': False, 'code': 'codex_cli_unsupported', 'message': 'Codex lacks the required bounded execution/check interfaces. No model request was made.', 'remediation': 'Update Codex CLI and run delivery doctor; do not broaden permissions.', 'model_verified': False}
            marker=target/'guest.started'
            program=("import json,pathlib,socket,subprocess,sys; "
                     "p=pathlib.Path('.git')/'preflight-write-denied'; "
                     "exec(\"try:\\n p.write_text('forbidden')\\nexcept PermissionError:\\n pass\\nelse:\\n raise SystemExit(7)\"); "
                     "s=socket.socket();s.bind(('127.0.0.1',0));s.close(); "
                     "r=subprocess.run([sys.argv[1],'--version'],capture_output=True,timeout=6); "
                     "sys.stdout.buffer.write(r.stdout);sys.stderr.buffer.write(r.stderr);raise SystemExit(r.returncode)")
            command=executor.check_command([sys.executable,'-I','-c',program,binary],target,marker,network_mode='loopback')
            code, output=probe(command,env,target,timeout=20)
            if code != 0 or not marker.is_file() or not re.search(rb'codex(?:-cli)?\s+\d+\.\d+\.\d+',output):
                return runtime_failure(output,default='check_runtime_failed')
            if not checks_only:
                credential=settings.preflight()
                if not credential['ready']:
                    return {'ready':False,'code':'credential_missing','message':credential['message'],'remediation':'Set the selected credential environment variable, then retry.','model_verified':False}
                if settings.provider=='codex-login' and probe([binary,'login','status'],env,target)[0]!=0:
                    return {'ready':False,'code':'codex_login_missing','message':'Codex does not report a usable local login. No model request was made.','remediation':'Run codex login in your terminal, then retry with the pinned profile.','model_verified':False}
    except (OSError, ValueError, subprocess.SubprocessError):
        return runtime_failure(b'',default='check_runtime_failed')
    return {'ready':True,'code':'protected_runtime_ready','message':'The selected CLI and protected check runtime passed model-free startup. Account/model connectivity remains unverified.','remediation':'','model_verified':False}
