"""claude-harness: A multi-stage LLM agent pipeline framework with Claude backends."""

from .executor import ClaudeAPIExecutor, ClaudeCodeExecutor, DryRunExecutor, Executor
from .pipeline import Pipeline, PipelineHooks
from .runner import create_cli_parser, resolve_cases_from_dir, run_from_cli
from .stage import Stage
from .types import CaseContext, CaseResult, CaseStatus, GateResult, PipelineResult, StageResult

__all__ = [
    "Pipeline",
    "PipelineHooks",
    "Stage",
    "Executor",
    "ClaudeAPIExecutor",
    "ClaudeCodeExecutor",
    "DryRunExecutor",
    "CaseContext",
    "CaseResult",
    "CaseStatus",
    "GateResult",
    "PipelineResult",
    "StageResult",
    "create_cli_parser",
    "resolve_cases_from_dir",
    "run_from_cli",
]
