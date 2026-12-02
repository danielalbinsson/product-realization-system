#!/usr/bin/env python3
"""Guided macOS verification of a native exact-port process inspector.

This trusted host adapter reads only its own application window. User controls
are observed through screenshots/OCR, never accepted as text attestations.
No product source, coordinator state or unrelated process is modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time

CHECKS = ("native-owner-match", "manual-refresh", "live-refresh")
SERVER = """import json,os,socket,sys
s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
s.bind(('127.0.0.1',int(sys.argv[1])));s.listen()
print(json.dumps({'pid':os.getpid(),'port':s.getsockname()[1]}),flush=True)
while True:
 c,a=s.accept();c.close()
"""


class VerificationBlocked(Exception):
    pass


class Cancelled(VerificationBlocked):
    pass


def atomic(path: Path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        name = stream.name
    os.replace(name, path)


def sha256(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(data)
    return value.hexdigest()


def contains_number(text, number):
    return bool(re.search(r"(?<!\d)" + re.escape(str(number)) + r"(?!\d)", text))


def has_pid(text, pid):
    return bool(re.search(r"\bpid\s*[:#·-]?\s*" + str(pid) + r"\b", text.lower()))


def observed_filters(text, query_lines, marker, port):
    normalized = text.lower()
    return (" ".join(line.strip() for line in query_lines).lower() == marker.lower()
            and bool(re.search(r"runtime\s*:\s*all\b", normalized))
            and bool(re.search(r"purpose\s*:\s*all\b", normalized))
            and bool(re.search(r"(?im)^[ \t]*port[ \t]*[:·-]?[ \t]*(?:\n[ \t]*)?" + str(port)
                               + r"(?:[ \t]+clear[ \t]+port)?[ \t]*$", normalized)))


def observed_owner(text, pid, port, control_pid, *, paused):
    """Actual PID label, active exact-port number, unrelated owner excluded."""
    footer = "live refresh paused" if paused else "updates every 3s"
    normalized = text.lower()
    owner = has_pid(normalized, pid)
    return owner and contains_number(normalized, port) and not has_pid(normalized, control_pid) and footer in normalized


def observed_empty(text, pid, port, *, paused):
    normalized = text.lower()
    footer = "live refresh paused" if paused else "updates every 3s"
    return (contains_number(normalized, port) and not has_pid(normalized, pid)
            and footer in normalized
            and bool(re.search(r"no\s+matching\s+tcp\s+listeners\s+on\s+port\s+" + str(port) + r"\b", normalized)))


def observation_feedback(step, text, query_lines, marker, port, pid, control_pid):
    """Explain unmet observations without changing any pass predicate."""
    normalized = text.lower()
    issues = []
    if " ".join(line.strip() for line in query_lines).lower() != marker.lower():
        issues.append(f"Keep Search exactly {marker}; the captured search value was not confirmed.")
    if not re.search(r"runtime\s*:\s*all\b", normalized):
        issues.append("Set Runtime to All.")
    if not re.search(r"purpose\s*:\s*all\b", normalized):
        issues.append("Set Purpose to All.")
    if not observed_filters(text, query_lines, marker, port) and not issues:
        issues.append(f"Set Port to {port}; the captured Port control was not confirmed.")
    paused = step != "live-refresh-start"
    if paused and "live refresh paused" not in normalized:
        issues.append("Uncheck Live in the native app. Its footer must say Live refresh paused.")
    elif not paused and "updates every 3s" not in normalized:
        issues.append("Enable Live in the native app and wait for its Live footer.")
    if step == "manual-refresh":
        if pid is not None and has_pid(text, pid):
            issues.append(f"Click Refresh or press Cmd-R in the native app; stopped PID {pid} is still shown.")
        elif not observed_empty(text, pid, port, paused=True):
            issues.append(f"The empty state for port {port} has not been observed yet.")
    elif pid is not None and not has_pid(text, pid):
        issues.append(f"The expected listener row, PID {pid}, is not visible in the capture.")
    if control_pid is not None and has_pid(text, control_pid):
        issues.append(f"The unrelated control PID {control_pid} is visible; check the exact port filter.")
    return " ".join(issues) or "The required native state was not confirmed. Check the step instructions and try again."


class GuidedPortVerification:
    command_poll_interval = 0.1
    def __init__(self, args):
        self.args = args
        self.output = args.output.resolve()
        self.output.mkdir(parents=True, exist_ok=True)
        self.children = []
        self.artifacts = []
        self.observations = []
        self.sequence = 0
        self.app = None
        self.control = None
        self.target = None
        self.target_port = None
        self.control_port = None
        self.capture_binary = self.output / "native-capture"
        self.last_observation = None
        self.deadline = time.monotonic() + args.timeout_seconds
        self.cleanup = []
        self.provenance = {}
        self.query_marker = "verify-" + secrets.choice(("amber", "copper", "coral", "pearl", "silver", "gold")) + "-" + secrets.choice(("maple", "cedar", "pine", "oak", "elm", "birch"))
        self.query_lines = []

    def artifact(self, path, description):
        relative = str(path.relative_to(self.output))
        if not any(item["path"] == relative for item in self.artifacts):
            self.artifacts.append({"path": relative, "description": description})

    def checkpoint(self):
        if time.monotonic() >= self.deadline:
            raise VerificationBlocked("Desktop verification reached its time limit. Start an explicit retry when ready to perform the guided steps.")
        path = self.output / "control.json"
        try:
            if path.stat().st_size > 16384:
                return None
            value = json.loads(path.read_text())
        except (FileNotFoundError, ValueError, OSError):
            return None
        sequence = value.get("sequence")
        if type(sequence) is not int or sequence <= self.sequence:
            return None
        self.sequence = sequence
        if value.get("action") == "cancel":
            raise Cancelled("Desktop verification was cancelled. Owned fixtures and application are closed; the product remains blocked until a successful retry.")
        return value

    def command(self, argv, *, timeout=90, output=None, env=None, cwd=None):
        self.checkpoint()
        remaining = max(1, int(self.deadline - time.monotonic()))
        destination = output or self.output / "command-output.txt"
        with destination.open("wb") as log:
            process = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
            self.children.append(process)
            limit = time.monotonic() + min(timeout, remaining)
            while process.poll() is None:
                self.checkpoint()
                if time.monotonic() >= limit:
                    self.stop(process)
                    raise VerificationBlocked("A verification helper timed out; inspect its recorded output before retrying.")
                time.sleep(self.command_poll_interval)
        if process.returncode:
            raise VerificationBlocked(f"Verification helper exited {process.returncode}; see {destination.name}.")
        return destination.read_text(errors="replace")

    def helper(self, *argv):
        text = self.command([str(self.capture_binary), *map(str, argv)], timeout=20, output=self.output / "native-helper-output.txt")
        try:
            return json.loads(text)
        except ValueError as error:
            raise VerificationBlocked("Native helper returned invalid observation data.") from error

    def progress(self, step, label, instructions, *, running=False, extra=None):
        details = {"target_port": self.target_port, "target_pid": self.target.pid if self.target else None,
                   "control_port": self.control_port, "control_pid": self.control.pid if self.control else None}
        details.update(extra or {})
        atomic(self.output / "progress.json", {"status": "running" if running else "action_required", "step": step,
               "label": label, "instructions": instructions, "details": {k: v for k, v in details.items() if v is not None},
               "can_capture": not running, "can_next": False, "can_cancel": True})
        print(label, flush=True)

    def preflight(self):
        if sys.platform != "darwin":
            raise VerificationBlocked("This native verification recipe requires a macOS desktop session.")
        self.progress("preflight", "Checking the desktop session", "Checking screenshot access without requesting or changing permissions.", running=True)
        build = self.output / "native-helper-build.txt"
        self.command(["/usr/bin/swiftc", "-module-cache-path", str(self.output / "swift-cache"), str(self.args.capture_helper), "-o", str(self.capture_binary)], timeout=180, output=build)
        self.artifact(build, "Native observation helper compilation")
        permissions = self.helper("preflight")
        atomic(self.output / "desktop-capabilities.json", permissions)
        self.artifact(self.output / "desktop-capabilities.json", "Observed macOS screenshot/input permissions; no permission requested")
        self.provenance["desktop_capabilities"] = permissions
        if not permissions.get("screen_capture"):
            raise VerificationBlocked("Enable Screen & System Audio Recording for the application running this factory in macOS System Settings → Privacy & Security, then explicitly retry. This helper does not grant permissions.")

    def build(self):
        binary = (self.args.target / self.args.binary).resolve()
        if not binary.is_relative_to(self.args.target.resolve()):
            raise VerificationBlocked("The configured binary must be inside the selected project.")
        if not self.args.build_argv_json:
            raise VerificationBlocked("A reviewed current-candidate build command is required before native verification. An existing binary alone does not prove the current source was built.")
        if self.args.build_argv_json:
            argv = json.loads(self.args.build_argv_json)
            if not isinstance(argv, list) or not argv or any(not isinstance(value, str) or not value for value in argv):
                raise VerificationBlocked("The reviewed build recipe is invalid.")
            self.progress("build", "Building the candidate application", "The reviewed local build runs before fixtures or the native application are started.", running=True)
            log = self.output / "candidate-build.txt"
            self.provenance["build_argv"] = argv
            self.command(argv, timeout=240, output=log, cwd=self.args.target)
            self.artifact(log, "Observed reviewed candidate build output")
        if not binary.is_file() or not os.access(binary, os.X_OK):
            raise VerificationBlocked("The reviewed native/CLI executable is missing; build the current candidate before retrying.")
        self.provenance.update(binary=str(binary), binary_sha256=sha256(binary), verification_mode="guided native window capture and OCR")
        return binary

    def server(self, port=0):
        fixture = self.output / "owned-listener.py"
        fixture.write_text(SERVER)
        cwd = self.output / self.query_marker
        cwd.mkdir(exist_ok=True)
        with self.output.joinpath("fixture-stderr.txt").open("ab") as stderr:
            process = subprocess.Popen([sys.executable, str(fixture), str(port)], cwd=cwd, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=stderr)
        self.children.append(process)
        import selectors
        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        try:
            end = time.monotonic() + 5
            while not selector.select(0.1):
                self.checkpoint()
                if process.poll() is not None or time.monotonic() >= end:
                    raise VerificationBlocked("An owned loopback fixture failed to start.")
            data = json.loads(process.stdout.readline())
        finally:
            selector.close()
        if data.get("pid") != process.pid or type(data.get("port")) is not int:
            raise VerificationBlocked("Owned fixture identity was not confirmed.")
        return process, data["port"]

    def control_alive(self):
        if self.control is None or self.control.poll() is not None:
            raise VerificationBlocked("The unrelated owned control listener exited; the verification cannot pass.")
        try:
            with socket.create_connection(("127.0.0.1", self.control_port), timeout=1):
                pass
        except OSError as error:
            raise VerificationBlocked("The unrelated owned control listener is no longer listening.") from error

    def cli(self, binary, expected):
        path = self.output / f"cli-{len(self.artifacts)}.json"
        result = self.command([str(binary), "list", "--all", "--port", str(self.target_port), "--json"], timeout=20, output=path, cwd=self.args.target)
        try:
            records = json.loads(result)["processes"]
            pids = {row["identity"]["pid"] for row in records}
        except (ValueError, KeyError, TypeError) as error:
            raise VerificationBlocked("The CLI did not return valid process ownership evidence.") from error
        if expected is not None and expected not in pids:
            raise VerificationBlocked("The CLI does not observe the owned target listener on its exact port.")
        if expected is None and pids:
            raise VerificationBlocked("The CLI still observes a listener on the target port after the owned target stopped.")
        if self.control.pid in pids:
            raise VerificationBlocked("The unrelated control listener appeared in the CLI exact-port results.")
        self.artifact(path, "Actual CLI exact-port listener observation")
        return pids

    def capture(self, name):
        self.checkpoint()
        if self.app.poll() is not None:
            raise VerificationBlocked("The owned native application closed before verification completed.")
        self.control_alive()
        window = self.helper("window", self.app.pid)
        if not window.get("available"):
            raise VerificationBlocked("The owned native application has no visible window. Restore it, then retry this verification.")
        image = self.output / f"{name}.png"
        self.command(["/usr/sbin/screencapture", "-x", "-l", str(window["window_id"]), str(image)], timeout=10, output=self.output / "capture-stderr.txt")
        ocr = self.helper("ocr", image)
        atomic(self.output / f"{name}.json", {"window": window, "ocr": ocr, "captured_at": time.time(), "app_pid": self.app.pid})
        text = "\n".join(row.get("text", "") for row in ocr.get("lines", []))
        self.last_observation = text
        self.query_lines = ocr.get("query_lines", [])
        return text

    def filters_match(self, text):
        return observed_filters(text, self.query_lines, self.query_marker, self.target_port)

    def keep_capture(self, current, final):
        for suffix in ("png", "json"):
            source = self.output / f"{current}.{suffix}"
            destination = self.output / f"{final}.{suffix}"
            destination.write_bytes(source.read_bytes())
            self.artifact(destination, "Observed owned native window" if suffix == "png" else "Native OCR/window observation")

    def guided(self, step, label, instructions, predicate):
        self.progress(step, label, instructions)
        while True:
            command = self.checkpoint()
            if command and command.get("step") == step and command.get("action") in {"capture", "next"}:
                self.progress(step, "Checking the captured app state", "Reading the native window. Keep its controls unchanged until this check finishes.", running=True)
                text = self.capture("current-window")
                if self.filters_match(text) and predicate(text):
                    self.keep_capture("current-window", step)
                    return text
                feedback = observation_feedback(step, text, self.query_lines, self.query_marker, self.target_port,
                                                self.target.pid if self.target else None, self.control.pid if self.control else None)
                self.progress(step, label, instructions, extra={"last_check": feedback})
            time.sleep(0.1)

    def stop(self, process):
        if process.poll() is None:
            process.terminate()
            forced = False
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                forced = True
                process.kill()
                process.wait(timeout=2)
            self.cleanup.append({"pid": process.pid, "returncode": process.returncode, "forced": forced})
        for stream in (process.stdout, process.stderr):
            if stream is not None:
                stream.close()

    def run(self):
        self.preflight()
        binary = self.build()
        self.binary = binary
        self.target, self.target_port = self.server()
        self.control, self.control_port = self.server()
        env = os.environ.copy()
        env["SHERLOCK_UI_TEST_QUERY"] = self.query_marker
        env["SHERLOCK_UI_TEST_SIZE"] = "1120x740"
        with self.output.joinpath("app-stdout.txt").open("wb") as stdout, self.output.joinpath("app-stderr.txt").open("wb") as stderr:
            self.app = subprocess.Popen([str(binary), "gui"], cwd=self.args.target, env=env, stdin=subprocess.DEVNULL,
                                        stdout=stdout, stderr=stderr)
        self.children.append(self.app)
        self.provenance.update(app_pid=self.app.pid, first_target_pid=self.target.pid, target_port=self.target_port,
                               control_pid=self.control.pid, control_port=self.control_port, query_marker=self.query_marker)
        self.cli(binary, self.target.pid)
        first_pid = self.target.pid
        self.guided("native-owner-match", "Find the owned listener in the native app",
                    f"In the newly opened app, choose Listening in the sidebar and Processes in the view controls. Keep the window at its original size, leave search exactly {self.query_marker}, Runtime: All and Purpose: All, enter {self.target_port} in Port, and uncheck Live. The matching row must show PID {first_pid}; control PID {self.control.pid} must be absent. Return here and select Check this step.",
                    lambda text: observed_owner(text, first_pid, self.target_port, self.control.pid, paused=True))
        self.observations.append({"id": "native-owner-match", "status": "passed", "evidence": f"The actual CLI and captured native window both observed owned PID {first_pid} on port {self.target_port}, excluded unrelated control PID {self.control.pid}, and showed Live paused. See native-owner-match.png/json and CLI artifacts."})
        self.stop(self.target)
        self.cli(binary, None)
        stale = self.capture("paused-after-stop")
        if not self.filters_match(stale) or not observed_owner(stale, first_pid, self.target_port, self.control.pid, paused=True):
            raise VerificationBlocked("The native window did not retain its paused snapshot after the target stopped. Manual refresh causality could not be established; retry with Live unchecked.")
        self.artifact(self.output / "paused-after-stop.png", "Paused native window still showing the stopped owned PID before manual refresh")
        self.artifact(self.output / "paused-after-stop.json", "Observed pre-manual-refresh native snapshot")
        self.guided("manual-refresh", "Refresh the paused native app",
                    f"The owned target PID {first_pid} is now stopped; the unrelated control is still alive. Keep search {self.query_marker}, Runtime: All, Purpose: All, Port {self.target_port} and Live unchecked, then press Cmd-R or click Refresh. Return here and select Check this step. The row must disappear while the port stays set.",
                    lambda text: observed_empty(text, first_pid, self.target_port, paused=True))
        self.observations.append({"id": "manual-refresh", "status": "passed", "evidence": f"After actual target exit and CLI removal, the paused native window initially retained PID {first_pid}. A subsequent native capture showed its removal, the exact port {self.target_port} retained and Live still paused. The unrelated control remained listening. See paused-after-stop and manual-refresh artifacts."})
        self.target, port = self.server(self.target_port)
        if port != self.target_port:
            raise VerificationBlocked("The replacement owned listener did not reuse the reviewed target port.")
        self.provenance["replacement_target_pid"] = self.target.pid
        second_pid = self.target.pid
        self.cli(binary, second_pid)
        self.guided("live-refresh-start", "Enable Live in the native app",
                    f"A new owned listener PID {second_pid} is running on the same port {self.target_port}. Keep search {self.query_marker}, Runtime: All and Purpose: All; enable Live and wait for that PID to appear. Return here and select Check this step. The helper will then stop only that owned listener and observe automatic removal.",
                    lambda text: observed_owner(text, second_pid, self.target_port, self.control.pid, paused=False))
        self.stop(self.target)
        self.cli(binary, None)
        self.progress("live-refresh", "Watching automatic native refresh", "The owned listener is stopped. Bring the native app to the front and keep it visible with Live enabled for the next 15 seconds; the helper is checking for automatic removal while the control stays alive.", running=True)
        start = time.monotonic()
        while time.monotonic() - start < 15:
            text = self.capture("live-after-stop")
            if self.filters_match(text) and observed_empty(text, second_pid, self.target_port, paused=False):
                final_hash = sha256(binary)
                self.provenance["binary_sha256_after"] = final_hash
                if final_hash != self.provenance["binary_sha256"]:
                    raise VerificationBlocked("The executable artifact changed during desktop verification. Retry against one stable candidate build.")
                self.artifact(self.output / "live-after-stop.png", "Native Live refresh after actual owned listener exit")
                self.artifact(self.output / "live-after-stop.json", "Observed Live refresh removal, preserved exact port and enabled Live")
                self.observations.append({"id": "live-refresh", "status": "passed", "evidence": f"The native app observed replacement PID {second_pid} while Live was enabled, then removed it after its actual exit within {time.monotonic() - start:.2f}s, retaining port {self.target_port} and Live enabled. CLI also observed no target listener; control PID {self.control.pid} remained listening."})
                return
            time.sleep(0.5)
        raise VerificationBlocked("Automatic native removal was not observed within 15 seconds. Inspect the captured window; the Live-refresh criterion remains unverified.")

    def finish(self, status, summary):
        errors = []
        for process in reversed(self.children):
            try:
                self.stop(process)
            except (OSError, subprocess.TimeoutExpired) as error:
                errors.append(str(error))
        if errors:
            status, summary = "blocked", "Owned-resource cleanup could not be confirmed. Inspect the recorded fixture identities before retrying."
        completed = {row["id"] for row in self.observations}
        for check in CHECKS:
            if check not in completed:
                self.observations.append({"id": check, "status": "blocked", "evidence": summary})
        atomic(self.output / "native-observations.json", {"provenance": self.provenance, "cleanup": self.cleanup, "cleanup_errors": errors})
        self.artifact(self.output / "native-observations.json", "Observed executable identity, owned fixtures and checked cleanup")
        report = {"status": status, "summary": summary, "observations": self.observations, "artifacts": self.artifacts}
        if status != "passed":
            report["permission_help"] = "Native steps require the user's macOS desktop and screenshot permission. Accessibility input is not required for this guided mode. Follow each step in the native app, then use Check this step in the dashboard; completion is based on captured observations."
        atomic(self.output / "report.json", report)
        atomic(self.output / "progress.json", {"status": "completed" if status == "passed" else "blocked", "step": "finished", "label": summary, "instructions": "", "details": {}, "can_capture": False, "can_next": False, "can_cancel": False})
        return 0 if status == "passed" else 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--binary", default="target/debug/sherlock")
    parser.add_argument("--capture-helper", type=Path, default=Path(__file__).with_name("macos_capture.swift"))
    parser.add_argument("--build-argv-json")
    parser.add_argument("--preflight-only", action="store_true", help="Observe desktop permissions only; never claim behavior verification")
    parser.add_argument("--timeout-seconds", type=int, default=900)
    args = parser.parse_args(argv)
    if not 30 <= args.timeout_seconds <= 900:
        parser.error("Timeout must be between 30 and 900 seconds.")
    run = GuidedPortVerification(args)
    def stop_signal(_number, _frame):
        raise Cancelled("Desktop verification was stopped; owned resources are being closed.")
    old = {number: signal.signal(number, stop_signal) for number in (signal.SIGTERM, signal.SIGINT)}
    try:
        try:
            if args.preflight_only:
                run.preflight()
                return run.finish("blocked", "Desktop capability preflight completed; native behavior has not been verified.")
            run.run()
            return run.finish("passed", "Native owner/CLI comparison, manual refresh and Live refresh were observed with known owned listeners; unrelated control survived.")
        except (VerificationBlocked, OSError, ValueError, KeyError) as error:
            return run.finish("blocked", str(error))
        except Exception:
            return run.finish("blocked", "Native verification stopped unexpectedly. Owned resources are closed; inspect the recorded helper output before an explicit retry.")
    finally:
        for number, handler in old.items():
            signal.signal(number, handler)


if __name__ == "__main__":
    raise SystemExit(main())
