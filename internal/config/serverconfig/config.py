"""Python port of internal/config/serverconfig/config.go.

Resolves shared configuration for Go Discovery services from environment
variables. Cloud-only paths (GCS overrides, GCE metadata) are stubbed
because they're not exercised in local/integration runs.
"""
from __future__ import annotations

import datetime
import os
import random
import sys
import time
from typing import Any, Optional

from internal import derrors
from internal import log
from internal.config import config as _config


def GetEnv(key: str, fallback: str) -> str:
    v = os.environ.get(key)
    return v if v is not None else fallback


def GetEnvInt(ctx: Any, key: str, fallback: int) -> int:
    s = os.environ.get(key)
    if s is None:
        return fallback
    try:
        return int(s)
    except ValueError as e:
        log.Fatalf(ctx, "bad value %q for %s: %v", s, key, e)
        return fallback


def GetEnvDuration(ctx: Any, key: str, fallback: datetime.timedelta) -> datetime.timedelta:
    s = os.environ.get(key)
    if s is None:
        return fallback
    try:
        # Accept Go-style "10s", "1h30m", or seconds as float.
        return _parse_go_duration(s)
    except Exception as e:
        log.Fatalf(ctx, "bad value %q for %s: %v", s, key, e)
        return fallback


def _parse_go_duration(s: str) -> datetime.timedelta:
    units = {"ns": 1e-9, "us": 1e-6, "µs": 1e-6, "ms": 1e-3, "s": 1, "m": 60, "h": 3600}
    total = 0.0
    i = 0
    n = len(s)
    if not s:
        raise ValueError("empty duration")
    if s == "0":
        return datetime.timedelta(0)
    sign = 1
    if s[0] == "-":
        sign = -1
        i = 1
    elif s[0] == "+":
        i = 1
    if i == n:
        raise ValueError(f"invalid duration {s!r}")
    while i < n:
        # Parse number.
        j = i
        while j < n and (s[j].isdigit() or s[j] == "."):
            j += 1
        if j == i:
            raise ValueError(f"invalid duration {s!r}")
        num = float(s[i:j])
        i = j
        # Parse unit (1 or 2 chars).
        if i < n and s[i:i + 2] in units:
            unit = s[i:i + 2]
            i += 2
        elif i < n and s[i] in units:
            unit = s[i]
            i += 1
        else:
            raise ValueError(f"missing unit in duration {s!r}")
        total += num * units[unit]
    return datetime.timedelta(seconds=sign * total)


def ValidateAppVersion(app_version: str) -> Optional[BaseException]:
    if app_version.startswith("gcr.io/"):
        return None
    try:
        time.strptime(app_version, _config.AppVersionFormat)
        return None
    except ValueError:
        pass
    alt = "%Y-%m-%dt%H-%M"
    candidate = app_version[: len("2006-01-02t15-04")] if len(app_version) > len("2006-01-02t15-04") else app_version
    try:
        time.strptime(candidate, alt)
        return None
    except ValueError as e:
        return derrors.DError(
            f"app version {app_version!r} does not match time formats {_config.AppVersionFormat!r} or {alt!r}: {e}"
        )


def OnAppEngine() -> bool:
    return os.environ.get("GAE_ENV") == "standard"


def OnGKE() -> bool:
    return os.environ.get("GO_DISCOVERY_ON_GKE") == "true"


def OnCloudRun() -> bool:
    for ev in ("K_SERVICE", "K_REVISION", "K_CONFIGURATION"):
        if not os.environ.get(ev):
            return False
    return True


def OnGCP() -> bool:
    return OnAppEngine() or OnGKE() or OnCloudRun()


def _parse_comma_list(s: str) -> list[str]:
    return [p.strip() for p in (s or "").split(",") if p.strip()]


def _choose_n(config_var: str, n: int) -> list[str]:
    fields = config_var.split() if config_var else []
    rng = random.Random(time.time_ns())
    rng.shuffle(fields)
    if len(fields) <= n:
        return fields + [""] * (n - len(fields))
    return fields[:n]


def Init(ctx: Any) -> tuple[Optional[_config.Config], Optional[BaseException]]:
    """Resolve configuration values from the environment."""
    try:
        dbs = _choose_n(GetEnv("GO_DISCOVERY_DATABASE_HOST", "localhost"), 2)
        primary_db, secondary_db = dbs[0], dbs[1]

        record_only = os.environ.get("GO_DISCOVERY_QUOTA_RECORD_ONLY") != "false"

        cfg = _config.Config(
            AuthValues=_parse_comma_list(os.environ.get("GO_DISCOVERY_AUTH_VALUES", "")),
            IndexURL=GetEnv("GO_MODULE_INDEX_URL", "https://index.golang.org/index"),
            ProxyURL=GetEnv("GO_MODULE_PROXY_URL", "https://proxy.golang.org"),
            Port=os.environ.get("PORT", ""),
            DebugPort=os.environ.get("DEBUG_PORT", ""),
            ProjectID=os.environ.get("GOOGLE_CLOUD_PROJECT", ""),
            ServiceID=GetEnv("GAE_SERVICE", os.environ.get("GO_DISCOVERY_SERVICE", "")),
            VersionID=GetEnv("GAE_VERSION", GetEnv("K_REVISION", os.environ.get("DOCKER_IMAGE", ""))),
            InstanceID=GetEnv("GAE_INSTANCE", os.environ.get("GO_DISCOVERY_INSTANCE", "")),
            GoogleTagManagerID=os.environ.get("GO_DISCOVERY_GOOGLE_TAG_MANAGER_ID", ""),
            QueueURL=os.environ.get("GO_DISCOVERY_QUEUE_URL", ""),
            QueueAudience=os.environ.get("GO_DISCOVERY_QUEUE_AUDIENCE", ""),
            LocationID=GetEnv("GO_DISCOVERY_GAE_LOCATION_ID", "us-central1"),
            FallbackVersionLabel=time.strftime(_config.AppVersionFormat),
            DBHost=primary_db,
            DBUser=GetEnv("GO_DISCOVERY_DATABASE_USER", "postgres"),
            DBPassword=os.environ.get("GO_DISCOVERY_DATABASE_PASSWORD", ""),
            DBSecondaryHost=secondary_db,
            DBPort=GetEnv("GO_DISCOVERY_DATABASE_PORT", "5432"),
            DBName=GetEnv("GO_DISCOVERY_DATABASE_NAME", "discovery-db"),
            DBSecret=os.environ.get("GO_DISCOVERY_DATABASE_SECRET", ""),
            DBSSL=GetEnv("GO_DISCOVERY_DATABASE_SSL", "disable"),
            DBMaxOpenConns=GetEnvInt(ctx, "GO_DISCOVERY_DATABASE_MAX_OPEN_CONNS", _config.DefaultDBMaxOpenConns),
            DBMaxIdleConns=GetEnvInt(ctx, "GO_DISCOVERY_DATABASE_MAX_IDLE_CONNS", _config.DefaultDBMaxIdleConns),
            DBConnMaxLifetime=GetEnvDuration(ctx, "GO_DISCOVERY_DATABASE_CONN_MAX_LIFETIME", _config.DefaultDBConnMaxLifetime),
            DBConnMaxIdleTime=GetEnvDuration(ctx, "GO_DISCOVERY_DATABASE_CONN_MAX_IDLE_TIME", _config.DefaultDBConnMaxIdleTime),
            RedisCacheHost=os.environ.get("GO_DISCOVERY_REDIS_HOST", ""),
            RedisCachePort=GetEnv("GO_DISCOVERY_REDIS_PORT", "6379"),
            Quota=_config.QuotaSettings(
                Enable=os.environ.get("GO_DISCOVERY_ENABLE_QUOTA") == "true",
                QPS=GetEnvInt(ctx, "GO_DISCOVERY_QUOTA_QPS", 10),
                Burst=20,
                MaxEntries=1000,
                RecordOnly=record_only,
                AuthValues=_parse_comma_list(os.environ.get("GO_DISCOVERY_AUTH_VALUES", "")),
            ),
            UseProfiler=os.environ.get("GO_DISCOVERY_USE_PROFILER") == "true",
            LogLevel=os.environ.get("GO_DISCOVERY_LOG_LEVEL", ""),
            ServeStats=os.environ.get("GO_DISCOVERY_SERVE_STATS") == "true",
            DisableErrorReporting=os.environ.get("GO_DISCOVERY_DISABLE_ERROR_REPORTING") == "true",
            VulnDB=GetEnv("GO_DISCOVERY_VULN_DB", "https://storage.googleapis.com/go-vulndb"),
        )
        log.SetLevel(cfg.LogLevel)

        bucket = os.environ.get("GO_DISCOVERY_CONFIG_BUCKET", "")
        config_dynamic = os.environ.get("GO_DISCOVERY_CONFIG_DYNAMIC", "")
        exclude = os.environ.get("GO_DISCOVERY_EXCLUDED_FILENAME", "")
        if bucket:
            if not config_dynamic:
                return None, derrors.DError(
                    "GO_DISCOVERY_CONFIG_DYNAMIC must be set if GO_DISCOVERY_CONFIG_BUCKET is"
                )
            cfg.DynamicConfigLocation = f"gs://{bucket}/{config_dynamic}"
            if exclude:
                cfg.DynamicExcludeLocation = f"gs://{bucket}/{exclude}"
        else:
            cfg.DynamicConfigLocation = config_dynamic
            cfg.DynamicExcludeLocation = exclude

        # Cloud paths (OnGCP) are intentionally not implemented in the Python port.
        cfg.MonitoredResource = _config.MonitoredResource(
            Type="global",
            Labels={"project_id": cfg.ProjectID},
        )
        if not cfg.DBHost:
            raise RuntimeError("DBHost is empty; impossible")
        if cfg.Quota.Enable:
            log.Debugf(ctx, "quota enforcement enabled: qps=%d burst=%d maxentry=%d",
                       cfg.Quota.QPS, cfg.Quota.Burst, cfg.Quota.MaxEntries)
        else:
            log.Debugf(ctx, "quota enforcement disabled")
        return cfg, None
    except BaseException as e:
        return None, derrors.DError(f"config.Init(ctx): {e}", wraps=e)
