"""Python port of cmd/internal/cmdconfig/cmdconfig.go.

Provides Logger, Reporter, Experimenter, ExperimentGetter, and OpenDB
functions for configuring commands. The cloud-only paths
(stackdriverlogger, errorreporting client, GCS dynamic config) are not
yet implemented; the local paths are.
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable, List, Optional, Tuple

from internal import derrors as _derrors
from internal import log as _log
from internal.config import config as _config
from internal.config.serverconfig import config as _serverconfig


def Logger(ctx: Any, cfg: _config.Config, log_name: str) -> Any:
    """Configure a middleware.Logger.

    On GCP this would return a Stackdriver-backed logger. The Python port
    returns a LocalLogger that writes to stderr via internal.log.
    """
    if _serverconfig.OnGCP():
        # Cloud Logging integration is not yet ported.
        _log.Warningf(ctx, "stackdriver logging is not implemented in the Python port; using LocalLogger")
    from internal.middleware import requestlog as _requestlog
    return _requestlog.LocalLogger()


def Reporter(ctx: Any, cfg: _config.Config) -> Optional[_derrors.Reporter]:
    """Configure an Error Reporting client.

    Returns None outside of GCP or when error reporting is disabled in config,
    matching the Go behaviour.
    """
    if not _serverconfig.OnGCP() or cfg.DisableErrorReporting:
        return None
    _log.Warningf(ctx, "GCP error reporting is not implemented in the Python port")
    return None


ExperimentGetterFunc = Callable[[Any], Tuple[List[Any], Optional[BaseException]]]


def ExperimentGetter(ctx: Any, cfg: _config.Config) -> ExperimentGetterFunc:
    """Return an ExperimentGetter using the config.

    When DynamicConfigLocation is empty, returns a function that always returns
    no experiments (matching the Go fallback).
    """
    if not cfg.DynamicConfigLocation:
        _log.Warningf(ctx, "experiments are not configured")

        def empty(_ctx: Any) -> Tuple[List[Any], Optional[BaseException]]:
            return [], None

        return empty

    _log.Debugf(ctx, "using dynamic config from %s for experiments", cfg.DynamicConfigLocation)

    def get(ctx2: Any) -> Tuple[List[Any], Optional[BaseException]]:
        # The dynconfig port is a stub; reading from GCS is not yet implemented.
        from internal.config.dynconfig import dynconfig as _dynconfig
        try:
            dc = _dynconfig.Read(ctx2, cfg.DynamicConfigLocation)
            return list(getattr(dc, "Experiments", []) or []), None
        except NotImplementedError as e:
            return [], None
        except BaseException as e:
            return [], e

    return get


def Experimenter(ctx: Any, cfg: _config.Config, getter: ExperimentGetterFunc, reporter: Optional[_derrors.Reporter]) -> Any:
    """Configure a middleware.Experimenter.

    Returns a thin object exposing Experiments(); the full polling logic
    lives in internal/middleware/experiment.py.
    """
    from internal.middleware import experiment as _exp_mw
    e, err = _exp_mw.NewExperimenter(ctx, 60.0, getter, reporter)
    if err is not None:
        _log.Fatal(ctx, err)
    return e


def OpenDB(ctx: Any, cfg: _config.Config, bypass_license_check: bool) -> Any:
    """Open the postgres database specified by the config.

    Opens a connection via ``internal.database`` and wraps it in
    ``internal.postgres.DB``. Returns ``None`` when ``cfg.DBHost`` is empty,
    matching the Go behaviour for in-memory configurations.
    """
    if not getattr(cfg, "DBHost", ""):
        _log.Infof(ctx, "OpenDB: no DBHost configured; skipping database connection")
        return None
    try:
        import psycopg  # noqa: F401
    except ImportError as e:
        _log.Errorf(
            ctx,
            "OpenDB: the 'psycopg' driver is not installed in this Python "
            "interpreter (%s). Install it with: "
            "'pip install \"psycopg[binary]>=3.1\"' (or run the frontend via "
            "the project's virtualenv, e.g. './.venv/bin/python -m cmd.frontend'). "
            "Original error: %v",
            __import__("sys").executable, e,
        )
        return None
    from internal import database as _database
    from internal import postgres as _postgres
    uri = _database.DBConnURI(getattr(cfg, "DBName", ""))
    db, err = _database.Open("postgres", uri, "frontend")
    if err is not None:
        _log.Errorf(ctx, "OpenDB: %v", err)
        return None
    return (_postgres.NewBypassingLicenseCheck(db)
            if bypass_license_check else _postgres.New(db))
