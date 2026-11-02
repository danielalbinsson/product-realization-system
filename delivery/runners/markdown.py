"""Read back a `## heading` section or a GFM pipe table from rendered markdown.

Each runner in this package renders its own artifacts; it never needs a general markdown
parser for that half. What it does need is a way to read an artifact back from disk the same
way a human reviewer would — from the file, not from the in-memory value that produced it —
and these two functions are that read side, shared across `discovery`, `architecture` and
`implementation` rather than copied three times.
"""

from __future__ import annotations

import re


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
    """
    lines = [line for line in text.splitlines() if line.strip().startswith("|")]
    if len(lines) < 2:
        return []
    headers = [cell.strip().lower() for cell in lines[0].strip().strip("|").split("|")]
    rows: list[dict[str, str]] = []
    for line in lines[2:]:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != len(headers):
            continue
        rows.append(dict(zip(headers, cells)))
    return rows
