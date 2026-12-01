"""Frozen dependency-free Cargo checks; no dependency resolution or downloads."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
META = ROOT / '.git' / 'delivery-starter'


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in {'compile', 'unit', 'smoke'}:
        raise ValueError('Choose compile, unit or smoke.')
    manifest = META / 'manifest.json'
    if manifest.is_symlink(): raise ValueError('Unsafe protected metadata.')
    meta = json.loads(manifest.read_text())
    for name in ('Cargo.toml', 'Cargo.lock'):
        path = ROOT / name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != meta['dependency_hashes'][name]:
            raise ValueError('Reviewed Cargo manifest/lock changed; dependency changes require review.')
    if any((ROOT / name).exists() or (ROOT / name).is_symlink() for name in ('build.rs', '.cargo', 'rust-toolchain', 'rust-toolchain.toml')):
        raise ValueError('Unreviewed Cargo configuration/build scripts are not permitted.')
    env = {key: value for key, value in os.environ.items() if key in {'HOME', 'LANG', 'LC_ALL', 'TMPDIR', 'TMP', 'TEMP', 'SYSTEMROOT', 'RUSTUP_HOME', 'CARGO_HOME'}}
    env['PATH'] = meta['toolchain']['path']
    cargo_home = ROOT / '.local' / 'cargo'
    if cargo_home.is_symlink() or (ROOT / '.local').is_symlink(): raise ValueError('Unsafe Cargo runtime directory.')
    cargo_home.mkdir(parents=True, exist_ok=True)
    env.update(CARGO_HOME=str(cargo_home), RUSTUP_AUTO_INSTALL='0', RUSTUP_NO_UPDATE_CHECK='1')
    cargo = meta['toolchain']['tools']['cargo']
    def run(argv, capture=False):
        return subprocess.run(argv, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, check=True,
                              timeout=120, capture_output=capture, text=True)
    if sys.argv[1] == 'compile':
        run([cargo, 'fmt', '--check'])
        run([cargo, 'clippy', '--locked', '--offline', '--', '-D', 'warnings'])
        run([cargo, 'build', '--locked', '--offline'])
    elif sys.argv[1] == 'unit':
        run([cargo, 'test', '--locked', '--offline'])
    else:
        binary = ROOT / 'target' / 'debug' / ('factory-app.exe' if os.name == 'nt' else 'factory-app')
        assert 'Usage:' in run([str(binary), '--help'], True).stdout
        assert run([str(binary), '--name', '  Ada  '], True).stdout.strip() == 'Hello, Ada!'
        result = subprocess.run([str(binary), '--unknown'], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=5)
        assert result.returncode == 2 and 'Usage:' in result.stderr
        print('Observed CLI help, named greeting, and invalid-argument exit code.')


if __name__ == '__main__': main()
