"""Python port of internal/vuln/regexp.go.

``CanonicalGoID`` and ``CanonicalAlias`` normalize vulnerability IDs to
their canonical (uppercase) form for GO/CVE/GHSA identifiers.
"""
from __future__ import annotations

import re
from typing import Tuple


_go_id = re.compile(r"^GO-[0-9]{4}-[0-9]{4,}$", re.IGNORECASE)
_cve_id = re.compile(r"^CVE-[0-9]{4}-[0-9]+$", re.IGNORECASE)
_ghsa_id = re.compile(r"^(GHSA)((-[23456789cfghjmpqrvwx]{4}){3})$", re.IGNORECASE)


def CanonicalGoID(id_: str) -> Tuple[str, bool]:
    if _go_id.match(id_):
        return id_.upper(), True
    return "", False


def CanonicalAlias(id_: str) -> Tuple[str, bool]:
    if _cve_id.match(id_):
        return id_.upper(), True
    m = _ghsa_id.match(id_)
    if not m:
        return "", False
    return m.group(1).upper() + m.group(2).lower(), True
