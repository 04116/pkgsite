"""Python port of internal/postgres/search/type.go."""
from __future__ import annotations

import enum


class InputType(enum.IntEnum):
    InputTypeNoMatch = 0
    InputTypeNoDot = 1
    InputTypeOneDot = 2
    InputTypeTwoDots = 3
    InputTypeMultiWord = 4


# Mirror the bare-name constants used by Go callers.
InputTypeNoMatch = InputType.InputTypeNoMatch
InputTypeNoDot = InputType.InputTypeNoDot
InputTypeOneDot = InputType.InputTypeOneDot
InputTypeTwoDots = InputType.InputTypeTwoDots
InputTypeMultiWord = InputType.InputTypeMultiWord


class SearchType(enum.IntEnum):
    SearchTypeSymbol = 0
    SearchTypePackageDotSymbol = 1
    SearchTypeMultiWordOr = 2
    SearchTypeMultiWordExact = 3

    def __str__(self) -> str:
        return self.name


SearchTypeSymbol = SearchType.SearchTypeSymbol
SearchTypePackageDotSymbol = SearchType.SearchTypePackageDotSymbol
SearchTypeMultiWordOr = SearchType.SearchTypeMultiWordOr
SearchTypeMultiWordExact = SearchType.SearchTypeMultiWordExact


def ParseInputType(q: str) -> InputType:
    q = q.strip()
    if any(c in q for c in " \t\n"):
        return InputTypeMultiWord
    parts = q.split(".")
    dots = q.count(".")
    if dots == 0:
        return InputTypeNoDot
    if dots == 1:
        return InputTypeOneDot
    if dots == 2:
        if "/" in parts[1]:
            return InputTypeNoMatch
        return InputTypeTwoDots
    return InputTypeNoMatch


__all__ = [
    "InputType",
    "InputTypeNoMatch",
    "InputTypeNoDot",
    "InputTypeOneDot",
    "InputTypeTwoDots",
    "InputTypeMultiWord",
    "SearchType",
    "SearchTypeSymbol",
    "SearchTypePackageDotSymbol",
    "SearchTypeMultiWordOr",
    "SearchTypeMultiWordExact",
    "ParseInputType",
]
