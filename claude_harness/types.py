"""Shared type definitions for the claude-harness framework."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class CaseStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"


@dataclass
class StageResult:
    stage_name: str
    success: bool
    returncode: int | None = None
    artifacts_produced: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class CaseResult:
    case_id: str
    status: CaseStatus
    stage_results: list[StageResult] = field(default_factory=list)
    session_id: str | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "case": self.case_id,
            "status": self.status.value,
            "session_id": self.session_id,
            "stages": [
                {
                    "name": sr.stage_name,
                    "success": sr.success,
                    "returncode": sr.returncode,
                    "artifacts": sr.artifacts_produced,
                    "error": sr.error,
                }
                for sr in self.stage_results
            ],
            "error": self.error,
        }


@dataclass
class PipelineResult:
    results: list[CaseResult]
    timestamp: str = field(default_factory=lambda: dt.datetime.now().isoformat())

    @property
    def complete(self) -> int:
        return sum(1 for r in self.results if r.status == CaseStatus.COMPLETE)

    @property
    def partial(self) -> int:
        return sum(1 for r in self.results if r.status == CaseStatus.PARTIAL)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if r.status == CaseStatus.FAILED)

    @property
    def skipped(self) -> int:
        return sum(1 for r in self.results if r.status == CaseStatus.SKIPPED)

    @property
    def errors(self) -> int:
        return sum(1 for r in self.results if r.status == CaseStatus.ERROR)

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "total_cases": len(self.results),
            "summary": {
                "complete": self.complete,
                "partial": self.partial,
                "failed": self.failed,
                "skipped": self.skipped,
                "errors": self.errors,
            },
            "results": [r.to_dict() for r in self.results],
        }


@dataclass
class CaseContext:
    """Runtime context available during template rendering for a specific case."""

    case_id: str
    case_dir: Path
    artifact_dir: Path
    input_data: dict[str, str] = field(default_factory=dict)
    pipeline_vars: dict[str, str] = field(default_factory=dict)


@dataclass
class GateResult:
    passed: bool
    missing: list[str] = field(default_factory=list)
    validation_errors: list[str] = field(default_factory=list)
