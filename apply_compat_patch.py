#!/usr/bin/env python3
"""Apply the pinned ViaBackwards negative-Y patch with exact-context checks.

Run from the root of a ViaBackwards checkout:
    python3 apply_compat_patch.py --check negative-y-1122.patch
    python3 apply_compat_patch.py negative-y-1122.patch
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Hunk:
    old_start: int
    old_count: int
    new_count: int
    body: list[str]
    suffix: str

    def chunks(self) -> tuple[list[str], list[str]]:
        old: list[str] = []
        new: list[str] = []
        for line in self.body:
            if not line:
                raise ValueError("Unprefixed blank line inside unified-diff hunk")
            marker, content = line[0], line[1:]
            if marker in (" ", "-"):
                old.append(content)
            if marker in (" ", "+"):
                new.append(content)
            if marker not in (" ", "+", "-", "\\"):
                raise ValueError(f"Invalid unified-diff line: {line!r}")
        if len(old) != self.old_count or len(new) != self.new_count:
            raise ValueError(
                f"Hunk count mismatch at old line {self.old_start}: "
                f"header says {self.old_count}/{self.new_count}, "
                f"body contains {len(old)}/{len(new)}"
            )
        return old, new


@dataclass
class FilePatch:
    path: str
    is_new: bool
    hunks: list[Hunk]


DIFF_RE = re.compile(r"^diff --git a/(.+) b/(.+)$")
HUNK_RE = re.compile(r"^@@ -(\\d+)(?:,(\\d+))? \\+(\\d+)(?:,(\\d+))? @@(.*)$")


def parse_patch(patch_text: str) -> list[FilePatch]:
    lines = patch_text.splitlines()
    result: list[FilePatch] = []
    i = 0

    while i < len(lines):
        if not lines[i].startswith("diff --git "):
            i += 1
            continue

        match = DIFF_RE.match(lines[i])
        if not match:
            raise ValueError(f"Invalid diff header: {lines[i]!r}")
        path = match.group(1)
        i += 1

        is_new = False
        while i < len(lines) and not lines[i].startswith("@@ ") and not lines[i].startswith("diff --git "):
            if lines[i] == "--- /dev/null":
                is_new = True
            i += 1

        hunks: list[Hunk] = []
        while i < len(lines) and lines[i].startswith("@@ "):
            match = HUNK_RE.match(lines[i])
            if not match:
                raise ValueError(f"Invalid hunk header: {lines[i]!r}")
            old_start = int(match.group(1))
            old_count = int(match.group(2) or "1")
            new_count = int(match.group(4) or "1")
            suffix = match.group(5)
            i += 1

            body: list[str] = []
            while i < len(lines) and not lines[i].startswith("@@ ") and not lines[i].startswith("diff --git "):
                line = lines[i]
                if line == "":
                    break
                if line.startswith("\\\\ No newline"):
                    i += 1
                    continue
                body.append(line)
                i += 1

            hunk = Hunk(old_start, old_count, new_count, body, suffix)
            hunk.chunks()  # Validate counts before touching any files.
            hunks.append(hunk)

            while i < len(lines) and lines[i] == "":
                i += 1

        if not hunks:
            raise ValueError(f"No hunks found for {path}")
        result.append(FilePatch(path, is_new, hunks))

    if not result:
        raise ValueError("Patch contains no file changes")
    return result


def find_exact_positions(source: list[str], old: list[str]) -> list[int]:
    if not old:
        return []
    return [
        start
        for start in range(0, len(source) - len(old) + 1)
        if source[start : start + len(old)] == old
    ]


def apply_file_patch(root: Path, file_patch: FilePatch, dry_run: bool) -> None:
    target = (root / file_patch.path).resolve()
    if root.resolve() not in target.parents:
        raise ValueError(f"Refusing path outside checkout: {file_patch.path}")

    if file_patch.is_new:
        if target.exists():
            raise FileExistsError(f"New-file target already exists: {file_patch.path}")
        created: list[str] = []
        for hunk in file_patch.hunks:
            old, new = hunk.chunks()
            if old:
                raise ValueError(f"New file unexpectedly removes old lines: {file_patch.path}")
            created.extend(new)
        print(f"{'[CHECK] ' if dry_run else ''}create {file_patch.path} ({len(created)} lines)")
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\\n".join(created) + "\\n", encoding="utf-8")
        return

    if not target.is_file():
        raise FileNotFoundError(f"Existing-file target not found: {file_patch.path}")

    original = target.read_text(encoding="utf-8").splitlines()
    updated = list(original)

    # Apply from bottom to top so earlier line positions remain stable.
    resolved_hunks: list[tuple[int, list[str], list[str]]] = []
    for hunk in file_patch.hunks:
        old, new = hunk.chunks()
        if old:
            positions = find_exact_positions(original, old)
            if not positions:
                raise ValueError(
                    f"Exact old context not found in {file_patch.path} "
                    f"near line {hunk.old_start}"
                )
            expected = max(0, hunk.old_start - 1)
            positions.sort(key=lambda pos: abs(pos - expected))
            if len(positions) > 1 and abs(positions[0] - expected) == abs(positions[1] - expected):
                raise ValueError(
                    f"Ambiguous old context in {file_patch.path} near line {hunk.old_start}: {positions[:5]}"
                )
            resolved_hunks.append((positions[0], old, new))
        else:
            # A zero-length old range is an insertion after old_start existing lines.
            resolved_hunks.append((hunk.old_start, old, new))

    resolved_hunks.sort(key=lambda item: item[0], reverse=True)
    previous_start: int | None = None
    for position, old, new in resolved_hunks:
        if previous_start is not None and position + len(old) > previous_start:
            raise ValueError(f"Overlapping hunks in {file_patch.path}")
        if old and updated[position : position + len(old)] != old:
            raise ValueError(f"Source changed while applying hunks in {file_patch.path}")
        updated[position : position + len(old)] = new
        previous_start = position

    print(f"{'[CHECK] ' if dry_run else ''}update {file_patch.path} ({len(file_patch.hunks)} hunks)")
    if not dry_run:
        target.write_text("\\n".join(updated) + "\\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path, help="Unified diff to apply")
    parser.add_argument("--check", action="store_true", help="Validate all contexts without writing files")
    args = parser.parse_args()

    root = Path.cwd().resolve()
    patch_path = args.patch.resolve()
    if not patch_path.is_file():
        parser.error(f"Patch file not found: {patch_path}")

    try:
        patches = parse_patch(patch_path.read_text(encoding="utf-8"))
        # First pass validates every file and all exact contexts without writing.
        for file_patch in patches:
            apply_file_patch(root, file_patch, dry_run=True)
        if args.check:
            print(f"Validated {len(patches)} files; no files changed.")
            return 0

        for file_patch in patches:
            apply_file_patch(root, file_patch, dry_run=False)
        print(f"Applied patch to {len(patches)} files.")
        return 0
    except Exception as exc:
        print(f"Patch application failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
