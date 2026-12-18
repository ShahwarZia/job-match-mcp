import sys
from pathlib import Path
from typing import Any

import anyio
import pytest
from job_match_agent.profile import DEFAULT_RADIUS_KM, Profile
from mcp import Client, StdioServerParameters
from mcp.server import MCPServer
from mcp.types import CallToolResult, TextContent

from job_match_mcp.messages import INSTRUCTIONS, NO_PROFILE_STEP
from job_match_mcp.server import SERVER_NAME, build_server, main
from job_match_mcp.store import ProfileStore

STDIO_TIMEOUT_S = 30


@pytest.fixture
def store(tmp_path: Path) -> ProfileStore:
    return ProfileStore(tmp_path / "data" / "profile.json")


def text_of(result: CallToolResult) -> str:
    assert len(result.content) == 1
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


def as_args(profile: Profile) -> dict[str, Any]:
    # Any: the tool arguments are JSON, as a client sends them.
    return profile.model_dump(mode="json")


@pytest.mark.anyio
async def test_list_tools_and_instructions(store: ProfileStore) -> None:
    async with Client(build_server(store)) as client:
        assert client.instructions == INSTRUCTIONS
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert set(tools) == {"get_profile", "save_profile", "find_jobs", "get_job"}

    get = tools["get_profile"]
    assert get.input_schema["properties"] == {}
    assert get.output_schema is not None
    assert set(get.output_schema["properties"]) == {"profile", "next_step"}
    assert get.annotations is not None
    assert get.annotations.read_only_hint is True
    assert get.description is not None
    assert "first" in get.description

    save = tools["save_profile"]
    properties = save.input_schema["properties"]
    assert set(properties) == {"profile", "replace"}
    assert properties["replace"]["type"] == "boolean"
    assert properties["replace"]["default"] is False
    assert save.input_schema["required"] == ["profile"]
    assert save.annotations is not None
    assert save.annotations.read_only_hint is False
    assert save.annotations.destructive_hint is True
    assert save.description is not None
    assert "confirmation" in save.description


@pytest.mark.anyio
async def test_get_profile_without_a_file(store: ProfileStore) -> None:
    async with Client(build_server(store)) as client:
        result = await client.call_tool("get_profile", {})
    assert not result.is_error
    assert result.structured_content == {"profile": None, "next_step": NO_PROFILE_STEP}
    assert "attach their CV (PDF or DOCX)" in NO_PROFILE_STEP
    assert f"radius_km {DEFAULT_RADIUS_KM}" in NO_PROFILE_STEP
    assert not store.path.exists()


@pytest.mark.anyio
async def test_get_profile_with_a_damaged_file(store: ProfileStore) -> None:
    store.path.parent.mkdir(parents=True)
    store.path.write_text('{"version": 1, "city": "SECRET-CITY"}', encoding="utf-8")
    async with Client(build_server(store)) as client:
        result = await client.call_tool("get_profile", {})
    assert result.is_error
    text = text_of(result)
    assert "SECRET-CITY" not in text
    assert "search_terms" in text
    assert "replace=true" in text


@pytest.mark.anyio
async def test_save_then_get(store: ProfileStore, profile: Profile) -> None:
    async with Client(build_server(store)) as client:
        saved = await client.call_tool("save_profile", {"profile": as_args(profile)})
        got = await client.call_tool("get_profile", {})
    assert not saved.is_error
    assert text_of(saved) == f"Profile saved to {store.path}."
    assert store.path.is_file()
    assert not got.is_error
    assert got.structured_content == {"profile": as_args(profile), "next_step": None}
    assert store.load() == profile


@pytest.mark.anyio
async def test_save_refuses_then_replaces(
    store: ProfileStore, profile: Profile
) -> None:
    store.save(profile, replace=False)
    before = store.path.read_bytes()
    other = profile.model_copy(update={"city": "Hamburg"})
    async with Client(build_server(store)) as client:
        refused = await client.call_tool("save_profile", {"profile": as_args(other)})
        assert refused.is_error
        assert "replace=true" in text_of(refused)
        assert store.path.read_bytes() == before

        replaced = await client.call_tool(
            "save_profile", {"profile": as_args(other), "replace": True}
        )
    assert not replaced.is_error
    assert store.load() == other


@pytest.mark.parametrize(
    "change", [{"version": 2}, {"search_terms": []}, {"nickname": "Al"}]
)
@pytest.mark.anyio
async def test_invalid_profile_is_rejected(
    store: ProfileStore, profile: Profile, change: dict[str, Any]
) -> None:
    # Any: a JSON value of any type, as a client may send.
    async with Client(build_server(store)) as client:
        result = await client.call_tool(
            "save_profile", {"profile": as_args(profile) | change}
        )
    assert result.is_error
    assert not store.path.parent.exists()


@pytest.mark.anyio
async def test_save_write_failure(tmp_path: Path, profile: Profile) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("not a folder", encoding="utf-8")
    store = ProfileStore(blocker / "profile.json")
    async with Client(build_server(store)) as client:
        result = await client.call_tool("save_profile", {"profile": as_args(profile)})
    assert result.is_error
    assert "cannot write the file" in text_of(result)


def test_main_runs_over_stdio(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[tuple[str, str]] = []

    def fake_run(self: MCPServer, transport: str) -> None:
        calls.append((self.name, transport))

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(MCPServer, "run", fake_run)
    main()
    assert calls == [(SERVER_NAME, "stdio")]


@pytest.mark.anyio
async def test_stdio_subprocess(tmp_path: Path) -> None:
    # Same interpreter, so the same venv locally and in CI. A stray print to
    # stdout would break the JSON-RPC stream and fail this test.
    params = StdioServerParameters(
        command=sys.executable,
        args=["-c", "from job_match_mcp.server import main; main()"],
        env={"XDG_DATA_HOME": str(tmp_path)},
    )
    with anyio.fail_after(STDIO_TIMEOUT_S):
        async with Client(params) as client:
            result = await client.call_tool("get_profile", {})
    assert not result.is_error
    assert result.structured_content == {"profile": None, "next_step": NO_PROFILE_STEP}
    assert not (tmp_path / "job-match-mcp").exists()
