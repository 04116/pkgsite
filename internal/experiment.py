"""Python port of internal/experiment.go (top-level package ``internal``).

This file lives next to ``internal/experiment/experiment.go`` (the
sub-package) but defines the top-level ``Experiment`` struct and the
master experiment registry.
"""
from __future__ import annotations

from dataclasses import dataclass


ExperimentEnableStdFrontendFetch = "enable-std-frontend-fetch"


Experiments: dict[str, str] = {
    ExperimentEnableStdFrontendFetch: "Enable frontend fetching for module std.",
}


@dataclass
class Experiment:
    """Data associated with an experimental feature for frontend or worker."""

    Name: str = ""
    Rollout: int = 0
    Description: str = ""
