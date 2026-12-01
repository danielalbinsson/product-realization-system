"""Core-owned browser installation and bounded, model-free readiness."""
from __future__ import annotations

import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def browser_root() -> Path:
    return Path(sys.prefix) / 'delivery-browsers'


def toolkit_status() -> dict:
    """Fast read-only projection; polling never starts a browser or driver."""
    missing = {'available': False, 'verified': False, 'message': 'Browser checks need the managed Chromium toolkit.',
               'remediation': 'Run ./start to install the browser toolkit, then reopen its launch link.'}
    try:
        version = importlib.metadata.version('playwright')
        root = browser_root()
        marker = root / 'installation.json'
        if root.is_symlink() or marker.is_symlink() or not marker.is_file() or marker.stat().st_size > 8192:
            return missing
        record = json.loads(marker.read_text())
        binary = Path(record['executable'])
        if record['version'] != version or not binary.resolve().is_relative_to(root.resolve()) or not binary.is_file() or not os.access(binary, os.X_OK):
            return missing
        return {'available': True, 'verified': False, 'version': version,
                'message': 'Managed browser toolkit is installed. Each verification runs fresh checks.', 'remediation': ''}
    except (OSError, ValueError, KeyError, TypeError, importlib.metadata.PackageNotFoundError):
        return missing


def probe_toolkit() -> dict:
    """Launch only about:blank in an isolated context; no project or model calls."""
    status = {'available': False, 'verified': False, 'message': 'The managed Chromium browser could not start or close cleanly.',
              'remediation': 'Run ./start to install the supported browser toolkit, then retry the readiness check.'}
    try:
        version = importlib.metadata.version('playwright')
        root = browser_root()
        if root.is_symlink():
            return dict(status, available=False, message='The managed browser directory is unsafe.')
        root.mkdir(mode=0o700, exist_ok=True)
        code = (
            'import json,os,sys; from pathlib import Path; '
            'os.environ["PLAYWRIGHT_BROWSERS_PATH"]=str(Path(sys.prefix)/"delivery-browsers"); '
            'from playwright.sync_api import sync_playwright; '
            'p=sync_playwright().start(); b=p.chromium.launch(headless=True,timeout=15000); '
            'c=b.new_context(service_workers="block",accept_downloads=False); '
            'page=c.new_page();page.goto("about:blank"); '
            'binary=p.chromium.executable_path; c.close();b.close();p.stop(); '
            'print(json.dumps({"executable":binary}))'
        )
        allowed = {'PATH', 'HOME', 'TMPDIR', 'TMP', 'TEMP', 'USER', 'LOGNAME', 'LANG', 'LC_ALL', 'SYSTEMROOT'}
        with tempfile.TemporaryFile() as output:
            process = subprocess.Popen([sys.executable, '-c', code], stdin=subprocess.DEVNULL, stdout=output,
                                       stderr=subprocess.STDOUT, env={key: value for key, value in os.environ.items() if key in allowed},
                                       start_new_session=True)
            try:
                process.wait(timeout=25)
            finally:
                # A successful trusted probe explicitly closed context, browser
                # and driver before exit. Do not signal its already reaped group:
                # Darwin can report EPERM for that now-unowned group ID.
                if process.poll() != 0:
                    if os.name == 'posix':
                        import signal
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    elif process.poll() is None:
                        process.kill()
                process.wait(timeout=3)
            output.seek(0)
            raw = output.read(65_536).decode('utf-8', errors='replace')
        if process.returncode != 0:
            return dict(status, available=False, verified=False)
        record = json.loads(raw.splitlines()[-1])
        binary = Path(record['executable'])
        if not binary.resolve().is_relative_to(root.resolve()) or not binary.is_file():
            return dict(status, available=False, verified=False)
        marker = root / 'installation.json'
        if marker.is_symlink():
            return dict(status, available=False, verified=False)
        from delivery.work import atomic_json
        atomic_json(marker, {'version': version, 'executable': str(binary)})
        return dict(toolkit_status(), verified=True, message='Managed Chromium launched and closed in an isolated context; no model was called.')
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, importlib.metadata.PackageNotFoundError):
        return dict(status, available=False, verified=False)


def install_browser() -> int:
    if toolkit_status()['available']:
        return 0
    root = browser_root()
    if root.is_symlink():
        print('Managed browser directory is unsafe; inspect it before installing.', file=sys.stderr)
        return 2
    environment = os.environ.copy()
    environment['PLAYWRIGHT_BROWSERS_PATH'] = str(root)
    print('Installing the managed Chromium browser for local verification…', flush=True)
    try:
        result = subprocess.run([sys.executable, '-m', 'playwright', 'install', 'chromium'], env=environment,
                                stdin=subprocess.DEVNULL, timeout=600)
        if result.returncode:
            return 2
    except (OSError, subprocess.SubprocessError):
        print('Browser installation did not finish. Check connectivity and retry ./start.', file=sys.stderr)
        return 2
    status = probe_toolkit()
    if not status['available']:
        print(status['message'] + ' ' + status['remediation'], file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(install_browser())
