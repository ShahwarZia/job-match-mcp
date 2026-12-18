import base64
import gzip
import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from jobsuche_client import JobsucheClient, JobsucheError
from jobsuche_client.client import BASE_URL, DETAILS_PATH, SEARCH_PATH

from job_match_mcp.record import (
    RECORD_ADS,
    CaptureTransport,
    RecordError,
    new_folder,
    record,
)
from job_match_mcp.replay import replay_board

FIXTURES = Path(__file__).parent / "fixtures" / "ba"
REF = "13645-283946-S"
SEARCH = "/" + BASE_URL.split("/", 3)[3] + SEARCH_PATH
DETAILS = "/" + BASE_URL.split("/", 3)[3] + DETAILS_PATH.removesuffix("{encoded}")

type Answer = Callable[[httpx.Request], httpx.Response]


def search_body(refs: list[str]) -> bytes:
    """A raw v6 search response listing ``refs``, fictional."""
    jobs = [
        {
            "referenznummer": ref,
            "stellenangebotsTitel": f"Job {ref}",
            "firma": "Muster GmbH",
            "stellenangebotsart": "ARBEIT",
        }
        for ref in refs
    ]
    data = {"ergebnisliste": jobs, "maxErgebnisse": len(jobs), "page": 1, "size": 30}
    return json.dumps(data).encode()


def details_body(ref: str) -> bytes:
    data = {
        "referenznummer": ref,
        "stellenangebotsTitel": f"Job {ref}",
        "firma": "Muster GmbH",
        "stellenangebotsart": "ARBEIT",
    }
    return json.dumps(data).encode()


def ba(
    search: bytes | int, details: dict[str, bytes | int]
) -> tuple[Answer, list[str]]:
    """A fake BA: the search answers ``search`` (a body or a status), details
    by ref (an unlisted ref is 404). Returns the handler and the details refs
    asked for."""
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == SEARCH:
            if isinstance(search, int):
                return httpx.Response(search)
            return httpx.Response(200, content=search)
        ref = base64.b64decode(path.removeprefix(DETAILS)).decode()
        asked.append(ref)
        body = details.get(ref, 404)
        if isinstance(body, int):
            return httpx.Response(body)
        return httpx.Response(200, content=body)

    return answer, asked


async def run(answer: Answer, folder: Path) -> object:
    capture = CaptureTransport(httpx.MockTransport(answer))
    async with JobsucheClient(transport=capture, max_retries=0) as client:
        return await record(
            client, capture, folder, what="Python", where="Kiel", radius_km=25
        )


@pytest.mark.anyio
async def test_raw_bodies_are_saved_unchanged(tmp_path: Path) -> None:
    search = (FIXTURES / "search_v6_arbeit.json").read_bytes()
    details = (FIXTURES / "details_v4.json").read_bytes()
    answer, _ = ba(search, {REF: details})
    folder = tmp_path / "replay" / "kiel"
    recorded = await run(answer, folder)
    assert (folder / "search.json").read_bytes() == search
    assert (folder / "details" / f"{REF}.json").read_bytes() == details
    assert [path.name for path in (folder / "details").iterdir()] == [f"{REF}.json"]
    # 27 found, all tried (one real ref has a dot: "19047-k61473.2021-S"):
    # 1 saved, 26 gone.
    assert recorded.__dict__ == {
        "folder": folder,
        "found": 27,
        "saved": 1,
        "gone": 26,
        "failed": 0,
        "skipped": 0,
    }


@pytest.mark.anyio
async def test_the_recording_replays(tmp_path: Path) -> None:
    search = (FIXTURES / "search_v6_arbeit.json").read_bytes()
    answer, _ = ba(search, {REF: (FIXTURES / "details_v4.json").read_bytes()})
    folder = tmp_path / "kiel"
    await run(answer, folder)
    async with replay_board(folder)() as board:
        assert (await board.search("anything")).total == 27
        assert (await board.details(REF)).employer == "Cs2 ITEC"


@pytest.mark.anyio
async def test_at_most_30_refs_and_each_once(tmp_path: Path) -> None:
    refs = [f"99999-{index:06d}-S" for index in range(35)]
    listed = [refs[0], *refs]  # the first ref twice
    answer, asked = ba(search_body(listed), {ref: details_body(ref) for ref in refs})
    recorded = await run(answer, tmp_path / "many")
    # The first 30 listed are tried: refs[0] once, then refs[1] to refs[28].
    assert asked == refs[:29]
    assert len(asked) <= RECORD_ADS
    assert len(list((tmp_path / "many" / "details").iterdir())) == 29
    assert recorded.__dict__["saved"] == 29


@pytest.mark.anyio
async def test_bad_refs_are_skipped_and_failures_counted(tmp_path: Path) -> None:
    refs = ["../evil", "99999-000001-S", "99999-000002-S", "a/b", "99999-000003-S"]
    # "../evil" starts with a dot and "a/b" has a slash: both skipped.
    answer, asked = ba(
        search_body(refs),
        {"99999-000001-S": details_body("99999-000001-S"), "99999-000003-S": 500},
    )
    folder = tmp_path / "mixed"
    recorded = await run(answer, folder)
    assert asked == ["99999-000001-S", "99999-000002-S", "99999-000003-S"]
    assert recorded.__dict__ == {
        "folder": folder,
        "found": 5,
        "saved": 1,
        "gone": 1,
        "failed": 1,
        "skipped": 2,
    }
    assert sorted(path.name for path in folder.rglob("*")) == [
        "99999-000001-S.json",
        "details",
        "search.json",
    ]


@pytest.mark.parametrize("status", [404, 500])
@pytest.mark.anyio
async def test_a_failed_search_writes_nothing(tmp_path: Path, status: int) -> None:
    answer, asked = ba(status, {})
    folder = tmp_path / "failed"
    with pytest.raises(JobsucheError):
        await run(answer, folder)
    assert not folder.exists()
    assert asked == []


@pytest.mark.anyio
async def test_gzip_bodies_are_saved_decoded(tmp_path: Path) -> None:
    search = (FIXTURES / "search_v6_arbeit.json").read_bytes()

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == SEARCH:
            return httpx.Response(
                200,
                content=gzip.compress(search),
                headers={
                    "content-encoding": "gzip",
                    "content-type": "application/json",
                },
            )
        return httpx.Response(404)

    folder = tmp_path / "gzip"
    recorded = await run(answer, folder)
    assert (folder / "search.json").read_bytes() == search
    assert recorded.__dict__["found"] == 27


@pytest.mark.anyio
async def test_a_folder_that_exists_is_never_replaced(tmp_path: Path) -> None:
    folder = tmp_path / "kiel"
    folder.mkdir()
    (folder / "search.json").write_bytes(b"mine")
    with pytest.raises(RecordError, match="exists already"):
        new_folder(tmp_path, "kiel")
    # Also at the end of a run: the folder appeared while it was recording.
    answer, _ = ba(search_body([]), {})
    with pytest.raises(FileExistsError):
        await run(answer, folder)
    assert (folder / "search.json").read_bytes() == b"mine"


@pytest.mark.parametrize("name", ["", ".", "..", "../x", "a/b", "/abs", "-x", "a b"])
def test_bad_folder_names_are_refused(tmp_path: Path, name: str) -> None:
    with pytest.raises(RecordError, match="not a folder name"):
        new_folder(tmp_path, name)


def test_a_good_folder_name(tmp_path: Path) -> None:
    assert new_folder(tmp_path, "20261218-0930_kiel") == tmp_path / "20261218-0930_kiel"
