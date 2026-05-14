"""Python port of internal/domain.go.

``TopLevelDomains`` table and ``IsGoPkgInPathElement``.
"""
from __future__ import annotations

import re
from typing import Dict


TopLevelDomains: Dict[str, bool] = {
    tld: True for tld in (
        "af", "africa", "ag", "agency", "ai", "app", "ar", "as", "at", "au",
        "beer", "berlin", "biz", "blue", "br", "build", "by",
        "ca", "cafe", "casa", "cc", "ch", "ci", "city", "cl", "click",
        "cloud", "club", "cn", "co", "codes", "coffee", "com", "computer",
        "consulting", "coop", "cx", "cz",
        "de", "design", "dev", "digital", "direct", "dk", "dog", "download",
        "earth", "edu", "ee", "engineer", "engineering", "es", "eu",
        "farm", "fi", "fm", "fr", "fun", "fyi",
        "ga", "gay", "gg", "gmbh", "gov", "gq", "gt",
        "haus", "host", "ht", "hu",
        "icu", "id", "ie", "im", "in", "info", "ink", "io", "ir", "is", "it",
        "jp", "ke", "kr", "kz",
        "la", "land", "lgbt", "li", "life", "link", "london", "lt", "lv",
        "me", "media", "mil", "ml", "mn", "moe", "ms",
        "name", "nc", "net", "network", "ninja", "nl", "no", "nu", "nz",
        "one", "online", "org",
        "pe", "pl", "pm", "pro", "pub", "pw",
        "re", "red", "ren", "rip", "ro", "rocks", "ru", "run",
        "school", "science", "se", "services", "sh", "site", "sm", "software",
        "solutions", "space", "st", "std", "studio", "study", "su", "supply",
        "systems",
        "taxi", "team", "tech", "technology", "tf", "th", "tickets", "tk",
        "tm", "to", "today", "tools", "top", "town", "trade", "tv", "tw",
        "ua", "uk", "us", "uz",
        "ve", "vip", "vn",
        "wang", "website", "work", "works", "wtf",
        "xyz", "yandex", "zone",
    )
}


_major = re.compile(r"^v\d+$")


def IsGoPkgInPathElement(p: str) -> bool:
    if p.lower().startswith("gopkg.in"):
        return True
    parts = p.split(".")
    if len(parts) <= 1:
        return False
    maj = parts[-1]
    return bool(_major.match(maj))
