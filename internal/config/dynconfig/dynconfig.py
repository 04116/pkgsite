"""Python port of internal/config/dynconfig/dynconfig.go.

Dynamic configuration loading from local files or GCS. The full GCS path
is not yet ported; local file reads work.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, List, Optional

import yaml


@dataclass
class Experiment:
    Name: str = ""
    Rollout: int = 0
    Description: str = ""


@dataclass
class DynamicConfig:
    Experiments: List[Experiment] = field(default_factory=list)


def Read(ctx: Any, location: str) -> DynamicConfig:
    """Read dynamic config from the given location.

    ``gs://`` locations are read via ``google-cloud-storage`` if it is
    installed; otherwise a clear ``ImportError`` is raised.
    """
    if location.startswith("gs://"):
        try:
            from google.cloud import storage  # type: ignore
        except ImportError as e:
            raise ImportError(
                "GCS-backed dynamic config requires google-cloud-storage",
            ) from e
        without_scheme = location[len("gs://"):]
        bucket_name, _, object_name = without_scheme.partition("/")
        client = storage.Client()
        blob = client.bucket(bucket_name).blob(object_name)
        data = yaml.safe_load(blob.download_as_bytes()) or {}
    else:
        with open(location, "rb") as fh:
            data = yaml.safe_load(fh) or {}
    experiments = [
        Experiment(
            Name=e.get("Name", ""),
            Rollout=int(e.get("Rollout", 0)),
            Description=e.get("Description", ""),
        )
        for e in (data.get("Experiments") or [])
    ]
    return DynamicConfig(Experiments=experiments)
