"""`delivery init` — scaffold a default `.delivery/config.yaml` in a target repository (G1,
PRO-59). Until this existed, a first run needed a hand-authored config before `delivery
validate` or `delivery run` had anything to read.

Refuses (exit 1), rather than overwriting silently, when a config already exists — the same
"nothing written on an ambiguous state" discipline `delivery/apply.py`'s `run_apply` follows
for generated files. `--force` is the explicit override.

The scaffolded config is deliberately a placeholder: every value a real project must choose
for itself (repository owner/name, human sponsor) is marked EDIT ME, but the file is schema-
valid as written — `delivery validate` and `delivery run` both work against it unedited,
which is the point (a stranger can run one command, then another, with nothing hand-written
in between).
"""

from __future__ import annotations

import re
from pathlib import Path

from delivery.safety import PathEscapeError, ensure_contained

CORE_ROOT = Path(__file__).resolve().parent.parent

CONFIG_REL = Path(".delivery/config.yaml")

_KEY_SANITIZE_RE = re.compile(r"[^a-z0-9-]+")
_FALLBACK_KEY = "local-project"


def core_version() -> str:
    return (CORE_ROOT / "VERSION").read_text(encoding="utf-8").strip()


def default_project_key(target: Path) -> str:
    """A schema-valid project key (`^[a-z0-9][a-z0-9-]{0,63}$`) derived from the target
    directory's own name, falling back to a fixed default for a name that sanitizes to
    nothing usable (empty, punctuation-only, or starting with neither a letter nor a digit
    after sanitizing)."""
    raw = _KEY_SANITIZE_RE.sub("-", target.resolve().name.lower()).strip("-")
    if not raw or not raw[0].isalnum():
        return _FALLBACK_KEY
    return raw[:64]


def default_config_body(*, core_version_str: str, project_key: str) -> str:
    return f"""\
# Scaffolded by `delivery init`. Every value below is schema-valid as written, so
# `delivery validate` and `delivery run` both work against this file unedited — but the
# values marked EDIT ME are placeholders, not a real project's own facts (ADR-0001: this
# file is the only thing that differs between projects; the core reads nothing else about
# yours).

schema_version: 1
core_version: {core_version_str}

project:
  key: {project_key}
  name: {project_key}  # EDIT ME -- a human-readable project name

repository:
  forge: github
  owner: EDIT-ME-owner   # EDIT ME -- the GitHub owner/org this project lives in
  name: EDIT-ME-repo     # EDIT ME -- the repository name
  default_branch: main

orchestration:
  adapter: local

stages:
  discovery:
    enabled: true
  requirements:
    enabled: true
  architecture:
    enabled: true
  implementation:
    enabled: true
  verification:
    enabled: true
  release:
    enabled: true
  outcomes:
    enabled: true

owners:
  human_sponsor: EDIT-ME-sponsor  # EDIT ME -- who answers decision requests and merges
"""


def run_init(target: Path, *, force: bool) -> int:
    config_path = target / CONFIG_REL
    try:
        ensure_contained(target, config_path)
    except PathEscapeError as exc:
        print(f"init: refused — {exc}; nothing written.")
        return 1

    if config_path.is_file() and not force:
        print(
            f"init: refused — {config_path} already exists; nothing written. "
            "Use --force to overwrite it."
        )
        return 1

    body = default_config_body(
        core_version_str=core_version(), project_key=default_project_key(target)
    )

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(body, encoding="utf-8")

    print(f"init: wrote {config_path}")
    print("  edit the EDIT ME values, then run `delivery validate` or `delivery run`")
    return 0
