import inspect

import job_match_agent
import pytest
from jobsuche_client import JobsucheClient
from mcp import Client
from mcp.server import MCPServer
from mcp.types import TextContent

import job_match_mcp


def test_imports() -> None:
    assert job_match_mcp.__name__ == "job_match_mcp"
    assert job_match_agent.__name__ == "job_match_agent"
    assert inspect.isclass(JobsucheClient)


@pytest.mark.anyio
async def test_in_memory_round_trip() -> None:
    server = MCPServer("smoke")

    @server.tool()
    def add(a: int, b: int) -> int:
        """Add two numbers."""
        return a + b

    async with Client(server) as client:
        listed = await client.list_tools()
        assert [tool.name for tool in listed.tools] == ["add"]

        result = await client.call_tool("add", {"a": 2, "b": 3})
        assert not result.is_error
        assert len(result.content) == 1
        block = result.content[0]
        assert isinstance(block, TextContent)
        assert block.text == "5"
