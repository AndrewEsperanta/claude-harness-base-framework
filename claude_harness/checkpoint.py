"""Checkpoint and resume logic — probe artifacts to determine where to continue."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .stage import Stage

SESSION_ID_FILE = "session_id.txt"


def save_session_id(case_dir: Path, session_id: str) -> None:
    """Persist the session/thread ID for crash recovery."""
    (case_dir / SESSION_ID_FILE).write_text(session_id, encoding="utf-8")


def load_session_id(case_dir: Path) -> str | None:
    """Load a previously saved session ID, or None if not found."""
    path = case_dir / SESSION_ID_FILE
    if path.exists():
        text = path.read_text(encoding="utf-8").strip()
        return text if text else None
    return None


def determine_resume_point(stages: list["Stage"], artifact_dir: Path) -> str | None:
    """Walk stages forward to find the last one whose artifacts all exist.

    Returns the name of the last completed stage, or None if no stage has completed.
    Only stages with expected_artifacts participate in checkpoint detection —
    a stage with no expected artifacts is never treated as a resume boundary.
    """
    if not artifact_dir.exists():
        return None

    last_completed: str | None = None

    for stage in stages:
        if not stage.expected_artifacts:
            continue

        all_present = all(
            (artifact_dir / artifact).exists()
            for artifact in stage.expected_artifacts
        )
        if all_present:
            last_completed = stage.name
        else:
            break

    return last_completed
