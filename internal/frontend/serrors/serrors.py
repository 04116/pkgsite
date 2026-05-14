"""Python port of internal/frontend/serrors/serrors.go."""
from __future__ import annotations

import dataclasses
from http import HTTPStatus
from typing import Any, Optional

from internal.frontend.page import ErrorPage


@dataclasses.dataclass
class ServerError(Exception):
    Status: int = 0
    ResponseText: str = ""
    Epage: Optional[ErrorPage] = None
    Err: Optional[BaseException] = None

    def __post_init__(self) -> None:
        super().__init__(self.__str__())

    def __str__(self) -> str:
        try:
            text = HTTPStatus(self.Status).phrase
        except ValueError:
            text = ""
        return f"{self.Status} ({text}): {self.Err} (epage={self.Epage})"

    def Error(self) -> str:
        return self.__str__()

    def Unwrap(self) -> Optional[BaseException]:
        return self.Err


def DatasourceNotSupportedError() -> ServerError:
    return ServerError(
        Status=424,
        Epage=ErrorPage(
            TemplateName="error",
            MessageTemplate=(
                '<h3 class="Error-message">This page is not supported by this datasource.</h3>'
            ),
        ),
    )


def InvalidVersionError(fullPath: str, requestedVersion: str) -> ServerError:
    return ServerError(
        Status=400,
        Epage=ErrorPage(
            TemplateName="error",
            MessageTemplate=(
                '<h3 class="Error-message">{Version} is not a valid semantic version.</h3>'
                '<p class="Error-message">'
                'To search for packages like {Path}, '
                '<a href="/search?q={Path}">click here</a>.'
                '</p>'
            ),
            MessageData={"Path": fullPath, "Version": requestedVersion},
        ),
    )


ErrUnitNotFoundWithoutFetch = ServerError(
    Status=404,
    Epage=ErrorPage(
        TemplateName="error",
        MessageTemplate=(
            '<h3 class="Error-message">{StatusText}</h3>'
            '<p class="Error-message">Check that you entered the URL correctly or try fetching it following the '
            '<a href="/about#adding-a-package">instructions here</a>.</p>'
        ),
        MessageData={"StatusText": "Not Found"},
    ),
)


__all__ = [
    "ServerError",
    "DatasourceNotSupportedError",
    "InvalidVersionError",
    "ErrUnitNotFoundWithoutFetch",
]
