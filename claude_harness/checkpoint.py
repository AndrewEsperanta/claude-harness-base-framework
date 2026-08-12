"""Checkpoint and resume logic — probe artifacts to determine where to continue."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .stage import Stage

SESSION_IDS_FILE = "session_ids.json"
SESSION_ID_FILE = "session_id.txt"  # backward compat


def save_session_id(case_dir: Path, session_id: str, key: str = "default") -> None:
    """Persist the session/thread ID for crash recovery.

    Stores in a JSON dict mapping stage names to session IDs.
    Also writes the legacy session_id.txt for backward compat.
    """
    path = case_dir / SESSION_IDS_FILE
    data = {}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    data[key] = session_id
    data["_current"] = session_id
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    (case_dir / SESSION_ID_FILE).write_text(session_id, encoding="utf-8")


def load_session_id(case_dir: Path, key: str | None = None) -> str | None:
    """Load a previously saved session ID, or None if not found.

    If key is provided, returns the session_id for that specific stage group.
    Otherwise returns the most recently saved (_current).
    """
    path = case_dir / SESSION_IDS_FILE
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if key:
            return data.get(key)
        return data.get("_current")
    # Backward compat: check old single-value file
    old = case_dir / SESSION_ID_FILE
    if old.exists():
        text = old.read_text(encoding="utf-8").strip()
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
