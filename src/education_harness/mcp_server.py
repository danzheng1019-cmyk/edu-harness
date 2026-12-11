"""Local stdio adapter using the official MCP Python SDK (v1)."""

from __future__ import annotations

from typing import Any

from .api import TOOLS, TraineeAPI


def register(server, api: TraineeAPI, name: str):
    def invoke(request_id: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return api.call(name, arguments or {}, request_id)

    server.tool(name=name, description=f"Education Harness v1: {name}. See the pilot tool guide.")(invoke)


def serve(api: TraineeAPI):
    from mcp.server.fastmcp import FastMCP

    with api.engine.db.connect() as conn:
        if conn.execute("SELECT 1 FROM curricula WHERE is_private=1").fetchone():
            raise PermissionError("The MCP pilot accepts synthetic databases only.")
    server = FastMCP("Education Harness pilot")
    for name in sorted(TOOLS):
        if name != "record_feedback":
            register(server, api, name)
    server.run(transport="stdio")
