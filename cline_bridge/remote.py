"""Thin client for the 'Remote Control' VS Code extension's WebSocket protocol.

Protocol (reverse-engineered from eliostruyf.vscode-remote-control 1.9.0):
each message is a JSON object {"command": <vscode command id>, "args": [...]}.
The extension calls vscode.commands.executeCommand(command, ...args) and, if
the command returns a truthy value, sends it back as a JSON string. There is
no authentication and no request/response id to match replies to requests -
callers that care about a value must send one command at a time and read the
next frame before sending the next.
"""

from __future__ import annotations

import json
from typing import Any

import websocket  # websocket-client


class RemoteControlClient:
    def __init__(self, port: int, host: str = "127.0.0.1", timeout: float = 5.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self._ws: websocket.WebSocket | None = None

    def __enter__(self) -> "RemoteControlClient":
        self._ws = websocket.create_connection(
            f"ws://{self.host}:{self.port}", timeout=self.timeout
        )
        return self

    def __exit__(self, *exc) -> None:
        if self._ws is not None:
            self._ws.close()
            self._ws = None

    def send(
        self, command: str, args: list[Any] | None = None, read_response: bool = False
    ) -> Any:
        if self._ws is None:
            raise RuntimeError("RemoteControlClient used outside a `with` block")
        payload = json.dumps({"command": command, "args": args or []})
        self._ws.send(payload)
        if not read_response:
            return None
        try:
            raw = self._ws.recv()
        except websocket.WebSocketTimeoutException:
            return None
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return raw
