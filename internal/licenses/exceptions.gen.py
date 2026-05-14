"""Python port of internal/licenses/exceptions.gen.go.

The Go file ships ~10000 LREs (License Recognition Expressions) used by
``licensecheck``. The Python port doesn't run a license classifier, so
only the *names* of the exception licenses are mirrored as a list — the
LRE bodies are intentionally omitted.
"""
from __future__ import annotations

from typing import Dict, List


# IDs in alphabetical order taken from the Go ``exceptionLicenses`` slice.
exceptionLicenseIDs: List[str] = [
    "AGPL-3.0", "Apache-2.0", "EUPL-1.2", "GPL-2.0", "GPL-3.0", "MIT",
    "MIT-0", "MIT-NoAd", "MITNFA", "MPL-2.0", "MPL-2.0-no-copyleft-exception",
    "NCSA", "Unlicense",
]


# ``exceptionTypes`` maps an exception license ID to the OSI/SPDX license
# types it should be classified as. The Python port keeps it as an
# identity map; full LRE-driven classification is not implemented.
exceptionTypes: Dict[str, List[str]] = {lid: [lid] for lid in exceptionLicenseIDs}


# Stub: licensecheck Scanner is not ported.
exceptionLicenses: List[Dict[str, str]] = [
    {"ID": lid, "LRE": ""} for lid in exceptionLicenseIDs
]
