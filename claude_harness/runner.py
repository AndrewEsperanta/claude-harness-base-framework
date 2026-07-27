"""CLI runner — standard argument parsing and entry point for pipelines."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any

from .executor import ClaudeAPIExecutor, ClaudeCodeExecutor, DryRunExecutor
from .pipeline import Pipeline
from .types import CaseStatus


def create_cli_parser(description: str = "Run a multi-stage Claude agent pipeline") -> argparse.ArgumentParser:
    """Create a standard CLI argument parser for pipeline execution.

    Returns a parser with common flags. Callers can add custom arguments before parsing.
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--cases", nargs="+", type=str,
        help="Specific case IDs to run (e.g. --cases 001 002 010)",
    )
    parser.add_argument(
        "--concurrency", type=int,
        help="Override concurrency limit (number of parallel cases)",
    )
    parser.add_argument(
        "--input-dir", type=str,
        help="Input directory containing case data files",
    )
    parser.add_argument(
        "--output-dir", type=str,
        help="Output directory for pipeline results",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Render prompts and log actions without executing",
    )
    parser.add_argument(
        "--executor-type", type=str, choices=["claude-code", "claude-api", "dry-run"],
        help="Override executor type",
    )
    parser.add_argument(
        "--model", type=str,
        help="Model to use (e.g. 'sonnet', 'opus', 'claude-sonnet-4-20250514')",
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="Enable verbose output",
    )
    parser.add_argument(
        "--config", type=str,
        help="Path to pipeline YAML config file",
    )
    return parser


def resolve_cases_from_dir(input_dir: Path, pattern: str = "case_*.txt") -> list[dict[str, Any]]:
    """Discover cases from input directory by scanning for matching files.

    Each file becomes a case with:
      - id: extracted from filename (e.g. case_001.txt -> "001")
      - content: file contents as string

    Args:
        input_dir: Directory to scan.
        pattern: Glob pattern for case files.

    Returns:
        List of case dicts suitable for Pipeline.run().
    """
    cases = []
    for path in sorted(input_dir.glob(pattern)):
        stem = path.stem  # e.g. "case_001"
        case_id = stem.replace("case_", "")
        content = path.read_text(encoding="utf-8")
        cases.append({"id": case_id, "content": content})
    return cases


def _apply_executor_override(pipeline: Pipeline, executor_type: str, model: str | None) -> None:
    """Override the pipeline's executor based on CLI flags."""
    if executor_type == "dry-run":
        pipeline.executor = DryRunExecutor(log_dir=pipeline.output_dir / "_dry_run_logs")
    elif executor_type == "claude-code":
        pipeline.executor = ClaudeCodeExecutor(model=model)
    elif executor_type == "claude-api":
        pipeline.executor = ClaudeAPIExecutor(model=model or "claude-sonnet-4-20250514")


def run_from_cli(
    pipeline: Pipeline,
    cases: list[dict[str, Any]] | None = None,
    parser: argparse.ArgumentParser | None = None,
) -> None:
    """Parse CLI args, apply overrides to pipeline, and run.

    This is the standard entry point for pipeline scripts.

    Args:
        pipeline: Pre-configured Pipeline instance.
        cases: Pre-built case list. If None, cases are discovered from --input-dir or --cases.
        parser: Custom parser. If None, uses create_cli_parser().
    """
    if parser is None:
        parser = create_cli_parser()
    args = parser.parse_args()

    # Apply overrides
    if args.concurrency:
        pipeline.concurrency = args.concurrency

    if args.output_dir:
        pipeline.output_dir = Path(args.output_dir)

    if args.dry_run:
        pipeline.executor = DryRunExecutor(log_dir=pipeline.output_dir / "_dry_run_logs")
    elif args.executor_type:
        _apply_executor_override(pipeline, args.executor_type, args.model)
    elif args.model:
        # Apply model to existing executor if possible
        if hasattr(pipeline.executor, "model"):
            pipeline.executor.model = args.model  # type: ignore[attr-defined]

    # Resolve cases
    if cases is None:
        if args.cases:
            cases = [{"id": c} for c in args.cases]
        elif args.input_dir:
            input_path = Path(args.input_dir)
            cases = resolve_cases_from_dir(input_path)
        else:
            print("Error: provide --cases, --input-dir, or pass cases programmatically.", file=sys.stderr)
            sys.exit(1)

    if not cases:
        print("No cases found to process.", file=sys.stderr)
        sys.exit(1)

    # Filter if --cases specified alongside programmatic cases
    if args.cases and any("content" in c for c in cases):
        filter_ids = set(args.cases)
        cases = [c for c in cases if c["id"] in filter_ids]

    # Run
    result = asyncio.run(pipeline.run(cases))

    # Exit code
    if result.failed > 0 or result.errors > 0:
        sys.exit(1)


def main() -> None:
    """Module entry point: python -m claude_harness run pipeline.yaml"""
    parser = argparse.ArgumentParser(description="Claude Harness — multi-stage agent pipeline framework")
    subparsers = parser.add_subparsers(dest="command")

    # 'run' subcommand
    run_parser = subparsers.add_parser("run", help="Run a pipeline from a YAML config")
    run_parser.add_argument("config", type=str, help="Path to pipeline.yaml")
    run_parser.add_argument("--cases", nargs="+", type=str, help="Specific case IDs")
    run_parser.add_argument("--concurrency", type=int, help="Override concurrency")
    run_parser.add_argument("--input-dir", type=str, help="Input directory for case discovery")
    run_parser.add_argument("--output-dir", type=str, help="Override output directory")
    run_parser.add_argument("--dry-run", action="store_true", help="Dry run mode")
    run_parser.add_argument(
        "--executor-type", type=str, choices=["claude-code", "claude-api", "dry-run"],
        help="Override executor type",
    )
    run_parser.add_argument("--model", type=str, help="Model override")
    run_parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")

    args = parser.parse_args()

    if args.command != "run":
        parser.print_help()
        sys.exit(1)

    config_path = Path(args.config)
    if not config_path.exists():
        print(f"Error: config file not found: {config_path}", file=sys.stderr)
        sys.exit(1)

    # Build pipeline from YAML
    overrides: dict[str, Any] = {}
    if args.concurrency:
        overrides["concurrency"] = args.concurrency
    if args.output_dir:
        overrides["output_dir"] = Path(args.output_dir)

    pipeline = Pipeline.from_yaml(config_path, **overrides)

    if args.dry_run:
        pipeline.executor = DryRunExecutor(log_dir=pipeline.output_dir / "_dry_run_logs")
    elif args.executor_type:
        _apply_executor_override(pipeline, args.executor_type, args.model)
    elif args.model:
        if hasattr(pipeline.executor, "model"):
            pipeline.executor.model = args.model  # type: ignore[attr-defined]

    # Resolve cases
    cases: list[dict[str, Any]]
    if args.cases:
        cases = [{"id": c} for c in args.cases]
    elif args.input_dir:
        cases = resolve_cases_from_dir(Path(args.input_dir))
    else:
        print("Error: provide --cases or --input-dir", file=sys.stderr)
        sys.exit(1)

    result = asyncio.run(pipeline.run(cases))

    if result.failed > 0 or result.errors > 0:
        sys.exit(1)
