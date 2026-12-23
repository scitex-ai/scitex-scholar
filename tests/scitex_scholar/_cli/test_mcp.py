"""``scitex-scholar mcp start`` must answer a real MCP client."""

from __future__ import annotations

import asyncio
import os
import sys

import pytest

fastmcp = pytest.importorskip("fastmcp")

from fastmcp.client.transports import StdioTransport

from scitex_scholar._mcp.all_handlers import __all__ as handler_names


async def _tools_of_started_server() -> set[str]:
    transport = StdioTransport(
        command=sys.executable,
        args=["-m", "scitex_scholar", "mcp", "start"],
        env=dict(os.environ),
    )
    async with fastmcp.Client(transport, init_timeout=60) as client:
        return {tool.name for tool in await client.list_tools()}


def test_the_started_server_offers_every_listed_tool():
    # Arrange
    listed = {"scholar_" + name.removesuffix("_handler") for name in handler_names}
    # Act
    offered = asyncio.run(_tools_of_started_server())
    # Assert
    assert listed <= offered
