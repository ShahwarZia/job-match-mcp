"""What the job tools return: facts from code, for Claude to judge.

No docstrings on these models: Pydantic would put them into the output schema
as descriptions.
"""

from job_match_agent.language import LanguageCheck, LanguageName, Level, Verdict
from job_match_agent.output import clean
from pydantic import BaseModel


class LanguageFact(BaseModel):
    language: LanguageName
    required_level: Level | None  # None: the ad states no clear level
    optional: bool
    verdict: Verdict


# Counts of one find_jobs run. failed leaves out the gone ads (404), so
# read + failed + gone + not_read is the number of ads picked. more_on_board is
# what the BA has for the searches beyond their results; a job that two searches
# find counts twice.
class Counts(BaseModel):
    searches: int
    failed_searches: int
    found: int
    read: int
    failed: int
    gone: int
    not_read: int
    more_on_board: int


class FoundJob(BaseModel):
    ref: str
    title: str
    employer: str
    city: str | None
    skill_hits: list[str]
    prescore: str  # "N of M": profile skills the ad names, of all
    languages: list[LanguageFact]
    link: str


class JobsFound(BaseModel):
    counts: Counts
    jobs: list[FoundJob]


class LanguageDetail(LanguageFact):
    sentence: str  # the ad sentence, cut to 300 characters


class JobAd(BaseModel):
    ref: str
    title: str
    employer: str
    city: str | None
    link: str
    external_url: str | None  # http or https only
    skill_hits: list[str]
    languages: list[LanguageDetail]
    ad_text: str  # title and description, written by the employer
    truncated: bool


def language_fact(check: LanguageCheck) -> LanguageFact:
    return LanguageFact(
        language=check.language,
        required_level=check.required_level,
        optional=check.optional,
        verdict=check.verdict,
    )


def clean_city(city: str | None) -> str | None:
    """A city from the BA, cleaned; None stays None."""
    return clean(city) if city is not None else None
