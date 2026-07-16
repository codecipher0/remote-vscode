from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import cline, tasks, vscode


def cmd_open(args: argparse.Namespace) -> int:
    dir_path = Path(args.dir)
    port = vscode.open_project(dir_path, wait_timeout=args.timeout)
    print(f"VS Code is open on {dir_path.resolve()} (Remote Control port {port})")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    dir_path = Path(args.dir).resolve()
    port = vscode.ensure_workspace_port(dir_path)
    reachable = vscode.is_port_open(port)
    print(f"dir:      {dir_path}")
    print(f"port:     {port}")
    print(f"reachable: {reachable}")
    return 0 if reachable else 1


def cmd_analyze(args: argparse.Namespace) -> int:
    dir_path = Path(args.dir)

    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    elif args.prompt:
        prompt = args.prompt
    else:
        if sys.stdin.isatty():
            print("error: provide --prompt, --prompt-file, or pipe a prompt on stdin", file=sys.stderr)
            return 2
        prompt = sys.stdin.read()

    if not prompt.strip():
        print("error: prompt is empty", file=sys.stderr)
        return 2

    print(f"Opening VS Code on {dir_path.resolve()} ...")
    port = vscode.open_project(dir_path, wait_timeout=args.open_timeout)

    print(f"Sending task to Cline (mode={args.mode}) ...")
    sent_at = cline.trigger_task(port, dir_path.resolve(), prompt, mode=args.mode)

    if not args.wait:
        print("Task sent. Watch the Cline panel in the opened VS Code window.")
        return 0

    print("Waiting for the new task to appear in Cline's history ...")
    task_id = tasks.find_new_task(sent_at)
    if task_id is None:
        print("error: never saw a new Cline task appear (check the VS Code window / API key config)", file=sys.stderr)
        return 1

    print(f"Task {task_id} started. Waiting up to {args.wait_timeout:.0f}s for it to finish ...")
    result = tasks.wait_for_completion(task_id, timeout=args.wait_timeout)
    if result is None:
        print(f"error: task {task_id} did not complete within {args.wait_timeout:.0f}s", file=sys.stderr)
        return 1

    print()
    print(result)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cline-bridge",
        description="Open VS Code and drive the Cline extension from the command line.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_open = sub.add_parser("open", help="Open (or reuse) a VS Code window on a directory")
    p_open.add_argument("--dir", required=True, help="Target directory")
    p_open.add_argument("--timeout", type=float, default=180.0, help="Seconds to wait for VS Code to become reachable")
    p_open.set_defaults(func=cmd_open)

    p_status = sub.add_parser("status", help="Check whether a directory's VS Code window is reachable")
    p_status.add_argument("--dir", required=True)
    p_status.set_defaults(func=cmd_status)

    p_analyze = sub.add_parser("analyze", help="Send a prompt to Cline for analysis")
    p_analyze.add_argument("--dir", required=True, help="Target directory (opened in VS Code if not already)")
    p_analyze.add_argument("--prompt", help="The analysis prompt text")
    p_analyze.add_argument("--prompt-file", help="Read the prompt from a file instead of --prompt")
    p_analyze.add_argument(
        "--mode",
        choices=sorted(cline.COMMANDS),
        default="explain",
        help="Which Cline code-action command to invoke (default: explain)",
    )
    p_analyze.add_argument("--open-timeout", type=float, default=180.0, help="Seconds to wait for VS Code to open")
    p_analyze.add_argument("--wait", action="store_true", help="Wait for Cline to finish and print its answer")
    p_analyze.add_argument("--wait-timeout", type=float, default=300.0, help="Seconds to wait for completion with --wait")
    p_analyze.set_defaults(func=cmd_analyze)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (TimeoutError, NotADirectoryError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
