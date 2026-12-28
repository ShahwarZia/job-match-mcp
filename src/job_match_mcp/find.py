"""One find_jobs run: searches, every ad read, pre-score and language check.

The steps are job-match-agent's, in the order of its ``run_match`` up to the
pre-score; nothing here rates a job.
"""

from collections.abc import Sequence

from job_match_agent.board import JobBoard
from job_match_agent.budget import Budget
from job_match_agent.language import check_languages
from job_match_agent.output import clean
from job_match_agent.pipeline import (
    Prescored,
    Search,
    SearchEvent,
    ba_link,
    fetch_ads,
    found_refs,
    pick_refs,
    prescore_ads,
    ref_places,
    run_searches,
    top,
)
from job_match_agent.profile import Profile
from job_match_agent.tools import job_city

from job_match_mcp.limits import MAX_ADS, MAX_SEARCH_TERMS, RESULTS_PER_SEARCH
from job_match_mcp.results import (
    Counts,
    FoundJob,
    JobsFound,
    clean_city,
    language_fact,
)


class NoPlaceError(Exception):
    """Neither the call nor the profile names a place to search."""


class JobBoardDownError(Exception):
    """Every BA call of the run failed."""


def plan_searches(
    profile: Profile,
    search_terms: Sequence[str] | None,
    where: str | None,
    radius_km: int | None,
) -> list[Search]:
    """The searches of a run: the given values, else the profile's first
    search terms, its city and its radius."""
    place = where if where is not None else profile.city
    if place is None:
        raise NoPlaceError
    terms = (
        search_terms
        if search_terms is not None
        else profile.search_terms[:MAX_SEARCH_TERMS]
    )
    radius = radius_km if radius_km is not None else profile.radius_km
    return [Search(term, place, radius) for term in terms]


async def find_jobs(
    board: JobBoard,
    profile: Profile,
    searches: Sequence[Search],
    *,
    limit: int,
    budget: Budget,
    results_per_search: int = RESULTS_PER_SEARCH,
    max_ads: int = MAX_ADS,
) -> JobsFound:
    """Runs ``searches``, reads the ads found (round-robin, at most ``max_ads``),
    and returns the ``limit`` best by pre-score with their facts. Raises
    ``JobBoardDownError`` when every BA call failed.

    The defaults keep the answer short enough for a model. A program that shows a
    list to a person can ask for more."""
    events: list[SearchEvent] = []
    searched = await run_searches(
        board, searches, size=results_per_search, budget=budget, emit=events.append
    )
    results = searched.results
    refs = pick_refs(results, max_ads)
    places = ref_places(results, searched.places)
    fetched = await fetch_ads(board, refs, budget=budget, places=places)

    failed = len(fetched.failed) - len(fetched.gone)
    calls = searched.calls + len(fetched.ads) + len(fetched.failed)
    if calls > 0 and searched.errors + failed == calls:
        raise JobBoardDownError

    best = top(prescore_ads(fetched.ads, profile.skills), limit)
    return JobsFound(
        counts=Counts(
            searches=searched.calls,
            failed_searches=searched.errors,
            found=found_refs(results),
            read=len(fetched.ads),
            failed=failed,
            gone=len(fetched.gone),
            not_read=len(fetched.not_read),
            more_on_board=sum(event.total - event.results for event in events),
        ),
        jobs=[_job(item, profile) for item in best],
    )


def _job(item: Prescored, profile: Profile) -> FoundJob:
    ad = item.ad
    checks = check_languages(profile.languages, ad.details.description)
    return FoundJob(
        ref=clean(ad.ref),
        title=clean(ad.details.title),
        employer=clean(ad.details.employer),
        city=clean_city(job_city(ad.details, ad.place)),
        skill_hits=list(item.prescore.hits),
        prescore=f"{item.prescore.score} of {item.prescore.total}",
        languages=[language_fact(check) for check in checks],
        link=ba_link(ad.ref),
    )
