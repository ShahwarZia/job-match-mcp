"""A fake BA job board and fictional ads. Tests never reach the BA."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import TracebackType
from typing import Self

from jobsuche_client import JobDetails, JobsucheError, JobSummary, SearchResult

# A URL the fake errors carry, so tests can check that no output shows it.
ERROR_URL = "https://rest.example.invalid/secret-path"


@dataclass(frozen=True)
class Failure:
    """A failed BA call: an HTTP status, or None for no response."""

    status: int | None


@dataclass(frozen=True)
class SearchCall:
    what: str | None
    where: str | None
    radius_km: int | None
    size: int


@dataclass
class FakeBoard:
    """Answers searches by ``what`` and details by ref. A search not listed
    finds nothing; a ref not listed is a 404. ``on_call`` runs before every
    call, for example to advance a fake clock."""

    searches: Mapping[str, Sequence[JobSummary] | Failure] = field(default_factory=dict)
    ads: Mapping[str, JobDetails | Failure] = field(default_factory=dict)
    on_call: Callable[[], None] | None = None
    search_calls: list[SearchCall] = field(default_factory=list)
    details_calls: list[str] = field(default_factory=list)
    opened: bool = False
    closed: bool = False

    async def __aenter__(self) -> Self:
        self.opened = True
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.closed = True

    async def search(
        self,
        what: str | None = None,
        where: str | None = None,
        *,
        radius_km: int | None = None,
        size: int = 25,
    ) -> SearchResult:
        if self.on_call is not None:
            self.on_call()
        self.search_calls.append(SearchCall(what, where, radius_km, size))
        found = self.searches.get(what or "", ())
        if isinstance(found, Failure):
            raise JobsucheError(found.status, ERROR_URL)
        return SearchResult(total=len(found), page=1, size=size, jobs=list(found))

    async def details(self, reference_number: str) -> JobDetails:
        if self.on_call is not None:
            self.on_call()
        self.details_calls.append(reference_number)
        ad = self.ads.get(reference_number, Failure(404))
        if isinstance(ad, Failure):
            raise JobsucheError(ad.status, ERROR_URL)
        return ad


@dataclass
class FakeClock:
    """A clock that moves only when told: ``tick`` as a board's ``on_call``
    makes every BA call take ``step`` seconds."""

    now: float = 0.0
    step: float = 0.0

    def __call__(self) -> float:
        return self.now

    def tick(self) -> None:
        self.now += self.step


def summary(ref: str) -> JobSummary:
    """A search hit: the fields a search result needs, fictional."""
    return JobSummary(
        reference_number=ref,
        title=f"Job {ref}",
        employer="Muster GmbH",
        offer_type="ARBEIT",
    )


def details(
    ref: str,
    *,
    title: str | None = None,
    description: str | None = "",
    employer: str = "Muster GmbH",
    cities: Sequence[str] = ("Kiel",),
    external_url: str | None = None,
) -> JobDetails:
    """A fictional ad with the given fields."""
    return JobDetails.model_validate(
        {
            "reference_number": ref,
            "title": title if title is not None else f"Job {ref}",
            "employer": employer,
            "offer_type": "ARBEIT",
            "locations": [{"address": {"city": city}} for city in cities],
            "description": description,
            "external_url": external_url,
        }
    )
