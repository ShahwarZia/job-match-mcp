"""The tools over a real JobsucheClient, answered by recorded BA responses.

``tests/fixtures/ba/`` are byte-identical copies of job-match-agent's recorded
fixtures: refresh them only by copying, never edit them.
"""

import base64
from pathlib import Path

import httpx
import pytest
from job_match_agent.pipeline import ba_link
from job_match_agent.profile import Profile
from jobsuche_client import JobsucheClient
from mcp import Client

from job_match_mcp.results import JobAd, JobsFound
from job_match_mcp.server import build_server
from job_match_mcp.store import ProfileStore

FIXTURES = Path(__file__).parent / "fixtures" / "ba"
SEARCH_PATH = "/jobboerse/jobsuche-service/pc/v6/jobs"
DETAILS_PREFIX = "/jobboerse/jobsuche-service/pc/v4/jobdetails/"
RECORDED_REF = "13645-283946-S"  # the one ad in details_v4.json


def recorded_ba(requests: list[httpx.Request]) -> httpx.MockTransport:
    """The search fixture for every search, the details fixture for its ref,
    404 for every other ref."""

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        path = request.url.path
        if path == SEARCH_PATH:
            body = (FIXTURES / "search_v6_arbeit.json").read_bytes()
            return httpx.Response(200, content=body)
        assert path.startswith(DETAILS_PREFIX)
        ref = base64.b64decode(path.removeprefix(DETAILS_PREFIX)).decode()
        if ref == RECORDED_REF:
            body = (FIXTURES / "details_v4.json").read_bytes()
            return httpx.Response(200, content=body)
        return httpx.Response(404)

    return httpx.MockTransport(answer)


@pytest.mark.anyio
async def test_find_jobs_and_get_job_over_recorded_responses(
    tmp_path: Path, profile: Profile
) -> None:
    store = ProfileStore(tmp_path / "profile.json")
    store.save(profile, replace=False)
    requests: list[httpx.Request] = []

    def board() -> JobsucheClient:
        return JobsucheClient(transport=recorded_ba(requests), max_retries=0)

    async with Client(build_server(store, board)) as client:
        found = await client.call_tool(
            "find_jobs", {"search_terms": ["Python"], "where": "Kiel"}
        )
        got = await client.call_tool("get_job", {"ref": RECORDED_REF})

    assert dict(requests[0].url.params) == {
        "was": "Python",
        "wo": "Kiel",
        "umkreis": "25",
        "angebotsart": "1",
        "page": "1",
        "size": "25",
    }

    assert not found.is_error
    jobs = JobsFound.model_validate(found.structured_content)
    # The fixture lists 27 jobs; 25 are kept, and only one has recorded
    # details: the rest answer 404 and count as gone.
    counts = jobs.counts
    assert (counts.searches, counts.failed_searches, counts.found) == (1, 0, 25)
    assert (counts.read, counts.failed, counts.gone, counts.not_read) == (1, 0, 24, 0)
    assert len(jobs.jobs) == 1
    job = jobs.jobs[0]
    assert job.ref == RECORDED_REF
    assert job.title == "Softwareentwickler / Test Engineer C++ und Python (m/w/d)"
    assert job.employer == "Cs2 ITEC"
    assert job.city == "Kiel"
    assert job.skill_hits == ["Python"]
    assert job.prescore == "1 of 4"
    languages = [
        (lang.language, lang.required_level, lang.verdict) for lang in job.languages
    ]
    assert languages == [("German", "B2", "ok"), ("English", "B2", "ok")]
    assert job.link == ba_link(RECORDED_REF)

    assert not got.is_error
    ad = JobAd.model_validate(got.structured_content)
    assert ad.title == job.title
    assert ad.external_url is not None
    assert ad.external_url.startswith("https://www.get-in-engineering.de/")
    assert {lang.sentence for lang in ad.languages} == {
        "Gute Deutsch- und Englischkenntnisse in Wort und Schrift"
    }
    assert ad.ad_text.startswith(f"{job.title}\n## Diese Aufgaben warten auf Sie:\n")
    assert ad.truncated is False
