"""Read Cline's own task history to observe what a triggered task did.

Cline (saoudrizwan.claude-dev) has no external API to report a task's
result, but it writes every task's transcript to VS Code's globalStorage as
it runs. Task directories are named with the task's creation timestamp in
epoch milliseconds, which lets us identify "the task we just started"
without any cooperation from the extension itself.
"""

from __future__ import annotations

import json
import platform
import time
from pathlib import Path

EXTENSION_ID = "saoudrizwan.claude-dev"


def _code_user_dir() -> Path:
    system = platform.system()
    home = Path.home()
    if system == "Windows":
        import os

        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else home / "AppData" / "Roaming"
        return base / "Code" / "User"
    if system == "Darwin":
        return home / "Library" / "Application Support" / "Code" / "User"
    return home / ".config" / "Code" / "User"


def tasks_dir() -> Path:
    return _code_user_dir() / "globalStorage" / EXTENSION_ID / "tasks"


def find_new_task(after_ts: float, timeout: float = 15.0, poll_interval: float = 1.0) -> str | None:
    """Poll for a task directory created after `after_ts` (time.time() value)."""
    root = tasks_dir()
    after_ms = after_ts * 1000
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if root.is_dir():
            candidates = []
            for entry in root.iterdir():
                if entry.is_dir() and entry.name.isdigit():
                    ts_ms = int(entry.name)
                    if ts_ms >= after_ms - 500:  # small slack for clock skew
                        candidates.append((ts_ms, entry.name))
            if candidates:
                candidates.sort()
                return candidates[-1][1]
        time.sleep(poll_interval)
    return None


def wait_for_completion(
    task_id: str, timeout: float = 300.0, poll_interval: float = 2.0
) -> str | None:
    """Poll ui_messages.json until a completion_result message appears."""
    ui_messages_path = tasks_dir() / task_id / "ui_messages.json"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if ui_messages_path.exists():
            try:
                messages = json.loads(ui_messages_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                messages = []
            for msg in reversed(messages):
                if msg.get("say") == "completion_result" and msg.get("text"):
                    return msg["text"]
                if msg.get("ask") == "completion_result" and msg.get("text"):
                    return msg["text"]
        time.sleep(poll_interval)
    return None
