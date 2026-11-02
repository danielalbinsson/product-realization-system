#!/usr/bin/env python3
"""`delivery/runners/markdown.py`: the `section`/`table` read-back helpers shared by
`discovery`, `architecture` and `implementation`.

PRO-28 review finding on PR #18: `table()` used to silently drop any row whose cell count
didn't match the header instead of raising, so a free-text column containing a literal `|`
made a row — and whatever path or claim it carried — vanish from the parsed result with no
error. For `change-scope`, the lifecycle's only fully `automated` gate (gates/change-
scope.yaml), that is a silent bypass, not a cosmetic parsing quirk. Same discipline as this
programme's other suites: accept and reject cases both, negative-tested (plant the violation,
confirm it fails, remove it, confirm it passes).

Run: python tools/test_markdown.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from delivery.runners import markdown  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def case_section_reads_back_the_named_heading_and_stops_at_the_next() -> None:
    text = "# Title\n\n## First\n\nbody one\n\n## Second\n\nbody two\n"
    record(markdown.section(text, "First") == "body one", "section reads the named heading's body")
    record(markdown.section(text, "Second") == "body two", "section stops at the next heading")
    record(markdown.section(text, "Missing") == "", "a heading that is absent returns an empty string")


def case_well_formed_table_parses_every_row() -> None:
    text = "| Path | In plan? |\n|---|---|\n| src/a.py | Yes |\n| src/b.py | No |\n"
    rows = markdown.table(text)
    record(
        rows == [{"path": "src/a.py", "in plan?": "Yes"}, {"path": "src/b.py", "in plan?": "No"}],
        "a well-formed table parses every row keyed by its lower-cased header",
        str(rows),
    )


def case_no_table_returns_empty() -> None:
    record(markdown.table("just prose, no pipes here") == [], "text with no table returns an empty list")


def case_row_with_fewer_cells_than_the_header_raises() -> None:
    text = "| Path | In plan? | Why, if not |\n|---|---|---|\n| src/a.py | Yes |\n"
    try:
        markdown.table(text)
    except ValueError:
        record(True, "a row short of the header's cell count raises instead of being dropped")
    else:
        record(False, "a row short of the header's cell count must not silently parse")


def case_embedded_pipe_in_a_cell_raises_instead_of_dropping_the_row() -> None:
    """The exact violation PRO-28 found: a literal `|` inside a free-text cell gives that row
    one extra cell, which used to make the whole row — and the path or claim it carried —
    disappear from the parsed result with no error."""
    text = (
        "| Path | In plan? | Why, if not |\n"
        "|---|---|---|\n"
        "| src/a.py | Yes | — |\n"
        "| src/EVIL_outside_plan.py | No | needs a | pipe here |\n"
    )
    try:
        rows = markdown.table(text)
    except ValueError as exc:
        record(True, "an embedded pipe in a cell raises instead of silently dropping the row")
        record("src/EVIL_outside_plan.py" in str(exc), "the error names the offending row", str(exc))
    else:
        record(False, "an embedded pipe in a cell must not silently drop the row", str(rows))


def case_removing_the_malformed_row_restores_clean_parsing() -> None:
    """The other half of the negative test: the fix must not reject well-formed input."""
    text = "| Path | In plan? | Why, if not |\n|---|---|---|\n| src/a.py | Yes | — |\n"
    rows = markdown.table(text)
    record(
        rows == [{"path": "src/a.py", "in plan?": "Yes", "why, if not": "—"}],
        "with the malformed row removed, the table parses cleanly again",
        str(rows),
    )


def case_embedded_newline_inside_the_table_body_raises() -> None:
    """PRO-29 review finding on PR #18: the PRO-28 fix only caught a malformed row that stays
    on one physical line. A free-text cell with an embedded `\\n` instead makes the back half
    of that cell's own row land on a line that does not start with `|` — the exact shape a
    naive `line.strip().startswith("|")` filter drops *before* the cell-count check ever runs.
    This is the parser-level backstop: the hand-crafted text below is the literal repro from
    the PRO-29 review, reproduced here against `table()` directly (not through a renderer),
    so this test still catches a regression even if some future caller builds a table without
    going through `markdown.render_row`."""
    text = (
        "| Path | In plan? | Why, if not |\n"
        "|---|---|---|\n"
        "| src/queue/sneaky.py | Yes | ok\n"
        "real_outside_path.py | Yes | — |\n"
    )
    try:
        rows = markdown.table(text)
    except ValueError as exc:
        record(True, "an embedded newline inside a row raises instead of silently dropping content")
        record("real_outside_path.py" in str(exc), "the error names the offending line", str(exc))
    else:
        record(
            False,
            "an embedded newline inside a row must not silently drop the real path",
            str(rows),
        )


def case_render_row_rejects_a_cell_containing_a_pipe() -> None:
    try:
        markdown.render_row(("fine", "has | a pipe", "fine"))
    except ValueError:
        record(True, "render_row rejects a cell containing a literal pipe")
    else:
        record(False, "render_row must reject a cell containing a literal pipe")


def case_render_row_rejects_a_cell_containing_a_newline() -> None:
    try:
        markdown.render_row(("fine", "has\na newline", "fine"))
    except ValueError:
        record(True, "render_row rejects a cell containing a newline")
    else:
        record(False, "render_row must reject a cell containing a newline")


def case_render_row_round_trips_clean_cells_through_table() -> None:
    """The other half of the negative test: ordinary cells must still render and read back."""
    header = markdown.render_row(("Path", "In plan?"))
    sep = "|---|---|"
    row = markdown.render_row(("src/a.py", "Yes"))
    rows = markdown.table("\n".join((header, sep, row)))
    record(
        rows == [{"path": "src/a.py", "in plan?": "Yes"}],
        "render_row output parses back cleanly through table()",
        str(rows),
    )


def main() -> int:
    for name, func in sorted(globals().items()):
        if name.startswith("case_") and callable(func):
            func()
    print(f"test_markdown: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
