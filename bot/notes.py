"""A note is a short list: every non-empty line is one item (a gift idea, a size, a hint)."""

from __future__ import annotations

import re
import zlib

_BULLET_RE = re.compile(r"^[-•*+–—]\s+")


def note_items(note: str | None) -> list[str]:
    """The lines of a note without list bullets and blank lines."""
    lines = (_BULLET_RE.sub("", line.strip()).strip() for line in (note or "").splitlines())
    return [line for line in lines if line]


def item_key(item: str) -> str:
    """Short id of an item for button data: a button on an old message can't hit another item."""
    return f"{zlib.crc32(item.encode()):x}"


def append_items(note: str | None, text: str) -> str:
    return "\n".join(note_items(note) + note_items(text))


def remove_item(note: str | None, key: str) -> tuple[str, str] | None:
    """(note without the item, the item), or None if it is not there any more."""
    items = note_items(note)
    for i, item in enumerate(items):
        if item_key(item) == key:
            return "\n".join(items[:i] + items[i + 1:]), item
    return None
