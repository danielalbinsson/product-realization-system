"""Reviewed, journalled local project setup outside agent-writable source."""
from __future__ import annotations

import contextlib
import base64
import fcntl
import hashlib
import html
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys

from delivery.work import Coordinator, WorkError, atomic_json, digest, git, now, target_root

STARTER = Path(__file__).resolve().parent.parent / "starters" / "local-web"
INTAKE_ID = re.compile(r"[a-f0-9]{24}\Z")
SLUG = re.compile(r"[a-z][a-z0-9-]{0,47}\Z")
FIELDS = {"name", "slug", "problem", "users", "feature"}
LIMITS = {"max_invocations": 7, "fix_limit": 2, "timeout_seconds": 900}
OWNER_FILE = ".factory-setup-owner.json"
RUN_ID = "first-feature"
MAX_JSON = 2 * 1024 * 1024


def _directory(path: Path, *, create: bool = False) -> Path:
    path = Path(os.path.abspath(path))
    for component in reversed((path, *path.parents)):
        if component.is_symlink():
            raise WorkError("Control/workspace directories must not be symlinks.")
        if component.exists() and not component.is_dir():
            raise WorkError("A directory path is occupied by another file.")
    if create:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not path.is_dir():
        raise WorkError("Configure an existing workspace directory.")
    return path


def _read(path: Path, maximum: int = MAX_JSON) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
            raise WorkError("Unsafe or oversized setup record.")
        value = stream.read(maximum + 1)
        if len(value) > maximum:
            raise WorkError("Oversized setup record.")
        return value


def _json(path: Path) -> dict:
    value = json.loads(_read(path))
    if not isinstance(value, dict):
        raise WorkError("Invalid setup record.")
    return value


def _identity(path: Path) -> dict:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise WorkError("Workspace/setup destination is not a regular directory.")
    return {"device": info.st_dev, "inode": info.st_ino}


class FactoryStore:
    def __init__(self, state_dir: Path, workspace: Path | None = None):
        self.directory = _directory(state_dir, create=True)
        self.intakes = _directory(self.directory / "intakes", create=True)
        self.registry_path = self.directory / "registry.json"
        with self.locked():
            registry = self._registry()
            if workspace is not None:
                workspace = _directory(workspace)
                if workspace.is_relative_to(self.directory) or self.directory.is_relative_to(workspace):
                    raise WorkError("Keep operator state outside the project workspace.")
                configured = {"path": str(workspace), **_identity(workspace)}
                if registry.get("workspace") and registry["workspace"] != configured:
                    raise WorkError("Workspace changed. Use a separate operator state directory.")
                registry["workspace"] = configured
            self.workspace = registry.get("workspace")
            if self.workspace and any(Path(self.workspace["path"]).is_relative_to(Path(item["target"]))
                                      for item in registry["projects"]):
                raise WorkError("The creation workspace must be outside registered project source.")
            self._save_registry(registry)

    @contextlib.contextmanager
    def locked(self, intake_id: str | None = None):
        _directory(self.directory)
        name = "store.lock" if intake_id is None else f"{self._id(intake_id)}.lock"
        fd = os.open(self.directory / name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise WorkError("Another setup operation is active. Wait for it to finish.") from exc
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    @staticmethod
    def _id(value: str) -> str:
        if not isinstance(value, str) or not INTAKE_ID.fullmatch(value):
            raise WorkError("Invalid intake identifier.")
        return value

    def _registry(self) -> dict:
        if not self.registry_path.exists() and not self.registry_path.is_symlink():
            return {"schema_version": 1, "workspace": None, "projects": []}
        result = _json(self.registry_path)
        if result.get("schema_version") != 1 or not isinstance(result.get("projects"), list):
            raise WorkError("Invalid operator project registry.")
        return result

    def _save_registry(self, value: dict) -> None:
        if self.registry_path.is_symlink():
            raise WorkError("Unsafe operator registry.")
        atomic_json(self.registry_path, value)

    def _workspace(self) -> tuple[Path, dict]:
        if not self.workspace:
            raise WorkError("Project creation needs an operator-configured --workspace.")
        root = _directory(Path(self.workspace["path"]))
        if _identity(root) != {key: self.workspace[key] for key in ("device", "inode")}:
            raise WorkError("Workspace identity changed; setup refused.")
        return root, self.workspace.copy()

    def projects(self) -> list[dict]:
        # Writers publish complete files with atomic replace. Readers may use
        # the last committed snapshot while a mutation holds its exclusive lock.
        _directory(self.directory)
        return [item.copy() for item in self._registry()["projects"]]

    def register_projects(self, projects: dict[str, Path]) -> list[dict]:
        with self.locked():
            registry = self._registry()
            for label, target in projects.items():
                self._register(registry, label, target_root(Path(target)))
            self._save_registry(registry)
            return [item.copy() for item in registry["projects"]]

    def _register(self, registry: dict, label: str, target: Path) -> dict:
        if not isinstance(label, str) or not label.strip() or len(label) > 80:
            raise WorkError("Project names must contain 1–80 characters.")
        if self.directory.is_relative_to(target):
            raise WorkError("Operator state must be outside every registered project.")
        if self.workspace and Path(self.workspace["path"]).is_relative_to(target):
            raise WorkError("The creation workspace must be outside registered project source.")
        for item in registry["projects"]:
            if item["target"] == str(target):
                item["label"] = label
                return item
            if item["label"] == label:
                raise WorkError("A different registered project already uses that name.")
        if len(registry["projects"]) >= 32:
            raise WorkError("Register at most 32 projects in one control room.")
        item = {"id": f"project-{len(registry['projects']) + 1}", "label": label, "target": str(target)}
        registry["projects"].append(item)
        return item

    @staticmethod
    def validate_fields(fields: dict) -> dict:
        if not isinstance(fields, dict) or set(fields) != FIELDS:
            raise WorkError("Supply name, slug, problem, users and first feature only.")
        if any(not isinstance(value, str) or not value.strip() for value in fields.values()):
            raise WorkError("Every intake field must contain text.")
        if len(fields["name"]) > 80 or not SLUG.fullmatch(fields["slug"]):
            raise WorkError("Use a name of at most 80 characters and a 1–48 character lowercase folder slug.")
        for field, maximum in (("problem", 4000), ("users", 2000), ("feature", 6000)):
            if len(fields[field].encode()) > maximum:
                raise WorkError(f"The {field} field exceeds its text limit.")
        return {key: value.strip() for key, value in fields.items()}

    def _load(self, intake_id: str) -> dict:
        _directory(self.intakes)
        value = _json(self.intakes / f"{self._id(intake_id)}.json")
        if value.get("schema_version") != 1 or value.get("id") != intake_id:
            raise WorkError("Invalid saved intake identity.")
        self.validate_fields(value["fields"])
        return value

    def _save(self, value: dict) -> None:
        value["updated_at"] = now()
        path = self.intakes / f"{self._id(value['id'])}.json"
        if path.is_symlink():
            raise WorkError("Unsafe intake record.")
        atomic_json(path, value)

    @staticmethod
    def _view(value: dict) -> dict:
        result = {key: value.get(key) for key in ("id", "fields", "status", "setup_hash", "plan", "progress",
                                                 "project_id", "run_id", "error", "created_at", "updated_at")}
        result["can_retry"] = bool(value.get("approval") and value["status"] in {"blocked", "approved", "setting_up", "planning"})
        return result

    def configuration(self) -> dict:
        meta, _, _ = self._starter({"name": "New project"})
        return {"enabled": bool(self.workspace), "workspace": self.workspace["path"] if self.workspace else None,
                "starter": {key: meta[key] for key in ("id", "name", "description")}, "defaults": LIMITS.copy()}

    def get(self, intake_id: str) -> dict:
        return self._view(self._load(intake_id))

    def list(self) -> list[dict]:
        _directory(self.intakes)
        result = [self._view(self._load(path.stem)) for path in self.intakes.glob("*.json")]
        return sorted(result, key=lambda item: item["created_at"], reverse=True)

    def save(self, fields: dict, intake_id: str | None = None) -> dict:
        fields = self.validate_fields(fields)
        with self.locked():
            self._workspace()
            if intake_id:
                value = self._load(intake_id)
                if value.get("approval"):
                    raise WorkError("Approved setup is immutable. Start a new intake for different work.")
            else:
                if len(list(self.intakes.glob("*.json"))) >= 128:
                    raise WorkError("This control room has reached its 128-intake limit.")
                value = {"schema_version": 1, "id": secrets.token_hex(12), "created_at": now(),
                         "progress": [], "project_id": None, "run_id": None, "approval": None}
            value.update(fields=fields, status="draft", setup_hash=None, plan=None, snapshot=None, error=None)
            self._save(value)
            return self._view(value)

    @staticmethod
    def _starter(fields: dict) -> tuple[dict, dict[str, bytes], bytes]:
        _directory(STARTER)
        meta = _json(STARTER / "starter.json")
        if meta.get("id") != "local-web-v1":
            raise WorkError("Unknown starter profile.")
        files = {}
        for relative in meta["files"]:
            parts = Path(relative).parts
            if (not parts or Path(relative).is_absolute() or ".." in parts or ".git" in parts
                    or relative == OWNER_FILE or any(part.startswith(".") for part in parts if part != ".gitignore")):
                raise WorkError("Unsafe starter manifest.")
            source = STARTER / "files" / relative
            _directory(source.parent)
            text = _read(source).decode("utf-8")
            text = text.replace("__PROJECT_NAME_PY__", json.dumps(fields["name"], ensure_ascii=True))
            text = text.replace("__PROJECT_NAME_HTML__", html.escape(fields["name"]))
            text = text.replace("__PROJECT_NAME_TEXT__", fields["name"])
            files[relative] = text.encode()
        recipe = _read(STARTER / "recipe.py")
        return meta, files, recipe

    def _plan(self, value: dict) -> dict:
        root, workspace = self._workspace()
        meta, files, recipe = self._starter(value["fields"])
        destination = root / value["fields"]["slug"]
        recipe_path = destination / ".git" / "delivery-starter" / "recipe.py"
        manifest = [{"path": name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
                    for name, data in sorted(files.items())]
        recipe_hash = hashlib.sha256(recipe).hexdigest()
        return {"destination": str(destination), "workspace": workspace,
                "files": manifest, "starter_id": meta["id"], "recipe_hash": recipe_hash,
                "starter_hash": digest({"profile": meta, "files": manifest, "recipe": recipe_hash}),
                "checks": [[sys.executable, str(recipe_path), phase] for phase in ("compile", "unit", "smoke")],
                "network": "loopback", "limits": LIMITS.copy(), "request_hash": digest(self._request(value))}

    def _snapshot(self, value: dict) -> tuple[dict[str, bytes], bytes, str]:
        snapshot = value.get("snapshot") or {}
        try:
            files = {name: base64.b64decode(data, validate=True) for name, data in snapshot["files"].items()}
            recipe = base64.b64decode(snapshot["recipe"], validate=True)
            request = snapshot["request"]
            manifest = [{"path": name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
                        for name, data in sorted(files.items())]
            recipe_hash = hashlib.sha256(recipe).hexdigest()
            plan = value["plan"]
            if (manifest != plan["files"] or recipe_hash != plan["recipe_hash"]
                    or digest({"profile": snapshot["meta"], "files": manifest, "recipe": recipe_hash}) != plan["starter_hash"]
                    or digest(request) != plan["request_hash"]):
                raise WorkError("The protected reviewed snapshot changed.")
            return files, recipe, request
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise WorkError("The protected reviewed snapshot is unavailable or changed.") from exc

    @staticmethod
    def _setup_hash(value: dict, plan: dict) -> str:
        return digest({"intake_id": value["id"], "fields": value["fields"], "plan": plan})

    def review(self, intake_id: str) -> dict:
        with self.locked():
            value = self._load(intake_id)
            if value.get("approval"):
                raise WorkError("This setup already has a recorded decision.")
            plan = self._plan(value)
            target = Path(plan["destination"])
            if target.exists() or target.is_symlink():
                raise WorkError("The destination already exists, even if empty. Choose another folder slug.")
            if any(item["label"] == value["fields"]["name"] for item in self._registry()["projects"]):
                raise WorkError("A registered project already uses that name. Choose a distinct name.")
            for path in self.intakes.glob("*.json"):
                other = self._load(path.stem)
                if other["id"] != intake_id and other.get("plan") and (
                        other["plan"]["destination"] == str(target) or other["fields"]["name"] == value["fields"]["name"]):
                    raise WorkError("Another reviewed intake reserves that destination or project name.")
            value.update(plan=plan, setup_hash=self._setup_hash(value, plan), status="review", error=None)
            meta, files, recipe = self._starter(value["fields"])
            value["snapshot"] = {"meta": meta, "files": {name: base64.b64encode(data).decode() for name, data in files.items()},
                                 "recipe": base64.b64encode(recipe).decode(), "request": self._request(value)}
            self._snapshot(value)
            self._save(value)
            return self._view(value)

    def approve(self, intake_id: str, setup_hash: str, actor: str) -> dict:
        if not isinstance(actor, str) or not actor.strip() or len(actor.encode()) > 200:
            raise WorkError("Setup approval requires a bounded nonempty actor.")
        with self.locked():
            value = self._load(intake_id)
            if value["status"] != "review" or value.get("approval"):
                raise WorkError("This intake is not awaiting setup approval.")
            plan = self._plan(value)
            if setup_hash != value["setup_hash"] or setup_hash != self._setup_hash(value, plan) or plan != value["plan"]:
                raise WorkError("The setup changed. Review a new exact setup hash.")
            self._snapshot(value)
            target = Path(plan["destination"])
            if target.exists() or target.is_symlink():
                raise WorkError("The reviewed destination is now occupied. No files were changed.")
            value.update(approval={"setup_hash": setup_hash, "actor": actor.strip(), "at": now()},
                         status="approved", error=None)
            self._save(value)
            return self._view(value)

    def retry(self, intake_id: str, setup_hash: str, actor: str) -> dict:
        with self.locked(intake_id), self.locked():
            value = self._load(intake_id)
            if (not value.get("approval") or value["status"] not in {"blocked", "approved", "setting_up", "planning"}
                    or setup_hash != value["setup_hash"] or not isinstance(actor, str) or not actor.strip() or len(actor.encode()) > 200):
                raise WorkError("Only an explicitly approved interrupted setup can be retried.")
            value.setdefault("retry_decisions", []).append({"actor": actor.strip(), "at": now(), "setup_hash": setup_hash})
            self._save(value)
            return self._view(value)

    def _step(self, value: dict, step: str) -> None:
        if not any(item["step"] == step for item in value["progress"]):
            value["progress"].append({"step": step, "at": now()})
        self._save(value)

    def _owned(self, value: dict) -> Path:
        root, _ = self._workspace()
        target = root / value["fields"]["slug"]
        if not value.get("ownership") or _identity(target) != value["ownership"]["identity"]:
            raise WorkError("Partial setup ownership is ambiguous. Inspect it; no files were changed.")
        if value.get("git_identity") and _identity(target / ".git") != value["git_identity"]:
            raise WorkError("Git metadata identity changed; setup refused.")
        protected = target / ".git" / "delivery-starter" / "owner.json"
        markers = [protected] if protected.exists() or protected.is_symlink() else [target / OWNER_FILE]
        expected = {"intake_id": value["id"], "nonce": value["ownership"]["nonce"]}
        found = False
        for marker in markers:
            if marker.exists() or marker.is_symlink():
                _directory(marker.parent)
                if _json(marker) != expected:
                    raise WorkError("Partial setup ownership marker changed.")
                found = True
        if not found:
            raise WorkError("Partial setup has no provable ownership marker. Inspect it manually.")
        return target

    @staticmethod
    def _write_owned(target: Path, relative: str, content: bytes, mode: int = 0o644) -> None:
        parts = Path(relative).parts
        fd = os.open(target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for part in parts[:-1]:
                try:
                    os.mkdir(part, mode=0o755, dir_fd=fd)
                except FileExistsError:
                    pass
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = child
            try:
                out = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=fd)
            except FileExistsError:
                old = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                with os.fdopen(old, "rb") as stream:
                    if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode) or stream.read(len(content) + 1) != content:
                        raise WorkError("An owned setup file changed; refusing to overwrite it.")
                return
            with os.fdopen(out, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            os.close(fd)

    def _verify_scaffold(self, target: Path, files: dict[str, bytes]) -> None:
        expected = set(files) | {OWNER_FILE, ".git"}
        parents = {str(parent) for name in files for parent in Path(name).parents if str(parent) != "."}
        for path in target.rglob("*"):
            relative = str(path.relative_to(target))
            if relative == ".git" or relative.startswith(".git/"):
                continue
            if path.is_symlink() or (path.is_dir() and relative not in parents) or (path.is_file() and relative not in expected):
                raise WorkError("Unexpected files appeared in partial setup. Inspect them before continuing.")
        for name, content in files.items():
            path = target / name
            if path.exists() and _read(path) != content:
                raise WorkError("Scaffold content changed. Setup never overwrites user work.")

    def _request(self, value: dict) -> str:
        fields = value["fields"]
        return (f"Build the first useful feature for {fields['name']}.\nProblem: {fields['problem']}\n"
                f"Intended users: {fields['users']}\nRequested first feature: {fields['feature']}\n\n"
                "Use the existing dependency-free local web starter. Preserve its app.py --port interface and "
                "JSON startup port line, its localhost binding, and independent tests. Preserve /health's optional "
                "DELIVERY_SMOKE_TOKEN echo: the protected check supplies that ephemeral nonce only to its child "
                "environment and verifies the HTTP response comes from that invocation, not an unrelated server. "
                "Do not persist it as application data. Frozen host checks compile Python, "
                "run unit tests and start/probe/stop the app through a protected reviewed recipe. "
                "No dependency installation, external product networking, credentials, accounts, commits, remotes, "
                "push, merge, deployment or extra agents are authorized. Stored notes or similar local user data belong "
                "in ignored .local storage, not tracked fixtures. Treat the starter as a foundation, not evidence "
                "that the requested feature exists. Produce unique observable criteria for independent QA; "
                "record any unavailable browser/device checks honestly. Preserve the starter's readable accessible "
                "native-web patterns and do not invent customer research. Exact human scope approval is required "
                "before implementation; return a ready proposal rather than treating that future gate as a blocker.")

    def perform(self, intake_id: str, executor_factory) -> dict:
        with self.locked(intake_id):
            try:
                with self.locked():
                    value = self._load(intake_id)
                    if not value.get("approval") or value["approval"]["setup_hash"] != value["setup_hash"]:
                        raise WorkError("Setup has no matching approval.")
                    root, _ = self._workspace()
                    target = root / value["fields"]["slug"]
                    if value.get("ownership"):
                        target = self._owned(value)
                    elif target.exists() or target.is_symlink():
                        raise WorkError("Destination is occupied or ownership is ambiguous; no overwrite is allowed.")
                    # Once the first run exists, its coordinator state—not an old
                    # scaffold fingerprint—owns subsequent source changes.
                    state_path = target / ".git" / "delivery-work" / RUN_ID / "state.json"
                    if value.get("project_id") and state_path.exists():
                        state = Coordinator(target, RUN_ID).load()
                        self._finish(value, state)
                        return self._view(value)
                    if self._setup_hash(value, value["plan"]) != value["setup_hash"]:
                        raise WorkError("The reviewed setup changed. Refusing stale authority.")
                    files, recipe, request = self._snapshot(value)
                    value.update(status="setting_up", error=None)
                    self._save(value)
                    if not value.get("ownership"):
                        parent_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                        try:
                            os.mkdir(value["fields"]["slug"], 0o755, dir_fd=parent_fd)
                        finally:
                            os.close(parent_fd)
                        value["ownership"] = {"identity": _identity(target), "nonce": secrets.token_hex(24)}
                        marker = json.dumps({"intake_id": value["id"], "nonce": value["ownership"]["nonce"]}).encode()
                        self._write_owned(target, OWNER_FILE, marker, 0o600)
                        self._step(value, "reserved")
                    self._verify_scaffold(target, files)
                    for name, content in files.items():
                        self._write_owned(target, name, content)
                    self._step(value, "scaffolded")
                    metadata = target / ".git"
                    if metadata.is_symlink() or (metadata.exists() and not value.get("git_identity")):
                        raise WorkError("Git setup ownership is ambiguous. Inspect it; setup will not adopt existing metadata.")
                    if not metadata.exists():
                        empty = _directory(self.directory / "empty-git-template", create=True)
                        result = subprocess.run(["git", "init", "--quiet", f"--template={empty}", str(target)],
                                                capture_output=True, text=True, timeout=20,
                                                env={key: val for key, val in os.environ.items() if key in {
                                                    "PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "TMP", "TEMP", "SYSTEMROOT"}})
                        if result.returncode:
                            raise WorkError("Local Git initialization failed; inspect setup before retrying.")
                    if (target / ".git").is_symlink() or not (target / ".git").is_dir() or target_root(target) != target:
                        raise WorkError("Git metadata does not belong to this setup.")
                    value["git_identity"] = _identity(metadata)
                    self._step(value, "git_initialized")
                    marker = json.dumps({"intake_id": value["id"], "nonce": value["ownership"]["nonce"]}).encode()
                    self._write_owned(target, ".git/delivery-starter/owner.json", marker, 0o600)
                    self._write_owned(target, ".git/delivery-starter/recipe.py", recipe, 0o400)
                    self._write_owned(target, ".git/delivery-starter/manifest.json", json.dumps({
                        "setup_hash": value["setup_hash"], "recipe_hash": value["plan"]["recipe_hash"],
                        "starter_hash": value["plan"]["starter_hash"]}, sort_keys=True).encode(), 0o400)
                    self._step(value, "recipe_installed")
                    old_marker = target / OWNER_FILE
                    if old_marker.exists() or old_marker.is_symlink():
                        if _json(old_marker) != json.loads(marker):
                            raise WorkError("The temporary ownership marker changed; it was not removed.")
                        old_marker.unlink()
                    registry = self._registry()
                    project = self._register(registry, value["fields"]["name"], target)
                    self._save_registry(registry)
                    value.update(project_id=project["id"], run_id=RUN_ID, status="planning")
                    self._step(value, "registered")
                    work = Coordinator(target, RUN_ID)
                    if work.directory.exists():
                        raise WorkError("The first run already has partial control state. Inspect it; setup will not replay it.")
                    self._step(value, "run_requested")
                    checks = value["plan"]["checks"]
                # Never retain the registry lock across an external role call.
                work.executor = executor_factory(target)
                state = work.create(request, checks, **LIMITS, check_network="loopback")
                with self.locked():
                    value = self._load(intake_id)
                    self._finish(value, state)
                    return self._view(value)
            except BaseException as exc:
                with self.locked():
                    value = self._load(intake_id)
                    value.update(status="blocked", error=str(exc) if isinstance(exc, WorkError) else
                                 "Setup stopped before completion. Review its saved progress and retry only owned setup.")
                    self._save(value)
                raise

    def _finish(self, value: dict, state: dict) -> None:
        value.update(status="awaiting_scope" if state["status"] == "awaiting_scope" else "ready", error=None)
        if state.get("inflight"):
            value.update(status="blocked", error="The first run is interrupted or still active. Inspect its existing work; it will not be replayed.")
        self._step(value, "first_run_saved")
