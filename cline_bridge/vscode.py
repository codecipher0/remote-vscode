"""Launch VS Code and pin a per-project Remote Control port."""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import time
import zlib
from pathlib import Path

PORT_BASE = 20000
PORT_RANGE = 10000


def deterministic_port(dir_path: Path) -> int:
    """Stable port derived from the absolute directory path.

    Remote Control's docs recommend pinning a per-workspace port when more
    than one VS Code window may be running; hashing the path keeps different
    projects on different, reproducible ports without any shared state.
    """
    key = str(dir_path.resolve()).lower().encode("utf-8")
    return PORT_BASE + (zlib.crc32(key) % PORT_RANGE)


def ensure_workspace_port(dir_path: Path) -> int:
    """Make sure .vscode/settings.json pins remoteControl.port; return it."""
    vscode_dir = dir_path / ".vscode"
    settings_path = vscode_dir / "settings.json"

    settings: dict = {}
    if settings_path.exists():
        raw = settings_path.read_text(encoding="utf-8")
        try:
            settings = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"{settings_path} isn't valid JSON ({exc}). "
                "Add \"remoteControl.port\" to it by hand, or fix/remove "
                "the file and re-run."
            ) from exc

    existing = settings.get("remoteControl.port")
    if isinstance(existing, int):
        return existing

    port = deterministic_port(dir_path)
    settings["remoteControl.port"] = port
    vscode_dir.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    return port


def is_port_open(port: int, host: str = "127.0.0.1", timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _code_command() -> list[str]:
    exe = shutil.which("code") or shutil.which("code.cmd")
    if exe:
        return [exe]
    # Fall back to a shell-resolved invocation (covers Windows PATH quirks
    # where "code" is a shim only visible to cmd.exe/PowerShell).
    return ["code"]


def launch_vscode(dir_path: Path, new_window: bool = True) -> None:
    cmd = _code_command() + (["-n"] if new_window else []) + [str(dir_path)]
    subprocess.run(cmd, check=True, shell=(cmd[0] == "code"))


def open_project(dir_path: Path, wait_timeout: float = 180.0) -> int:
    """Ensure a VS Code window is open on dir_path with Remote Control reachable.

    Returns the port the window's Remote Control server is listening on.
    Reuses an already-running window for this exact directory when possible
    (detected via the pinned port already being reachable); otherwise opens
    a brand new window rather than risking `-r` hijacking an unrelated one.
    """
    dir_path = dir_path.resolve()
    if not dir_path.is_dir():
        raise NotADirectoryError(f"{dir_path} is not a directory")

    port = ensure_workspace_port(dir_path)

    if is_port_open(port):
        return port

    launch_vscode(dir_path, new_window=True)

    deadline = time.monotonic() + wait_timeout
    while time.monotonic() < deadline:
        if is_port_open(port):
            return port
        time.sleep(1)

    raise TimeoutError(
        f"VS Code opened but Remote Control never came up on port {port} "
        f"within {wait_timeout:.0f}s. Is the 'eliostruyf.vscode-remote-control' "
        "extension installed and enabled?"
    )
