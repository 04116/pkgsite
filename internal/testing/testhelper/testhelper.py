"""Python port of internal/testing/testhelper/testhelper.go.

Shared helpers for tests: license constants, zip building, and helpers
to materialize an in-memory file map onto disk.
"""
from __future__ import annotations

import io
import os
import re
import tempfile
import zipfile
from typing import Any, Dict, Tuple


MITLicense = """Copyright 2019 Google Inc

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE."""


BSD0License = """Copyright 2019 Google Inc

Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee is hereby granted.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE."""


UnknownLicense = "THIS IS A LICENSE THAT I JUST MADE UP. YOU CAN DO WHATEVER YOU WANT WITH THIS CODE, TRUST ME."


def ZipContents(contents: Dict[str, str]) -> Tuple[bytes, Any]:
    """Create an in-memory zip of the given mapping. Returns ``(bytes, err)``."""
    buf = io.BytesIO()
    try:
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for name, body in contents.items():
                zf.writestr(name, body)
    except BaseException as e:
        return b"", RuntimeError(f"testhelper.ZipContents({contents!r}): {e}")
    return buf.getvalue(), None


def TestDataPath(rel: str) -> str:
    """Return an absolute path next to the calling file."""
    import inspect

    frame = inspect.stack()[1]
    caller = frame.filename
    return os.path.normpath(os.path.join(os.path.dirname(caller), rel.replace("/", os.sep)))


def CreateTestDirectory(files: Dict[str, str]) -> Tuple[str, Any]:
    """Write ``files`` to a new temporary directory and return its path."""
    try:
        tmp = tempfile.mkdtemp()
        _write_test_directory(tmp, files)
    except BaseException as e:
        return "", RuntimeError(f"CreateTestDirectory(files): {e}")
    return tmp, None


def _write_test_directory(temp_dir: str, files: Dict[str, str]) -> None:
    for path, contents in files.items():
        full = os.path.join(temp_dir, path)
        parent = os.path.dirname(full)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(contents)


_TXTAR_FILE_RE = re.compile(r"^-- ([^ ]+) --$", re.MULTILINE)


def _parse_txtar(data: str) -> Dict[str, str]:
    files: Dict[str, str] = {}
    parts = _TXTAR_FILE_RE.split(data)
    # parts: [preamble, name1, body1, name2, body2, ...]
    for i in range(1, len(parts), 2):
        name = parts[i].strip()
        body = parts[i + 1] if i + 1 < len(parts) else ""
        body = body.lstrip("\n")
        if name in files:
            raise ValueError(f"file {name!r} occurs twice in the provided archive")
        files[name] = body
    return files


def WriteTxtarToTempDir(_t: Any, data: str) -> Tuple[str, Dict[str, str]]:
    files = _parse_txtar(data)
    tmp = tempfile.mkdtemp()
    _write_test_directory(tmp, files)
    return tmp, files


def SetupTestClientAndServer(handler: Any) -> Tuple[Any, Any, Any]:
    """Return ``(http_client, server, close)`` backed by httpx + Starlette.

    The Go version creates an in-process TLS server. The Python port
    uses an httpx ``WSGITransport`` or ``ASGITransport`` against
    ``handler`` so callers can issue requests without spinning up a
    real socket.
    """
    import httpx
    try:
        transport = httpx.ASGITransport(app=handler)
    except (TypeError, ValueError):
        transport = httpx.WSGITransport(app=handler)
    client = httpx.Client(transport=transport, base_url="http://test")

    class _Server:
        URL = "http://test"

    return client, _Server(), client.close


def CompareWithGolden(_t: Any, got: str, filename: str, update: bool) -> None:
    path = os.path.join("testdata", filename)
    if update:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(got)
        return
    with open(path, "r", encoding="utf-8") as fh:
        want = fh.read()
    if want != got:
        raise AssertionError(f"{filename}: mismatch\nwant:\n{want}\n\ngot:\n{got}")


__all__ = [
    "MITLicense",
    "BSD0License",
    "UnknownLicense",
    "ZipContents",
    "TestDataPath",
    "CreateTestDirectory",
    "WriteTxtarToTempDir",
    "SetupTestClientAndServer",
    "CompareWithGolden",
]
