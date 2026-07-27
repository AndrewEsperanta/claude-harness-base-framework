"""Executor abstraction — pluggable backends for running agent stages."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable


class Executor(ABC):
    """Abstract base for stage execution backends.

    An executor handles two operations:
    1. start_session — launch a new agent session (first stage)
    2. resume_session — continue an existing session (subsequent stages)

    Implementations can wrap the Claude CLI, the Anthropic API, or any other backend.
    """

    @abstractmethod
    async def start_session(
        self,
        system_prompt: str | None,
        user_prompt: str,
        case_dir: Path,
        label: str,
    ) -> tuple[int, str | None]:
        """Start a new agent session.

        Args:
            system_prompt: Rendered system prompt (or None if stage has no system template).
            user_prompt: Rendered user/turn prompt.
            case_dir: Directory for this case's outputs (events, final response).
            label: Identifier for this stage invocation (e.g. "analyze").

        Returns:
            (returncode, session_id) — session_id is used for subsequent resumes.
        """
        ...

    @abstractmethod
    async def resume_session(
        self,
        session_id: str,
        user_prompt: str,
        case_dir: Path,
        label: str,
    ) -> int:
        """Resume an existing agent session with a new turn.

        Args:
            session_id: The session/thread ID from start_session.
            user_prompt: The rendered user/turn prompt for this turn.
            case_dir: Directory for this case's outputs.
            label: Identifier for this stage invocation.

        Returns:
            Process returncode (0 = success).
        """
        ...


@dataclass
class ClaudeCodeExecutor(Executor):
    """Executes stages via the `claude` CLI in non-interactive print mode.

    Uses `claude -p` for start, `claude -p --resume <session_id>` for resume.
    Session continuity is managed by Claude Code's built-in session persistence.
    """

    project_dir: Path = field(default_factory=Path.cwd)
    claude_binary: str = "claude"
    model: str | None = None
    permission_mode: str | None = None
    dangerously_skip_permissions: bool = True
    bare: bool = True
    additional_dirs: list[Path] = field(default_factory=list)
    allowed_tools: list[str] | None = None
    disallowed_tools: list[str] | None = None
    max_budget_usd: float | None = None
    output_format: str = "json"
    effort: str | None = None
    extra_flags: list[str] = field(default_factory=list)

    async def start_session(
        self,
        system_prompt: str | None,
        user_prompt: str,
        case_dir: Path,
        label: str,
    ) -> tuple[int, str | None]:
        session_id = str(uuid.uuid4())

        command = self._build_base_command()
        command.extend(["--session-id", session_id])

        if system_prompt:
            system_file = case_dir / f"{label}_system_prompt_input.txt"
            system_file.write_text(system_prompt, encoding="utf-8")
            command.extend(["--system-prompt", system_prompt])

        if self.model:
            command.extend(["--model", self.model])

        for d in self.additional_dirs:
            command.extend(["--add-dir", str(d)])

        if self.allowed_tools:
            command.extend(["--allowed-tools", ",".join(self.allowed_tools)])

        if self.disallowed_tools:
            command.extend(["--disallowed-tools", ",".join(self.disallowed_tools)])

        if self.max_budget_usd is not None:
            command.extend(["--max-budget-usd", str(self.max_budget_usd)])

        if self.effort:
            command.extend(["--effort", self.effort])

        command.extend(self.extra_flags)

        returncode, response_data = await self._execute(command, user_prompt, case_dir, label)

        actual_session_id = session_id
        if response_data and isinstance(response_data, dict):
            actual_session_id = response_data.get("session_id", session_id)

        return returncode, actual_session_id

    async def resume_session(
        self,
        session_id: str,
        user_prompt: str,
        case_dir: Path,
        label: str,
    ) -> int:
        command = self._build_base_command()
        command.extend(["--resume", session_id])

        if self.max_budget_usd is not None:
            command.extend(["--max-budget-usd", str(self.max_budget_usd)])

        if self.effort:
            command.extend(["--effort", self.effort])

        command.extend(self.extra_flags)

        returncode, _ = await self._execute(command, user_prompt, case_dir, label)
        return returncode

    def _build_base_command(self) -> list[str]:
        command = [self.claude_binary, "-p", "--output-format", self.output_format]

        if self.bare:
            command.append("--bare")

        if self.dangerously_skip_permissions:
            command.append("--dangerously-skip-permissions")
        elif self.permission_mode:
            command.extend(["--permission-mode", self.permission_mode])

        return command

    async def _execute(
        self,
        command: list[str],
        user_prompt: str,
        case_dir: Path,
        label: str,
    ) -> tuple[int, dict | None]:
        """Run the claude CLI subprocess and capture output."""
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=self.project_dir,
        )
        stdout, stderr = await process.communicate(input=user_prompt.encode("utf-8"))

        response_data: dict | None = None
        result_text = ""

        if stdout:
            try:
                response_data = json.loads(stdout.decode("utf-8"))
                result_text = response_data.get("result", "")
            except json.JSONDecodeError:
                result_text = stdout.decode("utf-8")

        # Write audit trail
        (case_dir / f"{label}_final.md").write_text(result_text, encoding="utf-8")

        if response_data:
            (case_dir / f"{label}_response.json").write_text(
                json.dumps(response_data, indent=2, ensure_ascii=False), encoding="utf-8"
            )

        if stderr:
            (case_dir / f"{label}_stderr.txt").write_text(
                stderr.decode("utf-8"), encoding="utf-8"
            )

        is_error = False
        if response_data and isinstance(response_data, dict):
            is_error = response_data.get("is_error", False)

        returncode = 1 if is_error else (process.returncode or 0)
        return returncode, response_data


@dataclass
class ClaudeAPIExecutor(Executor):
    """Executes stages via the Anthropic Messages API directly.

    Uses anthropic.AsyncAnthropic for async HTTP calls. Since the Messages API
    is stateless, this executor maintains conversation history in memory and
    persists it to disk as JSON files for crash recovery.

    Requires: pip install claude-harness[api]
    """

    model: str = "claude-sonnet-4-20250514"
    max_tokens: int = 16384
    api_key: str | None = None
    temperature: float | None = None
    tools: list[dict] | None = None
    tool_executor: Callable[[str, dict], Awaitable[str]] | None = None
    max_tool_rounds: int = 20
    extra_api_kwargs: dict[str, Any] = field(default_factory=dict)

    async def start_session(
        self,
        system_prompt: str | None,
        user_prompt: str,
        case_dir: Path,
        label: str,
    ) -> tuple[int, str | None]:
        try:
            import anthropic
        except ImportError:
            raise RuntimeError(
                "ClaudeAPIExecutor requires the anthropic package. "
                "Install with: pip install claude-harness[api]"
            )

        client = anthropic.AsyncAnthropic(api_key=self.api_key)
        session_id = str(uuid.uuid4())

        messages: list[dict[str, Any]] = [{"role": "user", "content": user_prompt}]

        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": messages,
        }
        if system_prompt:
            kwargs["system"] = system_prompt
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        if self.tools:
            kwargs["tools"] = self.tools
        kwargs.update(self.extra_api_kwargs)

        response = await client.messages.create(**kwargs)

        # Handle tool-use loop
        if self.tools and self.tool_executor:
            response, messages = await self._tool_loop(
                client, system_prompt, messages, response, kwargs
            )

        # Extract text from response
        result_text = self._extract_text(response)

        # Append assistant response to history
        messages.append({"role": "assistant", "content": self._serialize_content(response.content)})

        # Write outputs
        (case_dir / f"{label}_final.md").write_text(result_text, encoding="utf-8")

        # Persist conversation state
        conversation_state = {
            "session_id": session_id,
            "system_prompt": system_prompt,
            "model": self.model,
            "messages": messages,
            "metadata": {
                "created_at": dt.datetime.now().isoformat(),
                "last_updated": dt.datetime.now().isoformat(),
                "total_input_tokens": response.usage.input_tokens,
                "total_output_tokens": response.usage.output_tokens,
            },
        }
        conv_path = case_dir / f"{label}_conversation.json"
        conv_path.write_text(
            json.dumps(conversation_state, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        # Update session index
        self._update_session_index(case_dir, session_id, str(conv_path.name))

        await client.close()
        return 0, session_id

    async def resume_session(
        self,
        session_id: str,
        user_prompt: str,
        case_dir: Path,
        label: str,
    ) -> int:
        try:
            import anthropic
        except ImportError:
            raise RuntimeError(
                "ClaudeAPIExecutor requires the anthropic package. "
                "Install with: pip install claude-harness[api]"
            )

        client = anthropic.AsyncAnthropic(api_key=self.api_key)

        # Load conversation state
        conv_file = self._find_conversation_file(case_dir, session_id)
        if not conv_file:
            raise RuntimeError(
                f"Cannot resume session '{session_id}': no conversation file found in {case_dir}"
            )

        state = json.loads(conv_file.read_text(encoding="utf-8"))
        messages = state["messages"]
        system_prompt = state.get("system_prompt")

        # Append new user turn
        messages.append({"role": "user", "content": user_prompt})

        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": messages,
        }
        if system_prompt:
            kwargs["system"] = system_prompt
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        if self.tools:
            kwargs["tools"] = self.tools
        kwargs.update(self.extra_api_kwargs)

        response = await client.messages.create(**kwargs)

        # Handle tool-use loop
        if self.tools and self.tool_executor:
            response, messages = await self._tool_loop(
                client, system_prompt, messages, response, kwargs
            )

        # Extract text
        result_text = self._extract_text(response)

        # Append assistant response
        messages.append({"role": "assistant", "content": self._serialize_content(response.content)})

        # Write outputs
        (case_dir / f"{label}_final.md").write_text(result_text, encoding="utf-8")

        # Update conversation state (write to a NEW file for this label, keeping history)
        state["messages"] = messages
        state["metadata"]["last_updated"] = dt.datetime.now().isoformat()
        state["metadata"]["total_input_tokens"] = (
            state["metadata"].get("total_input_tokens", 0) + response.usage.input_tokens
        )
        state["metadata"]["total_output_tokens"] = (
            state["metadata"].get("total_output_tokens", 0) + response.usage.output_tokens
        )

        conv_path = case_dir / f"{label}_conversation.json"
        conv_path.write_text(
            json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        # Update session index to point to latest conversation file
        self._update_session_index(case_dir, session_id, str(conv_path.name))

        await client.close()
        return 0

    async def _tool_loop(
        self,
        client: Any,
        system_prompt: str | None,
        messages: list[dict[str, Any]],
        response: Any,
        base_kwargs: dict[str, Any],
    ) -> tuple[Any, list[dict[str, Any]]]:
        """Execute tool calls in a loop until the model stops requesting tools."""
        rounds = 0
        while response.stop_reason == "tool_use" and rounds < self.max_tool_rounds:
            rounds += 1

            # Append assistant response with tool_use blocks
            messages.append({"role": "assistant", "content": self._serialize_content(response.content)})

            # Execute each tool call
            tool_results: list[dict[str, Any]] = []
            for block in response.content:
                if hasattr(block, "type") and block.type == "tool_use":
                    assert self.tool_executor is not None
                    result = await self.tool_executor(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    })

            messages.append({"role": "user", "content": tool_results})

            # Call API again with updated history
            kwargs = dict(base_kwargs)
            kwargs["messages"] = messages
            response = await client.messages.create(**kwargs)

        return response, messages

    @staticmethod
    def _extract_text(response: Any) -> str:
        """Extract concatenated text from a Messages API response."""
        parts = []
        for block in response.content:
            if hasattr(block, "type") and block.type == "text":
                parts.append(block.text)
        return "\n".join(parts)

    @staticmethod
    def _serialize_content(content: Any) -> list[dict[str, Any]]:
        """Serialize response content blocks to JSON-safe dicts."""
        serialized = []
        for block in content:
            if hasattr(block, "model_dump"):
                serialized.append(block.model_dump())
            elif isinstance(block, dict):
                serialized.append(block)
            else:
                serialized.append({"type": "text", "text": str(block)})
        return serialized

    @staticmethod
    def _update_session_index(case_dir: Path, session_id: str, conv_filename: str) -> None:
        """Update the session index file mapping session_id to conversation file."""
        index_path = case_dir / "api_sessions.json"
        index: dict[str, str] = {}
        if index_path.exists():
            try:
                index = json.loads(index_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass
        index[session_id] = conv_filename
        index_path.write_text(json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def _find_conversation_file(case_dir: Path, session_id: str) -> Path | None:
        """Look up the conversation file for a session_id via the index."""
        index_path = case_dir / "api_sessions.json"
        if not index_path.exists():
            return None
        try:
            index = json.loads(index_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        filename = index.get(session_id)
        if not filename:
            return None
        conv_path = case_dir / filename
        return conv_path if conv_path.exists() else None


@dataclass
class DryRunExecutor(Executor):
    """Logs what would execute without actually running anything.

    Useful for validating pipeline configuration, testing template rendering,
    and debugging stage sequencing without consuming API calls.
    """

    log_dir: Path | None = None

    async def start_session(
        self,
        system_prompt: str | None,
        user_prompt: str,
        case_dir: Path,
        label: str,
    ) -> tuple[int, str | None]:
        session_id = f"dry-run-{label}-{case_dir.name}"
        self._log(case_dir, label, "start_session", system_prompt, user_prompt, session_id)
        return 0, session_id

    async def resume_session(
        self,
        session_id: str,
        user_prompt: str,
        case_dir: Path,
        label: str,
    ) -> int:
        self._log(case_dir, label, "resume_session", None, user_prompt, session_id)
        return 0

    def _log(
        self,
        case_dir: Path,
        label: str,
        action: str,
        system_prompt: str | None,
        user_prompt: str,
        session_id: str,
    ) -> None:
        log_entry = {
            "action": action,
            "label": label,
            "session_id": session_id,
            "system_prompt_length": len(system_prompt) if system_prompt else 0,
            "system_prompt_preview": (
                (system_prompt[:200] + "...") if system_prompt and len(system_prompt) > 200
                else system_prompt
            ),
            "user_prompt_length": len(user_prompt),
            "user_prompt_preview": (
                user_prompt[:200] + "..." if len(user_prompt) > 200 else user_prompt
            ),
        }

        target_dir = self.log_dir or case_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        log_path = target_dir / f"{label}_dry_run.json"
        log_path.write_text(
            json.dumps(log_entry, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        sys_len = len(system_prompt) if system_prompt else 0
        print(f"  [dry-run] {action}: {label} (system: {sys_len} chars, user: {len(user_prompt)} chars)")
