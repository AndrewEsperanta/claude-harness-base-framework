"""Stage definition — declares what a single pipeline step looks like."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .types import CaseContext


@dataclass
class Stage:
    """A single stage in the pipeline.

    Attributes:
        name: Unique identifier for this stage (e.g. "topology", "generate").
        turn_prompt: Path to turn template file, or inline template string.
        system_prompt: Path to system template file, inline string, or None.
        expected_artifacts: Filenames that must exist after this stage for it to pass.
        template_vars: Static variables for template rendering, or a callable that
            receives CaseContext and returns variables dynamically.
        validator: Optional function receiving artifact_dir, returns True if valid.
        json_schemas: Optional mapping of artifact filename -> JSON Schema dict.
        system_key: The placeholder name used to inject rendered system prompt into
            the turn template. Defaults to "{STAGE_NAME}_INSTRUCTIONS" (uppercased).
    """

    name: str
    turn_prompt: str | Path
    system_prompt: str | Path | None = None
    expected_artifacts: list[str] = field(default_factory=list)
    template_vars: dict[str, str] | Callable[[CaseContext], dict[str, str]] = field(
        default_factory=dict
    )
    validator: Callable[[Path], bool] | None = None
    json_schemas: dict[str, dict] | None = None
    system_key: str | None = None
    new_session: bool = False

    def get_system_key(self) -> str:
        """Return the placeholder key for injecting system prompt into turn template."""
        if self.system_key:
            return self.system_key
        return f"{self.name.upper()}_INSTRUCTIONS"

    def resolve_template_vars(self, context: CaseContext) -> dict[str, str]:
        """Resolve template variables — either static dict or dynamic callable."""
        if callable(self.template_vars):
            return self.template_vars(context)
        return dict(self.template_vars)

    def resolve_turn_template(self, base_dir: Path | None = None) -> str:
        """Load or return the turn template text."""
        if isinstance(self.turn_prompt, Path):
            path = self.turn_prompt if self.turn_prompt.is_absolute() else (base_dir or Path.cwd()) / self.turn_prompt
            return path.read_text(encoding="utf-8")
        return self.turn_prompt

    def resolve_system_template(self, base_dir: Path | None = None) -> str | None:
        """Load or return the system template text, or None."""
        if self.system_prompt is None:
            return None
        if isinstance(self.system_prompt, Path):
            path = self.system_prompt if self.system_prompt.is_absolute() else (base_dir or Path.cwd()) / self.system_prompt
            return path.read_text(encoding="utf-8")
        return self.system_prompt
