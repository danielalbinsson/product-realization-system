"""Explicit, reviewed fast-forward updates from a configured GitHub repository.

Checks fetch into isolated storage. Applying uses raw regular-file bytes and an
isolated index, never checkout/merge/reset, repository filters, or target hooks.
Historical acceptance is not rewritten or inherited by fetched changes.
"""
from __future__ import annotations
import difflib
import hashlib
import json
import os
import re
from pathlib import Path
import secrets
import shlex
import stat
import subprocess
import tempfile
import time

from delivery.accepted_handoff import AcceptedHandoff, safe_path, MAX_FILES, MAX_BYTES, MAX_FILE
from delivery.github_handoff import GitHubCLI, GitHubHandoff, SHA, field, repository_name
from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, digest, now, source_fingerprint

MAX_PACK = 128 * 1024 * 1024


def run_git(directory, *args, data=None, env=None):
    settings = GitHubCLI()._env() if env is None else dict(env)
    settings.update(GIT_NO_REPLACE_OBJECTS='1', GIT_OPTIONAL_LOCKS='0')
    result = subprocess.run(['git', '--no-pager', '-c', 'core.hooksPath=/dev/null',
        '-c', 'core.fsmonitor=false', '-c', 'core.attributesFile=/dev/null',
        '-c', 'commit.gpgsign=false', '-c', 'core.autocrlf=false', '-C', str(directory), *args],
        input=data, capture_output=True, timeout=90, env=settings)
    if result.returncode:
        raise WorkError('The bounded Git sync operation was refused. Inspect saved state; no reset, merge or retry was performed.')
    if len(result.stdout) > MAX_PACK:
        raise WorkError('Git sync output exceeds its supported size.')
    return result.stdout


def export_pack(directory, head, output):
    env = GitHubCLI()._env(); env.update(GIT_NO_REPLACE_OBJECTS='1', GIT_OPTIONAL_LOCKS='0')
    with output.open('xb') as stream, tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
            '-C', str(directory), 'pack-objects', '--stdout', '--revs'], stdin=subprocess.PIPE,
            stdout=stream, stderr=errors, env=env)
        try:
            process.stdin.write((head+'\n').encode()); process.stdin.close()
            deadline = time.monotonic()+60
            while process.poll() is None:
                if output.stat().st_size > MAX_PACK or time.monotonic() > deadline:
                    raise WorkError('The sync object export exceeds its supported size/time.')
                time.sleep(.05)
            if process.returncode or output.stat().st_size > MAX_PACK:
                raise WorkError('The sync object export could not be completed within its bound.')
        except BaseException:
            if process.poll() is None: process.kill()
            process.wait(timeout=5)
            raise


class GitHubSyncCLI(GitHubCLI):
    def fetch(self, target, head, repository, branch, snapshot):
        repository = repository_name(repository)
        run_git(snapshot.parent, 'init', '--bare', '--template=', str(snapshot))
        with tempfile.TemporaryDirectory(prefix='factory-sync-export-') as name:
            pack = Path(name)/'local.pack'; export_pack(target, head, pack)
            run_git(snapshot, 'index-pack', '--stdin', data=pack.read_bytes())
        helper = '!' + shlex.quote(self.executable) + ' auth git-credential'
        run_git(snapshot, '-c', 'credential.helper=', '-c', 'credential.helper='+helper,
            '-c', 'credential.useHttpPath=true', 'fetch', '--no-tags', '--no-write-fetch-head',
            '--no-recurse-submodules', '--no-auto-maintenance', '--',
            'https://github.com/'+repository+'.git', 'refs/heads/'+branch+':refs/heads/incoming', env=self._env())
        total = sum(path.stat().st_size for path in (snapshot/'objects').rglob('*') if path.is_file())
        if total > 2*MAX_PACK:
            raise WorkError('Fetched Git objects exceed the supported isolated snapshot size.')


class GitHubSync:
    def __init__(self, work, adapter=None):
        self.work, self.target = work, work.target
        self.local = AcceptedHandoff(work)
        self.adapter = adapter if adapter is not None else GitHubSyncCLI()
        self.directory = work.directory/'github-sync'
        self.check_path = self.directory/'check.json'
        self.review_path = self.directory/'review.json'
        self.intent_path = self.directory/'intent.json'
        self.receipt_path = self.directory/'receipt.json'

    def _record(self, path):
        if path.is_symlink(): raise WorkError('GitHub sync metadata must not be a symlink.')
        if not path.exists(): return None
        _directory(path.parent)
        value = json.loads(_read(path, 4*1024*1024))
        if not isinstance(value, dict) or value.get('hash') != digest(value.get('binding')):
            raise WorkError('GitHub sync evidence changed. Inspect it before continuing.')
        return value['binding']

    def _save(self, path, value):
        _directory(path.parent, create=True)
        atomic_json(path, dict(binding=value, hash=digest(value)))

    def _active(self):
        current = source_fingerprint(self.target)
        own = self.work.load()
        if own.get('status') not in {'accepted', 'closed_not_accepted'}:
            raise WorkError('Finish or inspect this delivery run before syncing the project.')
        for path in self.work.root.glob('*/state.json'):
            _directory(path.parent)
            value=json.loads(_read(path,4*1024*1024))
            if value.get('status') not in {'accepted','closed_not_accepted'} and (value.get('inflight')
                    or value.get('status')=='running' or value.get('expected_fingerprint')==current):
                raise WorkError('Another unfinished run uses this candidate. Finish or inspect it before syncing.')
        for pattern,label in [('*/local-handoff/intent.json','local commit'),('*/github-handoff/intent.json','GitHub publication')]:
            for path in self.work.root.glob(pattern):
                _directory(path.parent)
                wrapped=json.loads(_read(path,4*1024*1024));record=wrapped.get('binding',{})
                if wrapped.get('hash')!=digest(record):raise WorkError('A pending operation record changed. Inspect it before syncing.')
                if record.get('status')!='complete':
                    raise WorkError('A '+label+' needs inspection before project sync.')

    def _local(self):
        self.local._layout(); head, branch = self.local._head()
        if not head or not SHA.fullmatch(head): raise WorkError('Sync needs an existing local Git commit.')
        files = self.local._files()
        index_path = self.local.git_dir/'index'
        index = hashlib.sha256(_read(index_path,4*1024*1024)).hexdigest() if index_path.exists() else None
        reason = None
        try: self.local._index(head)
        except WorkError as error: reason = str(error)
        tree = self.local._text('rev-parse',head+'^{tree}')
        if self.local._tree(files) != tree:
            reason = reason or 'Local source has uncommitted changes or untracked files. Preserve them before syncing.'
        return dict(head=head, branch=branch, index=index, source_fingerprint=source_fingerprint(self.target),
            manifest=self.local._manifest(files), clean=reason is None, reason=reason)

    def _remotes(self):
        return GitHubHandoff(self.work, self.adapter)._remotes()

    def _destination(self):
        remotes = self._remotes()
        if not remotes: raise WorkError('This project has no configured GitHub remote. Connect its app repository first.')
        publication = GitHubHandoff(self.work,self.adapter)
        receipt = publication._record(publication.receipt_path)
        if receipt:
            remote = next((r for r in remotes if r['repository']==repository_name(receipt['upstream'])),None)
            if remote is None:raise WorkError('The recorded PR upstream is no longer configured. Review project remotes before syncing.')
        else:
            remote = next((r for r in remotes if r['name']=='upstream'), None) or next((r for r in remotes if r['name']=='origin'), None)
        if remote is None: raise WorkError('Configure an explicit origin or upstream app remote before syncing.')
        return remote['repository'], digest(remotes)

    def _remote(self):
        repository, remotes_hash = self._destination()
        account = self.adapter.account(); repo = self.adapter.repository(repository)
        if (not isinstance(account, dict) or type(account.get('id')) is not int or account['id']<=0
                or not isinstance(account.get('login'),str) or not account['login']):
            raise WorkError('The current GitHub account could not be verified.')
        if (not isinstance(repo,dict) or type(repo.get('id')) is not int or repo['id']<=0
                or repository_name(repo.get('full_name')) != repository or type(repo.get('private')) is not bool):
            raise WorkError('The GitHub repository identity could not be verified.')
        branch = field(repo.get('default_branch'), 'default branch', 180)
        GitHubHandoff(self.work,self.adapter)._branch(branch)
        sha = self.adapter.branch(repository,branch)
        if not isinstance(sha,str) or not SHA.fullmatch(sha):
            raise WorkError('The current GitHub default branch could not be verified.')
        return dict(repository=dict(id=repo['id'],full_name=repo['full_name'],private=repo['private'],default_branch=branch),
            account=dict(id=account['id'],login=account['login']), remote_branch=branch, remote_sha=sha, remotes_hash=remotes_hash)

    def _pr(self, remote):
        receipt = GitHubHandoff(self.work,self.adapter)._record(GitHubHandoff(self.work,self.adapter).receipt_path)
        if not receipt: return None
        value = self.adapter.pull(receipt['upstream'],receipt['number'])
        number = receipt['number']; expected = 'https://github.com/'+receipt['upstream']+'/pull/'+str(number)
        if (not isinstance(value,dict) or value.get('number')!=number or value.get('html_url')!=expected
                or repository_name(value.get('base',{}).get('repo',{}).get('full_name'))!=repository_name(receipt['upstream'])
                or value.get('base',{}).get('repo',{}).get('id')!=remote['repository']['id']
                or value.get('head',{}).get('sha')!=receipt['commit']
                or value.get('state') not in {'open','closed'} or type(value.get('draft')) is not bool):
            raise WorkError('The saved pull request no longer matches its recorded repository and commit.')
        merged = value.get('merged') is True or bool(value.get('merged_at'))
        state = 'merged' if merged else 'closed' if value.get('state')=='closed' else 'draft' if value.get('draft') is True else 'open'
        return dict(number=number,url=expected,state=state,merged_at=value.get('merged_at'))

    def _snapshot(self, check):
        name=check.get('snapshot')
        if not isinstance(name,str) or not re.fullmatch(r'[a-f0-9]{24}',name):
            raise WorkError('The saved sync snapshot identity is invalid.')
        path=self.directory/'snapshots'/name
        _directory(path)
        for directory in (path/'objects',path/'refs'):
            _directory(directory)
            if any(p.is_symlink() for p in directory.rglob('*')):
                raise WorkError('The sync snapshot contains unsafe Git metadata.')
        if run_git(path,'rev-parse','refs/heads/incoming').decode().strip()!=check['remote_sha']:
            raise WorkError('The saved remote snapshot changed. Check GitHub again.')
        return path

    def _tree_files(self, snapshot, head):
        listing=run_git(snapshot,'ls-tree','-r','-l','-z',head)
        result=[];total=0
        for entry in listing.split(b'\0'):
            if not entry: continue
            info,name=entry.split(b'\t',1);mode,kind,oid,size=info.split();name=name.decode('utf-8');safe_path(name)
            if kind!=b'blob' or mode not in {b'100644',b'100755'}:
                raise WorkError('Remote symlinks/submodules need manual sync.')
            size=int(size);total+=size
            if len(result)>=MAX_FILES or size>MAX_FILE or total>MAX_BYTES:
                raise WorkError('The remote source exceeds the bounded sync file review.')
            data=run_git(snapshot,'cat-file','blob',oid.decode())
            if len(data)!=size:raise WorkError('Remote source bytes changed during review.')
            result.append(dict(path=name,bytes=size,sha256=hashlib.sha256(data).hexdigest(),
                mode=0o755 if mode==b'100755' else 0o644,_data=data))
        return result

    def _relation(self,snapshot,local,new):
        if not local['clean']:return 'dirty'
        old=local['head']
        if old==new:return 'up_to_date'
        env=GitHubCLI()._env();env['GIT_NO_REPLACE_OBJECTS']='1'
        def ancestor(a,b):
            result=subprocess.run(['git','-c','core.hooksPath=/dev/null','-C',str(snapshot),'merge-base','--is-ancestor',a,b],capture_output=True,timeout=15,env=env)
            if result.returncode not in {0,1}:raise WorkError('Local and remote ancestry could not be established.')
            return result.returncode==0
        if ancestor(old,new):return 'updates_available'
        if ancestor(new,old):return 'local_ahead'
        return 'diverged'

    def _ready(self):
        self._active()
        intent=self._record(self.intent_path)
        if intent and intent['status']!='complete':
            raise WorkError('A prior local sync needs inspection. Do not retry the update automatically.')

    def _inspect(self):
        self._ready();local=self._local();remote=self._remote()
        _directory(self.directory/'snapshots',create=True)
        name=secrets.token_hex(12);snapshot=self.directory/'snapshots'/name
        self.adapter.fetch(self.target,local['head'],remote['repository']['full_name'],remote['remote_branch'],snapshot)
        check=dict(**remote,local=local,snapshot=name,checked_at=now())
        path=self._snapshot(check)
        if len(run_git(path,'rev-list','--all',local['head']).splitlines())>4096:
            raise WorkError('Fetched history exceeds the supported sync commit bound.')
        self._tree_files(path,remote['remote_sha'])
        check.update(relation=self._relation(path,local,remote['remote_sha']),pr=self._pr(remote))
        if self._local()!=local or self._remote()!=remote:
            raise WorkError('Local source or GitHub identity changed during inspection. Check again.')
        self._save(self.check_path,check)
        return check

    def check(self):
        with self.work.locked():self._inspect()
        return self.view()

    def _changes(self,old,new):
        old={i['path']:i for i in old};new={i['path']:i for i in new};changes=[];remaining=128000
        for name in sorted(set(old)|set(new)):
            a,b=old.get(name),new.get(name)
            if a and b and (a['sha256'],a['mode'])==(b['sha256'],b['mode']):continue
            left=a['_data'] if a else b'';right=b['_data'] if b else b'';binary=b'\0' in left+right;diff=''
            if not binary:
                try:diff=''.join(difflib.unified_diff(left.decode().splitlines(keepends=True),right.decode().splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
                except UnicodeError:binary=True
            raw=diff.encode();shown=raw[:min(16000,remaining)].decode(errors='ignore');remaining-=len(shown.encode())
            changes.append(dict(path=name,status='added' if not a else 'deleted' if not b else 'modified',
                old_bytes=len(left),new_bytes=len(right),sha256=b['sha256'] if b else None,binary=binary,
                diff=shown,truncated=len(shown.encode())<len(raw)))
        return changes

    def _conflicts(self,old,new):
        old={i['path']:i for i in old}
        for item in new:
            relative=safe_path(item['path']);path=self.target/relative
            for parent in relative.parents:
                current=self.target/parent
                if current.is_symlink() or current.exists() and not current.is_dir():
                    raise WorkError('An incoming path conflicts with an existing file or symlink. Use manual Git.')
            if path.is_symlink() or path.exists() and item['path'] not in old:
                raise WorkError('An incoming file would replace an existing untracked or ignored path. Preserve it and review again.')

    def review(self):
        with self.work.locked():
            check=self._inspect()
            if check['relation']!='updates_available':
                raise WorkError('A clean same-history fast-forward is required. Dirty, ahead, diverged or squash-merged work needs manual reconciliation.')
            snapshot=self._snapshot(check);old=self._tree_files(snapshot,check['local']['head']);new=self._tree_files(snapshot,check['remote_sha'])
            self._conflicts(old,new)
            shas=run_git(snapshot,'rev-list','--reverse',check['local']['head']+'..'+check['remote_sha']).decode().splitlines()
            if len(shas)>100:raise WorkError('More than 100 incoming commits require manual review.')
            commits=[dict(sha=sha,subject=run_git(snapshot,'show','-s','--format=%s',sha).decode(errors='replace').strip()[:400]) for sha in shas]
            review=dict(**check,changes=self._changes(old,new),commits=commits,commit_count=len(commits),
                old_manifest=self.local._manifest(old),new_manifest=self.local._manifest(new),new_tree=self.local._tree(new))
            self._save(self.review_path,review)
        return self.view()

    def view(self):
        result=dict(status='not_checked',reason=None,configured=False,can_check=False,can_review=False,
            can_update=False,can_reconcile=False,check=None,review=None,receipt=None,defaults={})
        try:
            result['receipt']=self._record(self.receipt_path)
            check=self._record(self.check_path);review=self._record(self.review_path);intent=self._record(self.intent_path)
            if check:result['check']=dict(check,check_hash=digest(check))
            if review:result['review']=dict(review,review_hash=digest(review))
            repository,_=self._destination();result.update(configured=True,defaults=dict(repository=repository,branch=''))
            if not getattr(self.adapter,'available',True):raise WorkError('Install GitHub CLI and sign in before checking GitHub updates.')
            if intent and intent['status']!='complete':
                result.update(status='needs_inspection',reason='A local sync was interrupted. Inspect the saved transition before any further update.',can_reconcile=True)
                return result
            self._active();local=self._local();result['can_check']=True
            if check:
                stale=check['local']!=local or check['remotes_hash']!=self._destination()[1]
                status='updated' if result['receipt'] and local['head']==result['receipt']['new_head'] and stale else 'stale' if stale else check['relation']
                result.update(status=status,can_review=not stale and check['relation']=='updates_available',
                    reason='Local source or remote configuration changed. Check GitHub again.' if stale and status!='updated' else local['reason'])
                result['can_update']=bool(review and not stale and review['local']==local and review['remote_sha']==check['remote_sha'] and review['repository']==check['repository'])
            elif not local['clean']:result.update(status='dirty',reason=local['reason'])
        except (WorkError,OSError,ValueError,TypeError,KeyError) as error:
            result.update(status='unavailable',reason=str(error),can_check=False,can_review=False,can_update=False,can_reconcile=False)
        return result

    def _write_file(self,path,data,mode):
        _directory(path.parent,create=True)
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as stream:
            temporary=Path(stream.name);stream.write(data);stream.flush();os.fsync(stream.fileno())
        try:temporary.chmod(mode);os.replace(temporary,path)
        finally:temporary.unlink(missing_ok=True)

    def _verify_path(self,item):
        path=self.target/item['path']
        _directory(path.parent)
        if not path.exists() or path.is_symlink():raise WorkError('A source path changed during the sync transaction.')
        data=_read(path,MAX_FILE)
        if hashlib.sha256(data).hexdigest()!=item['sha256'] or stat.S_IMODE(path.stat().st_mode)!=item['mode']:
            raise WorkError('A source path changed during the sync transaction.')

    def _completed(self,review,intent):
        local=self._local()
        if (local['head']!=review['remote_sha'] or local['branch']!=review['local']['branch']
                or not local['clean'] or local['manifest']!=review['new_manifest']):
            raise WorkError('The ref, index and source do not match a completed sync. Inspect manually; no update was replayed.')
        receipt=dict(review_hash=digest(review),old_head=review['local']['head'],new_head=review['remote_sha'],
            branch=local['branch'],repository=review['repository']['full_name'],remote_branch=review['remote_branch'],
            old_source_fingerprint=review['local']['source_fingerprint'],new_source_fingerprint=local['source_fingerprint'],
            actor=intent['actor'],at=now(),manifest=review['new_manifest'])
        history=self.directory/'receipts'/(digest(review)+'.json')
        previous=self._record(history)
        if previous:receipt=previous
        else:self._save(history,receipt)
        self._save(self.receipt_path,receipt);self._save(self.intent_path,dict(intent,status='complete',phase='verified'))
        return receipt

    def update(self,review_hash,actor):
        actor=field(actor,'reviewer name',200)
        with self.work.locked():
            history=self._record(self.directory/'receipts'/(review_hash+'.json')) if isinstance(review_hash,str) and re.fullmatch(r'[a-f0-9]{64}',review_hash) else None
            if history:
                value=self.view();value['repeated_update']=history
                return value
            self._ready();review=self._record(self.review_path)
            if not review or digest(review)!=review_hash:raise WorkError('Review the exact incoming GitHub update before confirming it.')
            if self._local()!=review['local'] or not review['local']['clean'] or self._remote()!={k:review[k] for k in ('repository','account','remote_branch','remote_sha','remotes_hash')}:
                raise WorkError('Local source, index, branch or GitHub target changed. Review the update again.')
            snapshot=self._snapshot(review);old=self._tree_files(snapshot,review['local']['head']);new=self._tree_files(snapshot,review['remote_sha'])
            if self.local._manifest(old)!=review['old_manifest'] or self.local._manifest(new)!=review['new_manifest']:
                raise WorkError('The reviewed snapshot changed.')
            if self._relation(snapshot,review['local'],review['remote_sha'])!='updates_available':raise WorkError('Only a fast-forward update is authorized.')
            self._conflicts(old,new)
            if self._local()!=review['local']:raise WorkError('Local files changed before the update lock.')
            lock=self.local.git_dir/'index.lock';descriptor=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_RDWR|os.O_NOFOLLOW,0o600);owned=os.fstat(descriptor)
            intent=dict(status='applying',phase='prepared',review_hash=review_hash,actor=actor,at=now(),
                lock=dict(device=owned.st_dev,inode=owned.st_ino),old_head=review['local']['head'],new_head=review['remote_sha'])
            mutating=False
            try:
                self._save(self.intent_path,intent)
                if self._local()!=review['local']:raise WorkError('The local project changed before exclusive update.')
                with tempfile.TemporaryDirectory(prefix='sync-import-',dir=self.directory) as name:
                    pack=Path(name)/'incoming.pack';export_pack(snapshot,review['remote_sha'],pack)
                    self.local._git('index-pack','--stdin',data=pack.read_bytes(),extra_env={'GIT_NO_REPLACE_OBJECTS':'1','GIT_CONFIG_GLOBAL':os.devnull})
                    index=Path(name)/'new-index'
                    self.local._git('read-tree',review['remote_sha'],extra_env={'GIT_INDEX_FILE':str(index),'GIT_NO_REPLACE_OBJECTS':'1','GIT_CONFIG_GLOBAL':os.devnull})
                    index_data=_read(index,4*1024*1024)
                pending=memoryview(index_data)
                while pending:pending=pending[os.write(descriptor,pending):]
                os.fsync(descriptor)
                self._active()
                if self._local()!=review['local'] or self._remote()!={k:review[k] for k in ('repository','account','remote_branch','remote_sha','remotes_hash')}:
                    raise WorkError('The reviewed project or GitHub identity changed before applying source.')
                intent.update(phase='writing_files');self._save(self.intent_path,intent);mutating=True
                old_map={i['path']:i for i in old};new_map={i['path']:i for i in new}
                for name in sorted(set(old_map)|set(new_map)):
                    a,b=old_map.get(name),new_map.get(name)
                    if a and b and (a['sha256'],a['mode'])==(b['sha256'],b['mode']):continue
                    if a:self._verify_path(a)
                    elif (self.target/name).exists() or (self.target/name).is_symlink():raise WorkError('An untracked path appeared during sync; it was preserved.')
                    if b:self._write_file(self.target/name,b['_data'],b['mode'])
                    else:(self.target/name).unlink()
                if self.local._manifest(self.local._files())!=review['new_manifest']:
                    raise WorkError('The source changed during update. Inspect the saved partial transition.')
                info=lock.lstat()
                if (info.st_dev,info.st_ino)!=(owned.st_dev,owned.st_ino):raise WorkError('Index lock ownership changed during update.')
                if self.local._head()!=(review['local']['head'],review['local']['branch']):raise WorkError('HEAD changed during update.')
                current_index=hashlib.sha256(_read(self.local.git_dir/'index',4*1024*1024)).hexdigest()
                if current_index!=review['local']['index']:raise WorkError('Staging changed during the saved transition.')
                intent.update(phase='installing_index');self._save(self.intent_path,intent)
                os.replace(lock,self.local.git_dir/'index')
                intent.update(phase='updating_ref');self._save(self.intent_path,intent)
                self.local._git('update-ref',review['local']['branch'],review['remote_sha'],review['local']['head'],extra_env={'GIT_NO_REPLACE_OBJECTS':'1','GIT_CONFIG_GLOBAL':os.devnull})
                self._completed(review,intent)
            except BaseException:
                if not mutating:
                    info=lock.lstat() if lock.exists() else None
                    if info and (info.st_dev,info.st_ino)==(owned.st_dev,owned.st_ino):lock.unlink()
                    self._save(self.intent_path,dict(intent,status='complete',phase='not_applied'))
                else:self._save(self.intent_path,dict(intent,status='needs_inspection'))
                raise
            finally:os.close(descriptor)
        return self.view()

    def reconcile(self,actor):
        actor=field(actor,'reviewer name',200)
        with self.work.locked():
            intent=self._record(self.intent_path);review=self._record(self.review_path)
            if not intent or intent['status']=='complete':return self.view()
            if not review or digest(review)!=intent['review_hash']:raise WorkError('The interrupted review identity changed. Inspect manually.')
            self._active()
            self._completed(review,dict(intent,inspected_by=actor,inspected_at=now()))
        return self.view()
