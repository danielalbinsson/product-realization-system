"""Exact, separately approved additive npm changes with owned transactional staging.

Call mutating operations while holding the coordinator's target lock. No role
invocation, scope amendment or automatic engineering continuation occurs here.
"""
from __future__ import annotations
import base64
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

from delivery.accepted_handoff import AcceptedHandoff
from delivery.project_preview import runtime_snapshot
from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, digest, git, now, source_fingerprint

CORE=Path(__file__).resolve().parent.parent
PACKAGE=re.compile(r'(?:@[a-z0-9][a-z0-9._-]{0,80}/)?[a-z0-9][a-z0-9._-]{0,100}\Z')
VERSION=re.compile(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?\Z')
MAX_RECORD=20*1024*1024
PATHS={'package':'package.json','lock':'package-lock.json','modules':'node_modules',
       'metadata':'.git/delivery-starter/manifest.json','inventory':'.git/delivery-starter/dependencies.json'}


def sha(data):return hashlib.sha256(data).hexdigest()
def pack(data):return base64.b64encode(data).decode('ascii')
def unpack(data):return base64.b64decode(data,validate=True)


def requests_valid(requests):
    if not isinstance(requests,list) or not 1<=len(requests)<=4:raise WorkError('Choose one to four exact new dependencies.')
    result=[];seen=set()
    for item in requests:
        if not isinstance(item,dict) or set(item)!={'name','version','kind','reason'}:raise WorkError('Each dependency needs only name, exact version, runtime/dev kind and reason.')
        name,version,kind,reason=(item[k] for k in ('name','version','kind','reason'))
        if (not isinstance(name,str) or not PACKAGE.fullmatch(name) or name in seen or name in {'.','..','node_modules'}
            or not isinstance(version,str) or len(version)>80 or not VERSION.fullmatch(version)
            or not isinstance(kind,str) or kind not in {'runtime','dev'} or not isinstance(reason,str) or not reason.strip() or len(reason)>1000):
            raise WorkError('Use unique npm package names, exact versions, runtime/dev kind and a bounded reason. URLs, aliases and ranges are refused.')
        seen.add(name);result.append(dict(name=name,version=version,kind=kind,reason=reason))
    return result


def graph(lock):
    if not isinstance(lock,dict) or lock.get('lockfileVersion')!=3 or not isinstance(lock.get('packages'),dict):raise WorkError('Only a regular npm v3 lock graph is supported.')
    packages=lock['packages']
    if not 1<=len(packages)<=1024:raise WorkError('Dependency graph exceeds its bounded review limit.')
    for path,item in packages.items():
        if not isinstance(path,str) or not isinstance(item,dict) or Path(path).is_absolute() or '..' in Path(path).parts:raise WorkError('Unsafe lock graph entry.')
        if path and not path.startswith('node_modules/'):raise WorkError('Workspace and local dependency links need a separate scope.')
        if item.get('link'):raise WorkError('Linked dependencies are not supported by this review.')
        if item.get('resolved'):
            parsed=urlsplit(item['resolved'])
            if parsed.scheme!='https' or parsed.netloc!='registry.npmjs.org' or parsed.username or parsed.fragment:
                raise WorkError('Dependency tarballs must use only https://registry.npmjs.org.')
            if not isinstance(item.get('integrity'),str) or not item['integrity'].startswith('sha512-'):raise WorkError('Dependency tarball integrity is missing.')
        elif path:raise WorkError('Every installed package needs an exact public-registry tarball identity.')
    return packages


def _sync_directory(path):
    descriptor=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(descriptor)
    finally:os.close(descriptor)


def _replace(source,destination):
    _directory(source.parent);_directory(destination.parent)
    os.replace(source,destination)
    _sync_directory(source.parent)
    if destination.parent!=source.parent:_sync_directory(destination.parent)


def _json_bytes(data):
    result=json.loads(data)
    if not isinstance(result,dict):raise WorkError('Package metadata must be an object.')
    return result


def assert_dependency_consistent(target):
    git_dir=Path(git(Path(target),'rev-parse','--path-format=absolute','--git-dir'))
    marker=git_dir/'delivery-starter/dependency-transition.json'
    if not marker.exists() and not marker.is_symlink():return
    _directory(marker.parent);wrapped=_json_bytes(_read(marker,MAX_RECORD));binding=wrapped.get('binding')
    if not isinstance(binding,dict) or wrapped.get('hash')!=digest(binding):raise WorkError('Dependency transition evidence changed; inspect it before using this runtime.')
    if binding.get('status') not in {'complete','rolled_back'}:raise WorkError('A dependency transition is pending or uncertain. Use explicit dependency recovery before continuing.')
    hashes=binding['after_hashes'] if binding['status']=='complete' else binding['before_hashes']
    for key,expected in hashes.items():
        if sha(_read(Path(target)/PATHS[key],MAX_RECORD))!=expected:raise WorkError('Dependency runtime does not match the recorded complete transition.')
    modules=Path(target)/'node_modules';info=modules.lstat()
    if not stat.S_ISDIR(info.st_mode) or [info.st_dev,info.st_ino]!=binding['modules_identity']:raise WorkError('Dependency runtime ownership changed after the recorded transition.')
    if binding['status']=='complete':
        from delivery.work import RUN_ID
        if not isinstance(binding.get('run_id'),str) or not RUN_ID.fullmatch(binding['run_id']):raise WorkError('Invalid dependency transition run identity.')
        receipt=git_dir/'delivery-work'/binding['run_id']/'dependency-updates/receipts'/(binding['review_hash']+'.json')
        _directory(receipt.parent);record=_json_bytes(_read(receipt,MAX_RECORD))
        if record.get('hash')!=digest(record.get('binding')) or record['binding'].get('review_hash')!=binding['review_hash'] or record['binding'].get('after_hashes')!=hashes:raise WorkError('Complete dependency transition has no matching protected receipt.')


class DependencyUpdates:
    def __init__(self,work):
        self.work=work;self.target=work.target;self.handoff=AcceptedHandoff(work)
        self.directory=work.directory/'dependency-updates';self.path=self.directory/'review.json';self.intent_path=self.directory/'intent.json';self.receipt_path=self.directory/'receipt.json';self.marker_path=work.root.parent/'delivery-starter/dependency-transition.json';self.diagnostics_path=self.directory/'diagnostics.json'

    def _record(self,path):
        if not path.exists() and not path.is_symlink():return None
        _directory(path.parent);value=_json_bytes(_read(path,MAX_RECORD))
        if value.get('hash')!=digest(value.get('binding')):raise WorkError('Protected dependency evidence changed; inspect it before continuing.')
        return value['binding']

    def _marker(self,intent,status):
        value={k:intent.get(k) for k in ('review_hash','before_identity','after_identity')}
        value.update(status=status,run_id=self.work.run_id,before_hashes={k:v for k,v in intent['before_identity'].items() if k!='modules'},
                     after_hashes={k:v for k,v in intent['after_identity'].items() if k!='modules'},
                     modules_identity=intent['after_identity'].get('modules') if status=='complete' else intent['before_identity']['modules'])
        if self.marker_path.is_symlink():raise WorkError('Unsafe dependency transition marker.')
        atomic_json(self.marker_path,{'binding':value,'hash':digest(value)});_sync_directory(self.marker_path.parent)

    def _save(self,path,value):
        _directory(self.directory,create=True)
        if len(json.dumps({'binding':value,'hash':digest(value)}).encode('utf-8'))>MAX_RECORD:raise WorkError('Dependency review evidence exceeds its bounded record limit.')
        if path.is_symlink():raise WorkError('Unsafe dependency evidence path.')
        atomic_json(path,{'binding':value,'hash':digest(value)});_sync_directory(path.parent)

    def _state(self,*,apply=False):
        state=self.work.load()
        if state.get('inflight'):raise WorkError('Wait for the current coordinator invocation to finish.')
        if apply:
            if state['phase']!='engineer' or not state.get('approval') or state['status'] not in {'ready','awaiting_dependencies'}:raise WorkError('Dependency installation requires the approved scope and its explicit dependency gate before engineering.')
            self.work._assert_approval(state)
        elif state['status'] not in {'awaiting_scope','awaiting_dependencies','ready'}:raise WorkError('Prepare dependencies only at a saved scope or dependency review gate.')
        return state

    def _binding(self,state):
        self.handoff._layout();head,branch=self.handoff._head();index=self.handoff._index(head)
        files=self.handoff._files();source=source_fingerprint(self.target)
        if source!=state['expected_fingerprint']:raise WorkError('Source or HEAD changed; review the current scope before dependencies.')
        runtime=runtime_snapshot(self.target,verify_tools=True)
        if runtime['starter_id'] not in {'react-ts-v1','next-ts-v1','node-api-ts-v1'}:raise WorkError('Dependency changes support only the three protected JavaScript starters.')
        metadata=self.work.root.parent/'delivery-starter'
        before={key:_read(self.target/PATHS[key],2*1024*1024 if key=='lock' else MAX_RECORD) for key in ('package','lock','metadata','inventory')}
        package=_json_bytes(before['package']);graph(_json_bytes(before['lock']))
        for field in ('dependencies','devDependencies'):
            values=package.get(field,{})
            if not isinstance(values,dict) or any(not isinstance(v,str) or not VERSION.fullmatch(v) for v in values.values()):raise WorkError('Existing direct dependency versions must remain pinned exactly.')
        if any((self.target/name).exists() or (self.target/name).is_symlink() for name in ('.npmrc','.npm-extension.js','.npm-extension.cjs','.npm-extension.mjs')):raise WorkError('Unreviewed npm configuration is not supported.')
        modules=self.target/'node_modules';info=modules.lstat()
        if not stat.S_ISDIR(info.st_mode):raise WorkError('Installed dependencies must be an ordinary owned directory.')
        binding={'target':str(self.target),'run_id':self.work.run_id,'source_before':source,'head':head,'branch':branch,'index_hash':index,
                 'definition_digest':state['definition_digest'],'proposal_digest':digest(state['proposal']),'scope_hash':self.work.scope_digest(state),
                 'starter_id':runtime['starter_id'],'runtime':runtime,'before_hashes':{k:sha(v) for k,v in before.items()},
                 'modules_identity':[info.st_dev,info.st_ino], 'source_manifest':self.handoff._manifest(files),
                 'modes':{key:stat.S_IMODE((self.target/PATHS[key]).lstat().st_mode) for key in ('package','lock','metadata','inventory')}}
        return binding,before,package

    def _helper(self,operation,target,runtime,metadata=None):
        _directory(self.directory,create=True)
        token=secrets.token_hex(12);spec=self.directory/(token+'-spec.json');result=self.directory/(token+'-result.json')
        meta=Path(metadata) if metadata else Path(target)/'.git/delivery-starter'
        values={'core':str(CORE),'target':str(target),'metadata':str(meta),'operation':operation,'starter_id':runtime['starter_id'],
                'recipe_hash':sha(bytes.fromhex(runtime['files']['recipe.py'])),'result':str(result),'original':str(self.target),'original_git':str(self.work.root.parent)}
        if operation in {'resolve','install'}:
            manifest=json.loads(bytes.fromhex(runtime['files']['manifest.json']))
            values.update(npm=manifest['toolchain']['tools']['npm'],node=manifest['toolchain']['tools']['node'],path=manifest['toolchain']['path'],tool_hashes={k:v['sha256'] for k,v in runtime['tools'].items() if k in {'npm','node'}})
        atomic_json(spec,values)
        log=self.directory/(token+'-worker.txt');process=None
        try:
            with log.open('wb') as output:
                process=subprocess.Popen([sys.executable,'-I',str(CORE/'adapters/npm/dependencies.py'),'--spec',str(spec)],
                    cwd=CORE,stdin=subprocess.PIPE,stdout=output,stderr=subprocess.STDOUT,start_new_session=True,
                    env={k:v for k,v in os.environ.items() if k in {'PATH','HOME','USER','LOGNAME','LANG','LC_ALL','TMPDIR','TMP','TEMP','CODEX_HOME'}})
                process.wait(timeout=270)
            observed=_json_bytes(_read(result,MAX_RECORD)) if result.exists() else {}
            if operation in {'resolve','install'}:
                self._save(self.diagnostics_path,{'operation':operation,'returncode':process.returncode,'stdout':str(observed.get('stdout',''))[-8000:],'stderr':str(observed.get('stderr',''))[-8000:]})
            if process.returncode:raise WorkError('The protected dependency operation failed. Existing project files were preserved; inspect bounded dependency diagnostics.')
            return observed
        except subprocess.TimeoutExpired as exc:raise WorkError('The dependency operation reached its bounded timeout; no automatic replay was performed.') from exc
        finally:
            if process:
                if process.stdin and not process.stdin.closed:process.stdin.close()
                for sig in (signal.SIGTERM,signal.SIGKILL):
                    try:os.killpg(process.pid,sig)
                    except ProcessLookupError:pass
                process.wait(timeout=5)

    def _stage(self):
        path=Path(tempfile.mkdtemp(prefix='.factory-dependencies-',dir=self.target.parent)).resolve()
        (path/'.factory-owner').write_text(secrets.token_hex(24));empty=path/'.empty-template';empty.mkdir()
        subprocess.run(['git','init','-q',f'--template={empty}',str(path)],check=True,capture_output=True,timeout=10)
        return path

    def _frozen(self,stage,runtime,manifest=None):
        metadata=stage/'.git/delivery-starter';metadata.mkdir()
        for name,encoded in runtime['files'].items():
            (metadata/name).write_bytes(bytes.fromhex(encoded))
        if manifest is not None:(metadata/'manifest.json').write_text(json.dumps(manifest,sort_keys=True))
        return metadata

    def prepare(self,requests):
        requests=requests_valid(requests);state=self._state();binding,before,package=self._binding(state)
        if self._record(self.intent_path) and self._record(self.intent_path).get('status') not in {'rolled_back','applied'}:raise WorkError('Inspect and recover the existing dependency transaction before preparing another.')
        declared=(state.get('proposal') or {}).get('dependency_changes') or []
        if len(declared)!=len(requests) or {(v['name'],v['kind'],v['reason']) for v in declared}!={(v['name'],v['kind'],v['reason']) for v in requests}:raise WorkError('Choose exactly the packages and purposes declared by this saved scope; replan for unrelated dependencies.')
        for item in requests:
            if any(item['name'] in package.get(key,{}) for key in ('dependencies','devDependencies','optionalDependencies','peerDependencies')):raise WorkError('This slice only adds new direct packages; upgrades, kind changes and removals need a separate scope.')
            package.setdefault('dependencies' if item['kind']=='runtime' else 'devDependencies',{})[item['name']]=item['version']
        self._helper('verify',self.target,binding['runtime'],self.work.root.parent/'delivery-starter')
        stage=self._stage()
        try:
            package_after=(json.dumps(package,indent=2,ensure_ascii=False)+'\n').encode();(stage/'package.json').write_bytes(package_after);(stage/'package-lock.json').write_bytes(before['lock'])
            self._helper('resolve',stage,binding['runtime'])
            after={'package':_read(stage/'package.json',128000),'lock':_read(stage/'package-lock.json',2*1024*1024)}
            if _json_bytes(after['package'])!=package:raise WorkError('npm changed package structure outside the reviewed additions.')
            old_graph=graph(_json_bytes(before['lock']));new_graph=graph(_json_bytes(after['lock']))
            for path,item in old_graph.items():
                if path and new_graph.get(path)!=item:raise WorkError('Resolution changed an existing locked package. No framework or transitive upgrade is authorized by this additive review.')
            if {k:v for k,v in new_graph[''].items() if k not in {'dependencies','devDependencies'}}!={k:v for k,v in old_graph[''].items() if k not in {'dependencies','devDependencies'}}:raise WorkError('Resolution changed root lock structure.')
            if any(new_graph[''].get(k,{})!=package.get(k,{}) for k in ('dependencies','devDependencies')):raise WorkError('Resolved direct package graph does not match the exact request.')
            # Original source/runtime/index must still match after the network resolution.
            if self._binding(self._state())[0]!=binding:raise WorkError('Project authority changed while resolving dependencies.')
            changes={}
            for key in ('package','lock'):
                text=''.join(difflib.unified_diff(before[key].decode().splitlines(True),after[key].decode().splitlines(True),fromfile='before/'+PATHS[key],tofile='after/'+PATHS[key]))
                changes[key+'_diff']=text[:24000];changes[key+'_diff_truncated']=len(text)>24000
            added=[{'path':path,'version':item.get('version'),'resolved':item.get('resolved'),'integrity':item.get('integrity'),'has_install_script':bool(item.get('hasInstallScript'))} for path,item in new_graph.items() if path not in old_graph]
            binding.update(requests=requests,declared_requests=declared,selections=[dict(item,declared_version=next(v['version'] for v in declared if v['name']==item['name']),selected_version=item['version']) for item in requests],after={k:pack(v) for k,v in after.items()},before_package={k:pack(before[k]) for k in ('package','lock')},changes=changes,added_packages=added,
                           effects=['Download only pinned public-registry tarballs into isolated staging.','Skip all package lifecycle scripts; do not install global tools.','Replace package files and the verified local dependency tree only after staged installation succeeds.','Do not change existing pinned packages, custom scripts, Git staging or coordinator budgets.'])
            review={'status':'review','binding':binding,'review_hash':digest(binding),'created_at':now(),'approval':None,'error':None}
            self._save(self.directory/'reviews'/(review['review_hash']+'.json'),review)
            self._save(self.path,review);return self.status()
        finally:shutil.rmtree(stage)

    def _review(self,review_hash=None):
        value=self._record(self.path)
        if not value or value.get('review_hash')!=digest(value.get('binding')) or (review_hash and value['review_hash']!=review_hash):raise WorkError('Review the exact current dependency proposal before continuing.')
        return value

    def status(self):
        value=self._record(self.path)
        if not value:return None
        binding=value['binding'];result={k:value.get(k) for k in ('status','review_hash','created_at','approval','error')}
        result['review']={k:binding.get(k) for k in ('requests','declared_requests','selections','source_before','head','branch','starter_id','scope_hash','definition_digest','proposal_digest','before_hashes','changes','added_packages','effects')}
        receipt=self._record(self.receipt_path)
        result['receipt']=receipt if receipt and receipt.get('review_hash')==value['review_hash'] else None
        result['diagnostics']=self._record(self.diagnostics_path)
        result['transaction']=None
        intent=self._record(self.intent_path)
        if intent:result['transaction']={k:intent.get(k) for k in ('status','review_hash','error','progress')}
        return result

    def approve(self,review_hash,actor):
        if not isinstance(actor,str) or not actor.strip() or len(actor)>200:raise WorkError('Name the local reviewer for this exact dependency change.')
        value=self._review(review_hash);state=self._state(apply=True)
        current=self._binding(state)[0]
        if any(current[k]!=value['binding'][k] for k in current):raise WorkError('Source, index, runtime or dependency authority changed; prepare a new exact review.')
        if value.get('approval'):raise WorkError('This dependency review is already approved; inspect its apply or recovery state.')
        value.update(status='approved',approval={'review_hash':review_hash,'actor':actor.strip(),'at':now()})
        self._save(self.directory/'reviews'/(review_hash+'.json'),value)
        self._save(self.path,value);return self.status()

    def _expected_source(self,binding,after):
        head=self.handoff._git('rev-parse','--verify','HEAD',allow_fail=True)
        value=hashlib.sha256(head.stdout.strip() if head.returncode==0 else b'UNBORN')
        entries={item['path']:item for item in binding['source_manifest']}
        names=self.handoff._git('ls-files','-z','--cached','--others','--exclude-standard').stdout
        for name in sorted(set(names.split(b'\0'))-{b''}):
            path=os.fsdecode(name);value.update(name+b'\0')
            if path not in entries:value.update(b'deleted\0');continue
            item=entries[path];value.update(str(item['mode']).encode()+b'\0')
            data=after.get('package' if path=='package.json' else 'lock' if path=='package-lock.json' else '')
            if data is None:data=_read(self.target/path,8*1024*1024)
            value.update(data);value.update(b'\0')
        return value.hexdigest()

    def _owned_stage(self,intent):
        stage=Path(intent['stage'])
        if stage.parent!=self.target.parent or not stage.name.startswith('.factory-dependencies-'):raise WorkError('Dependency staging ownership changed.')
        _directory(stage)
        if _read(stage/'.factory-owner',1000).decode()!=intent['owner']:raise WorkError('Dependency staging ownership changed.')
        return stage

    def _identity(self,path,key,inventory=None):
        if not path.exists() and not path.is_symlink():return None
        if path.is_symlink():raise WorkError('A transaction destination became a symlink; inspect it before recovery.')
        if key=='modules':
            if not path.is_dir():raise WorkError('Installed dependency tree changed type.')
            info=path.stat();return [info.st_dev,info.st_ino]
        return sha(_read(path,MAX_RECORD))

    def _rollback(self,intent):
        stage=self._owned_stage(intent);backups=stage/'backups';trash=stage/'rollback-new';trash.mkdir(exist_ok=True)
        runtime=self._review(intent['review_hash'])['binding']['runtime']
        for root,filename in ((self.target,'after-inventory.json' if self._identity(self.target/'node_modules','modules')==intent['after_identity'].get('modules') else 'before-inventory.json'),(backups,'before-inventory.json')):
            if (root/'node_modules').is_dir():
                actual=self._helper('inventory',root,runtime,self.work.root.parent/'delivery-starter')['inventory']
                if actual!=json.loads(_read(stage/filename,MAX_RECORD)):raise WorkError('Dependency bytes changed outside this transaction; recovery will not discard them.')
        for key in reversed(list(PATHS)):
            destination=self.target/PATHS[key];backup=backups/('node_modules' if key=='modules' else key)
            current=self._identity(destination,key)
            old=intent['before_identity'][key];new=intent['after_identity'].get(key)
            if current not in (None,old,new):raise WorkError('A transaction file has unexpected user changes; recovery will not overwrite it.')
            if backup.exists():
                if self._identity(backup,key)!=old:raise WorkError('A dependency backup changed; manual inspection is required.')
                if current is not None:
                    if current!=new:raise WorkError('Both original and backup exist unexpectedly; manual inspection is required.')
                    _replace(destination,trash/key)
                _replace(backup,destination)
            elif current!=old:raise WorkError('A dependency backup is missing; manual inspection is required.')
        intent.update(status='rolled_back',error=None);self._save(self.intent_path,intent);self._marker(intent,'rolled_back')
        shutil.rmtree(stage)

    def apply(self,review_hash):
        value=self._review(review_hash);binding=value['binding'];approval=value.get('approval')
        if not approval or approval.get('review_hash')!=review_hash:raise WorkError('Exact dependency approval is required before installation.')
        receipt=self._record(self.receipt_path)
        if receipt and receipt['review_hash']==review_hash:return self.read_receipt(review_hash)
        state=self._state(apply=True);current,before,_=self._binding(state)
        if any(current[k]!=binding[k] for k in current):raise WorkError('Project state changed since dependency review; installation refused.')
        previous=self._record(self.intent_path)
        if previous and previous.get('status') not in {'rolled_back','applied'}:raise WorkError('Inspect and recover the interrupted transaction; installation is never replayed automatically.')
        self._helper('verify',self.target,binding['runtime'],self.work.root.parent/'delivery-starter')
        stage=self._stage();after={k:unpack(v) for k,v in binding['after'].items()}
        intent={'status':'staging','review_hash':review_hash,'stage':str(stage),'owner':(stage/'.factory-owner').read_text(),'before_identity':dict(binding['before_hashes'],modules=binding['modules_identity']),
                'after_identity':{},'progress':[],'error':None}
        self._save(self.intent_path,intent)
        (stage/'before-inventory.json').write_bytes(before['inventory'])
        try:
            for key,data in after.items():(stage/PATHS[key]).write_bytes(data)
            manifest=_json_bytes(before['metadata']);manifest['dependency_hashes']={PATHS[k]:sha(v) for k,v in after.items()};manifest['dependency_review_hash']=review_hash
            metadata=self._frozen(stage,binding['runtime'],manifest)
            self._helper('install',stage,binding['runtime'])
            if any(_read(stage/PATHS[k],MAX_RECORD)!=v for k,v in after.items()):raise WorkError('Staged installation changed the frozen package or lockfile.')
            installed=self._helper('inventory',stage,binding['runtime'],metadata)['inventory']
            inventory=(json.dumps(installed,sort_keys=True)+'\n').encode();(metadata/'dependencies.json').write_bytes(inventory);(stage/'after-inventory.json').write_bytes(inventory)
            after['metadata']=(metadata/'manifest.json').read_bytes();after['inventory']=inventory
            for key in ('package','lock','metadata','inventory'):(stage/PATHS[key]).chmod(binding['modes'][key])
            staged_modules=(stage/'node_modules').stat();intent['after_identity']={**{k:sha(v) for k,v in after.items()},'modules':[staged_modules.st_dev,staged_modules.st_ino]}
            if self._binding(self._state(apply=True))[0]!=current:raise WorkError('Project state changed during staged installation.')
            self._helper('verify',self.target,binding['runtime'],self.work.root.parent/'delivery-starter')
            expected=self._expected_source(binding,after);intent.update(status='applying',source_after=expected);self._save(self.intent_path,intent);self._marker(intent,'promoting')
            backups=stage/'backups';backups.mkdir()
            for key,relative in PATHS.items():
                destination=self.target/relative
                if self._identity(destination,key)!=intent['before_identity'][key]:raise WorkError('Transaction destination changed before swap.')
                _replace(destination,backups/('node_modules' if key=='modules' else key));intent['progress'].append('backup:'+key);self._save(self.intent_path,intent)
                _replace(stage/relative,destination);intent['progress'].append('install:'+key);self._save(self.intent_path,intent)
            if source_fingerprint(self.target)!=expected:raise WorkError('Source changed during dependency swap; restoring only the owned package changes.')
            head,branch=self.handoff._head()
            if head!=binding['head'] or branch!=binding['branch'] or self.handoff._index(head)!=binding['index_hash']:raise WorkError('Git HEAD or index changed during dependency swap.')
            receipt={'status':'applied','review_hash':review_hash,'actor':approval['actor'],'at':now(),'target':str(self.target),'run_id':self.work.run_id,
                     'source_before':binding['source_before'],'source_after':expected,'head':head,'index_hash':binding['index_hash'],
                     'scope_hash':binding['scope_hash'],'definition_digest':binding['definition_digest'],'proposal_digest':binding['proposal_digest'],
                     'recipe_hash':sha(bytes.fromhex(binding['runtime']['files']['recipe.py'])),'before_hashes':binding['before_hashes'],
                     'after_hashes':{k:sha(v) for k,v in after.items()},'requests':binding['requests']}
            receipt['modules_identity']=intent['after_identity']['modules']
            self._save(self.directory/'receipts'/(review_hash+'.json'),receipt)
            self._save(self.receipt_path,receipt);self._marker(intent,'complete');intent.update(status='applied');self._save(self.intent_path,intent);value.update(status='applied',error=None);self._save(self.path,value)
            try:shutil.rmtree(stage)
            except OSError:
                value['error']='Installation is complete; owned staging cleanup needs inspection.';self._save(self.path,value)
            return receipt
        except Exception as exc:
            intent.update(error=str(exc)[:1000]);self._save(self.intent_path,intent)
            try:
                if intent['status']=='staging':
                    intent.update(status='rolled_back');self._save(self.intent_path,intent);shutil.rmtree(stage)
                else:self._rollback(intent)
            except Exception as recovery:
                intent.update(status='uncertain',error=str(recovery)[:1000]);self._save(self.intent_path,intent);self._marker(intent,'needs_inspection')
                raise WorkError('Dependency transaction needs explicit inspection/recovery; no unknown bytes were overwritten.') from exc
            value.update(status='approved',error=str(exc)[:1000]);self._save(self.path,value)
            raise

    def recover(self,review_hash,actor):
        self._review(review_hash)
        if not isinstance(actor,str) or not actor.strip():raise WorkError('Name the operator inspecting dependency recovery.')
        intent=self._record(self.intent_path)
        if not intent or intent['review_hash']!=review_hash:raise WorkError('No matching interrupted dependency transaction exists.')
        if intent['status']=='applied':return self.read_receipt(review_hash)
        receipt=self._record(self.directory/'receipts'/(review_hash+'.json'))
        if receipt:
            # A crash after the durable result must not roll a completed runtime
            # back. Validate the exact initial transition and finish its journal.
            receipt=self.read_receipt(review_hash,verify_source=True)
            self._marker(intent,'complete');intent.update(status='applied',error=None,recovered_by=actor.strip());self._save(self.intent_path,intent)
            value=self._review(review_hash);value.update(status='applied',error=None);self._save(self.path,value)
            stage=self._owned_stage(intent)
            try:shutil.rmtree(stage)
            except OSError:pass
            return receipt
        if intent['status']=='rolled_back':return self.status()
        if intent['status']=='staging':
            stage=self._owned_stage(intent);shutil.rmtree(stage);intent.update(status='rolled_back',error=None,recovered_by=actor.strip());self._save(self.intent_path,intent)
        else:self._rollback(intent)
        return self.status()

    def read_receipt(self,review_hash,*,verify_source=False):
        receipt=self._record(self.directory/'receipts'/(review_hash+'.json'))
        if not receipt or receipt['review_hash']!=review_hash or receipt.get('target')!=str(self.target) or receipt.get('run_id')!=self.work.run_id:raise WorkError('The installed dependency receipt identity changed.')
        if verify_source and source_fingerprint(self.target)!=receipt['source_after']:raise WorkError('The initial dependency transition source no longer matches its receipt.')
        info=(self.target/'node_modules').lstat()
        if not stat.S_ISDIR(info.st_mode) or [info.st_dev,info.st_ino]!=receipt['modules_identity']:raise WorkError('Installed dependency ownership changed after the receipt.')
        for key,expected in receipt['after_hashes'].items():
            if sha(_read(self.target/PATHS[key],MAX_RECORD))!=expected:raise WorkError('Installed protected dependency metadata changed after the receipt.')
        binding=self._review(review_hash)['binding']
        self._helper('verify',self.target,binding['runtime'],self.work.root.parent/'delivery-starter')
        return receipt

    def approve_apply(self,review_hash,actor):
        self.approve(review_hash,actor);return self.apply(review_hash)
