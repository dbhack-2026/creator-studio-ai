"""Deterministic editing helpers; no external services or media required."""
from __future__ import annotations

import textwrap


# English function words are weak breakpoints, not hard linguistic rules.
_CLAUSE_STARTS = frozenset("and but or while instead because when although unless if so".split())
_WEAK_ENDS = frozenset("a an the and or but to of in on at for with from by while as instead without".split())


def caption_blocks(text: str, max_words: int = 6, max_chars: int = 48, *,
                   duration: float | None = None) -> list[list[str]]:
    """Balance phrases within measured chunks; never remove or reorder words.

    Sentence punctuation is a hard boundary. Within a sentence, a bounded
    dynamic program avoids orphan/flash cues, then minimizes cue count and
    weak phrase breaks. An indivisible long token is preserved. Duration is
    proportional within the chunk, not verified word alignment.
    """
    import math
    if max_words < 1 or max_chars < 1:
        raise ValueError("Invalid caption limits")
    if duration is not None and (not math.isfinite(duration) or duration <= 0):
        raise ValueError("Invalid caption duration")
    words = text.split()
    if not words:
        return []
    seconds_per_word = duration / len(words) if duration is not None else None

    def sentence_end(word):
        return word.rstrip("\"'”’)]").endswith((".", "!", "?", ";", ":"))

    def partition(sentence):
        count = len(sentence)
        # Score: avoid solitary words and very short cues, then minimize the
        # number of >2-line cues and the count of cards, then improve phrasing.
        best = {count: ((0, 0, 0, 0, 0, 0), [])}
        for i in range(count - 1, -1, -1):
            choice = None
            for j in range(i+1, min(count, i+max_words)+1):
                block = sentence[i:j]
                if len(block)>1 and len(" ".join(block))>max_chars:
                    break
                n = len(block)
                suffix_score, suffix = best[j]
                bad_break = (j<count and block[-1].strip(".,!?;:").casefold() in _WEAK_ENDS)
                natural_break = j<count and (block[-1].endswith((",", "—", "–")) or sentence[j].casefold() in _CLAUSE_STARTS)
                score = (int(n==1), int(seconds_per_word is not None and n*seconds_per_word<.85),
                         int(len(caption_text(block).splitlines())>2), 1,
                         int(bad_break)*2-int(natural_break), (max_words-n)**2)
                total = tuple(x+y for x,y in zip(score,suffix_score))
                candidate = (total, [block]+suffix)
                if choice is None or candidate[0]<choice[0]:
                    choice = candidate
            best[i] = choice
        return best[0][1]

    blocks, sentence = [], []
    for word in words:
        sentence.append(word)
        if sentence_end(word):
            blocks.extend(partition(sentence))
            sentence = []
    if sentence:
        blocks.extend(partition(sentence))
    return blocks


def caption_text(words: list[str]) -> str:
    """Escape SRT/libass formatting; prefer balanced two-line cards."""
    safe = " ".join(words).replace("<", "‹").replace(">", "›").replace("{", "(").replace("}", ")")
    safe = safe.replace("\\", "／")
    width = 26
    if len(safe) <= width:
        return safe
    tokens = safe.split()
    choices = []
    for i in range(1, len(tokens)):
        left, right = " ".join(tokens[:i]), " ".join(tokens[i:])
        if max(len(left), len(right)) <= width:
            weak = left.split()[-1].strip(".,!?;:").casefold() in _WEAK_ENDS
            choices.append((abs(len(left)-len(right)) + 5*int(weak), i, left, right))
    if choices:
        _, _, left, right = min(choices)
        return left+"\n"+right
    return "\n".join(textwrap.wrap(safe, width=width, break_long_words=True,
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

