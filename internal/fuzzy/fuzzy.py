"""Python port of internal/fuzzy/fuzzy.go.

A right-to-left fuzzy matcher tuned for Go-style symbol paths
(``example.com/path/to/package.object.field``). Mirrors the Go API:
``SymbolMatcher`` with ``NewSymbolMatcher(pattern)`` and ``Match(chunks)``.

The algorithm is reproduced as closely as the Python data model allows.
``uint8`` indices in the original become plain ``int`` here; semantics are
preserved (256 buffer with 255 max length).
"""
from __future__ import annotations

from typing import List, Tuple


_SEGMENT_START = 1 << 0
_WORD_START = 1 << 1
_SEPARATOR = 1 << 2

_BUFFER_SIZE = 256
_MAX_LEN = 255

# Scoring constants — names mirror the Go file.
_SEG_STREAK = 1.0
_WORD_STREAK = 0.8
_NO_STREAK = 0.6
_PER_SEGMENT = 0.2
_MAX_SEG = 3


class SymbolMatcher:
    """Right-to-left fuzzy matcher for Go symbol paths."""

    def __init__(self) -> None:
        self.pattern: list[str] = [""] * _BUFFER_SIZE
        self.patternLen: int = 0
        self.inputBuffer: list[str] = [""] * _BUFFER_SIZE
        self.roles: list[int] = [0] * _BUFFER_SIZE
        self.segments: list[int] = [0] * _BUFFER_SIZE

    def Match(self, chunks: List[str]) -> Tuple[int, float]:
        if self.patternLen == 0:
            return -1, 0.0

        input_len = 0
        modifiers = _WORD_START | _SEGMENT_START
        full_break = False
        for chunk in chunks:
            if full_break:
                break
            for r in chunk:
                if r in (".", "/"):
                    modifiers |= _SEPARATOR
                if "A" <= r <= "Z":
                    l = chr(ord(r) + ord("a") - ord("A"))
                else:
                    l = r.lower()
                if l != r:
                    modifiers |= _WORD_START
                self.inputBuffer[input_len] = l
                self.roles[input_len] = modifiers
                input_len += 1
                if self.roles[input_len - 1] & _SEPARATOR:
                    modifiers = _WORD_START | _SEGMENT_START
                else:
                    modifiers = 0
                if input_len == _MAX_LEN:
                    full_break = True
                    break

        if input_len == 0:
            return -1, 0.0

        # Phase two: right-to-left search for any match, count segments.
        pi = self.patternLen - 1
        p = self.pattern[pi]
        start = -1
        rseg = 0
        ii = input_len - 1
        while True:
            r = self.inputBuffer[ii]
            if rseg < _MAX_SEG and (self.roles[ii] & _SEPARATOR):
                rseg += 1
            self.segments[ii] = rseg
            if p == r:
                if pi == 0:
                    start = ii
                    break
                pi -= 1
                p = self.pattern[pi]
            if ii == 0:
                break
            ii -= 1

        if start < 0:
            return -1, 0.0

        # Phase three: shortest match scoring.
        pi = 0
        p = self.pattern[pi]
        streak_bonus = _NO_STREAK
        tot_score = 0.0
        ii = start
        while ii < input_len:
            r = self.inputBuffer[ii]
            if r == p:
                pi += 1
                if pi < self.patternLen:
                    p = self.pattern[pi]
                if (self.roles[ii] & _SEGMENT_START) and _SEG_STREAK > streak_bonus:
                    streak_bonus = _SEG_STREAK
                elif (self.roles[ii] & _WORD_START) and _WORD_STREAK > streak_bonus:
                    streak_bonus = _WORD_STREAK
                final_char = pi >= self.patternLen
                if final_char and streak_bonus > _NO_STREAK:
                    if ii == input_len - 1 or (self.roles[ii + 1] & _SEGMENT_START):
                        pass  # full segment, no reduction
                    elif self.roles[ii + 1] & _WORD_START:
                        streak_bonus = _WORD_STREAK
                    else:
                        streak_bonus = _NO_STREAK
                tot_score += streak_bonus * (1.0 - self.segments[ii] * _PER_SEGMENT)
                if final_char:
                    break
            else:
                streak_bonus = _NO_STREAK
            ii += 1

        return start, tot_score / self.patternLen


def NewSymbolMatcher(pattern: str) -> SymbolMatcher:
    """Create a SymbolMatcher for the given pattern (case-insensitive)."""
    m = SymbolMatcher()
    for p in pattern:
        m.pattern[m.patternLen] = p.lower()
        m.patternLen += 1
        if m.patternLen == _MAX_LEN or m.patternLen == len(pattern):
            break
    return m
