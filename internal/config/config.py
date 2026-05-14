"""Python port of internal/config/config.go.

Provides the Config dataclass and related constants used to instantiate
the frontend server components.
"""
from __future__ import annotations

import dataclasses
import datetime
import json
import sys
from dataclasses import dataclass, field
from typing import IO, Any, List, Optional


AppVersionFormat = "%Y%m%dt%H%M%S"

BypassQuotaAuthHeader = "X-Go-Discovery-Auth-Bypass-Quota"
BypassCacheAuthHeader = "X-Go-Discovery-Auth-Bypass-Cache"
BypassErrorReportingHeader = "X-Go-Discovery-Bypass-Error-Reporting"
AllowDebugHeader = "X-Go-Discovery-Debug"

StatementTimeout = datetime.timedelta(minutes=30)

DefaultDBMaxOpenConns = 80
DefaultDBMaxIdleConns = 6
DefaultDBConnMaxLifetime = datetime.timedelta(hours=1)
DefaultDBConnMaxIdleTime = datetime.timedelta(minutes=10)

SourceTimeout = datetime.timedelta(minutes=1)
TaskIDChangeIntervalFrontend = datetime.timedelta(minutes=30)


@dataclass
class MonitoredResource:
    Type: str = ""
    Labels: dict[str, str] = field(default_factory=dict)


@dataclass
class QuotaSettings:
    Enable: bool = False
    QPS: int = 0
    Burst: int = 0
    MaxEntries: int = 0
    RecordOnly: Optional[bool] = None
    AuthValues: List[str] = field(default_factory=list)
    HMACKey: bytes = b""


@dataclass
class Config:
    AuthValues: List[str] = field(default_factory=list)

    ProxyURL: str = ""
    IndexURL: str = ""

    Port: str = ""
    DebugPort: str = ""

    ProjectID: str = ""
    ServiceID: str = ""
    VersionID: str = ""
    ZoneID: str = ""
    InstanceID: str = ""
    LocationID: str = ""

    ServiceAccount: str = ""

    QueueURL: str = ""
    QueueAudience: str = ""

    GoogleTagManagerID: str = ""

    MonitoredResource: Optional[MonitoredResource] = None

    FallbackVersionLabel: str = ""

    DBSecret: str = ""
    DBUser: str = ""
    DBHost: str = ""
    DBPort: str = ""
    DBName: str = ""
    DBSSL: str = ""
    DBSecondaryHost: str = ""
    DBPassword: str = ""
    DBMaxOpenConns: int = 0
    DBMaxIdleConns: int = 0
    DBConnMaxLifetime: datetime.timedelta = field(default_factory=lambda: datetime.timedelta(0))
    DBConnMaxIdleTime: datetime.timedelta = field(default_factory=lambda: datetime.timedelta(0))

    RedisCacheHost: str = ""
    RedisCachePort: str = ""

    UseProfiler: bool = False

    Quota: QuotaSettings = field(default_factory=QuotaSettings)

    LogLevel: str = ""

    DynamicConfigLocation: str = ""
    DynamicExcludeLocation: str = ""

    ServeStats: bool = False
    DisableErrorReporting: bool = False

    VulnDB: str = ""

    def AppVersionLabel(self) -> str:
        if self.VersionID:
            return self.VersionID
        return self.FallbackVersionLabel

    def DBConnInfo(self) -> str:
        return self._db_conn_info(self.DBHost)

    def DBSecondaryConnInfo(self) -> str:
        if not self.DBSecondaryHost:
            return ""
        return self._db_conn_info(self.DBSecondaryHost)

    def _db_conn_info(self, host: str) -> str:
        timeout_ms = int(StatementTimeout.total_seconds() * 1000)
        timeout_option = f"-c statement_timeout={timeout_ms}"
        return (
            f"user='{self.DBUser}' password='{self.DBPassword}' "
            f"host='{host}' port={self.DBPort} dbname='{self.DBName}' "
            f"sslmode='{self.DBSSL}' options='{timeout_option}'"
        )

    def HostAddr(self, dflt: str) -> str:
        if self.Port:
            return f":{self.Port}"
        return dflt

    def DebugAddr(self, dflt: str) -> str:
        if self.DebugPort:
            return f":{self.DebugPort}"
        return dflt

    def DeploymentEnvironment(self) -> str:
        if not self.ServiceID:
            return "local"
        before, sep, _ = self.ServiceID.partition("-")
        if not sep:
            return "prod"
        if not before:
            return "unknownEnv"
        return before

    def Application(self) -> str:
        if not self.ServiceID:
            return "unknownApp"
        before, sep, after = self.ServiceID.partition("-")
        svc = after if sep else before
        if svc == "default":
            return "frontend"
        return svc

    def Dump(self, w: IO[str]) -> None:
        """Output the current config information to the given writer."""
        w.write("config: ")
        d = dataclasses.asdict(self)
        # Drop secrets / non-serializable bits to mirror Go json:"-".
        d.pop("DBPassword", None)
        if "Quota" in d:
            d["Quota"].pop("HMACKey", None)
        # Convert timedelta to seconds for serialization.
        for k, v in list(d.items()):
            if isinstance(v, datetime.timedelta):
                d[k] = v.total_seconds()
        json.dump(d, w, indent=4, default=str)
        w.write("\n")
