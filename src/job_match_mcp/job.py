"""One job ad for get_job: its facts and its text, cleaned and cut."""

from urllib.parse import urlsplit

from job_match_agent.language import check_languages
from job_match_agent.output import APPLY_SCHEMES, GONE, clean
from job_match_agent.pipeline import FetchedAd, ad_text, ba_link, prescore_ads
from job_match_agent.pipeline.fetch import NOT_FOUND
from job_match_agent.profile import Profile
from job_match_agent.tools import job_city
from jobsuche_client import JobDetails, JobsucheError

from job_match_mcp.limits import AD_TEXT_CHARS
from job_match_mcp.results import JobAd, LanguageDetail, clean_city


def job_ad(ref: str, details: JobDetails, profile: Profile) -> JobAd:
    """The ad's facts against ``profile``, every BA text cleaned."""
    ad = FetchedAd(ref, details)
    text = clean_lines(ad_text(ad))
    checks = check_languages(profile.languages, details.description)
    (prescored,) = prescore_ads([ad], profile.skills)
    return JobAd(
        ref=clean(ref),
        title=clean(details.title),
        employer=clean(details.employer),
        city=clean_city(job_city(details, None)),
        link=ba_link(ref),
        external_url=http_url(details.external_url),
        skill_hits=list(prescored.prescore.hits),
        languages=[
            LanguageDetail(
                language=check.language,
                required_level=check.required_level,
                optional=check.optional,
                verdict=check.verdict,
                sentence=clean(check.sentence),
            )
            for check in checks
        ],
        ad_text=text[:AD_TEXT_CHARS],
        truncated=len(text) > AD_TEXT_CHARS,
    )


def clean_lines(text: str) -> str:
    """``clean`` per line: line breaks stay, as ``\\n``; every other control
    and bidi character goes, as in job-match-agent's terminal output."""
    return "\n".join(clean(line) for line in text.splitlines())


def http_url(url: str | None) -> str | None:
    """The cleaned URL if it is http or https, else None. The same check as
    job-match-agent's private ``_apply_url`` in output.py."""
    if not url:
        return None
    url = clean(url)
    try:
        scheme = urlsplit(url).scheme  # lowercased by urlsplit
    except ValueError:  # a broken URL from the ad, e.g. "http://[x"
        return None
    return url if scheme in APPLY_SCHEMES else None


def board_error(ref: str, exc: JobsucheError) -> str:
    """A BA failure for get_job, without the URL the error carries."""
    if exc.status_code == NOT_FOUND:
        return f"{ref}: {GONE}."
    if exc.status_code is None:
        return "The job board did not respond. Try again later."
    return f"The job board returned HTTP {exc.status_code}."
