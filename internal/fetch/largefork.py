"""Python port of internal/fetch/largefork.go.

Implements ``FSSignature`` (the cryptographic fingerprint of a
filesystem subtree) and the helper ``forkedFrom`` used to recognise
large forks that share content with a known module.
"""
from __future__ import annotations

import hashlib
import os
import os.path
from typing import Tuple, Union

try:
    from internal.fetch.zip_signatures import ZipSignatures  # type: ignore
except ImportError:
    ZipSignatures: dict = {}


def FSSignature(fsys: Union[str, dict]) -> Tuple[str, BaseException]:
    """Return a SHA-256 hex digest of the files in ``fsys``.

    ``fsys`` may be either a filesystem path (string) or a dict-like
    mapping of paths to bytes, in which case it's treated as an
    in-memory filesystem (used by tests).
    """
    h = hashlib.sha256()
    paths = []
    if isinstance(fsys, str):
        if not os.path.isdir(fsys):
            return "", FileNotFoundError(fsys)
        for root, _, files in os.walk(fsys):
            for f in files:
                full = os.path.join(root, f)
                rel = os.path.relpath(full, fsys).replace(os.sep, "/")
                paths.append((rel, full))
        paths.sort(key=lambda x: x[0])
        for rel, full in paths:
            h.update(("/" + rel).encode("utf-8"))
            h.update(b"\x00")
            try:
                with open(full, "rb") as fh:
                    for chunk in iter(lambda: fh.read(65536), b""):
                        h.update(chunk)
            except OSError as e:
                return "", e
    elif isinstance(fsys, dict):
        for rel in sorted(fsys.keys()):
            h.update(("/" + rel).encode("utf-8"))
            h.update(b"\x00")
            v = fsys[rel]
            h.update(v if isinstance(v, (bytes, bytearray)) else v.encode("utf-8"))
    else:
        return "", TypeError(f"FSSignature: unsupported type {type(fsys).__name__}")
    return h.hexdigest(), None  # type: ignore[return-value]


def forkedFrom(moduleContents: Union[str, dict], module: str, version: str
                  ) -> Tuple[str, BaseException]:
    """Return a known module path that ``moduleContents`` is a fork of."""
    sig, err = FSSignature(moduleContents)
    if err is not None:
        return "", err
    for mv in ZipSignatures.get(sig, []):
        if mv.get("Path") != module and mv.get("Version") == version:
            return mv["Path"], None  # type: ignore[return-value]
    return "", None  # type: ignore[return-value]


__all__ = ["FSSignature", "forkedFrom", "ZipSignatures"]
