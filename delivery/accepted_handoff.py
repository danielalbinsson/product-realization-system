"""Exact accepted-source review and explicitly authorized local Git commits.

Historical coordinator acceptance is immutable. A separate receipt records the
HEAD transition; no source, hooks, user configuration or remote is executed.
"""
from __future__ import annotations
import contextlib
import difflib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tempfile

from delivery.project_setup import _directory, _read
from delivery.work import Coordinator, WorkError, atomic_json, digest, now, source_fingerprint

MAX_FILES, MAX_BYTES, MAX_FILE = 512, 32 * 1024 * 1024, 8 * 1024 * 1024
PRIVATE = {'.git', '.ssh', '.aws', '.codex', '.claude', '.netrc', '.npmrc', '.git-credentials',
           '.local', '.config', 'node_modules', '.venv', 'venv', '__pycache__', '.next', 'target', 'dist',
           'auth.json', 'credentials.json', 'id_rsa', 'id_ed25519'}


def safe_path(name):
    path = PurePosixPath(name)
    if (not name or path.is_absolute() or '..' in path.parts or any(ord(c) < 32 for c in name)
            or any(part.lower() in PRIVATE for part in path.parts)
            or any(part.lower().startswith('.env') and part.lower() not in {'.env.example', '.env.sample', '.env.template'} for part in path.parts)
            or path.suffix.lower() in {'.pem', '.key', '.p12', '.pfx'}):
        raise WorkError(f'Protected or unsupported source path {name!r}. Inspect it and use manual handoff for this repository.')
    try:
        name.encode('utf-8')
    except UnicodeError as exc:
        raise WorkError('Source paths must be valid UTF-8 for this review.') from exc
    return path


class AcceptedSourceChanged(WorkError):
    """The acceptance is historical; it cannot authorize the current source."""


class AcceptedHandoff:
    def __init__(self, work: Coordinator):
        self.work, self.target = work, work.target
        self.git_dir = work.root.parent
        self.directory = work.directory / 'local-handoff'
        self.review_path = self.directory / 'review.json'
        self.receipt_path = self.directory / 'commit.json'
        self.intent_path = self.directory / 'intent.json'

    def _git(self, *args, data=None, extra_env=None, allow_fail=False):
        env = {key: value for key, value in os.environ.items() if key in {'PATH', 'HOME', 'LANG', 'LC_ALL', 'TMPDIR', 'TMP', 'TEMP', 'SYSTEMROOT'}}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0', GIT_PAGER='cat')
        env.update(extra_env or {})
        command = ['git', '--no-pager', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null',
                   '-c', 'core.attributesFile=/dev/null', '-c', 'commit.gpgsign=false', '-c', 'core.autocrlf=false',
                   '-c', 'core.untrackedCache=false', '-C', str(self.target), *args]
        result = subprocess.run(command, input=data, capture_output=True, env=env, timeout=30)
        if result.returncode and not allow_fail:
            raise WorkError('The reviewed Git operation was refused. Inspect Git state; no automatic reset or retry was performed.')
        return result

    def _text(self, *args, **kwargs):
        return self._git(*args, **kwargs).stdout.decode('utf-8').strip()

    def _record(self, path):
        if path.is_symlink():
            raise WorkError('Local handoff metadata must not be a symlink.')
        if not path.exists():
            return None
        _directory(path.parent)
        value = json.loads(_read(path, 4 * 1024 * 1024))
        if value.get('hash') != digest(value.get('binding')):
            raise WorkError('Local handoff evidence changed. Inspect it before continuing.')
        return value['binding']

    def _save(self, path, value):
        _directory(self.directory, create=True)
        atomic_json(path, {'binding': value, 'hash': digest(value)})

    def _layout(self):
        if not (self.target / '.git').is_dir() or (self.target / '.git').is_symlink():
            raise WorkError('Automatic local commit requires a regular repository .git directory; linked worktrees and bare layouts need manual Git.')
        _directory(self.git_dir)
        if Path(self._text('rev-parse', '--path-format=absolute', '--git-common-dir')).resolve() != self.git_dir:
            raise WorkError('Shared Git layouts require manual Git.')
        _directory(self.git_dir / 'objects')
        if any(path.is_symlink() for path in (self.git_dir / 'objects').iterdir()):
            raise WorkError('Object-store symlinks require manual Git.')
        for name in ('index', 'HEAD', 'objects/info/alternates'):
            if (self.git_dir / name).is_symlink():
                raise WorkError('Git metadata symlinks are unsupported for automatic commits.')
        if (self.git_dir / 'objects/info/alternates').exists():
            raise WorkError('Alternate object stores require manual Git.')
        for name in ('MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'rebase-merge', 'rebase-apply', 'BISECT_LOG'):
            if (self.git_dir / name).exists():
                raise WorkError('Finish the existing Git operation before preparing a local commit.')

    def _head(self):
        result = self._git('rev-parse', '--verify', 'HEAD', allow_fail=True)
        head = result.stdout.decode().strip() if result.returncode == 0 else None
        branch = self._git('symbolic-ref', '-q', 'HEAD', allow_fail=True)
        if branch.returncode or not branch.stdout.startswith(b'refs/heads/'):
            raise WorkError('Choose a local branch before preparing a commit; detached HEAD is unsupported.')
        return head, branch.stdout.decode().strip()

    def _index(self, head):
        index = self.git_dir / 'index'
        if index.is_symlink():
            raise WorkError('Git index must not be a symlink.')
        value = _read(index, 4 * 1024 * 1024) if index.exists() else None
        if self._git('ls-files', '--unmerged', '-z').stdout:
            raise WorkError('Resolve index conflicts manually before committing.')
        flags = self._git('ls-files', '-v', '-z', '--cached').stdout
        if any(entry[:1] != b'H' for entry in flags.split(b'\0') if entry):
            raise WorkError('Special index flags need manual Git; the factory will not replace that staging state.')
        if head:
            result = self._git('diff', '--cached', '--quiet', '--no-ext-diff', '--no-textconv', head, '--', allow_fail=True)
            clean = result.returncode == 0
        else:
            clean = not self._git('ls-files', '--cached', '-z').stdout
        if not clean:
            raise WorkError('Your staging index contains changes. Preserve or finish that staged work before using this action; the factory will not reset it.')
        return hashlib.sha256(value).hexdigest() if value is not None else None

    def _files(self):
        names = self._git('ls-files', '-z', '--cached', '--others', '--exclude-standard').stdout
        if len(names) > 256_000:
            raise WorkError('Source paths exceed the local handoff review limit.')
        names = sorted(set(names.split(b'\0')) - {b''})
        if len(names) > MAX_FILES:
            raise WorkError('This source snapshot exceeds the 512-file handoff limit; use manual Git.')
        result, total = [], 0
        for encoded in names:
            name = os.fsdecode(encoded); relative = safe_path(name)
            path = self.target / relative
            for component in relative.parents:
                if (self.target / component).is_symlink():
                    raise WorkError('Source symlinks require manual handoff.')
            if not path.exists() and not path.is_symlink():
                continue
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
                    raise WorkError('Only bounded regular source files support automatic handoff.')
                data = stream.read(MAX_FILE + 1)
            total += len(data)
            if len(data) > MAX_FILE or total > MAX_BYTES:
                raise WorkError('This candidate exceeds the 32 MB local handoff limit.')
            result.append({'path': name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                           'mode': stat.S_IMODE(info.st_mode), '_data': data})
        return result

    @staticmethod
    def _manifest(files):
        return [{k: v for k, v in item.items() if k != '_data'} for item in files]

    def _accepted(self, candidate=None):
        self.work._assert_dependency_consistency()
        state = self.work.load(); acceptance = state.get('acceptance') or {}
        accepted = state.get('expected_fingerprint')
        recorded = any(item.get('event') == 'handoff.accepted' and item.get('detail', {}).get('candidate') == accepted for item in state.get('events', []))
        if state['status'] != 'accepted' or not recorded or not acceptance.get('actor') or acceptance.get('candidate') != accepted or (candidate and candidate != accepted):
            raise WorkError('This action requires the exact recorded accepted candidate.')
        files = self._files(); manifest = self._manifest(files)
        current = source_fingerprint(self.target)
        receipt = self._record(self.receipt_path)
        if current != accepted:
            head, branch = self._head()
            if (not receipt or receipt['candidate'] != accepted or receipt['commit'] != head
                    or receipt['branch'] != branch or receipt['manifest'] != manifest):
                raise AcceptedSourceChanged('Source or HEAD changed since acceptance. The old acceptance remains recorded; this action needs a matching current candidate.')
            if self._text('rev-parse', head + '^{tree}') != receipt['tree']:
                raise WorkError('Recorded local commit tree no longer matches.')
        return state, files, receipt, current

    def _tree(self, files):
        algorithm = self._text('rev-parse', '--show-object-format')
        if algorithm not in {'sha1', 'sha256'}: raise WorkError('This Git object format requires manual handoff.')
        def oid(kind, value):
            return hashlib.new(algorithm, kind.encode() + b' ' + str(len(value)).encode() + b'\0' + value).digest()
        root = {}
        for item in files:
            parts = PurePosixPath(item['path']).parts; current = root
            for part in parts[:-1]: current = current.setdefault(part, {})
            current[parts[-1]] = (b'100755' if item['mode'] & 0o111 else b'100644', oid('blob', item['_data']))
        def tree(entries):
            value = b''
            for name in sorted(entries, key=lambda key: key.encode() + (b'/' if isinstance(entries[key], dict) else b'')):
                item = entries[name]; mode, child = (b'40000', tree(item)) if isinstance(item, dict) else item
                value += mode + b' ' + name.encode() + b'\0' + child
            return oid('tree', value)
        return tree(root).hex()

    def _no_other_work(self, current):
        if not self.work.root.exists(): return
        for path in self.work.root.glob('*/state.json'):
            if path == self.work.state_path: continue
            if path.is_symlink(): raise WorkError('Another run has unsafe metadata; inspect it first.')
            value = json.loads(_read(path, 4 * 1024 * 1024))
            if value.get('status') != 'accepted' and (value.get('inflight') or value.get('status') == 'running'
                    or value.get('expected_fingerprint') == current):
                raise WorkError('Another unfinished run uses this candidate. Finish or inspect that work before previewing or committing this accepted version.')

    def authorize(self, candidate):
        _, files, _, current = self._accepted(candidate)
        self._no_other_work(current)
        manifest = self._manifest(files)
        if len(files) > 256 or sum(item['bytes'] for item in files) > 8 * 1024 * 1024:
            raise WorkError('This candidate exceeds the managed preview copy limit. Use its manual run instructions.')
        return {'target': str(self.target), 'candidate': candidate, 'source_fingerprint': current, 'files': manifest}

    def view(self):
        state = self.work.load()
        acceptance = state.get('acceptance') or {}
        recorded = any(item.get('event') == 'handoff.accepted' and item.get('detail', {}).get('candidate') == state['expected_fingerprint'] for item in state.get('events', []))
        valid = state['status'] == 'accepted' and recorded and bool(acceptance.get('actor')) and acceptance.get('candidate') == state['expected_fingerprint']
        result = {'accepted': valid, 'candidate': state['expected_fingerprint'],
                  'status': 'not_accepted', 'can_review': False, 'reason': None, 'commit': None, 'review': None,
                  'identity': {'name': '', 'email': ''}}
        if not result['accepted']:
            return result
        result['status'] = 'not_recorded'
        try:
            receipt = self._record(self.receipt_path)
            if receipt:
                result.update(status='committed', commit={key: receipt[key] for key in ('commit', 'parent', 'tree', 'branch', 'candidate', 'at', 'actor', 'message')})
            intent = self._record(self.intent_path)
            if intent and intent['status'] != 'complete':
                raise WorkError('A local commit was interrupted or uncertain. Inspect its saved intent and Git HEAD; do not retry automatically.')
            self._layout(); _, files, _, current = self._accepted()
            self._no_other_work(current)
            if not receipt:
                head, _ = self._head(); self._index(head)
                if head and self._tree(files) == self._text('rev-parse', head + '^{tree}'):
                    result.update(status='matches_head', reason='This accepted source already matches Git HEAD. No new commit is needed.')
                else:
                    result['can_review'] = True
            for field in ('name', 'email'):
                value = self._git('config', '--get', 'user.' + field, allow_fail=True).stdout.decode(errors='replace').strip()
                result['identity'][field] = value[:254]
            review = self._record(self.review_path)
            if review and not receipt:
                result['review'] = dict(review, review_hash=digest(review))
        except AcceptedSourceChanged:
            result.update(status='historical', can_review=False,
                reason='This task records an earlier accepted version. Local files or Git HEAD have changed since then. '
                       'The original acceptance is preserved; preview, commit and publication need a matching version.')
        except (WorkError, OSError, ValueError, KeyError) as error:
            result.update(can_review=False, reason=str(error), status='committed' if result['commit'] else 'unavailable')
        return result

    def _baseline(self, head):
        if not head:
            return {}
        listing = self._git('ls-tree', '-r', '-l', '-z', head).stdout
        result, total = {}, 0
        for line in listing.split(b'\0'):
            if not line: continue
            info, path = line.split(b'\t', 1); mode, kind, oid, size = info.split()
            name = os.fsdecode(path); safe_path(name)
            if kind != b'blob' or mode not in (b'100644', b'100755'):
                raise WorkError('Baseline symlinks/submodules require manual Git.')
            total += int(size)
            if len(result) >= MAX_FILES or int(size) > MAX_FILE or total > MAX_BYTES:
                raise WorkError('The baseline exceeds the bounded review limit.')
            result[name] = {'oid': oid.decode(), 'mode': int(mode, 8), 'bytes': int(size)}
        return result

    def _changes(self, files, baseline):
        current = {item['path']: item for item in files}; changes = []; remaining = 128_000
        for name in sorted(set(current) | set(baseline)):
            new, old = current.get(name), baseline.get(name)
            old_data = self._git('cat-file', 'blob', old['oid']).stdout if old else b''
            new_data = new['_data'] if new else b''
            mode = (0o100755 if new['mode'] & 0o111 else 0o100644) if new else None
            if old and new and old_data == new_data and old['mode'] == mode:
                continue
            binary = b'\0' in old_data or b'\0' in new_data
            diff = ''
            if not binary:
                try:
                    lines = difflib.unified_diff(old_data.decode('utf-8').splitlines(keepends=True), new_data.decode('utf-8').splitlines(keepends=True), fromfile='a/' + name, tofile='b/' + name)
                    diff = ''.join(lines)
                except UnicodeError:
                    binary = True
            size = len(diff.encode()); limit = min(16_000, remaining); shown = diff.encode()[:limit].decode('utf-8', errors='ignore'); remaining -= len(shown.encode())
            changes.append({'path': name, 'status': 'added' if not old else 'deleted' if not new else 'modified',
                            'binary': binary, 'old_bytes': len(old_data), 'new_bytes': len(new_data),
                            'sha256': new['sha256'] if new else None, 'mode': mode, 'diff': shown, 'truncated': size > limit})
        return changes

    @staticmethod
    def _field(value, name, maximum):
        if not isinstance(value, str) or not value.strip() or len(value.encode()) > maximum or '\0' in value:
            raise WorkError(f'Provide a bounded {name}.')
        return value.strip()

    def review(self, message, author_name, author_email):
        message = self._field(message, 'commit message', 4000)
        author_name = self._field(author_name, 'author name', 200)
        author_email = self._field(author_email, 'author email', 254)
        if any(c in author_name + author_email for c in '\n\r<>') or not re.fullmatch(r'[^\s@]+@[^\s@]+', author_email):
            raise WorkError('Use a plain author name and email address for this commit.')
        with self.work.locked():
            self._layout(); state, files, receipt, current = self._accepted()
            self._no_other_work(current)
            if receipt: raise WorkError('This accepted candidate already has a recorded local commit.')
            intent = self._record(self.intent_path)
            if intent and intent['status'] != 'complete': raise WorkError('Inspect the interrupted local commit before making another review.')
            head, branch = self._head(); index = self._index(head); baseline = self._baseline(head)
            changes = self._changes(files, baseline)
            if not changes: raise WorkError('The accepted source already matches HEAD. There are no changes to commit.')
            binding = {'target': str(self.target), 'run_id': self.work.run_id, 'candidate': state['expected_fingerprint'],
                       'parent': head, 'branch': branch, 'index': index, 'manifest': self._manifest(files), 'tree': self._tree(files),
                       'changes': changes, 'message': message, 'author': {'name': author_name, 'email': author_email}}
            if source_fingerprint(self.target) != state['expected_fingerprint']:
                raise WorkError('Source changed during review. Review the current candidate again.')
            self._save(self.review_path, binding)
            return dict(binding, review_hash=digest(binding))

    def commit(self, review_hash, candidate, actor):
        actor = self._field(actor, 'reviewer name', 200)
        with self.work.locked():
            self._layout(); state, files, receipt, current = self._accepted(candidate)
            self._no_other_work(current)
            if receipt:
                if receipt['review_hash'] == review_hash: return self.view()
                raise WorkError('This candidate already has a different local commit receipt.')
            review = self._record(self.review_path)
            if not review or digest(review) != review_hash or review['candidate'] != candidate:
                raise WorkError('Review the exact current commit proposal before creating a commit.')
            intent = self._record(self.intent_path)
            if intent and intent['status'] != 'complete': raise WorkError('An unfinished commit requires inspection; no commit was replayed.')
            head, branch = self._head(); index_hash = self._index(head)
            if (head != review['parent'] or branch != review['branch'] or index_hash != review['index']
                    or self._manifest(files) != review['manifest']):
                raise WorkError('Source, HEAD, branch or staging changed. Prepare a fresh exact review.')
            _directory(self.directory, create=True)
            lock = self.git_dir / 'index.lock'
            descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            ownership = os.fstat(descriptor); ref_updated = False
            try:
                # Acquiring index.lock must not legitimize an intervening stage.
                if self._index(head) != index_hash: raise WorkError('Staging changed before the exclusive lock.')
                with tempfile.TemporaryDirectory(prefix='commit-index-', dir=self.directory) as name:
                    temp_index = Path(name) / 'index'; env = {'GIT_INDEX_FILE': str(temp_index)}
                    self._git('read-tree', '--empty', extra_env=env)
                    entries = []
                    for item in files:
                        oid = self._text('hash-object', '-w', '--no-filters', '--stdin', data=item['_data'])
                        mode = '100755' if item['mode'] & 0o111 else '100644'
                        entries.append(mode.encode() + b' ' + oid.encode() + b'\t' + item['path'].encode() + b'\0')
                    if entries: self._git('update-index', '-z', '--index-info', data=b''.join(entries), extra_env=env)
                    tree = self._text('write-tree', extra_env=env)
                    if tree != review['tree']: raise WorkError('The prepared Git tree differs from the exact reviewed tree.')
                    identity = review['author']; env.update(GIT_AUTHOR_NAME=identity['name'], GIT_AUTHOR_EMAIL=identity['email'], GIT_COMMITTER_NAME=identity['name'], GIT_COMMITTER_EMAIL=identity['email'])
                    args = ['commit-tree', tree, '--no-gpg-sign'] + (['-p', head] if head else [])
                    commit = self._text(*args, data=(review['message'] + '\n').encode(), extra_env=env)
                    if self._head() != (head, branch) or self._index(head) != index_hash or source_fingerprint(self.target) != candidate:
                        raise WorkError('The reviewed candidate changed before commit. No branch was updated.')
                    index_bytes = _read(temp_index, 4 * 1024 * 1024)
                    pending = memoryview(index_bytes)
                    while pending:
                        pending = pending[os.write(descriptor, pending):]
                    os.fsync(descriptor)
                    intent = dict(status='prepared', review_hash=review_hash, candidate=candidate, parent=head,
                                  branch=branch, tree=tree, commit=commit, actor=actor, at=now())
                    self._save(self.intent_path, intent)
                    zero = '0' * len(commit)
                    info = lock.lstat()
                    if (info.st_dev, info.st_ino) != (ownership.st_dev, ownership.st_ino):
                        raise WorkError('Index lock ownership changed; no branch was updated.')
                    self._git('update-ref', branch, commit, head or zero)
                    ref_updated = True
                    info = lock.lstat()
                    if (info.st_dev, info.st_ino) != (ownership.st_dev, ownership.st_ino):
                        raise WorkError('Index lock ownership changed after the commit; inspect the saved intent.')
                    if self._head() != (commit, branch):
                        raise WorkError('HEAD changed after the commit; inspect the saved intent before touching staging.')
                    os.replace(lock, self.git_dir / 'index')
                    receipt = dict(intent, status='complete', manifest=review['manifest'], message=review['message'], author=identity)
                    self._save(self.receipt_path, receipt); self._save(self.intent_path, dict(intent, status='complete'))
            finally:
                os.close(descriptor)
                # Preserve the owned lock on uncertain ref/index transition for
                # inspection; never unlink another actor's lock.
                if not ref_updated and lock.exists():
                    info = lock.lstat()
                    if (info.st_dev, info.st_ino) == (ownership.st_dev, ownership.st_ino): lock.unlink()
            return self.view()
