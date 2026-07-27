# claude-harness

A generic multi-stage LLM agent pipeline framework with Claude backends. Define stages as prompt templates, wire them into a linear pipeline, and let the harness handle concurrency, artifact gating, checkpoint/resume, and output organization.

```
┌─────────────────────────────────────────────────────────────────┐
│                        Pipeline                                  │
│                                                                  │
│  Case 001 ─► [Stage A] ─► gate ─► [Stage B] ─► gate ─► [Stage C]│
│  Case 002 ─► [Stage A] ─► gate ─► [Stage B] ─► gate ─► [Stage C]│
│  Case 003 ─► [Stage A] ─► gate ─► [Stage B] ─► gate ─► [Stage C]│
│       ▲                                                          │
│       │ concurrency-limited (asyncio.Semaphore)                  │
└─────────────────────────────────────────────────────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
    ┌─────────┐         ┌─────────┐         ┌─────────┐
    │Executor │         │Executor │         │Executor │
    │(claude) │         │(resume) │         │(resume) │
    └─────────┘         └─────────┘         └─────────┘
```

## When to use this

You have a task that can be decomposed into sequential stages where each stage:
- Is driven by an LLM agent (via Claude Code CLI, Anthropic API, or any other backend)
- Produces artifacts (files) that gate progression to the next stage
- Uses prompt templates that vary per case/input
- Benefits from multi-turn conversation continuity

Examples: code generation pipelines, data transformation workflows, multi-step content creation, automated testing harnesses, research synthesis pipelines.

---

## Installation

```bash
# From the framework directory
pip install -e .

# With Anthropic API support (for ClaudeAPIExecutor)
pip install -e ".[api]"

# With JSON schema validation support
pip install -e ".[schema]"

# Everything
pip install -e ".[all]"
```

Requirements: Python 3.11+, PyYAML.

---

## Quickstart

### 1. Create prompt templates

```markdown
<!-- prompts/analyze_system.md -->
You are an analysis agent. Analyze the input and write a JSON summary.
Write output to: `{{ARTIFACT_DIR}}/analysis.json`
You have {{MAX_FIX_LOOPS}} attempts to fix validation errors.
```

```markdown
<!-- prompts/analyze_turn.md -->
# Task: Analysis

## Instructions
{{ANALYZE_INSTRUCTIONS}}

## Input
{{content}}

## Output
Write to: {{ARTIFACT_DIR}}/analysis.json
```

### 2. Define the pipeline

```python
# run.py
from pathlib import Path
from claude_harness import Pipeline, Stage, ClaudeCodeExecutor, run_from_cli

stages = [
    Stage(
        name="analyze",
        turn_prompt=Path("prompts/analyze_turn.md"),
        system_prompt=Path("prompts/analyze_system.md"),
        expected_artifacts=["analysis.json"],
        template_vars={"MAX_FIX_LOOPS": "3"},
    ),
    Stage(
        name="generate",
        turn_prompt=Path("prompts/generate_turn.md"),
        expected_artifacts=["output.py"],
    ),
]

pipeline = Pipeline(
    stages=stages,
    executor=ClaudeCodeExecutor(project_dir=Path(".")),
    output_dir=Path("output/cases"),
    concurrency=3,
    base_dir=Path(__file__).parent,
    pipeline_vars={"PROJECT_NAME": "My Pipeline"},
)

if __name__ == "__main__":
    cases = [
        {"id": "001", "content": "Reverse a linked list"},
        {"id": "002", "content": "Implement a binary search tree"},
    ]
    run_from_cli(pipeline, cases=cases)
```

### 3. Run it

```bash
# Full run
python run.py

# Specific cases
python run.py --cases 001 002

# Dry run (no API calls, just renders prompts)
python run.py --dry-run

# Override concurrency
python run.py --concurrency 1

# Override executor
python run.py --executor-type claude-api --model claude-sonnet-4-20250514
```

### Or use YAML config

```bash
python -m claude_harness run pipeline.yaml --cases 001 --dry-run
```

---

## Core Concepts

### Stage

A stage is a single step in the pipeline. It defines:
- **Prompt templates** (system + turn) with `{{PLACEHOLDER}}` variables
- **Expected artifacts** — files that must exist after execution for the gate to pass
- **Template variables** — static dict or dynamic function providing values at render time
- **Validators** — optional custom logic beyond file-existence checks

```python
from claude_harness import Stage, CaseContext

Stage(
    name="validate",
    turn_prompt="prompts/validate_turn.md",       # Path or inline string
    system_prompt="prompts/validate_system.md",   # Optional
    expected_artifacts=["report.json"],            # Gate artifacts
    template_vars={"THRESHOLD": "0.95"},          # Static vars
    # Or dynamic:
    # template_vars=lambda ctx: {"INPUT_FILE": str(ctx.artifact_dir / "prev_output.json")},
    validator=lambda artifact_dir: check_report(artifact_dir / "report.json"),
    json_schemas={"report.json": {"type": "object", "required": ["score"]}},
)
```

### Pipeline

The pipeline orchestrates stages across cases:
- Runs cases concurrently (bounded by semaphore)
- Executes stages sequentially within each case
- Checks artifact gates between stages
- Handles checkpoint/resume automatically
- Writes structured output per case

```python
from claude_harness import Pipeline, PipelineHooks

pipeline = Pipeline(
    stages=[...],
    executor=executor,
    output_dir=Path("output"),
    concurrency=4,
    base_dir=Path("."),
    pipeline_vars={"GLOBAL_VAR": "value"},
    hooks=PipelineHooks(
        on_stage_start=lambda case_id, stage: print(f"  -> {stage}"),
        on_gate_fail=lambda case_id, stage, issues: log_failure(case_id, issues),
    ),
)

result = await pipeline.run(cases)
```

### Executors

The executor is a pluggable backend responsible for running the agent. The framework ships with three:

| Executor | Purpose |
|----------|---------|
| `ClaudeCodeExecutor` | Shells out to `claude` CLI in non-interactive mode |
| `ClaudeAPIExecutor` | Calls Anthropic Messages API directly via the SDK |
| `DryRunExecutor` | Logs what would run, writes prompt files, no API calls |

#### ClaudeCodeExecutor

Uses the `claude` CLI (`claude -p`) for execution. Session continuity via `--session-id` / `--resume`.

```python
from claude_harness import ClaudeCodeExecutor

executor = ClaudeCodeExecutor(
    project_dir=Path("."),
    claude_binary="claude",
    model="sonnet",                          # Model alias or full ID
    dangerously_skip_permissions=True,       # For sandboxed environments
    bare=True,                               # Skip hooks/CLAUDE.md/LSP
    effort="high",                           # Reasoning effort level
    max_budget_usd=1.0,                      # Cost limit per stage
    additional_dirs=[Path("/data/shared")],  # Extra directories
)
```

#### ClaudeAPIExecutor

Calls the Anthropic Messages API directly. Maintains conversation history in JSON files on disk for crash recovery.

```python
from claude_harness import ClaudeAPIExecutor

executor = ClaudeAPIExecutor(
    model="claude-sonnet-4-20250514",
    max_tokens=16384,
    api_key=None,              # Uses ANTHROPIC_API_KEY env var
    temperature=None,
    tools=None,                # Optional: list of tool definitions
    tool_executor=None,        # Optional: async callable for tool execution
    max_tool_rounds=20,        # Max tool-use loop iterations
)
```

#### Custom Executor

To support a different backend, implement the `Executor` ABC:

```python
from claude_harness import Executor

class MyExecutor(Executor):
    async def start_session(self, system_prompt, user_prompt, case_dir, label):
        # Launch a new agent session, return (returncode, session_id)
        ...

    async def resume_session(self, session_id, user_prompt, case_dir, label):
        # Continue an existing session, return returncode
        ...
```

### Gate

After each stage, the harness checks whether expected artifacts were produced:

1. **File existence** (default) — all `expected_artifacts` must exist in `artifact_dir`
2. **JSON Schema** — optional schema validation for JSON outputs
3. **Custom validator** — any function `(Path) -> bool`

If the gate fails, the case stops with `PARTIAL` or `FAILED` status.

### Checkpoint / Resume

On restart, the harness automatically determines where each case left off:
- Scans `artifact_dir` for files matching each stage's `expected_artifacts`
- Finds the last stage where all artifacts are present
- Resumes from the next stage
- The session ID is persisted to `session_id.txt` for conversation continuity

No configuration needed — just re-run the same command and completed stages are skipped.

### Template System

Simple `{{KEY}}` replacement with two-level rendering:

1. **System template** is rendered first with all available variables
2. **Rendered system text** is injected into the turn template under a placeholder (default: `{STAGENAME}_INSTRUCTIONS`)
3. **Turn template** is then rendered with all variables + the injected system text
4. Both rendered system and turn prompts are passed separately to the executor

Available variables in every template:
| Variable | Source |
|----------|--------|
| `{{CASE_ID}}` | Auto-injected case identifier |
| `{{CASE_DIR}}` | Per-case output directory path |
| `{{ARTIFACT_DIR}}` | Per-case artifacts directory path |
| `{{*}}` from `pipeline_vars` | Global pipeline variables |
| `{{*}}` from `stage.template_vars` | Per-stage variables |
| `{{*}}` from case `input_data` | Per-case data (all keys except "id") |

---

## Configuration Reference (YAML)

```yaml
pipeline:
  name: "my-pipeline"
  concurrency: 3
  output_dir: "output/cases"

  vars:
    PROJECT_ROOT: "/path/to/project"
    MAX_FIX_LOOPS: "3"

  executor:
    type: claude-code                        # "claude-code" | "claude-api" | "dry-run" | "dotted.path.Class"
    project_dir: "."
    claude_binary: "claude"
    model: "sonnet"
    bare: true
    dangerously_skip_permissions: true
    effort: "high"
    additional_dirs:
      - "/data/shared"

  # Alternative: API executor
  # executor:
  #   type: claude-api
  #   model: "claude-sonnet-4-20250514"
  #   max_tokens: 16384

  stages:
    - name: analyze
      system_prompt: prompts/sys.md
      turn_prompt: prompts/turn.md
      expected_artifacts:
        - analysis.json
      template_vars:
        TASK: "Analyze input"
      system_key: "CUSTOM_KEY"               # Override placeholder name (optional)
```

---

## CLI Reference

### Module entry point

```bash
python -m claude_harness run <config.yaml> [options]
```

### Standard flags (available via `run_from_cli`)

| Flag | Description |
|------|-------------|
| `--cases ID [ID...]` | Run specific cases only |
| `--concurrency N` | Override parallel case limit |
| `--input-dir PATH` | Discover cases from directory (scans `case_*.txt`) |
| `--output-dir PATH` | Override output directory |
| `--dry-run` | Swap executor for DryRunExecutor |
| `--executor-type TYPE` | Override executor: `claude-code`, `claude-api`, `dry-run` |
| `--model MODEL` | Model to use (e.g. `sonnet`, `opus`, full model ID) |
| `--verbose`, `-v` | Enable verbose output |

---

## Output Structure

After a run, the output directory looks like:

```
output/cases/
├── pipeline_summary.json          # Global results summary
├── case_001/
│   ├── run_metadata.json          # Case metadata + timestamp
│   ├── session_id.txt             # Session ID for resume
│   ├── run_summary.json           # Per-case result summary
│   ├── api_sessions.json          # Session index (API executor only)
│   ├── analyze_system_prompt.md   # Rendered system prompt (audit trail)
│   ├── analyze_user_prompt.md     # Rendered user prompt (audit trail)
│   ├── analyze_final.md           # Agent's final text response
│   ├── analyze_response.json      # Full JSON response (CLI executor)
│   ├── analyze_conversation.json  # Conversation state (API executor)
│   ├── generate_system_prompt.md
│   ├── generate_user_prompt.md
│   ├── generate_final.md
│   └── artifacts/
│       ├── analysis.json          # Stage 1 output (gate artifact)
│       └── output.py              # Stage 2 output (gate artifact)
├── case_002/
│   └── ...
```

---

## Hooks & Extensibility

### Lifecycle hooks

```python
from claude_harness import Pipeline, PipelineHooks, CaseResult, StageResult

def log_failure(case_id: str, stage_name: str, issues: list[str]):
    print(f"GATE FAIL [{case_id}] {stage_name}: {issues}")

hooks = PipelineHooks(
    on_case_start=lambda case_id: print(f"Starting {case_id}"),
    on_case_complete=lambda result: print(f"Done: {result.case_id} -> {result.status.value}"),
    on_stage_start=lambda case_id, stage: print(f"  [{case_id}] {stage}..."),
    on_stage_complete=lambda case_id, sr: print(f"  [{case_id}] {sr.stage_name} done"),
    on_gate_fail=log_failure,
)

pipeline = Pipeline(stages=stages, executor=executor, output_dir=out, hooks=hooks)
```

### Custom executor with tool use (API)

```python
from claude_harness import ClaudeAPIExecutor

async def execute_tool(name: str, input_data: dict) -> str:
    if name == "run_tests":
        import subprocess
        result = subprocess.run(["pytest", input_data["path"]], capture_output=True, text=True)
        return result.stdout + result.stderr
    return f"Unknown tool: {name}"

executor = ClaudeAPIExecutor(
    model="claude-sonnet-4-20250514",
    max_tokens=16384,
    tools=[{
        "name": "run_tests",
        "description": "Run pytest on a file",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    }],
    tool_executor=execute_tool,
    max_tool_rounds=10,
)
```

### Dynamic template variables

```python
from claude_harness import Stage, CaseContext

def build_vars(ctx: CaseContext) -> dict[str, str]:
    return {
        "INPUT_FILE": str(ctx.artifact_dir / "previous_output.json"),
        "CASE_LABEL": f"Case #{ctx.case_id}",
        "ALL_INPUTS": ", ".join(ctx.input_data.values()),
    }

stage = Stage(
    name="process",
    turn_prompt="prompts/process.md",
    expected_artifacts=["result.json"],
    template_vars=build_vars,
)
```

---

## How Checkpoint/Resume Works

```
First run:
  Case 001: Stage A ok → Stage B fails (gate — no artifact)
  Result: PARTIAL

Second run (same command):
  Case 001: Probes artifacts...
    - Stage A artifacts exist → skip
    - Stage B artifacts missing → resume from Stage B
  Uses saved session_id.txt for conversation continuity
```

To force a full re-run, delete the case directory or its artifacts:

```bash
rm -rf output/cases/case_001/artifacts/
```

---

## API Reference

### `Pipeline`

```python
Pipeline(
    stages: list[Stage],
    executor: Executor,
    output_dir: Path,
    concurrency: int = 3,
    hooks: PipelineHooks = ...,
    base_dir: Path | None = None,
    pipeline_vars: dict = {},
)

await pipeline.run(cases: list[dict]) -> PipelineResult
Pipeline.from_yaml(path: Path, **overrides) -> Pipeline
```

### `Stage`

```python
Stage(
    name: str,
    turn_prompt: str | Path,
    system_prompt: str | Path | None = None,
    expected_artifacts: list[str] = [],
    template_vars: dict | Callable = {},
    validator: Callable[[Path], bool] | None,
    json_schemas: dict[str, dict] | None,
    system_key: str | None = None,
)
```

### `ClaudeCodeExecutor`

```python
ClaudeCodeExecutor(
    project_dir: Path = Path.cwd(),
    claude_binary: str = "claude",
    model: str | None = None,
    permission_mode: str | None = None,
    dangerously_skip_permissions: bool = True,
    bare: bool = True,
    additional_dirs: list[Path] = [],
    allowed_tools: list[str] | None = None,
    disallowed_tools: list[str] | None = None,
    max_budget_usd: float | None = None,
    output_format: str = "json",
    effort: str | None = None,
    extra_flags: list[str] = [],
)
```

### `ClaudeAPIExecutor`

```python
ClaudeAPIExecutor(
    model: str = "claude-sonnet-4-20250514",
    max_tokens: int = 16384,
    api_key: str | None = None,
    temperature: float | None = None,
    tools: list[dict] | None = None,
    tool_executor: Callable | None = None,
    max_tool_rounds: int = 20,
    extra_api_kwargs: dict = {},
)
```

### `DryRunExecutor`

```python
DryRunExecutor(log_dir: Path | None = None)
```

### `CaseResult`

```python
@dataclass
class CaseResult:
    case_id: str
    status: CaseStatus          # COMPLETE | PARTIAL | FAILED | SKIPPED | ERROR
    stage_results: list[StageResult]
    session_id: str | None
    error: str | None
```

### `PipelineResult`

```python
@dataclass
class PipelineResult:
    results: list[CaseResult]
    timestamp: str

    # Properties: .complete, .partial, .failed, .skipped, .errors (counts)
    def to_dict() -> dict
```

---

## Design Principles

1. **Convention over configuration** — sensible defaults that work out of the box
2. **Fail fast, fail loud** — missing templates and broken gates surface immediately
3. **Audit trail by default** — every rendered prompt, response, and conversation state is saved
4. **Resumable by nature** — artifact probing means crashes are recoverable without extra code
5. **Pluggable where it matters** — executor backend is the main extension point
6. **Minimal dependencies** — PyYAML only; anthropic SDK and jsonschema are optional
