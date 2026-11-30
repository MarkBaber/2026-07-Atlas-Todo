# TODO.md discovery + parsing + sync. Pure functions over text -> TodoItem DTOs (sim-testable).
# This module currently implements the pure parser only (architecture.md §11).
from __future__ import annotations

import re
from dataclasses import dataclass, field

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
_ITEM = re.compile(r"^(?P<indent>[ \t]*)[-*+][ \t]+\[(?P<mark>[ xX])\][ \t]+(?P<text>.*)$")
_FENCE = re.compile(r"^[ \t]*(```|~~~)")
_TAG = re.compile(r"(?<![\w@])@([A-Za-z0-9][\w-]*)")
_PRIORITY = re.compile(r"(?:^|\s)(!{1,2})$")


@dataclass(frozen=True)
class TodoItem:
    text: str  # title with tags/priority marker kept out
    checked: bool
    heading_path: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    priority: str = "low"  # low | med | high
    body: tuple[str, ...] = field(default=())
    line: int = 0  # 1-based line number of the item

    @property
    def key(self) -> tuple[tuple[str, ...], str]:
        """(heading-path, normalized text); callers prefix the file path."""
        return (self.heading_path, " ".join(self.text.lower().split()))


def _indent_width(s: str) -> int:
    return len(s.expandtabs(4))


def parse(text: str) -> list[TodoItem]:
    items: list[TodoItem] = []
    headings: list[tuple[int, str]] = []
    in_fence = False
    cur: dict | None = None
    cur_indent = 0

    def flush() -> None:
        nonlocal cur
        if cur is not None:
            cur["body"] = tuple(cur["body"])
            items.append(TodoItem(**cur))
            cur = None

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip()
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        h = _HEADING.match(line)
        if h:
            flush()
            level, title = len(h.group(1)), h.group(2).strip()
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, title))
            continue
        m = _ITEM.match(line)
        if m and (cur is None or _indent_width(m["indent"]) <= cur_indent):
            flush()
            body = m["text"].strip()
            tags = tuple(dict.fromkeys(t.lower() for t in _TAG.findall(body)))
            pm = _PRIORITY.search(body)
            priority = {"!": "med", "!!": "high"}[pm.group(1)] if pm else "low"
            if pm:
                body = body[: pm.start()].rstrip()
            title = " ".join(_TAG.sub("", body).split())
            cur = {
                "text": title,
                "checked": m["mark"] in "xX",
                "heading_path": tuple(t for _, t in headings),
                "tags": tags,
                "priority": priority,
                "body": [],
                "line": lineno,
            }
            cur_indent = _indent_width(m["indent"])
        elif cur is not None:
            if not line.strip():
                continue
            if _indent_width(raw) > cur_indent:
                nested = _ITEM.match(line)
                cur["body"].append((nested["text"] if nested else line).strip())
            else:
                flush()
    flush()
    return items
