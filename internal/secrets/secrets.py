"""Python port of internal/secrets/secrets.go.

Used to interact with Google Secret Manager. The Python port currently
supports only the local fallback path (reading a secret value from an
environment variable) since the production Secret Manager client is not
ported.

Mirrors:
    secrets.Get(ctx, name) -> (plaintext, err)
"""
from __future__ import annotations

import os
from typing import Any, Optional, Tuple

from internal import derrors as _derrors


def Get(ctx: Any, name: str) -> Tuple[str, Optional[BaseException]]:
    """Return the named secret as plaintext.

    The Go implementation reads via Google Secret Manager. The Python port
    looks up an environment variable of the form
    ``GO_DISCOVERY_SECRET__<NAME>`` (suffix uppercased, ``-`` replaced with
    ``_``) so local development and tests can supply secret values without
    a GCP dependency.
    """
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "")
    if not project:
        return "", _derrors.DError(
            f"secrets.Get(ctx, {name!r}): need GOOGLE_CLOUD_PROJECT environment variable"
        )

    env_key = "GO_DISCOVERY_SECRET__" + name.upper().replace("-", "_")
    val = os.environ.get(env_key)
    if val is None:
        return "", _derrors.DError(
            f"secrets.Get(ctx, {name!r}): no value for env var {env_key!r} "
            f"(GCP Secret Manager is not implemented in the Python port)"
        )
    return val, None
