#!/usr/bin/env python3
"""Hello Pipeline — minimal example using the Python API."""

from pathlib import Path

from claude_harness import ClaudeCodeExecutor, Pipeline, Stage, run_from_cli

stages = [
    Stage(
        name="analyze",
        turn_prompt=Path("prompts/stage1_turn.md"),
        system_prompt=Path("prompts/stage1_system.md"),
        expected_artifacts=["analysis.json"],
        template_vars={
            "TASK": "Analyze the input and produce a structured JSON summary",
        },
    ),
    Stage(
        name="generate",
        turn_prompt=Path("prompts/stage2_turn.md"),
        system_prompt=Path("prompts/stage2_system.md"),
        expected_artifacts=["output.py"],
        template_vars={
            "TASK": "Generate Python code based on the analysis",
        },
    ),
]

pipeline = Pipeline(
    stages=stages,
    executor=ClaudeCodeExecutor(project_dir=Path(".")),
    output_dir=Path("output/cases"),
    concurrency=2,
    base_dir=Path(__file__).parent,
    pipeline_vars={
        "PROJECT_NAME": "Hello Pipeline",
        "MAX_FIX_LOOPS": "3",
    },
)

if __name__ == "__main__":
    cases = [
        {"id": "001", "content": "Build a function that reverses a linked list"},
        {"id": "002", "content": "Build a function that finds the shortest path in a graph"},
    ]
    run_from_cli(pipeline, cases=cases)
