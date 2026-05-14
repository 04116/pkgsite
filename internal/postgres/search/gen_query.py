"""Python port of internal/postgres/search/gen_query.go.

This is a one-shot generator (the Go file is build-tag ``ignore``).
We expose ``generateFile`` and a ``main`` entry point that mirrors
the Go program's behaviour: write the ``Content`` constant to disk.
"""
from __future__ import annotations

import os
from typing import Optional

from internal.postgres.search.content import Content


filename = "query.gen.go"


def generateFile(ctx: object, filename: str) -> Optional[BaseException]:
    try:
        with open(filename, "w", encoding="utf-8") as f:
            f.write(Content)
    except OSError as e:
        return e
    return None


def main() -> None:
    err = generateFile(None, filename)
    if err is not None:
        raise SystemExit(f"generateFile: {err}")
    print(f"Wrote {filename}.")


if __name__ == "__main__":
    main()


__all__ = ["filename", "generateFile", "main"]
