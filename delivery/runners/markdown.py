"""Read back a `## heading` section or a GFM pipe table from rendered markdown.

Each runner in this package renders its own artifacts; it never needs a general markdown
parser for that half. What it does need is a way to read an artifact back from disk the same
way a human reviewer would — from the file, not from the in-memory value that produced it —
and these two functions are that read side, shared across `discovery`, `architecture` and
`implementation` rather than copied three times.
"""

from __future__ import annotations

import re
from typing import Sequence


def render_row(cells: Sequence[str]) -> str:
    """Render one GFM table row from `cells`, refusing any cell that cannot survive the
    round trip back through `table()`.

    A cell containing a literal `|` or a newline does not survive a plain pipe table: the
    reader must either mistake it for an extra column boundary or a row boundary. Raising
    here — before the value is ever written to an artifact — is a stronger guarantee than
    catching it on read-back alone: the malformed value never reaches disk in a shape that
    could be misparsed (PRO-29 review finding on PR #18, where an embedded newline in a
    `changed_paths` entry let the real, out-of-plan path split across lines in a way that
    `table()`'s own row-count check could be made to miss).
    """
    for cell in cells:
        if "|" in cell:
            raise ValueError(f"table cell must not contain '|': {cell!r}")
        if "\n" in cell or "\r" in cell:
            raise ValueError(f"table cell must not contain a newline: {cell!r}")
    return "| " + " | ".join(cells) + " |"


def section(text: str, heading: str) -> str:
    """Content of the `## {heading}` section, stripped. `""` if the heading is absent."""
    match = re.search(rf"^##\s+{re.escape(heading)}\s*$", text, re.M)
    if not match:
        return ""
    start = match.end()
    rest = text[start:]
    next_heading = re.search(r"^##\s+", rest, re.M)
    end = start + next_heading.start() if next_heading else len(text)
    return text[start:end].strip()


def table(text: str) -> list[dict[str, str]]:
    """Rows of the first GFM pipe table in `text`, keyed by lower-cased, stripped header.

    Assumes a header row followed by a `|---|---|` separator, which is all this package's
    own renderers ever produce. A section with no table at all returns `[]`.

    Raises `ValueError` on a row whose cell count doesn't match the header — e.g. a free-text
    column containing a literal `|` — rather than silently dropping it. `change-scope` is the
    lifecycle's only fully `automated` gate (gates/change-scope.yaml); a row that quietly
    vanishes from `changed_paths` here is a row that stops being checked against the plan at
    all, which is a bypass of the one gate in this system with no human in the loop, not a
    cosmetic parsing quirk (PRO-28 review finding on PR #18).

    Also raises on any non-blank line, from the table's first `|`-prefixed line to the end of
    `text`, that does not itself start with `|`. That shape is what an embedded newline inside
    a cell produces: the cell's own content splits across a physical line that no longer
    starts with `|`, so a filter that simply keeps `|`-prefixed lines drops it — and the
    row-count check above never runs on it at all, cell count or no. Scanning to the end of
    `text` rather than only up to the last *recognized* `|`-prefixed line matters: a leaked
    continuation line that happens to be the last line of the table sits after that last
    recognized line, not between two of them (PRO-29 review finding on PR #18, found after the
    first fix above landed).
    """
    all_lines = text.splitlines()
    pipe_indices = [i for i, line in enumerate(all_lines) if line.strip().startswith("|")]
    if len(pipe_indices) < 2:
        return []
    first = pipe_indices[0]
    for line in all_lines[first:]:
        if line.strip() and not line.strip().startswith("|"):
            raise ValueError(
                "malformed table: non-row content inside the table body, consistent with a "
                f"cell containing an embedded newline: {line!r}"
            )
    lines = [all_lines[i] for i in pipe_indices]
    headers = [cell.strip().lower() for cell in lines[0].strip().strip("|").split("|")]
    rows: list[dict[str, str]] = []
    for line in lines[2:]:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != len(headers):
            raise ValueError(
                f"malformed table row: expected {len(headers)} cell(s) (header {headers!r}), "
                f"got {len(cells)}: {line.strip()!r}"
            )
        rows.append(dict(zip(headers, cells)))
    return rows
