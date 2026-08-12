#!/usr/bin/env python3
"""ARPG Scene Generation Pipeline — entry point."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from claude_harness import (
    CaseContext,
    ClaudeCodeExecutor,
    Pipeline,
    Stage,
    create_cli_parser,
    run_from_cli,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GRAPH_PRIMITIVES_DIR = PROJECT_ROOT / "libs" / "graph_primitives"
TERRAIN_TOOLKIT_DIR = PROJECT_ROOT / "libs" / "terrain_toolkit"


def dynamic_template_vars(ctx: CaseContext) -> dict[str, str]:
    """Inject absolute paths as template variables."""
    return {
        "GRAPH_PRIMITIVES_DIR": str(GRAPH_PRIMITIVES_DIR),
        "PROJECT_ROOT": str(PROJECT_ROOT),
        "TERRAIN_TOOLKIT_DIR": str(TERRAIN_TOOLKIT_DIR),
    }


def discover_cases(
    style: str | None = None,
    case_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Discover cases from game_description/ directory.

    Case ID format: {style}_{nn} (e.g. cyberpunk_01)
    Skips Chinese (_cn) files.
    """
    game_desc_dir = PROJECT_ROOT / "game_description"
    cases: list[dict[str, Any]] = []

    if style:
        styles = [style]
    else:
        styles = sorted(d.name for d in game_desc_dir.iterdir() if d.is_dir())

    for s in styles:
        style_dir = game_desc_dir / s
        if not style_dir.exists():
            print(f"Warning: style directory not found: {style_dir}", file=sys.stderr)
            continue

        for path in sorted(style_dir.glob("case_*.txt")):
            if "_cn" in path.name:
                continue
            case_num = path.stem.replace("case_", "")
            case_id = f"{s}_{case_num}"

            if case_ids and case_id not in case_ids:
                continue

            content = path.read_text(encoding="utf-8")
            cases.append({"id": case_id, "content": content, "style": s})

    return cases


def main() -> None:
    parser = create_cli_parser("ARPG Scene Generation Pipeline")
    parser.add_argument(
        "--style", type=str,
        help="Run only cases from a specific style (e.g. cyberpunk, dark_medieval)",
    )

    args, _ = parser.parse_known_args()

    # Load pipeline from YAML
    config_name = getattr(args, "config", None) or "pipeline.yaml"
    config_path = Path(__file__).parent / config_name
    pipeline = Pipeline.from_yaml(config_path)

    # Override template_vars on stages that need graph primitives path
    for stage in pipeline.stages:
        if stage.name in ("raw_topology", "outdoor_scene", "landmark_layout", "terrain_voronoi", "terrain", "terrain_material", "terrain_water", "terrain_roads", "terrain_landmarks"):
            original_vars = stage.template_vars
            if callable(original_vars):
                def merged(ctx: CaseContext, _orig=original_vars) -> dict[str, str]:
                    base = _orig(ctx)
                    base.update(dynamic_template_vars(ctx))
                    return base
                stage.template_vars = merged
            else:
                static = dict(original_vars)
                def merged_static(ctx: CaseContext, _static=static) -> dict[str, str]:
                    base = dict(_static)
                    base.update(dynamic_template_vars(ctx))
                    return base
                stage.template_vars = merged_static

    # Discover cases
    style_filter = getattr(args, "style", None)
    case_filter = getattr(args, "cases", None)
    cases = discover_cases(style=style_filter, case_ids=case_filter)

    if not cases:
        print("No cases found to process.", file=sys.stderr)
        sys.exit(1)

    run_from_cli(pipeline, cases=cases, parser=parser)


if __name__ == "__main__":
    main()
