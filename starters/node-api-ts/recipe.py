"""Frozen reviewed JavaScript tool commands; never execute package scripts."""
from __future__ import annotations
import argparse
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import uuid

PROFILE = 'node-api-ts-v1'
ROOT = Path(__file__).resolve().parents[2]
META = ROOT / '.git' / 'delivery-starter'
MAX_FILES, MAX_BYTES = 40000, 900 * 1024 * 1024
SKIP = {'.cache', '.vite', '.package-lock.json'}


def load(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError('Unsafe protected metadata.')
    return json.loads(path.read_text())


def metadata():
    value = load(META / 'manifest.json')
    for name in ('package.json', 'package-lock.json'):
        path = ROOT / name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != value['dependency_hashes'][name]:
            raise ValueError('Reviewed package manifest/lock changed; review a separate dependency scope.')
    for name in ('.npmrc', '.npm-extension.js', '.npm-extension.cjs', '.npm-extension.mjs'):
        if (ROOT / name).exists() or (ROOT / name).is_symlink():
            raise ValueError('Unreviewed npm configuration is not allowed.')
    lock = load(ROOT / 'package-lock.json')
    for item in lock.get('packages', {}).values():
        if item.get('link') or (item.get('resolved') and not item['resolved'].startswith('https://registry.npmjs.org/')):
            raise ValueError('Only reviewed npm-registry dependency tarballs are allowed.')
        if item.get('resolved') and not item.get('integrity', '').startswith('sha512-'):
            raise ValueError('Dependency tarball integrity is missing.')
    return value


def environment(meta):
    env = {key: value for key, value in os.environ.items() if key in {'HOME', 'LANG', 'LC_ALL', 'TMPDIR', 'TMP', 'TEMP', 'SYSTEMROOT'}}
    env.update(PATH=meta['toolchain']['path'], NEXT_TELEMETRY_DISABLED='1', CI='1', NODE_ENV='production')
    if os.environ.get('DELIVERY_SMOKE_TOKEN'):
        env['DELIVERY_SMOKE_TOKEN'] = os.environ['DELIVERY_SMOKE_TOKEN']
    return env


def execute(argv, meta, timeout=180):
    subprocess.run(argv, cwd=ROOT, env=environment(meta), stdin=subprocess.DEVNULL, check=True, timeout=timeout)


def open_dependency(relative):
    descriptor = os.open(ROOT / 'node_modules', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in Path(relative).parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            os.close(descriptor); descriptor = child
        return os.open(Path(relative).name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
    finally:
        os.close(descriptor)


def inventory():
    root = ROOT / 'node_modules'
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Installed dependency root must be a regular directory.')
    result, total = [], 0
    for directory, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(name for name in dirs if Path(directory) != root or name not in SKIP)
        for name in sorted([*dirs, *names]):
            path = Path(directory) / name
            if Path(directory) == root and name in SKIP:
                continue
            relative = str(path.relative_to(root))
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                continue
            if stat.S_ISLNK(info.st_mode):
                link = os.readlink(path)
                if os.path.isabs(link) or not path.resolve().is_relative_to(root.resolve()) or not path.resolve().is_file():
                    raise ValueError('Dependency symlink escapes the reviewed installed tree.')
                result.append({'path': relative, 'type': 'symlink', 'target': link})
            elif stat.S_ISREG(info.st_mode):
                with os.fdopen(open_dependency(relative), 'rb') as stream:
                    info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode) or total + info.st_size > MAX_BYTES:
                        raise ValueError('Dependency file exceeds reviewed bounds.')
                    sha = hashlib.file_digest(stream, 'sha256').hexdigest()
                total += info.st_size
                result.append({'path': relative, 'type': 'file', 'bytes': info.st_size,
                               'sha256': sha, 'mode': stat.S_IMODE(info.st_mode) & ~0o222})
            else:
                raise ValueError('Dependency inventory contains an unsupported file.')
            if len(result) > MAX_FILES or total > MAX_BYTES:
                raise ValueError('Installed dependencies exceed the reviewed copy bounds.')
    return result


def verify_dependencies():
    metadata()
    expected = load(META / 'dependencies.json')
    if inventory() != expected:
        raise ValueError('Installed dependency bytes changed; refusing build or browser copy.')
    return expected


def copy_dependencies(destination):
    entries = verify_dependencies()
    destination = Path(destination)
    if not destination.is_absolute() or destination.exists() or destination.is_symlink() or destination.parent.is_symlink():
        raise ValueError('Dependency copy needs a new absolute destination under an owned directory.')
    destination.mkdir()
    for item in entries:
        relative = Path(item['path'])
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Unsafe dependency copy path.')
        source, target = ROOT / 'node_modules' / relative, destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if item['type'] == 'symlink':
            target.symlink_to(item['target'])
        else:
            descriptor = open_dependency(relative)
            with os.fdopen(descriptor, 'rb') as stream, target.open('xb') as out:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size != item['bytes']:
                    raise ValueError('Dependency source changed during copying.')
                sha = hashlib.sha256()
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    sha.update(block); out.write(block)
            if sha.hexdigest() != item['sha256']:
                raise ValueError('Dependency source bytes changed during copying.')
            target.chmod(item['mode'] & ~0o222)
    print(json.dumps({'status': 'copied', 'files': len(entries)}), flush=True)


def install(meta):
    local = ROOT / '.local'
    if local.is_symlink():
        raise ValueError('Unsafe npm runtime storage.')
    local.mkdir(exist_ok=True)
    configs = []
    for name in ('npm-user.config', 'npm-global.config'):
        path = local / name
        if path.is_symlink() or (path.exists() and path.read_bytes()):
            raise ValueError('Unexpected npm configuration.')
        path.write_text(''); configs.append(path)
    execute([meta['toolchain']['tools']['npm'], 'ci', '--ignore-scripts', '--no-audit', '--no-fund',
             '--registry=https://registry.npmjs.org', '--include=dev', '--cache=' + str(local / 'npm-cache'),
             '--userconfig=' + str(configs[0]), '--globalconfig=' + str(configs[1])], meta)
    result = inventory()
    path = META / 'dependencies.json'
    if path.is_symlink():
        raise ValueError('Unsafe dependency inventory.')
    with tempfile.NamedTemporaryFile(mode='w', dir=META, prefix='dependencies-', suffix='.json', delete=False) as out:
        json.dump(result, out, sort_keys=True)
        temporary = Path(out.name)
    temporary.chmod(0o400); temporary.replace(path)
    print(json.dumps({'status': 'installed', 'files': len(result)}), flush=True)


NODE_SERVER = r'''
const [root, profile, portText] = process.argv.slice(1);
const { createServer } = await import('node:http');
const { pathToFileURL } = await import('node:url');
const nonce = process.env.DELIVERY_SMOKE_TOKEN;
let server;
if (profile === 'next-ts-v1') {
 const {default: next} = await import(pathToFileURL(root+'/node_modules/next/dist/server/next.js'));
 const app = next({dev:false,dir:root}); await app.prepare(); const handle=app.getRequestHandler();
 server=createServer((req,res)=>{if(req.url==='/health'){res.setHeader('content-type','application/json');res.end(JSON.stringify({status:'ok',...(nonce?{smoke_token:nonce}:{})}));}else handle(req,res);});
} else {
 const {createApp} = await import(pathToFileURL(root+'/.local/build/src/server.js'));
 server=createApp();
}
server.listen(Number(portText),'127.0.0.1',()=>console.log(JSON.stringify({port:server.address().port})));
'''


def serve(meta, port):
    if PROFILE == 'react-ts-v1':
        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(ROOT / 'dist'), **kwargs)
            def do_GET(self):
                if self.path == '/health':
                    body = {'status': 'ok'}
                    if os.environ.get('DELIVERY_SMOKE_TOKEN'):
                        body['smoke_token'] = os.environ['DELIVERY_SMOKE_TOKEN']
                    data = json.dumps(body).encode(); self.send_response(200)
                    self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data)))
                    self.end_headers(); self.wfile.write(data)
                else:
                    super().do_GET()
            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler)
        print(json.dumps({'port': server.server_address[1]}), flush=True)
        server.serve_forever()
    else:
        os.chdir(ROOT)
        os.execvpe(meta['toolchain']['tools']['node'], [meta['toolchain']['tools']['node'], '--input-type=module', '-e', NODE_SERVER,
                    str(ROOT), PROFILE, str(port)], environment(meta))


def smoke(meta):
    nonce = uuid.uuid4().hex
    env = environment(meta); env['DELIVERY_SMOKE_TOKEN'] = nonce
    process = subprocess.Popen([sys.executable, str(__file__), 'serve', '--port', '0'], cwd=ROOT, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    port = None
    try:
        import selectors
        selector = selectors.DefaultSelector()
        for stream in (process.stdout, process.stderr):
            os.set_blocking(stream.fileno(), False); selector.register(stream, selectors.EVENT_READ)
        pending, diagnostics = b'', b''
        deadline = time.monotonic() + 30
        try:
            while time.monotonic() < deadline and port is None:
                for key, _ in selector.select(.1):
                    block = os.read(key.fileobj.fileno(), 4096)
                    if not block:
                        selector.unregister(key.fileobj); continue
                    if key.fileobj is process.stderr:
                        diagnostics = (diagnostics + block)[-4000:]; continue
                    pending = (pending + block)[-64000:]
                    while b'\n' in pending:
                        line, pending = pending.split(b'\n', 1)
                        try: value = json.loads(line)
                        except ValueError: continue
                        if isinstance(value, dict) and type(value.get('port')) is int and 0 < value['port'] < 65536:
                            port = value['port']; break
                if process.poll() is not None and port is None:
                    raise ValueError('Starter exited before readiness: ' + diagnostics.decode(errors='replace'))
        finally:
            selector.close()
        if not port:
            raise ValueError('Starter did not report an actual port.')
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=5) as response:
            assert json.load(response).get('smoke_token') == nonce, 'Owned health nonce mismatch.'
        path = '/api/message' if PROFILE == 'node-api-ts-v1' else '/'
        with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=5) as response:
            assert response.status == 200 and response.read(100000), 'Starter body missing.'
    finally:
        # This is an ephemeral smoke-owned session, not a user server. One
        # uncatchable group signal avoids process-table access (forbidden by
        # the check sandbox) and duplicate post-reap Darwin killpg races.
        group_error = None
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except PermissionError as error:
            group_error = error
            if process.poll() is None:
                process.kill()
        process.wait(timeout=3)
        process.stdout.close(); process.stderr.close()
        if group_error is not None:
            raise ValueError('Owned smoke process-group termination was denied.') from group_error
        if port:
            import socket
            for _ in range(30):
                with socket.socket() as connection:
                    connection.settimeout(.1)
                    if connection.connect_ex(('127.0.0.1', port)) != 0: break
                time.sleep(.05)
            else: raise ValueError('Owned listener leaked.')
    print('Observed starter health nonce, body and bounded cleanup.', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['install', 'compile', 'unit', 'smoke', 'serve', 'verify-dependencies', 'copy-dependencies'])
    parser.add_argument('destination', nargs='?'); parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args(); meta = metadata()
    if not 0 <= args.port <= 65535: raise ValueError('Invalid port.')
    if args.phase == 'install': return install(meta)
    if args.phase == 'copy-dependencies': return copy_dependencies(args.destination)
    verify_dependencies()
    node = meta['toolchain']['tools']['node']; modules = ROOT / 'node_modules'
    if args.phase == 'verify-dependencies': print('Installed dependency bytes verified.'); return
    if args.phase == 'compile':
        execute([node, str(modules / 'typescript/bin/tsc'), '--project', 'tsconfig.json'], meta)
        if PROFILE == 'react-ts-v1': execute([node, str(modules / 'vite/bin/vite.js'), 'build'], meta)
        if PROFILE == 'next-ts-v1': execute([node, str(modules / 'next/dist/bin/next'), 'build', '--webpack'], meta)
    elif args.phase == 'unit':
        if PROFILE == 'node-api-ts-v1':
            execute([node, '--test', '.local/build/tests/domain.test.js', '.local/build/tests/server.test.js'], meta)
        else:
            execute([node, str(modules / 'typescript/bin/tsc'), '--project', 'tsconfig.tests.json'], meta)
            execute([node, '--test', '.local/test/tests/domain.test.js'], meta)
    elif args.phase == 'smoke': smoke(meta)
    elif args.phase == 'serve': serve(meta, args.port)


if __name__ == '__main__': main()
