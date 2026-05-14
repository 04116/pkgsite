"""Re-export from log.py so callers can use ``from internal import log``.

This mirrors Go's package layout where `internal/log/log.go` declares
`package log` and consumers write `log.Infof(...)`.
"""
from internal.log.log import (  # noqa: F401
    Severity,
    SeverityDefault, SeverityDebug, SeverityInfo,
    SeverityWarning, SeverityError, SeverityCritical,
    Logger,
    SetLevel, GetLevel, Use,
    Info, Infof, Warning, Warningf, Error, Errorf, Debug, Debugf, Fatal, Fatalf,
)
