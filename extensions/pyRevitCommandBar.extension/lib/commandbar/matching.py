"""Rank command names against what has been typed so far."""

import re

_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")

SCORE_ALIAS = 1000
SCORE_EXACT = 900
SCORE_ALIAS_PREFIX = 800
SCORE_PREFIX = 700
SCORE_INITIALS = 600
SCORE_WORD_START = 500
SCORE_SUBSTRING = 400
SCORE_SUBSEQUENCE = 200

MAX_USAGE_BONUS = 90
"""Cap on the usage bonus, kept below the gap between two match tiers.

Frequent use reorders commands inside a tier but never lifts a weaker kind of
match above a stronger one, so ranking stays predictable as habits form.
"""


def split_words(name):
    """Split a CamelCase or spaced name into lower-case words.

    ``ArchitecturalWall`` and ``Architectural Wall`` both give
    ``["architectural", "wall"]``; ``View3D`` gives ``["view", "3", "d"]``.
    """
    return [word.lower() for word in _WORDS.findall(name)]


def _is_subsequence(query, text):
    position = 0
    for char in query:
        position = text.find(char, position) + 1
        if not position:
            return False
    return True


def score(query, name, aliases=(), usage=0):
    """Score a command against a query, higher is better.

    Args:
        query (str): what the user typed; spaces are ignored.
        name (str): command name.
        aliases (Iterable[str]): the command's aliases.
        usage (int): how many times the command has been run.

    Returns:
        (int | None): the score, or None when the command doesn't match. An
            empty query matches everything, ranked by usage.
    """
    needle = "".join(query.lower().split())
    bonus = min(usage, MAX_USAGE_BONUS)
    if not needle:
        return bonus
    lowered_aliases = [alias.lower() for alias in aliases]
    words = split_words(name)
    joined = "".join(words) or name.lower()
    if needle in lowered_aliases:
        base = SCORE_ALIAS
    elif needle == joined:
        base = SCORE_EXACT
    elif any(alias.startswith(needle) for alias in lowered_aliases):
        base = SCORE_ALIAS_PREFIX
    elif joined.startswith(needle):
        base = SCORE_PREFIX
    elif len(words) > 1 and "".join(word[0] for word in words).startswith(needle):
        base = SCORE_INITIALS
    elif any(
        "".join(words[start:]).startswith(needle) for start in range(1, len(words))
    ):
        base = SCORE_WORD_START
    elif needle in joined:
        base = SCORE_SUBSTRING
    elif len(needle) > 1 and _is_subsequence(needle, joined):
        base = SCORE_SUBSEQUENCE
    else:
        return None
    return base + bonus
