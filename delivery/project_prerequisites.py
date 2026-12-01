"""Read-only, bounded host-tool checks for the fixed starter catalog.

No package installation, model invocation or project command is performed.
Only parsed versions and fixed remediation text cross the public boundary.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import tempfile
import time

PROBE_TIMEOUT = 3.0
MAX_OUTPUT = 16384
STARTERS = {'local-web-v1': (), 'rust-cli-v1': ('rustc', 'cargo', 'rustfmt', 'clippy', 'mac-build-tools'),
            'react-ts-v1': ('node', 'npm'), 'next-ts-v1': ('node', 'npm'), 'node-api-ts-v1': ('node', 'npm')}
_RUST_URL = 'https://www.rust-lang.org/tools/install'
_NODE_URL = 'https://nodejs.org/en/download'
_SPECS = {
    'rustc': {'name': 'Rust compiler', 'minimum_version': '1.85.0', 'installation_url': _RUST_URL,
              'instructions': 'Install a stable Rust toolchain using the official Rust installer. Rust 2024 requires Rust 1.85 or newer. Then choose Check again.'},
    'cargo': {'name': 'Cargo', 'minimum_version': '1.85.0', 'installation_url': _RUST_URL,
              'instructions': 'Install or update the stable Rust toolchain with the official Rust installer; Cargo is included. Then choose Check again.'},
    'rustfmt': {'name': 'Rust formatter', 'minimum_version': None, 'installation_url': 'https://rust-lang.github.io/rustup/concepts/components.html',
                'instructions': 'Install the rustfmt component for your Rust toolchain using rustup component add rustfmt, then choose Check again.'},
    'clippy': {'name': 'Clippy', 'minimum_version': None, 'installation_url': 'https://rust-lang.github.io/rustup/concepts/components.html',
               'instructions': 'Install the Clippy component for your Rust toolchain using rustup component add clippy, then choose Check again.'},
    'node': {'name': 'Node.js', 'minimum_version': '22.12.0', 'installation_url': _NODE_URL,
             'instructions': 'Install a current supported Node.js LTS release, at least 22.12.0, using the official installer. npm is included. Then choose Check again.'},
    'npm': {'name': 'npm', 'minimum_version': '10.0.0', 'installation_url': _NODE_URL,
            'instructions': 'Install a current Node.js LTS distribution with npm 10 or newer. A global TypeScript installation is not needed. Then choose Check again.'},
    'mac-build-tools': {'name': 'macOS build tools and SDK', 'minimum_version': None,
                        'platforms': ['darwin'],
                        'installation_url': 'https://developer.apple.com/documentation/xcode/installing-the-command-line-tools',
                        'instructions': 'Install Apple Command Line Tools manually with xcode-select --install, or select an installed Xcode in Xcode Settings > Locations. Finish Apple’s prompts, then choose Check again. The factory never opens the installer.'},
}
_VERSION = re.compile(r'(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\Z')


def requirement_specs(starter_id):
    if starter_id not in STARTERS:
        raise ValueError('Unknown project starter.')
    return [dict(id=key, required=True, **copy.deepcopy(_SPECS[key])) for key in STARTERS[starter_id]]


def _directories():
    # Relative PATH entries could point into caller-controlled project data.
    values = [value for value in os.environ.get('PATH', '').split(os.pathsep) if Path(value).is_absolute()]
    values += _standard_directories()
    result = []
    for value in values:
        value = os.path.abspath(value)
        if value not in result:
            result.append(value)
    return result


def _standard_directories():
    return [str(Path.home() / '.cargo/bin'), '/opt/homebrew/bin', '/usr/local/bin', '/usr/bin', '/bin',
            '/opt/homebrew/opt/node/bin', '/opt/homebrew/opt/node@24/bin', '/opt/homebrew/opt/node@22/bin']


def _candidates(name, directories):
    seen = set()
    for directory in directories:
        path = Path(directory) / name
        # Preserve argv[0]: rustup selects its proxy command by symlink name.
        if str(path) not in seen and path.is_file() and os.access(path, os.X_OK):
            seen.add(str(path))
            yield str(path)


def _environment(cwd, directories):
    result = {key: value for key, value in os.environ.items()
              if key in {'HOME', 'USER', 'LOGNAME', 'SYSTEMROOT', 'SystemRoot'}}
    result.update(PATH=os.pathsep.join(directories), LANG='C', LC_ALL='C',
                  TMPDIR=str(cwd), TMP=str(cwd), TEMP=str(cwd),
                  RUSTUP_AUTO_INSTALL='0', CARGO_NET_OFFLINE='true',
                  NPM_CONFIG_OFFLINE='true', NPM_CONFIG_IGNORE_SCRIPTS='true',
                  NPM_CONFIG_UPDATE_NOTIFIER='false', NPM_CONFIG_AUDIT='false',
                  NPM_CONFIG_FUND='false', NPM_CONFIG_LOGS_MAX='0',
                  NPM_CONFIG_CACHE=str(cwd / 'npm-cache'),
                  NPM_CONFIG_USERCONFIG=str(cwd / 'user.npmrc'),
                  NPM_CONFIG_GLOBALCONFIG=str(cwd / 'global.npmrc'))
    return result


def _stop(process):
    """Stop the entire owned probe group, including an inherited-pipe helper."""
    if os.name == 'posix':
        for number in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(process.pid, number)
            except ProcessLookupError:
                pass
            except PermissionError:
                if process.poll() is None:
                    raise
            if number == signal.SIGTERM:
                try:
                    process.wait(timeout=.2)
                except subprocess.TimeoutExpired:
                    pass
    elif process.poll() is None:
        process.kill()
    process.wait(timeout=1)


def _probe(argv, cwd, environment):
    process, result = None, None
    try:
        process = subprocess.Popen(argv, cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=True)
        selector = selectors.DefaultSelector()
        output = bytearray()
        size = 0
        deadline = time.monotonic() + PROBE_TIMEOUT
        try:
            for stream in (process.stdout, process.stderr):
                selector.register(stream, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError()
                for key, _ in selector.select(min(remaining, .1)):
                    data = os.read(key.fd, 4096)
                    if not data:
                        selector.unregister(key.fileobj)
                        continue
                    size += len(data)
                    if size > MAX_OUTPUT:
                        raise ValueError()
                    if key.fileobj is process.stdout:
                        output.extend(data)
            process.wait(timeout=max(.01, deadline - time.monotonic()))
            if process.returncode == 0:
                result = bytes(output).decode('utf-8', errors='strict').strip()
        finally:
            selector.close()
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError):
        result = None
    finally:
        if process is not None:
            try:
                _stop(process)
            except (OSError, subprocess.SubprocessError):
                # Cleanup uncertainty never becomes an installed prerequisite.
                result = None
            finally:
                if process.stdout:
                    process.stdout.close()
                if process.stderr:
                    process.stderr.close()
    return result


def _version(key, output):
    if not output or len(output) > 256 or '\n' in output:
        return None
    if key in ('rustc', 'cargo', 'rustfmt', 'clippy'):
        match = re.fullmatch(re.escape(key) + r' ([0-9]+\.[0-9]+\.[0-9]+)(?:-stable)?(?: \([A-Za-z0-9 .:-]+\))?', output)
        return match.group(1) if match and _VERSION.fullmatch(match.group(1)) else None
    value = output[1:] if key == 'node' and output.startswith('v') else output
    return value if _VERSION.fullmatch(value) else None


def _tool_check(spec, cwd, environment, directories):
    key = spec['id']
    candidates = list(_candidates('cargo' if key == 'clippy' else key, directories))
    selected = None
    for binary in candidates:
        # npm's env-node launcher must use the same validated Node candidate.
        command = [binary, 'clippy', '--version'] if key == 'clippy' else [binary, '--version']
        output = _probe(command, cwd, environment)
        version = _version(key, output)
        minimum = spec['minimum_version']
        compatible = version is not None and (minimum is None or tuple(map(int, version.split('.'))) >= tuple(map(int, minimum.split('.'))))
        entry = dict(spec, status='installed' if compatible else 'incompatible',
                     found_version=version, command=command)
        if compatible:
            return entry
        if selected is None:
            selected = entry
    return selected or dict(spec, status='missing', found_version=None, command=None)


def _mac_build_tools(spec, cwd, environment):
    command = ['/usr/bin/xcode-select', '--print-path']
    if not Path(command[0]).is_file():
        return dict(spec, status='missing', found_version=None, command=command)
    selected = _probe(command, cwd, environment)
    if not selected or len(selected) > 4096 or '\n' in selected or not Path(selected).is_absolute():
        return dict(spec, status='missing', found_version=None, command=command)
    directory = Path(selected)
    if directory.name == 'CommandLineTools':
        tools, sdk = directory / 'usr/bin', directory / 'SDKs/MacOSX.sdk'
        label = 'Command Line Tools'
    elif directory.parts[-2:] == ('Contents', 'Developer'):
        tools = directory / 'Toolchains/XcodeDefault.xctoolchain/usr/bin'
        sdk = directory / 'Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk'
        label = 'Xcode'
    else:
        return dict(spec, status='incompatible', found_version=None, command=command)
    ready = (tools / 'ld').is_file() and (tools / 'clang').is_file() and (sdk / 'SDKSettings.json').is_file()
    return dict(spec, status='installed' if ready else 'incompatible', found_version=label if ready else None, command=command)


def check_prerequisites(starter_id):
    specs = requirement_specs(starter_id)
    directories = _directories()
    requirements = []
    with tempfile.TemporaryDirectory(prefix='factory-prerequisites-') as name:
        cwd = Path(name).resolve()
        for filename in ('user.npmrc', 'global.npmrc'):
            (cwd / filename).write_text('')
        environment = _environment(cwd, directories)
        for spec in specs:
            if spec.get('platforms') and sys.platform not in spec['platforms']:
                continue
            result = _mac_build_tools(spec, cwd, environment) if spec['id'] == 'mac-build-tools' else _tool_check(spec, cwd, environment, directories)
            requirements.append(result)
            if result['id'] == 'node' and result['status'] == 'installed':
                directory = str(Path(result['command'][0]).parent)
                environment['PATH'] = os.pathsep.join([directory, *[path for path in directories if path != directory]])
    ready = all(item['status'] == 'installed' for item in requirements if item['required'])
    return {'starter_id': starter_id, 'checked_at': datetime.now(timezone.utc).isoformat(),
            'ready': ready, 'requirements': requirements,
            'message': 'Required local tools are available. No software was installed.' if ready else
                       'Install or update the highlighted tools, then choose Check again. No software was installed.'}


def resolved_tools(result):
    return {item['id']: item['command'][0] for item in result['requirements']
            if item['status'] == 'installed' and item.get('command') and item['id'] != 'mac-build-tools'}


def normalized_tool_path(result):
    directories = []
    for binary in resolved_tools(result).values():
        directory = str(Path(binary).parent)
        if directory not in directories:
            directories.append(directory)
    return os.pathsep.join([*directories, *[path for path in _directories() if path not in directories]])
