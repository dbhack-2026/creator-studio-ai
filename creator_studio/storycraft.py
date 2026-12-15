"""Deterministic editing helpers; no external services or media required."""
from __future__ import annotations

import textwrap


def caption_blocks(text: str, max_words: int = 6, max_chars: int = 48) -> list[list[str]]:
    """Prefer punctuation boundaries and avoid long, crowded caption cards."""
    if max_words < 1 or max_chars < 1:
        raise ValueError("Invalid caption limits")
    blocks = []
    pending = []
    for word in text.split():
        if pending and (len(pending) >= max_words or
                        len(" ".join(pending + [word])) > max_chars):
            blocks.append(pending)
            pending = []
        pending.append(word)
        if len(pending) >= 2 and word.rstrip("\"'”’)]").endswith((".", "!", "?", ";", ":")):
            blocks.append(pending)
            pending = []
    if pending:
        blocks.append(pending)
    return blocks


def caption_text(words: list[str]) -> str:
    """Escape SRT/libass formatting and wrap ordinary phrases into short lines."""
    safe = " ".join(words).replace("<", "‹").replace(">", "›").replace("{", "(").replace("}", ")")
    safe = safe.replace("\\", "／")
    return "\n".join(textwrap.wrap(safe, width=26, break_long_words=True,
                                   break_on_hyphens=False))


PALETTES = (
    ((12, 22, 40), (15, 32, 30), "#4ee1c5", "#315870"),
    ((20, 16, 41), (32, 24, 45), "#c4b5fd", "#63588b"),
    ((18, 28, 25), (21, 38, 25), "#a3e635", "#456750"),
    ((37, 20, 22), (32, 30, 30), "#fbbf78", "#80534d"),
)


def scene_palette(number: int):
    return PALETTES[(number - 1) % len(PALETTES)]


def visual_query_variants(query: str) -> list[str]:
    """Bounded search alternatives preserving every subject word.

    Search syntax changes, never subject truncation. The original query remains
    the semantic acceptance target.
    """
    words = query.split()
    if not words or len(words) > 12:
        return []
    normalized = " ".join(words)
    alternatives = [f'"{normalized}"', f"{normalized} photograph"]
    return [value for value in dict.fromkeys(alternatives) if len(value) <= 120 and value != query]
