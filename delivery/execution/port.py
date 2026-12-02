"""Runtime-neutral execution boundary for the resumable work coordinator.

One execution is one fresh role context. Reports are claims; independently run
project checks and the coordinator's state machine decide whether work advances.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class ExecutionNotStarted(ValueError):
    """Positive evidence that model/role dispatch did not begin.

    Host validation and model-free probes may have run. Never use this for an
    ambiguous exception or for failure after starting a model CLI process.
    """
    def __init__(self, message, *, code='execution_not_started', remediation=''):
        super().__init__(message)
        self.code, self.remediation = code, remediation


@dataclass(frozen=True)
class ExecutionRequest:
    role: str
    prompt: str
    target: Path
    output_schema: dict
    output_dir: Path
    timeout_seconds: int = 900


@dataclass(frozen=True)
class ExecutionResult:
    status: str
    report: dict | None
    returncode: int | None
    thread_id: str | None
    stdout_path: Path
    stderr_path: Path
    report_path: Path
    error: str | None = None


class ExecutionPort(Protocol):
    def execute(self, request: ExecutionRequest) -> ExecutionResult: ...

    def check_command(self, argv: list[str], target: Path, started_marker: Path, *, network_mode: str = "none") -> list[str]:
        """Wrap approved argv with the frozen network mode; never fall back unsandboxed."""
        ...
