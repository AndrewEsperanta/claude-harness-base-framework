"""Template rendering engine with two-level composition support."""

from __future__ import annotations

from pathlib import Path


def load_template(path: Path) -> str:
    """Read a template file from disk."""
    return path.read_text(encoding="utf-8")


def render(template: str, values: dict[str, str]) -> str:
    """Replace all {{KEY}} placeholders in template with corresponding values."""
    rendered = template
    for key, value in values.items():
        rendered = rendered.replace("{{" + key + "}}", value)
    return rendered


def render_stage_prompt(
    turn_template: str,
    system_template: str | None,
    values: dict[str, str],
    system_key: str | None = None,
) -> str:
    """Two-level render: render system template first, inject into turn template.

    If system_template is provided, it is rendered with `values` first, then
    injected into the turn template under `system_key` (defaults to "SYSTEM_INSTRUCTIONS").
    Finally, the turn template is rendered with all values (including the injected system text).
    """
    merged = dict(values)

    if system_template is not None:
        rendered_system = render(system_template, values)
        key = system_key or "SYSTEM_INSTRUCTIONS"
        merged[key] = rendered_system

    return render(turn_template, merged)


def render_stage_prompts_separate(
    turn_template: str,
    system_template: str | None,
    values: dict[str, str],
    system_key: str | None = None,
) -> tuple[str | None, str]:
    """Render system and turn templates, returning both separately.

    The system template is rendered with `values`. The rendered system text
    is also injected into the turn template under `system_key` (for backward
    compatibility with templates using e.g. {{ANALYZE_INSTRUCTIONS}}).

    Returns:
        (rendered_system, rendered_turn) — rendered_system is None if no
        system_template was provided.
    """
    merged = dict(values)
    rendered_system: str | None = None

    if system_template is not None:
        rendered_system = render(system_template, values)
        key = system_key or "SYSTEM_INSTRUCTIONS"
        merged[key] = rendered_system

    rendered_turn = render(turn_template, merged)
    return rendered_system, rendered_turn
