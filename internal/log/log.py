"""Python port of internal/log/log.go.

Package log supports structured and unstructured logging with levels.
Mirrors the Go API: Info, Infof, Warning, Warningf, Error, Errorf, Debug,
Debugf, Fatal, Fatalf, SetLevel, GetLevel, Use, Logger interface, Severity.
"""
from __future__ import annotations

import enum
import logging
import sys
import threading
from typing import Any, Optional, Protocol


class Severity(enum.IntEnum):
    SeverityDefault = 0
    SeverityDebug = 1
    SeverityInfo = 2
    SeverityWarning = 3
    SeverityError = 4
    SeverityCritical = 5

    def __str__(self) -> str:
        names = {
            Severity.SeverityDefault: "Default",
            Severity.SeverityDebug: "Debug",
            Severity.SeverityInfo: "Info",
            Severity.SeverityWarning: "Warning",
            Severity.SeverityError: "Error",
            Severity.SeverityCritical: "Critical",
        }
        return names.get(self, str(int(self)))


SeverityDefault = Severity.SeverityDefault
SeverityDebug = Severity.SeverityDebug
SeverityInfo = Severity.SeverityInfo
SeverityWarning = Severity.SeverityWarning
SeverityError = Severity.SeverityError
SeverityCritical = Severity.SeverityCritical


class Logger(Protocol):
    def Log(self, ctx: Any, s: Severity, payload: Any) -> None: ...
    def Flush(self) -> None: ...


_mu = threading.Lock()
_current_level: Severity = SeverityDefault


class _StdlibLogger:
    def __init__(self) -> None:
        self._py = logging.getLogger("pkgsite")
        if not self._py.handlers:
            handler = logging.StreamHandler(sys.stderr)
            handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
            self._py.addHandler(handler)
        self._py.setLevel(logging.DEBUG)

    def Log(self, ctx: Any, s: Severity, payload: Any) -> None:
        extras: list[str] = []
        es = _experiment_string(ctx)
        if es:
            extras.append(f"experiments {es}")
        extra = f" ({', '.join(extras)})" if extras else ""
        self._py.info("%s%s: %r", s, extra, payload)

    def Flush(self) -> None:
        for h in self._py.handlers:
            h.flush()


_logger: Logger = _StdlibLogger()


def _experiment_string(ctx: Any) -> str:
    # Avoid an import cycle with internal.experiment by importing lazily.
    try:
        from internal import experiment as _exp
    except Exception:
        return ""
    try:
        return ", ".join(_exp.FromContext(ctx).Active())
    except Exception:
        return ""


def SetLevel(v: str) -> None:
    """Set the log level."""
    global _current_level
    with _mu:
        _current_level = _to_level(v)


def GetLevel() -> Severity:
    with _mu:
        return _current_level


def Use(l: Logger) -> None:
    global _logger
    with _mu:
        _logger = l


def Infof(ctx: Any, fmt: str, *args: Any) -> None:
    _logf(ctx, SeverityInfo, fmt, args)


def Warningf(ctx: Any, fmt: str, *args: Any) -> None:
    _logf(ctx, SeverityWarning, fmt, args)


def Errorf(ctx: Any, fmt: str, *args: Any) -> None:
    _logf(ctx, SeverityError, fmt, args)


def Debugf(ctx: Any, fmt: str, *args: Any) -> None:
    _logf(ctx, SeverityDebug, fmt, args)


def Fatalf(ctx: Any, fmt: str, *args: Any) -> None:
    _logf(ctx, SeverityCritical, fmt, args)
    _die()


def _logf(ctx: Any, s: Severity, fmt: str, args: tuple) -> None:
    try:
        msg = _go_sprintf(fmt, args)
    except Exception:
        msg = fmt + " " + repr(args)
    _do_log(ctx, s, msg)


def Info(ctx: Any, arg: Any) -> None:
    _do_log(ctx, SeverityInfo, arg)


def Warning(ctx: Any, arg: Any) -> None:
    _do_log(ctx, SeverityWarning, arg)


def Error(ctx: Any, arg: Any) -> None:
    _do_log(ctx, SeverityError, arg)


def Debug(ctx: Any, arg: Any) -> None:
    _do_log(ctx, SeverityDebug, arg)


def Fatal(ctx: Any, arg: Any) -> None:
    _do_log(ctx, SeverityCritical, arg)
    _die()


def _do_log(ctx: Any, s: Severity, payload: Any) -> None:
    if GetLevel() > s:
        return
    with _mu:
        l = _logger
    l.Log(ctx, s, payload)


def _die() -> None:
    with _mu:
        _logger.Flush()
    sys.exit(1)


def _to_level(v: str) -> Severity:
    v = (v or "").lower()
    if v in ("", "default"):
        return SeverityDefault
    if v == "debug":
        return SeverityDebug
    if v == "info":
        return SeverityInfo
    if v == "warning":
        return SeverityWarning
    if v == "error":
        return SeverityError
    if v == "fatal":
        return SeverityCritical
    logging.getLogger("pkgsite").error(
        "Error: %s is invalid LogLevel. Possible values are [debug, info, warning, error, fatal]",
        v,
    )
    return SeverityDefault


def _go_sprintf(fmt: str, args: tuple) -> str:
    """Translate Go-style fmt verbs (%v, %+v, %s, %d, %q, %w) to Python format."""
    out: list[str] = []
    i = 0
    arg_i = 0
    while i < len(fmt):
        c = fmt[i]
        if c != "%":
            out.append(c)
            i += 1
            continue
        i += 1
        if i >= len(fmt):
            out.append("%")
            break
        # Skip flags like '+' or '#'
        while i < len(fmt) and fmt[i] in "+-# 0":
            i += 1
        if i >= len(fmt):
            out.append("%")
            break
        verb = fmt[i]
        i += 1
        if verb == "%":
            out.append("%")
            continue
        if arg_i >= len(args):
            out.append("(MISSING)")
            continue
        a = args[arg_i]
        arg_i += 1
        if verb in ("v", "s", "w"):
            out.append(str(a))
        elif verb == "q":
            out.append(f'"{a}"')
        elif verb == "d":
            try:
                out.append(str(int(a)))
            except Exception:
                out.append(str(a))
        elif verb == "f":
            try:
                out.append(f"{float(a):f}")
            except Exception:
                out.append(str(a))
        elif verb == "x":
            try:
                out.append(f"{int(a):x}")
            except Exception:
                out.append(str(a))
        elif verb == "t":
            out.append(str(bool(a)).lower())
        else:
            out.append(str(a))
    return "".join(out)
