from pathlib import Path
from typing import Any

import pytest
from fakes import ERROR_URL, Failure, FakeBoard, FakeClock, SearchCall, details, summary
from job_match_agent.budget import Budget
from job_match_agent.pipeline import Search, ba_link
from job_match_agent.profile import Profile
from mcp import Client
from mcp.types import CallToolResult, TextContent

from job_match_mcp.find import find_jobs
from job_match_mcp.limits import MAX_ADS, RESULTS_PER_SEARCH, TIME_BUDGET_S
from job_match_mcp.messages import BOARD_DOWN, NEEDS_PROFILE, NO_PLACE
from job_match_mcp.results import JobsFound
from job_match_mcp.server import build_server
from job_match_mcp.store import ProfileStore


@pytest.fixture
def store(tmp_path: Path, profile: Profile) -> ProfileStore:
    store = ProfileStore(tmp_path / "profile.json")
    store.save(profile, replace=False)
    return store


# Any: tool arguments are JSON values of any type, as a client sends them.
type Args = dict[str, Any]


async def call(
    store: ProfileStore,
    board: FakeBoard,
    args: Args | None = None,
    clock: FakeClock | None = None,
) -> CallToolResult:
    server = build_server(store, lambda: board, clock or FakeClock())
    async with Client(server) as client:
        return await client.call_tool("find_jobs", args or {})


async def found(
    store: ProfileStore,
    board: FakeBoard,
    args: Args | None = None,
    clock: FakeClock | None = None,
) -> JobsFound:
    result = await call(store, board, args, clock)
    assert not result.is_error, error_text(result)
    return JobsFound.model_validate(result.structured_content)


def error_text(result: CallToolResult) -> str:
    """The tool's message, without the SDK's "Error executing tool ...: "."""
    block = result.content[0]
    assert isinstance(block, TextContent)
    prefix = "Error executing tool find_jobs: "
    assert block.text.startswith(prefix)
    return block.text.removeprefix(prefix)


def refs(prefix: str, count: int) -> list[str]:
    return [f"{prefix}-{index}" for index in range(count)]


# Arguments


@pytest.mark.anyio
async def test_schema_shows_the_caps_and_no_ctx(store: ProfileStore) -> None:
    async with Client(build_server(store, FakeBoard)) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    tool = tools["find_jobs"]
    schema = tool.input_schema
    assert set(schema["properties"]) == {"search_terms", "where", "radius_km", "limit"}
    assert "required" not in schema
    terms = schema["properties"]["search_terms"]["anyOf"][0]
    assert (terms["minItems"], terms["maxItems"]) == (1, 4)
    assert (terms["items"]["minLength"], terms["items"]["maxLength"]) == (2, 80)
    where = schema["properties"]["where"]["anyOf"][0]
    assert (where["minLength"], where["maxLength"]) == (2, 60)
    limit = schema["properties"]["limit"]
    assert (limit["default"], limit["minimum"], limit["maximum"]) == (30, 1, 30)
    assert tool.description is not None
    assert "do not trust the order" in tool.description
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.open_world_hint is True


@pytest.mark.anyio
async def test_defaults_come_from_the_profile(tmp_path: Path, profile: Profile) -> None:
    store = ProfileStore(tmp_path / "profile.json")
    terms = ("Softwareentwickler", "Backend Entwickler", "Python", "SQL", "Docker")
    store.save(profile.model_copy(update={"search_terms": terms}), replace=False)
    board = FakeBoard()
    result = await found(store, board)
    assert board.search_calls == [
        SearchCall(term, "Kiel", 25, RESULTS_PER_SEARCH) for term in terms[:4]
    ]
    assert result.counts.searches == 4


@pytest.mark.anyio
async def test_arguments_override_the_profile(store: ProfileStore) -> None:
    board = FakeBoard()
    args = {"search_terms": [" Data Engineer "], "where": "Hamburg", "radius_km": 50}
    await found(store, board, args)
    assert board.search_calls == [
        SearchCall("Data Engineer", "Hamburg", 50, RESULTS_PER_SEARCH)
    ]


@pytest.mark.parametrize(
    "args",
    [
        {"search_terms": ["a" * 81]},
        {"search_terms": ["  a "]},  # stripped first, then too short
        {"search_terms": []},
        {"search_terms": ["Python", "SQL", "Docker", "Java", "Rust"]},
        {"where": "K" * 61},
        {"where": " K "},
        {"radius_km": 101},
        {"radius_km": -1},
        {"limit": 0},
        {"limit": 31},
    ],
)
@pytest.mark.anyio
async def test_caps_are_enforced(store: ProfileStore, args: Args) -> None:
    board = FakeBoard()
    result = await call(store, board, args)
    assert result.is_error
    assert board.search_calls == []


@pytest.mark.anyio
async def test_no_place_asks_for_one(tmp_path: Path, profile: Profile) -> None:
    store = ProfileStore(tmp_path / "profile.json")
    store.save(profile.model_copy(update={"city": None}), replace=False)
    board = FakeBoard()
    result = await call(store, board)
    assert result.is_error
    assert error_text(result) == NO_PLACE
    assert board.search_calls == []

    await found(store, board, {"where": "Lübeck"})
    assert {call.where for call in board.search_calls} == {"Lübeck"}


@pytest.mark.anyio
async def test_without_a_profile(tmp_path: Path) -> None:
    board = FakeBoard()
    result = await call(ProfileStore(tmp_path / "profile.json"), board)
    assert result.is_error
    assert error_text(result) == NEEDS_PROFILE
    assert board.search_calls == []


# Fetching


@pytest.mark.anyio
async def test_round_robin_and_the_ad_cap(store: ProfileStore) -> None:
    first, second = refs("A", 20), refs("B", 20)
    board = FakeBoard(
        searches={
            "Python": [summary(ref) for ref in first],
            "SQL": [summary(ref) for ref in [first[0], *second]],
        },
        ads={ref: details(ref) for ref in first + second},
    )
    result = await found(store, board, {"search_terms": ["Python", "SQL"]})
    # A-0 is in both lists and is read once; then the lists take turns.
    assert board.details_calls[:5] == ["A-0", "A-1", "B-0", "A-2", "B-1"]
    assert len(board.details_calls) == MAX_ADS
    assert len(set(board.details_calls)) == MAX_ADS
    assert result.counts.found == 40
    assert result.counts.read == MAX_ADS
    assert result.counts.not_read == 0


@pytest.mark.anyio
async def test_a_program_can_read_more(profile: Profile) -> None:
    first, second = refs("A", 60), refs("B", 60)
    board = FakeBoard(
        searches={
            "Python": [summary(ref) for ref in first],
            "SQL": [summary(ref) for ref in second],
        },
        ads={ref: details(ref) for ref in first + second},
    )
    result = await find_jobs(
        board,
        profile,
        [Search("Python", "Kiel", 25), Search("SQL", "Kiel", 25)],
        limit=80,
        budget=Budget(TIME_BUDGET_S, FakeClock()),
        results_per_search=50,
        max_ads=80,
    )
    assert {call.size for call in board.search_calls} == {50}
    assert (result.counts.found, result.counts.read, len(result.jobs)) == (100, 80, 80)
    assert result.counts.more_on_board == 20  # 10 of each search


@pytest.mark.anyio
async def test_more_on_board(store: ProfileStore) -> None:
    many = [summary(ref) for ref in refs("A", RESULTS_PER_SEARCH + 7)]
    board = FakeBoard(searches={"Python": many, "SQL": Failure(500)})
    result = await found(store, board, {"search_terms": ["Python", "SQL"]})
    assert result.counts.found == RESULTS_PER_SEARCH
    assert result.counts.more_on_board == 7


@pytest.mark.anyio
async def test_time_budget_stops_fetching(store: ProfileStore) -> None:
    clock = FakeClock(step=10.0)
    ads = refs("A", 10)
    board = FakeBoard(
        searches={"Python": [summary(ref) for ref in ads]},
        ads={ref: details(ref) for ref in ads},
        on_call=clock.tick,
    )
    result = await found(store, board, {"search_terms": ["Python"]}, clock)
    # The search ends at 10 s; fetches start at 10, 20, 30 and 40 s; at 50 s
    # the 45 s budget is spent.
    assert TIME_BUDGET_S == 45.0
    assert len(board.details_calls) == 4
    assert result.counts.read == 4
    assert result.counts.not_read == 6
    assert result.counts.read + result.counts.not_read == len(ads)


@pytest.mark.anyio
async def test_failed_search_and_gone_ad_are_counted(store: ProfileStore) -> None:
    board = FakeBoard(
        searches={
            "Python": Failure(500),
            "SQL": [summary("A-1"), summary("A-2"), summary("A-3")],
        },
        ads={"A-1": details("A-1"), "A-3": Failure(503)},  # A-2: 404
    )
    result = await found(store, board, {"search_terms": ["Python", "SQL"]})
    counts = result.counts
    assert (counts.searches, counts.failed_searches) == (2, 1)
    assert (counts.found, counts.read, counts.failed, counts.gone) == (3, 1, 1, 1)
    assert counts.read + counts.failed + counts.gone + counts.not_read == 3
    assert [job.ref for job in result.jobs] == ["A-1"]


@pytest.mark.anyio
async def test_every_ba_call_failing(store: ProfileStore) -> None:
    board = FakeBoard(searches={"Python": Failure(None), "SQL": Failure(502)})
    result = await call(store, board, {"search_terms": ["Python", "SQL"]})
    assert result.is_error
    assert error_text(result) == BOARD_DOWN
    assert ERROR_URL not in error_text(result)


@pytest.mark.anyio
async def test_every_fetch_failing_is_counted(store: ProfileStore) -> None:
    # The searches answered, so the board did respond: counts, not an error.
    board = FakeBoard(
        searches={"Python": [summary("A-1"), summary("A-2")]},
        ads={"A-1": Failure(None), "A-2": Failure(500)},
    )
    result = await found(store, board, {"search_terms": ["Python"]})
    assert (result.counts.read, result.counts.failed) == (0, 2)
    assert result.jobs == []


@pytest.mark.anyio
async def test_only_gone_ads_is_no_board_failure(store: ProfileStore) -> None:
    board = FakeBoard(searches={"Python": [summary("A-1")]})  # A-1: 404
    result = await found(store, board, {"search_terms": ["Python"]})
    assert (result.counts.read, result.counts.gone) == (0, 1)
    assert result.jobs == []


# Results


@pytest.mark.anyio
async def test_default_limit_returns_every_ad_read(store: ProfileStore) -> None:
    # A strong ad can have no hit: "Vue.js" is not the profile's "Vue 3".
    # Two searches of 20: one search keeps at most 25, the run reads 30.
    first, second = refs("A", 20), refs("B", 20)
    texts = {ref: "Python" for ref in first + second} | {"A-0": "Vue.js"}
    board = FakeBoard(
        searches={
            "Python": [summary(ref) for ref in first],
            "SQL": [summary(ref) for ref in second],
        },
        ads={ref: details(ref, description=text) for ref, text in texts.items()},
    )
    result = await found(store, board, {"search_terms": ["Python", "SQL"]})
    assert result.counts.read == MAX_ADS
    assert len(result.jobs) == MAX_ADS
    assert result.jobs[-1].ref == "A-0"  # no hit: last, but still there
    assert result.jobs[-1].skill_hits == []


@pytest.mark.anyio
async def test_prescore_order_and_limit(store: ProfileStore) -> None:
    texts = {
        "A-1": "Python",
        "A-2": "Python, SQL und Docker",
        "A-3": "SQL und Python",
        "A-4": "Docker und SQL",
    }
    board = FakeBoard(
        searches={"Python": [summary(ref) for ref in texts]},
        ads={ref: details(ref, description=text) for ref, text in texts.items()},
    )
    result = await found(store, board, {"search_terms": ["Python"], "limit": 3})
    # A-3 and A-4 tie at 2: they keep BA order.
    assert [job.ref for job in result.jobs] == ["A-2", "A-3", "A-4"]
    best = result.jobs[0]
    assert best.skill_hits == ["Python", "SQL", "Docker"]
    assert best.prescore == "3 of 4"
    assert best.link == ba_link("A-2")
    assert result.counts.read == 4


@pytest.mark.anyio
async def test_language_verdicts_and_city(store: ProfileStore) -> None:
    text = "Ihr Profil: Sehr gute Deutschkenntnisse und gute Französischkenntnisse."
    board = FakeBoard(
        searches={"Python": [summary("A-1")]},
        ads={"A-1": details("A-1", description=text, cities=("Hamburg", "Kiel"))},
    )
    result = await found(store, board, {"search_terms": ["Python"]})
    job = result.jobs[0]
    assert job.city == "Kiel"  # the searched place, not the first city
    languages = [
        (lang.language, lang.required_level, lang.optional, lang.verdict)
        for lang in job.languages
    ]
    assert languages == [("German", "C1", False, "ok"), ("French", "B2", False, "gap")]


@pytest.mark.anyio
async def test_control_and_bidi_characters_are_removed(store: ProfileStore) -> None:
    ad = details(
        "A-1",
        title="Entwickler\u202e(m/w/d)\x1b[31m",
        employer="Muster\x07 GmbH\u2066",
        cities=("Ki\x00el",),
    )
    board = FakeBoard(searches={"Python": [summary("A-1")]}, ads={"A-1": ad})
    result = await found(store, board, {"search_terms": ["Python"], "where": "Kiel"})
    job = result.jobs[0]
    assert job.title == "Entwickler(m/w/d)[31m"
    assert job.employer == "Muster GmbH"
    assert job.city == "Kiel"
