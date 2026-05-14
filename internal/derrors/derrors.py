"""Python port of internal/derrors/derrors.go.

Defines internal error sentinels and helpers for translating between
errors and HTTP status codes.
"""
from __future__ import annotations

import http
import traceback
from typing import Any, Callable, Optional


class DError(Exception):
    """Base exception type used for errors from the derrors package."""

    def __init__(self, message: str, wraps: Optional[BaseException] = None) -> None:
        super().__init__(message)
        self.__cause__ = wraps

    def Unwrap(self) -> Optional[BaseException]:
        return self.__cause__


def _new(name: str) -> DError:
    return DError(name)


Unsupported = _new("unsupported operation")
HasIncompletePackages = _new("has incomplete packages")
NotFound = _new("not found")
NotFetched = _new("not fetched by proxy")
InvalidArgument = _new("invalid argument")
BadModule = _new("bad module")
Excluded = _new("excluded")
AlternativeModule = _new("alternative module")
ModuleTooLarge = _new("module too large")
SheddingLoad = _new("shedding load")
Cleaned = _new("cleaned")
Unknown = _new("unknown")
ProxyTimedOut = _new("proxy timed out")
ProxyError = _new("proxy error")
VulnDBError = _new("vulndb error")
PackageBuildContextNotSupported = _new("package build context not supported")
PackageMaxImportsLimitExceeded = _new("package max imports limit exceeded")
PackageMaxFileSizeLimitExceeded = _new("package max file size limit exceeded")
PackageDocumentationHTMLTooLarge = _new("package documentation HTML is too large")
PackageBadImportPath = _new("package bad import path")
PackageInvalidContents = _new("package invalid contents")
DBModuleInsertInvalid = _new("db module insert invalid")
ReprocessStatusOK = _new("reprocess status ok")
ReprocessHasIncompletePackages = _new("reprocess has incomplete packages")
ReprocessBadModule = _new("reprocess bad module")
ReprocessAlternative = _new("reprocess alternative module")
ReprocessDBModuleInsertInvalid = _new("reprocess db module insert invalid")


_codes: list[tuple[DError, int]] = [
    (NotFound, http.HTTPStatus.NOT_FOUND.value),
    (InvalidArgument, http.HTTPStatus.BAD_REQUEST.value),
    (Excluded, http.HTTPStatus.FORBIDDEN.value),
    (SheddingLoad, http.HTTPStatus.SERVICE_UNAVAILABLE.value),
    (HasIncompletePackages, 290),
    (DBModuleInsertInvalid, 480),
    (NotFetched, 481),
    (BadModule, 490),
    (AlternativeModule, 491),
    (ModuleTooLarge, 492),
    (Cleaned, 493),
    (ProxyTimedOut, 550),
    (ProxyError, 551),
    (VulnDBError, 552),
    (ReprocessStatusOK, 520),
    (ReprocessHasIncompletePackages, 521),
    (ReprocessBadModule, 540),
    (ReprocessAlternative, 541),
    (ReprocessDBModuleInsertInvalid, 542),
    (PackageBuildContextNotSupported, 600),
    (PackageMaxImportsLimitExceeded, 601),
    (PackageMaxFileSizeLimitExceeded, 602),
    (PackageDocumentationHTMLTooLarge, 603),
    (PackageInvalidContents, 604),
    (PackageBadImportPath, 605),
]


def _is(err: BaseException, target: BaseException) -> bool:
    """Mirror errors.Is: walks the cause chain looking for target."""
    cur: Optional[BaseException] = err
    while cur is not None:
        if cur is target:
            return True
        cur = cur.__cause__
    # Compare on identity or equality of message for sentinels.
    return False


def FromStatus(code: int, fmt: str, *args: Any) -> Optional[BaseException]:
    """Generate an error for the given HTTP status code, or None for 200 OK."""
    if code == http.HTTPStatus.OK.value:
        return None
    inner: BaseException = Unknown
    for e, c in _codes:
        if c == code:
            inner = e
            break
    if not fmt:
        return inner
    msg = fmt % args if args else fmt
    return DError(f"{msg}: {inner}", wraps=inner)


def ToStatus(err: Optional[BaseException]) -> int:
    if err is None:
        return http.HTTPStatus.OK.value
    for e, c in _codes:
        if _is(err, e):
            return c
    return http.HTTPStatus.INTERNAL_SERVER_ERROR.value


def ToReprocessStatus(status: int) -> int:
    if status == http.HTTPStatus.OK.value:
        return ToStatus(ReprocessStatusOK)
    if status == ToStatus(HasIncompletePackages):
        return ToStatus(ReprocessHasIncompletePackages)
    if status == ToStatus(BadModule):
        return ToStatus(ReprocessBadModule)
    if status == ToStatus(AlternativeModule):
        return ToStatus(ReprocessAlternative)
    if status == ToStatus(DBModuleInsertInvalid):
        return ToStatus(ReprocessDBModuleInsertInvalid)
    return status


class _ErrPtr:
    """Mirror of Go's *error: a mutable holder so Add/Wrap can rewrite the value."""

    def __init__(self, err: Optional[BaseException] = None) -> None:
        self.err: Optional[BaseException] = err


def Add(errp: _ErrPtr, fmt: str, *args: Any) -> None:
    """Add context to the error in errp; no-op if errp.err is None."""
    if errp.err is not None:
        msg = fmt % args if args else fmt
        errp.err = DError(f"{msg}: {errp.err}")


def Wrap(errp: _ErrPtr, fmt: str, *args: Any) -> None:
    """Wrap with context, allowing the result to be unwrapped."""
    if errp.err is not None:
        msg = fmt % args if args else fmt
        errp.err = DError(f"{msg}: {errp.err}", wraps=errp.err)


class StackError(DError):
    """Wraps an error and adds a stack trace."""

    def __init__(self, err: BaseException) -> None:
        super().__init__(str(err), wraps=err)
        self.Stack: bytes = ("".join(traceback.format_stack())[:16 * 1024]).encode()


def NewStackError(err: BaseException) -> StackError:
    return StackError(err)


def WrapStack(errp: _ErrPtr, fmt: str, *args: Any) -> None:
    if errp.err is not None:
        if not isinstance(errp.err, StackError):
            errp.err = NewStackError(errp.err)
        Wrap(errp, fmt, *args)


_reporter: Optional["Reporter"] = None


class Reporter:
    """Interface used for reporting errors."""

    def Report(self, err: BaseException, req: Any, stack: Optional[bytes]) -> None:
        raise NotImplementedError


def SetReporter(r: Optional[Reporter]) -> None:
    global _reporter
    _reporter = r


def Report(err: BaseException) -> None:
    if _reporter is not None:
        _reporter.Report(err, None, None)


def WrapAndReport(errp: _ErrPtr, fmt: str, *args: Any) -> None:
    Wrap(errp, fmt, *args)
    if errp.err is not None:
        Report(errp.err)
