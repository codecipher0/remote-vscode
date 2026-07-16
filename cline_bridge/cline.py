"""Start a real Cline task from arbitrary text via the Remote Control bridge.

Cline's own commands (cline.explainCode / improveCode / fixWithCline) ignore
any argument object passed to them over Remote Control and instead re-derive
their prompt from whatever text is currently selected in the active editor
(verified empirically - see README.md). So to hand Cline
an arbitrary prompt we write it to a file inside the opened project, open
that file, select all its text, then invoke one of those commands. Cline
wraps the selection in a fixed template (e.g. "Explain the following code
from X:\n```\n...\n```") but treats the content as instructions fine since
it's just text to an LLM.
"""

from __future__ import annotations

import time
from pathlib import Path

from .remote import RemoteControlClient

COMMANDS = {
    "explain": "cline.explainCode",
    "improve": "cline.improveCode",
    "fix": "cline.fixWithCline",
}

PROMPT_SUBDIR = ".cline_bridge"
PROMPT_MAX_AGE_SECONDS = 3600


def _ensure_gitignored(dir_path: Path) -> None:
    gitignore = dir_path / ".gitignore"
    entry = f"{PROMPT_SUBDIR}/"
    if gitignore.exists():
        content = gitignore.read_text(encoding="utf-8")
        if entry in content.splitlines():
            return
        gitignore.write_text(content.rstrip("\n") + f"\n{entry}\n", encoding="utf-8")
    else:
        gitignore.write_text(entry + "\n", encoding="utf-8")


def _cleanup_old_prompts(prompt_dir: Path) -> None:
    if not prompt_dir.is_dir():
        return
    cutoff = time.time() - PROMPT_MAX_AGE_SECONDS
    for entry in prompt_dir.glob("prompt_*.md"):
        try:
            if entry.stat().st_mtime < cutoff:
                entry.unlink()
        except OSError:
            pass


def _write_prompt_file(dir_path: Path, prompt: str) -> Path:
    prompt_dir = dir_path / PROMPT_SUBDIR
    prompt_dir.mkdir(parents=True, exist_ok=True)
    _cleanup_old_prompts(prompt_dir)
    _ensure_gitignored(dir_path)

    path = prompt_dir / f"prompt_{int(time.time() * 1000)}.md"
    path.write_text(prompt, encoding="utf-8")
    return path


def trigger_task(port: int, dir_path: Path, prompt: str, mode: str = "explain") -> float:
    """Start a new Cline task whose content is `prompt`.

    Returns the time.time() timestamp taken right before the task-creating
    command was sent, meant for tasks.find_new_task().
    """
    if mode not in COMMANDS:
        raise ValueError(f"mode must be one of {sorted(COMMANDS)}, got {mode!r}")

    prompt_file = _write_prompt_file(dir_path, prompt)

    with RemoteControlClient(port) as client:
        client.send("vscode.open", [str(prompt_file)])
        time.sleep(1.0)
        client.send("editor.action.selectAll")
        time.sleep(0.3)
        sent_at = time.time()
        client.send(COMMANDS[mode])

    return sent_at
