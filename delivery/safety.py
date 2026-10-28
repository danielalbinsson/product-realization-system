"""Guard `apply`'s write destinations against escaping the target repository.

`apply` only ever writes to paths built from fixed relative constants (the workflow, the
resolved-stages file, the evidence trail) joined onto `--target`. The one way that can still
land outside the target repository is if something upstream of the destination —
`.github`, `.github/workflows`, `.delivery/evidence`, `.delivery/generated`, or the
destination file itself — is a symlink pointing elsewhere. `Path.resolve()` follows symlinks
the same way the filesystem will when `apply` opens the file for writing, so resolving the
destination and comparing it against the resolved target root catches the escape before
anything is written — on either side of the symlink.
"""

from __future__ import annotations

from pathlib import Path


class PathEscapeError(Exception):
    pass


def ensure_contained(target: Path, dest: Path) -> None:
    """Raise `PathEscapeError` if `dest` resolves outside `target`.

    Read-only: `Path.resolve()` only stats existing path components, it does not create or
    modify anything, so a rejected destination leaves both the target repository and whatever
    a symlink pointed at untouched.
    """
    target_real = target.resolve()
    dest_real = dest.resolve()
    try:
        dest_real.relative_to(target_real)
    except ValueError:
        raise PathEscapeError(
            f"{dest}: resolves to {dest_real}, outside the target repository ({target_real}) "
            "— a symlinked parent directory?"
        ) from None
