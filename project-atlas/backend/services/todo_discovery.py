# TODO.md discovery walker (architecture.md §11): depth-limited, excludes .git/node_modules,
# skips files whose content hash is unchanged.
from __future__ import annotations

import hashlib
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

EXCLUDED_DIRS = frozenset({".git", "node_modules"})
TODO_NAMES = frozenset({"TODO.md", "todo.md"})
DEFAULT_MAX_DEPTH = 5


@dataclass(frozen=True)
class Candidate:
    path: str
    mtime: float
    content_hash: str


def hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def discover(
    roots: Iterable[str | Path],
    known_hashes: Mapping[str, str] | None = None,
    max_depth: int = DEFAULT_MAX_DEPTH,
) -> list[Candidate]:
    """Find TODO.md files under roots; root is depth 0. Files whose hash equals
    known_hashes[path] are skipped."""
    known = known_hashes or {}
    found: list[Candidate] = []
    for root in roots:
        root = Path(root)
        if not root.is_dir():
            continue
        base = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            depth = len(Path(dirpath).parts) - base
            dirnames[:] = sorted(
                d for d in dirnames if d not in EXCLUDED_DIRS and depth < max_depth
            )
            for name in sorted(filenames):
                if name not in TODO_NAMES:
                    continue
                p = Path(dirpath) / name
                try:
                    h = hash_file(p)
                    mtime = p.stat().st_mtime
                except OSError:
                    continue
                if known.get(str(p)) == h:
                    continue
                found.append(Candidate(str(p), mtime, h))
    return found
