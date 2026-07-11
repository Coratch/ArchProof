from __future__ import annotations

import pytest

from archproof.application.diff import changed_paths, parse_unified_diff


def test_parses_changed_paths_and_added_line_numbers(project_root) -> None:
    diff = (project_root / "examples/demo/diffs/violation.diff").read_text()

    assert changed_paths(diff) == ("src/payments/http.py",)
    changed = parse_unified_diff(diff)
    assert changed.affected_files == ("src/payments/http.py",)
    assert [(line.line, line.content) for line in changed.added_lines] == [
        (2, "from payments.persistence import payment_repository"),
        (6, "# Repository access bypasses the application service."),
    ]


def test_rejects_parent_traversal_path() -> None:
    diff = "diff --git a/x b/../secret\n+++ b/../secret\n@@ -0,0 +1 @@\n+oops\n"

    with pytest.raises(ValueError, match="unsafe diff path"):
        parse_unified_diff(diff)


def test_supports_diff_with_only_plus_header() -> None:
    diff = "+++ b/docs/new.md\n@@ -0,0 +1 @@\n+hello\n"

    assert changed_paths(diff) == ("docs/new.md",)
    assert parse_unified_diff(diff).added_lines[0].line == 1
