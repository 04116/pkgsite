"""Python port of internal/middleware/secureheaders.go.

Adds Content-Security-Policy and other security-related headers to all
responses. The script-source SHA256 hashes are mirrored verbatim from
the Go source so identical CSP values are produced.
"""
from __future__ import annotations

from typing import List

from starlette.requests import Request
from starlette.responses import Response

from internal.middleware import middleware as _mw


scriptHashes: List[str] = [
    "'sha256-DVdvl49HC0iGx/YKQq/kVNATnEdzGfExbJVTHqT95l8='",
    "'sha256-CoGrkqEM1Kjjf5b1bpcnDLl8ZZLAsVX+BoAzZ5+AOmc='",
    "'sha256-QqhlxKosyquihHG/Jahbski3BB1pDss2/CDgLzKKbmE='",
    "'sha256-karKh1IrXOF1g+uoSxK+k9BuciCwYY/ytGuQVUiRzcM='",
    "'sha256-mxm3e8M0u3nPPBmLIBgGuMvGUIL5LGv+HzV3bLAIBgw='",
    "'sha256-+iS8jRq15Ez/Kzz0/G+SNc0geLNvTyf2NZC7MyJgpRE='",
    "'sha256-UiVwSVJIK9udADqG5GZe+nRUXWK9wEot2vrxL4D2pQs='",
    "'sha256-cB+y/oSfWGFf7lHk8KX+ZX2CZQz/dPamIICuPvHcB6w='",
    "'sha256-7mi5SPcD1cogj2+ju8J/+/qJG99F6Qo+3pO4xQkRf6Q='",
    "'sha256-rEbn/zvLCsDDvDrVWQuUkKGEQsjQjFvIvJK4NVIMqZ4='",
]


def SecureHeaders(enable_csp: bool) -> _mw.Middleware:
    csp_parts = [
        "object-src 'none'",
        "base-uri 'none'",
        f"script-src 'unsafe-inline' 'strict-dynamic' https: http: {' '.join(scriptHashes)}",
    ]
    csp_value = "; ".join(csp_parts)

    def wrap(h: _mw.Handler) -> _mw.Handler:
        async def inner(request: Request) -> Response:
            resp = await h(request)
            if enable_csp:
                resp.headers["Content-Security-Policy"] = csp_value
            resp.headers["X-Frame-Options"] = "deny"
            resp.headers["X-Content-Type-Options"] = "nosniff"
            return resp

        return inner

    return wrap
