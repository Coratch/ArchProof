from __future__ import annotations

import re
from pathlib import PurePosixPath

from archproof.domain.models import ChangedCode, ChangedFile, ChangedLine

_DIFF_HEADER = re.compile(r"^diff --git a/(.+) b/(.+)$")
_HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def _safe_path(value: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"unsafe diff path: {value}")
    return str(path)


def changed_paths(diff: str) -> tuple[str, ...]:
    paths: list[str] = []
    for line in diff.splitlines():
        match = _DIFF_HEADER.match(line)
        if match:
            path = _safe_path(match.group(2))
            if path not in paths:
                paths.append(path)
    if not paths:
        for line in diff.splitlines():
            if line.startswith("+++ b/"):
                path = _safe_path(line[6:])
                if path not in paths:
                    paths.append(path)
    return tuple(paths)


def parse_unified_diff(diff: str) -> ChangedCode:
    files: list[ChangedFile] = []
    current_path: str | None = None
    added_lines: list[ChangedLine] = []
    deleted_count = 0
    new_line: int | None = None

    def flush() -> None:
        nonlocal added_lines, deleted_count
        if current_path is not None:
            files.append(
                ChangedFile(
                    path=current_path,
                    added_lines=tuple(added_lines),
                    deleted_line_count=deleted_count,
                )
            )
        added_lines = []
        deleted_count = 0

    for raw_line in diff.splitlines():
        header = _DIFF_HEADER.match(raw_line)
        if header:
            flush()
            current_path = _safe_path(header.group(2))
            new_line = None
            continue
        if raw_line.startswith("+++ b/"):
            path = _safe_path(raw_line[6:])
            if current_path is None:
                current_path = path
            continue
        hunk = _HUNK_HEADER.match(raw_line)
        if hunk:
            new_line = int(hunk.group(1))
            continue
        if current_path is None or new_line is None:
            continue
        if raw_line.startswith("+") and not raw_line.startswith("+++"):
            added_lines.append(ChangedLine(path=current_path, line=new_line, content=raw_line[1:]))
            new_line += 1
        elif raw_line.startswith("-") and not raw_line.startswith("---"):
            deleted_count += 1
        elif raw_line.startswith("\\ No newline at end of file"):
            continue
        else:
            new_line += 1

    flush()
    unique: dict[str, ChangedFile] = {}
    for item in files:
        previous = unique.get(item.path)
        if previous is None:
            unique[item.path] = item
        else:
            unique[item.path] = ChangedFile(
                path=item.path,
                added_lines=previous.added_lines + item.added_lines,
                deleted_line_count=previous.deleted_line_count + item.deleted_line_count,
            )
    return ChangedCode(files=tuple(unique.values()))
