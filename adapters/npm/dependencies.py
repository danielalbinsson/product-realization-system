"""Trusted npm worker. Only fixed argv and an isolated project enter the sandbox."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import threading
import time

MAX_SECONDS = 240
MAX_STORAGE = 1200 * 1024 * 1024


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--spec', type=Path, required=True)
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text())
    core = Path(spec['core']).resolve();sys.path.insert(0,str(core))
    from adapters.codex.executor import CodexExecutor
    from delivery.work import atomic_json
    target, metadata = Path(spec['target']), Path(spec['metadata'])
    starter = spec['starter_id']
    if starter not in {'react-ts-v1','next-ts-v1','node-api-ts-v1'}:
        raise ValueError('Unsupported dependency profile.')
    recipe = core/'starters'/{'react-ts-v1':'react-ts','next-ts-v1':'next-ts','node-api-ts-v1':'node-api-ts'}[starter]/'recipe.py'
    if hashlib.sha256(recipe.read_bytes()).hexdigest()!=spec['recipe_hash']:
        raise ValueError('Trusted dependency recipe changed.')
    # -I at entry excludes source-local import hooks. This is trusted core code.
    namespace = runpy.run_path(str(recipe));inventory=namespace['inventory']
    inventory.__globals__.update(ROOT=target,META=metadata)
    if spec['operation']=='verify':
        expected=json.loads((metadata/'dependencies.json').read_text())
        actual=inventory()
        if actual!=expected:raise ValueError('Installed dependency bytes changed.')
        atomic_json(Path(spec['result']),{'inventory_hash':hashlib.sha256((metadata/'dependencies.json').read_bytes()).hexdigest(),'files':len(actual)})
        return
    if spec['operation']=='inventory':
        atomic_json(Path(spec['result']),{'inventory':inventory()})
        return
    if spec['operation'] not in {'resolve','install'}:raise ValueError('Unsupported npm operation.')
    npm=Path(spec['npm']);node=Path(spec['node'])
    for key,path in [('npm',npm),('node',node)]:
        if hashlib.sha256(path.resolve().read_bytes()).hexdigest()!=spec['tool_hashes'][key]:raise ValueError('Reviewed tool bytes changed.')
    home=target/'.factory-home';home.mkdir(exist_ok=True)
    user=home/'user.npmrc';global_=home/'global.npmrc';user.write_text('');global_.write_text('')
    env={'PATH':spec['path'],'HOME':str(home),'LANG':'C','LC_ALL':'C','TMPDIR':str(home),'TMP':str(home),'TEMP':str(home),
         'NPM_CONFIG_USERCONFIG':str(user),'NPM_CONFIG_GLOBALCONFIG':str(global_),'NPM_CONFIG_REGISTRY':'https://registry.npmjs.org/',
         'NPM_CONFIG_IGNORE_SCRIPTS':'true','NPM_CONFIG_AUDIT':'false','NPM_CONFIG_FUND':'false',
         'NPM_CONFIG_UPDATE_NOTIFIER':'false','NEXT_TELEMETRY_DISABLED':'1','CI':'1'}
    argv=[str(npm),'install' if spec['operation']=='resolve' else 'ci']
    if spec['operation']=='resolve':argv.append('--package-lock-only')
    argv+=['--ignore-scripts','--no-audit','--no-fund','--include=dev','--strict-peer-deps',
           '--registry=https://registry.npmjs.org/','--userconfig='+str(user),'--globalconfig='+str(global_),'--cache='+str(home/'cache')]
    marker=target/('.npm-'+spec['operation']+'-started')
    command=CodexExecutor().check_command(argv,target,marker,network_mode='loopback')
    runtime=Path(sys.prefix).resolve()
    denied=[Path(spec['original']),Path(spec['original_git']),*[p.resolve() for p in core.iterdir() if p.resolve()!=runtime]]
    filesystem={str(Path('/tmp')):'read',str(Path('/private/tmp')):'read',str(runtime):'read'}
    for path in denied:filesystem[str(path)]='deny'
    for name in ('.codex','.claude','.ssh','.aws','.config','.netrc','.npmrc','.git-credentials','.gnupg','.kube','.docker','.azure','Library/Keychains'):
        filesystem[str((Path.home()/name).resolve())]='deny'
    if os.environ.get('CODEX_HOME'):filesystem[str(Path(os.environ['CODEX_HOME']).resolve())]='deny'
    filesystem[str(target)]='write';filesystem[str(target/'.git')]='read'
    table=','.join(json.dumps(k)+'='+json.dumps(v) for k,v in sorted(filesystem.items()))
    profile='permissions.delivery-checks={extends=":workspace",network={enabled=true,allow_local_binding=false,allow_upstream_proxy=false,domains={"registry.npmjs.org"="allow"}},filesystem={'+table+'}}'
    for index,value in enumerate(command):
        if value.startswith('permissions.delivery-checks='):command[index]=profile;break
    else:raise ValueError('Could not construct registry-only npm permissions.')
    # Lease EOF tears down this fresh group, including npm and its sandbox wrapper.
    def lease():
        try:
            while os.read(0,1):pass
        finally:os.killpg(os.getpgrp(),signal.SIGTERM)
    threading.Thread(target=lease,daemon=True).start()
    out=target/'.npm-stdout';err=target/'.npm-stderr'
    flags=os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_APPEND|os.O_NOFOLLOW
    a=os.open(out,flags,0o600);b=os.open(err,flags,0o600)
    try:
        process=subprocess.Popen(command,cwd=target,env=env,stdin=subprocess.DEVNULL,stdout=a,stderr=b)
        deadline=time.monotonic()+MAX_SECONDS
        while process.poll() is None:
            if time.monotonic()>deadline:raise TimeoutError('Bounded npm deadline reached.')
            if os.fstat(a).st_size+os.fstat(b).st_size>128000:raise ValueError('npm output exceeded its bound.')
            # Bound installed/cache bytes without following dependency symlinks.
            total=count=0
            for directory,dirs,names in os.walk(target,followlinks=False):
                for name in names:
                    p=Path(directory)/name
                    try:
                        if not p.is_symlink():total+=p.stat().st_size
                    except FileNotFoundError:
                        continue  # npm atomically replaces transient cache files
                    count+=1
                if total>MAX_STORAGE or count>60000:raise ValueError('npm staging storage exceeded its bound.')
            time.sleep(.2)
        stdout=os.pread(a,64000,0).decode('utf-8',errors='replace');stderr=os.pread(b,64000,0).decode('utf-8',errors='replace')
        atomic_json(Path(spec['result']),{'returncode':process.returncode,'guest_started':marker.is_file(),'stdout':stdout,'stderr':stderr})
        if process.returncode or not marker.is_file():raise ValueError('The registry-only npm operation failed; inspect bounded output.')
    finally:
        os.close(a);os.close(b)


if __name__=='__main__':main()
