"""Guard `apply`'s write destinations against escaping the target repository.

`apply` only ever writes to paths built from fixed relative constants (the workflow, the
resolved-stages file, the evidence trail) joined onto `--target`. A write can still land
outside the target repository two ways:

- something upstream of the destination — `.github`, `.github/workflows`,
  `.delivery/evidence`, `.delivery/generated`, or the destination file itself — is a symlink
  pointing elsewhere. `Path.resolve()` follows symlinks the same way the filesystem will when
  `apply` opens the file for writing, so resolving the destination and comparing it against
  the resolved target root catches this before anything is written, on either side of the
  symlink.
- the destination is an ordinary path inside the target repository, but it is a **hardlink**:
  an existing file can share its inode with a file anywhere else on the filesystem, under a
  completely different path. `Path.resolve()` sees nothing wrong — a hardlink has no target to
  resolve, it is just a second directory entry for the same inode — so writing into it (which
  `--force` does once a conflict is detected) silently mutates the other name too. Catching
  this needs its own check, `st_nlink > 1`, not a resolution comparison.

Closing the symlink case means refusing before the write; closing the hardlink case means
both refusing a destination that already has more than one name (here) and never writing into
an existing destination's inode at all, by always writing a fresh file and renaming it into
place (`delivery/provenance.py::commit`). Either alone leaves a gap; both together are
load-bearing independently, not merely redundant with each other.
"""

from __future__ import annotations

from pathlib import Path


class PathEscapeError(Exception):
    pass


def ensure_contained(target: Path, dest: Path) -> None:
    """Raise `PathEscapeError` if `dest` resolves outside `target`, or is a hardlink.

    Read-only: `Path.resolve()` and `Path.stat()` only stat existing path components, neither
    creates or modifies anything, so a rejected destination leaves both the target repository
    and whatever it pointed at or shared an inode with untouched.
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

    if dest_real.is_file() and dest_real.stat().st_nlink > 1:
        raise PathEscapeError(
            f"{dest}: has {dest_real.stat().st_nlink} hard links — a generated-file "
            "destination with more than one name may write through to a file outside the "
            "target repository and must not be overwritten"
        )
