#!/usr/bin/env python3
"""YAML Pipeline — loads pipeline definition from a YAML config file."""

import sys
from pathlib import Path

# Add the framework to path (in a real install, this isn't needed)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from claude_harness import Pipeline, resolve_cases_from_dir, run_from_cli

config_path = Path(__file__).parent / "pipeline.yaml"
pipeline = Pipeline.from_yaml(config_path)

if __name__ == "__main__":
    # Option 1: Run from CLI
    # python run.py --cases 001 002
    # python run.py --input-dir ./inputs --dry-run

    # Option 2: Programmatic cases
    cases = [
        {"id": "demo", "content": "Build a REST API for a todo list application"},
    ]
    run_from_cli(pipeline, cases=cases)
