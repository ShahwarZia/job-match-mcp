import base64
from pathlib import Path

import httpx
import pytest
from jobsuche_client import JobsucheClient, JobsucheError
from jobsuche_client.client import BASE_URL

from job_match_mcp.replay import (
    ReplayTransport,
    replay_board,
    replay_problem,
)

FIXTURES = Path(__file__).parent / "fixtures" / "ba"
REF = "13645-283946-S"  # the ad in details_v4.json


@pytest.fixture
def folder(replay_folder: Path) -> Path:
    return replay_folder


def client(folder: Path) -> JobsucheClient:
    return JobsucheClient(transport=ReplayTransport(folder), max_retries=0)


async def details_status(folder: Path, ref: str) -> int | None:
    async with client(folder) as board:
        with pytest.raises(JobsucheError) as caught:
            await board.details(ref)
    return caught.value.status_code


async def raw_status(folder: Path, path: str) -> int:
    request = httpx.Request("GET", BASE_URL + path)
    response = await ReplayTransport(folder).handle_async_request(request)
    return response.status_code


@pytest.mark.anyio
async def test_search_serves_search_json_for_every_search(folder: Path) -> None:
    async with client(folder) as board:
        first = await board.search("Python", "Kiel", radius_km=25)
        second = await board.search("Koch", "München", radius_km=5, size=10)
    assert first.total == second.total == 27
    assert first.jobs[0].reference_number == REF


@pytest.mark.anyio
async def test_details_serves_the_refs_file(folder: Path) -> None:
    async with client(folder) as board:
        details = await board.details(REF)
    assert details.reference_number == REF
    assert details.employer == "Cs2 ITEC"


@pytest.mark.anyio
async def test_raw_bytes_are_served_unchanged(folder: Path) -> None:
    encoded = base64.b64encode(REF.encode()).decode()
    request = httpx.Request("GET", f"{BASE_URL}/pc/v4/jobdetails/{encoded}")
    response = await ReplayTransport(folder).handle_async_request(request)
    assert response.status_code == 200
    assert response.content == (FIXTURES / "details_v4.json").read_bytes()


@pytest.mark.anyio
async def test_a_ref_with_a_dot_is_served(folder: Path) -> None:
    ref = "19047-k61473.2021-S"  # a real BA ref, from the recorded search
    body = (FIXTURES / "details_v4.json").read_text(encoding="utf-8")
    (folder / "details" / f"{ref}.json").write_text(
        body.replace(REF, ref), encoding="utf-8"
    )
    async with client(folder) as board:
        details = await board.details(ref)
    assert details.reference_number == ref


@pytest.mark.parametrize("ref", [".", "..", ".env", "..x", ".hidden-S"])
@pytest.mark.anyio
async def test_a_ref_starting_with_a_dot_is_404(folder: Path, ref: str) -> None:
    # Each would name a real file if it were served.
    (folder / "details" / f"{ref}.json").write_text("{}", encoding="utf-8")
    assert await details_status(folder, ref) == 404


@pytest.mark.parametrize(
    "ref",
    [
        "99999-000404-S",  # well formed, no file
        "../search",
        "../../../../etc/passwd",
        "/etc/passwd",
        "..%2Fsearch",
        "details/13645-283946-S",
        "13645-283946-S.json",
        "A" * 41,
        "Zürich-1",  # not ASCII
    ],
)
@pytest.mark.anyio
async def test_bad_or_unknown_ref_is_404(folder: Path, ref: str) -> None:
    assert await details_status(folder, ref) == 404


@pytest.mark.parametrize(
    "path",
    [
        "/pc/v4/jobdetails/..%2Fsearch.json",  # an encoded slash
        "/pc/v4/jobdetails/Li4vc2VhcmNo/x",  # two segments
        "/pc/v4/jobdetails/!!!",  # not base64
        "/pc/v4/jobdetails/",  # no ref
        "/pc/v5/jobs",
        "/pc/v6/jobs/extra",
        "/../search.json",
        "/search.json",
    ],
)
@pytest.mark.anyio
async def test_other_paths_are_404(folder: Path, path: str) -> None:
    assert await raw_status(folder, path) == 404


@pytest.mark.anyio
async def test_a_link_out_of_the_folder_is_404(folder: Path, tmp_path: Path) -> None:
    secret = tmp_path / "secret.json"
    secret.write_text("{}", encoding="utf-8")
    (folder / "details" / "99999-000001-S.json").symlink_to(secret)
    assert await details_status(folder, "99999-000001-S") == 404


@pytest.mark.anyio
async def test_a_linked_details_folder_is_404(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / f"{REF}.json").write_bytes((FIXTURES / "details_v4.json").read_bytes())
    folder = tmp_path / "replay"
    folder.mkdir()
    (folder / "search.json").write_bytes(b"{}")
    (folder / "details").symlink_to(outside)
    assert await details_status(folder, REF) == 404


@pytest.mark.anyio
async def test_missing_search_json_is_404(folder: Path) -> None:
    (folder / "search.json").unlink()
    async with client(folder) as board:
        with pytest.raises(JobsucheError) as caught:
            await board.search("Python", "Kiel")
    assert caught.value.status_code == 404


def test_replay_problem(folder: Path, tmp_path: Path) -> None:
    assert replay_problem(folder) is None
    nowhere = tmp_path / "nowhere"
    assert replay_problem(nowhere) == f"{nowhere} is not a folder"
    (folder / "search.json").unlink()
    assert replay_problem(folder) == f"{folder} has no search.json"
    file = tmp_path / "file"
    file.write_text("x", encoding="utf-8")
    assert replay_problem(file) == f"{file} is not a folder"


@pytest.mark.anyio
async def test_replay_board_answers_from_the_folder(folder: Path) -> None:
    async with replay_board(folder)() as board:
        result = await board.search("Python", "Kiel")
    assert result.total == 27
