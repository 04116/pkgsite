"""Python port of internal/postgres/searchdoc.go.

Computes the B/C/D text-search sections from a synopsis and README.
Mirrors the Go logic; the Go original uses blackfriday to flatten
markdown, the Python port uses the ``markdown`` package's plain-text
extension if available and falls back to a regex stripper otherwise.
"""
from __future__ import annotations

import os
import re
import unicodedata
from typing import List, Tuple


maxSectionWords = 50
maxReadmeFraction = 0.5


def SearchDocumentSections(synopsis: str, readme_filename: str, readme: str
                              ) -> Tuple[str, str, str]:
    return _search_document_sections(synopsis, readme_filename, readme,
                                          maxSectionWords, maxReadmeFraction)


def _search_document_sections(synopsis: str, readme_filename: str, readme: str,
                                 max_sec_words: int, max_readme_frac: float
                                 ) -> Tuple[str, str, str]:
    readme_first, readme_rest = "", ""
    if isMarkdown(readme_filename):
        readme = processMarkdown(readme)
    i = sentenceEndIndex(readme)
    if i > 0:
        readme_first = readme[: i + 1]
        readme_rest = readme[i + 1 :]
    else:
        readme_rest = readme
    sw = processWords(synopsis)
    rwf = processWords(readme_first)
    rwr = processWords(readme_rest)

    section_b, _ = _split(sw, max_sec_words)
    section_c, rwfd = _split(rwf, max_sec_words)
    rwd = rwfd + rwr
    f = int(max_readme_frac * float(len(rwd)))
    nkeep = min(max_sec_words, f)
    section_d, _ = _split(rwd, nkeep)

    if not section_b:
        section_b = section_c
        section_c = []

    def _prep(ws: List[str]) -> str:
        return makeValidUnicode(" ".join(ws))

    return _prep(section_b), _prep(section_c), _prep(section_d)


def _split(a: List[str], n: int) -> Tuple[List[str], List[str]]:
    if n >= len(a):
        return list(a), []
    return list(a[:n]), list(a[n:])


def sentenceEndIndex(s: str) -> int:
    prev1, prev2 = "", ""

    def _end() -> bool:
        return (not prev2.isupper()) and prev1 in (".", "!", "?")

    for i, r in enumerate(s):
        if r.isspace() and _end():
            return i - 1
        prev2, prev1 = prev1, r
    if _end():
        return len(s) - 1
    return -1


summaryReplacements = {
    "postgres":   ["postgres", "postgresql"],
    "postgresql": ["postgres", "postgresql"],
    "rand":       ["random"],
    "mongo":      ["mongo", "mongodb"],
    "mongodb":    ["mongo", "mongodb"],
    "redis":      ["redis", "redisdb"],
    "redisdb":    ["redis", "redisdb"],
    "logger":     ["logger", "log"],
    "parser":     ["parser", "parse"],
    "utf-8":      ["utf-8", "utf8"],
}


def processWords(s: str) -> List[str]:
    """Split ``s`` into words and apply :func:`processWord` to each."""
    words: List[str] = []
    for f in s.lower().split():
        words.extend(processWord(f))
    return words


_PUNCT_TRIM_RE = re.compile(r"^[^\w]+|[^\w]+$", re.UNICODE)


def processWord(s: str) -> List[str]:
    s = _PUNCT_TRIM_RE.sub("", s)
    if not s:
        return []
    if s in summaryReplacements:
        return list(summaryReplacements[s])
    if not hyphenSplit(s):
        return [s]
    ws = s.split("-")
    if len(ws) == 1:
        return ws
    result = [s]
    for w in ws:
        if w in summaryReplacements:
            result.extend(summaryReplacements[w])
    return result


def hyphenSplit(s: str) -> bool:
    return not (s.startswith("http://") or s.startswith("https://"))


def isMarkdown(filename: str) -> bool:
    ext = os.path.splitext(filename)[1].lower()
    return ext in (".md", ".markdown")


_MARKDOWN_STRIP_RE = re.compile(
    r"!\[[^\]]*\]\([^)]+\)|"          # images
    r"```.*?```|"                    # fenced code blocks
    r"`[^`]+`|"                      # inline code
    r"\[([^\]]*)\]\([^)]+\)|"        # links → label only
    r"^#+\s*",                       # heading prefixes
    re.DOTALL | re.MULTILINE,
)


def processMarkdown(s: str) -> str:
    """Strip markdown formatting/images and return plain text."""
    def _sub(m: re.Match) -> str:
        return m.group(1) or ""
    text = _MARKDOWN_STRIP_RE.sub(_sub, s)
    # Collapse multiple spaces produced by stripping.
    return re.sub(r"\s+", " ", text).strip()


def makeValidUnicode(s: str) -> str:
    """Drop characters Postgres would reject in a tsvector."""
    return "".join(
        ch for ch in s
        if (unicodedata.category(ch)[0] != "C") or ch in {" ", "\n", "\t"}
    ).strip()


__all__ = [
    "maxSectionWords",
    "maxReadmeFraction",
    "SearchDocumentSections",
    "sentenceEndIndex",
    "processWords",
    "processWord",
    "hyphenSplit",
    "isMarkdown",
    "processMarkdown",
    "summaryReplacements",
    "makeValidUnicode",
]
