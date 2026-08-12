"""Pipeline orchestrator — ties stages, executor, gates, and checkpoints together."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml

from .checkpoint import determine_resume_point, load_session_id, save_session_id
from .executor import ClaudeAPIExecutor, ClaudeCodeExecutor, DryRunExecutor, Executor
from .gate import run_gate
from .stage import Stage
from .template import load_template, render_stage_prompts_separate
from .types import CaseContext, CaseResult, CaseStatus, PipelineResult, StageResult


@dataclass
class PipelineHooks:
    """Optional lifecycle callbacks for observability and custom logic."""

    on_case_start: Callable[[str], None] | None = None
    on_case_complete: Callable[[CaseResult], None] | None = None
    on_stage_start: Callable[[str, str], None] | None = None  # (case_id, stage_name)
    on_stage_complete: Callable[[str, StageResult], None] | None = None
    on_gate_fail: Callable[[str, str, list[str]], None] | None = None  # (case_id, stage_name, issues)


@dataclass
class Pipeline:
    """Multi-stage agent pipeline orchestrator.

    Runs a sequence of stages for each case, with concurrency control,
    artifact gating, and checkpoint/resume support.
    """

    stages: list[Stage]
    executor: Executor
    output_dir: Path
    concurrency: int = 3
    hooks: PipelineHooks = field(default_factory=PipelineHooks)
    base_dir: Path | None = None
    pipeline_vars: dict[str, str] = field(default_factory=dict)

    async def run(self, cases: list[dict[str, Any]]) -> PipelineResult:
        """Run the pipeline across all cases.

        Args:
            cases: List of case definitions. Each must have an "id" key.
                Additional keys are passed as input_data for template rendering.

        Returns:
            PipelineResult with per-case outcomes and summary.
        """
        self.output_dir.mkdir(parents=True, exist_ok=True)
        semaphore = asyncio.Semaphore(self.concurrency)

        stage_names = " → ".join(s.name for s in self.stages)
        print(f"=== Pipeline Starting ===")
        print(f"Cases: {len(cases)} | Concurrency: {self.concurrency}")
        print(f"Stages: {stage_names}")
        print(f"Output: {self.output_dir}")
        print(f"{'=' * 40}\n")

        tasks = [self._run_case(case, semaphore) for case in cases]
        results = await asyncio.gather(*tasks)

        pipeline_result = PipelineResult(results=list(results))

        # Write global summary
        summary_path = self.output_dir / "pipeline_summary.json"
        summary_path.write_text(
            json.dumps(pipeline_result.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        print(f"\n=== Pipeline Complete ===")
        print(
            f"Complete: {pipeline_result.complete} | "
            f"Partial: {pipeline_result.partial} | "
            f"Failed: {pipeline_result.failed} | "
            f"Skipped: {pipeline_result.skipped} | "
            f"Errors: {pipeline_result.errors}"
        )
        print(f"{'=' * 40}")

        return pipeline_result

    async def _run_case(
        self, case: dict[str, Any], semaphore: asyncio.Semaphore
    ) -> CaseResult:
        """Run all stages for a single case."""
        case_id = str(case["id"])
        input_data = {k: str(v) for k, v in case.items() if k != "id"}

        case_dir = self.output_dir / f"case_{case_id}"
        artifact_dir = case_dir / "artifacts"

        # Check if already fully complete (last stage's artifacts all present)
        if self.stages and self.stages[-1].expected_artifacts:
            all_final = all(
                (artifact_dir / a).exists()
                for a in self.stages[-1].expected_artifacts
            )
            if all_final:
                print(f"[{case_id}] Already complete, skipping.")
                return CaseResult(case_id=case_id, status=CaseStatus.SKIPPED)

        async with semaphore:
            if self.hooks.on_case_start:
                self.hooks.on_case_start(case_id)

            print(f"[{case_id}] Starting...")
            artifact_dir.mkdir(parents=True, exist_ok=True)

            # Write run metadata
            metadata = {
                "case": case_id,
                "timestamp": dt.datetime.now().isoformat(),
                "input_data": input_data,
                "stages": [s.name for s in self.stages],
            }
            (case_dir / "run_metadata.json").write_text(
                json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
            )

            # Determine resume point
            session_id = load_session_id(case_dir)
            last_completed = determine_resume_point(self.stages, artifact_dir)

            if last_completed:
                print(f"[{case_id}] Resuming after '{last_completed}'")

            # Build case context
            context = CaseContext(
                case_id=case_id,
                case_dir=case_dir,
                artifact_dir=artifact_dir,
                input_data=input_data,
                pipeline_vars=dict(self.pipeline_vars),
            )

            stage_results: list[StageResult] = []
            should_run = last_completed is None

            try:
                for i, stage in enumerate(self.stages):
                    is_first_stage = i == 0 and last_completed is None

                    # Skip stages until we pass the last completed one
                    if not should_run:
                        if stage.name == last_completed:
                            should_run = True
                        continue

                    if self.hooks.on_stage_start:
                        self.hooks.on_stage_start(case_id, stage.name)

                    print(f"[{case_id}] Stage '{stage.name}': running...")

                    # Render the prompts (system + turn separately)
                    system_prompt, user_prompt = self._render_prompt(stage, context)

                    # Save prompts for debugging/audit
                    if system_prompt:
                        (case_dir / f"{stage.name}_system_prompt.md").write_text(
                            system_prompt, encoding="utf-8"
                        )
                    (case_dir / f"{stage.name}_user_prompt.md").write_text(
                        user_prompt, encoding="utf-8"
                    )

                    # Execute
                    if is_first_stage or session_id is None or stage.new_session:
                        returncode, new_session_id = await self.executor.start_session(
                            system_prompt, user_prompt, case_dir, stage.name
                        )
                        if new_session_id:
                            session_id = new_session_id
                            save_session_id(case_dir, session_id, key=stage.name)
                    else:
                        if not session_id:
                            error = f"No session_id available for resume at '{stage.name}'"
                            print(f"[{case_id}] {error}")
                            stage_results.append(
                                StageResult(stage_name=stage.name, success=False, error=error)
                            )
                            result = CaseResult(
                                case_id=case_id,
                                status=CaseStatus.PARTIAL if stage_results else CaseStatus.FAILED,
                                stage_results=stage_results,
                                session_id=session_id,
                                error=error,
                            )
                            if self.hooks.on_case_complete:
                                self.hooks.on_case_complete(result)
                            return result

                        returncode = await self.executor.resume_session(
                            session_id, user_prompt, case_dir, stage.name
                        )

                    # Gate check
                    if stage.expected_artifacts:
                        gate_result = run_gate(
                            artifact_dir,
                            stage.expected_artifacts,
                            validator=stage.validator,
                            json_schemas=stage.json_schemas,
                        )

                        if not gate_result.passed:
                            issues = gate_result.missing + gate_result.validation_errors
                            print(f"[{case_id}] Stage '{stage.name}' FAILED gate: {issues}")

                            if self.hooks.on_gate_fail:
                                self.hooks.on_gate_fail(case_id, stage.name, issues)

                            stage_results.append(
                                StageResult(
                                    stage_name=stage.name,
                                    success=False,
                                    returncode=returncode,
                                    error=f"Gate failed: {issues}",
                                )
                            )

                            status = CaseStatus.PARTIAL if any(sr.success for sr in stage_results) else CaseStatus.FAILED
                            result = CaseResult(
                                case_id=case_id,
                                status=status,
                                stage_results=stage_results,
                                session_id=session_id,
                            )
                            if self.hooks.on_case_complete:
                                self.hooks.on_case_complete(result)
                            return result

                    # Stage passed
                    produced = [
                        a for a in stage.expected_artifacts
                        if (artifact_dir / a).exists()
                    ]
                    sr = StageResult(
                        stage_name=stage.name,
                        success=True,
                        returncode=returncode,
                        artifacts_produced=produced,
                    )
                    stage_results.append(sr)

                    if self.hooks.on_stage_complete:
                        self.hooks.on_stage_complete(case_id, sr)

                    print(f"[{case_id}] Stage '{stage.name}': done")

                # All stages passed
                self._write_case_summary(case_dir, case_id, stage_results)
                print(f"[{case_id}] Complete!")

                result = CaseResult(
                    case_id=case_id,
                    status=CaseStatus.COMPLETE,
                    stage_results=stage_results,
                    session_id=session_id,
                )
                if self.hooks.on_case_complete:
                    self.hooks.on_case_complete(result)
                return result

            except Exception as e:
                print(f"[{case_id}] ERROR: {e}")
                result = CaseResult(
                    case_id=case_id,
                    status=CaseStatus.ERROR,
                    stage_results=stage_results,
                    session_id=session_id,
                    error=str(e),
                )
                if self.hooks.on_case_complete:
                    self.hooks.on_case_complete(result)
                return result

    def _render_prompt(self, stage: Stage, context: CaseContext) -> tuple[str | None, str]:
        """Render system and turn prompts separately for a stage."""
        values: dict[str, str] = {}
        values.update(self.pipeline_vars)
        values["CASE_ID"] = context.case_id
        values["CASE_DIR"] = str(context.case_dir)
        values["ARTIFACT_DIR"] = str(context.artifact_dir)
        values.update(context.input_data)
        values.update(stage.resolve_template_vars(context))

        turn_text = stage.resolve_turn_template(self.base_dir)
        system_text = stage.resolve_system_template(self.base_dir)

        return render_stage_prompts_separate(
            turn_template=turn_text,
            system_template=system_text,
            values=values,
            system_key=stage.get_system_key(),
        )

    def _write_case_summary(
        self, case_dir: Path, case_id: str, stage_results: list[StageResult]
    ) -> None:
        """Write a per-case summary JSON file."""
        summary = {
            "case": case_id,
            "status": "complete",
            "stages": {
                sr.stage_name: {
                    "success": sr.success,
                    "artifacts": sr.artifacts_produced,
                }
                for sr in stage_results
            },
        }
        (case_dir / "run_summary.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    @classmethod
    def from_yaml(cls, path: Path, **overrides: Any) -> "Pipeline":
        """Load a pipeline definition from a YAML config file.

        Args:
            path: Path to the YAML file.
            **overrides: Override any pipeline-level setting (concurrency, output_dir, etc.)

        Returns:
            A configured Pipeline instance.
        """
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        pipeline_config = config.get("pipeline", config)
        base_dir = path.parent

        # Resolve executor
        executor_config = pipeline_config.get("executor", {})
        executor = cls._build_executor(executor_config, base_dir)

        # Resolve stages
        stages: list[Stage] = []
        for stage_def in pipeline_config.get("stages", []):
            json_schemas = None
            json_schemas_config = stage_def.get("json_schemas")
            if json_schemas_config:
                json_schemas = {}
                for filename, schema_path in json_schemas_config.items():
                    schema_file = base_dir / schema_path
                    json_schemas[filename] = json.loads(schema_file.read_text(encoding="utf-8"))

            stage = Stage(
                name=stage_def["name"],
                turn_prompt=Path(stage_def["turn_prompt"]),
                system_prompt=Path(stage_def["system_prompt"]) if stage_def.get("system_prompt") else None,
                expected_artifacts=stage_def.get("expected_artifacts", []),
                template_vars=stage_def.get("template_vars", {}),
                system_key=stage_def.get("system_key"),
                json_schemas=json_schemas,
                new_session=stage_def.get("new_session", False),
            )
            stages.append(stage)

        # Build pipeline
        output_dir = overrides.pop("output_dir", None) or pipeline_config.get("output_dir", "output/cases")
        concurrency = overrides.pop("concurrency", None) or pipeline_config.get("concurrency", 3)
        pipeline_vars = pipeline_config.get("vars", {})

        return cls(
            stages=stages,
            executor=overrides.pop("executor", executor),
            output_dir=Path(output_dir) if not isinstance(output_dir, Path) else output_dir,
            concurrency=int(concurrency),
            base_dir=base_dir,
            pipeline_vars=pipeline_vars,
            **overrides,
        )

    @staticmethod
    def _build_executor(config: dict[str, Any], base_dir: Path) -> Executor:
        """Construct an executor from config dict."""
        executor_type = config.get("type", "claude-code")

        if executor_type == "dry-run":
            log_dir = config.get("log_dir")
            return DryRunExecutor(log_dir=Path(log_dir) if log_dir else None)

        if executor_type == "claude-code":
            project_dir = config.get("project_dir", ".")
            project_path = Path(project_dir)
            if not project_path.is_absolute():
                project_path = base_dir / project_path

            return ClaudeCodeExecutor(
                project_dir=project_path,
                claude_binary=config.get("claude_binary", "claude"),
                model=config.get("model"),
                permission_mode=config.get("permission_mode"),
                dangerously_skip_permissions=config.get("dangerously_skip_permissions", True),
                bare=config.get("bare", True),
                additional_dirs=[Path(d) for d in config.get("additional_dirs", [])],
                allowed_tools=config.get("allowed_tools"),
                disallowed_tools=config.get("disallowed_tools"),
                max_budget_usd=config.get("max_budget_usd"),
                output_format=config.get("output_format", "json"),
                effort=config.get("effort"),
                extra_flags=config.get("extra_flags", []),
            )

        if executor_type == "claude-api":
            return ClaudeAPIExecutor(
                model=config.get("model", "claude-sonnet-4-20250514"),
                max_tokens=config.get("max_tokens", 16384),
                api_key=config.get("api_key"),
                temperature=config.get("temperature"),
            )

        # Try to import custom executor class
        module_path, class_name = executor_type.rsplit(".", 1)
        import importlib
        module = importlib.import_module(module_path)
        executor_class = getattr(module, class_name)
        return executor_class(**{k: v for k, v in config.items() if k != "type"})
