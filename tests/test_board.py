from pathlib import Path

import pytest
from fakes import FakeBoard
from mcp import Client

from job_match_mcp import board as board_module
from job_match_mcp.board import default_board
from job_match_mcp.limits import BA_MAX_RETRIES, BA_TIMEOUT_S
from job_match_mcp.server import build_server
from job_match_mcp.store import ProfileStore


@pytest.mark.anyio
async def test_board_opens_with_the_session_and_closes_after(tmp_path: Path) -> None:
    board = FakeBoard()
    server = build_server(ProfileStore(tmp_path / "profile.json"), lambda: board)
    assert not board.opened
    async with Client(server) as client:
        assert board.opened
        assert not board.closed
        await client.list_tools()
    assert board.closed


def test_default_board_has_explicit_timeout_and_one_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made: list[dict[str, float | int]] = []

    def fake_client(*, timeout: float, max_retries: int) -> FakeBoard:
        made.append({"timeout": timeout, "max_retries": max_retries})
        return FakeBoard()

    monkeypatch.setattr(board_module, "JobsucheClient", fake_client)
    assert isinstance(default_board(), FakeBoard)
    assert made == [{"timeout": BA_TIMEOUT_S, "max_retries": BA_MAX_RETRIES}]
    assert (BA_TIMEOUT_S, BA_MAX_RETRIES) == (10.0, 1)
