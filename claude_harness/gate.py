"""Artifact gate logic — validates stage outputs before allowing progression."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from .types import GateResult


def check_artifacts(artifact_dir: Path, expected: list[str]) -> list[str]:
    """Return list of missing artifact filenames."""
    return [name for name in expected if not (artifact_dir / name).exists()]


def validate_json_schema(file_path: Path, schema: dict) -> list[str]:
    """Validate a JSON file against a JSON Schema. Returns list of errors.

    Requires the optional 'jsonschema' dependency. If not installed,
    returns a single-item error list indicating the missing dependency.
    """
    try:
        import jsonschema
    except ImportError:
        return ["jsonschema package not installed — install with: pip install claude-harness[schema]"]

    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        return [f"Failed to read/parse {file_path.name}: {e}"]

    validator = jsonschema.Draft7Validator(schema)
    return [err.message for err in validator.iter_errors(data)]


def run_gate(
    artifact_dir: Path,
    expected_artifacts: list[str],
    validator: Callable[[Path], bool] | None = None,
    json_schemas: dict[str, dict] | None = None,
) -> GateResult:
    """Run all gate checks for a stage.

    Args:
        artifact_dir: Directory where artifacts are written.
        expected_artifacts: Filenames that must exist.
        validator: Optional custom function — receives artifact_dir, returns True if valid.
        json_schemas: Optional mapping of filename -> JSON Schema for validation.

    Returns:
        GateResult with pass/fail status and details.
    """
    missing = check_artifacts(artifact_dir, expected_artifacts)
    validation_errors: list[str] = []

    if missing:
        return GateResult(passed=False, missing=missing, validation_errors=[])

    if json_schemas:
        for filename, schema in json_schemas.items():
            file_path = artifact_dir / filename
            if file_path.exists():
                errors = validate_json_schema(file_path, schema)
                validation_errors.extend(f"{filename}: {e}" for e in errors)

    if validator is not None:
        try:
            if not validator(artifact_dir):
                validation_errors.append("Custom validator returned False")
        except Exception as e:
            validation_errors.append(f"Custom validator raised: {e}")

    return GateResult(
        passed=len(validation_errors) == 0,
        missing=[],
        validation_errors=validation_errors,
    )
