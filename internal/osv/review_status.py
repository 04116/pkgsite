"""Python port of internal/osv/review_status.go.

Defines the ``ReviewStatus`` enum and ``ToReviewStatus``/``ReviewStatusValues``
helpers.
"""
from __future__ import annotations

import enum
from typing import List, Tuple


class ReviewStatus(enum.IntEnum):
    Unknown = 0
    Unreviewed = 1
    Reviewed = 2

    def __str__(self) -> str:
        return _status_strs[int(self)]

    def IsValid(self) -> bool:
        return 0 <= int(self) < len(_status_strs)


_status_strs = ["", "UNREVIEWED", "REVIEWED"]


# Aliases mirroring Go's ``ReviewStatusUnknown`` etc.
ReviewStatusUnknown = ReviewStatus.Unknown
ReviewStatusUnreviewed = ReviewStatus.Unreviewed
ReviewStatusReviewed = ReviewStatus.Reviewed


def ReviewStatusValues() -> List[str]:
    return list(_status_strs[1:])


def ToReviewStatus(s: str) -> Tuple[ReviewStatus, bool]:
    for i, name in enumerate(_status_strs):
        if s == name:
            return ReviewStatus(i), True
    return ReviewStatus.Unknown, False
