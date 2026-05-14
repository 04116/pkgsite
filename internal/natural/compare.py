"""Python port of internal/natural/compare.go.

Implements Natural Sort Order for strings: ``"uint8" < "uint16" < "uint32"``.

Mirrors the Go API: ``Compare(a, b) -> int`` and ``Less(a, b) -> bool``.
"""
from __future__ import annotations


def _isdigit(c: str) -> bool:
    return "0" <= c <= "9"


def _bool_to_sign(b: bool) -> int:
    return 1 if b else -1


def _nondigit_common_prefix_length(a: str, b: str) -> int:
    i = 0
    while i < len(a) and i < len(b) and a[i] == b[i] and not _isdigit(a[i]):
        i += 1
    return i


def _count_digits(s: str) -> tuple[int, int]:
    """Return (digit_count, leading_zero_count) for the digit prefix of s."""
    leading_zeros = 0
    found_non_zero = False
    for i, c in enumerate(s):
        if not _isdigit(c):
            return i, leading_zeros
        if not found_non_zero and c == "0":
            leading_zeros += 1
        else:
            found_non_zero = True
    return len(s), leading_zeros


def Compare(a: str, b: str) -> int:
    """Natural-sort string compare; numeric runs are compared numerically."""
    while True:
        prefix = _nondigit_common_prefix_length(a, b)
        a, b = a[prefix:], b[prefix:]
        if a == "" or b == "":
            return (len(a) > len(b)) - (len(a) < len(b))

        adig = _isdigit(a[0])
        bdig = _isdigit(b[0])

        if adig != bdig:
            return -_bool_to_sign(adig)

        if not adig:
            return -_bool_to_sign(a[0] < b[0])

        ac, azeros = _count_digits(a)
        bc, bzeros = _count_digits(b)

        if ac - azeros != bc - bzeros:
            x = ac - azeros
            y = bc - bzeros
            return (x > y) - (x < y)

        sa, sb = a[azeros:ac], b[bzeros:bc]
        if sa < sb:
            return -1
        if sa > sb:
            return 1

        if azeros != bzeros and azeros + bzeros > 0:
            return (azeros > bzeros) - (azeros < bzeros)

        a, b = a[ac:], b[bc:]


def Less(a: str, b: str) -> bool:
    """Natural-sort string less-than."""
    return Compare(a, b) < 0
