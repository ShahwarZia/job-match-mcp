"""Recording a replay folder from the live BA: one search and the details of
up to 30 of its ads, saved as the BA sent them.

``JobsucheClient`` does the calls, with its timeout, retry and errors; a
``CaptureTransport`` under it keeps each successful response's body. Run by
scripts/record_replay.py, which the user runs, never Claude Code.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import httpx
from jobsuche_client import JobsucheClient, JobsucheError

from job_match_mcp.limits import MAX_ADS
from job_match_mcp.replay import DETAILS_DIR, REF_PATTERN, SEARCH_FILE

REPLAY_ROOT = Path("data/replay")  # the user's recordings; data/ is not in git
RECORD_ADS = MAX_ADS  # ads asked for and details fetched, at most
NOT_FOUND = 404

# A folder name: one path segment, never "." or "..".
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


class RecordError(Exception):
    """The recording cannot start: a bad name or a folder that exists."""


@dataclass(frozen=True)
class Recorded:
    folder: Path
    found: int  # jobs in the search response
    saved: int  # details files written
    gone: int  # details the BA answered with 404
    failed: int  # details that failed otherwise
    skipped: int  # refs with characters a replay folder does not serve


class CaptureTransport(httpx.AsyncBaseTransport):
    """Passes requests to ``inner`` and keeps the body of the last successful
    response. The body is decoded (no gzip), so the copy handed on carries
    only the content type."""

    def __init__(self, inner: httpx.AsyncBaseTransport) -> None:
        self._inner = inner
        self._last = b""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        response = await self._inner.handle_async_request(request)
        body = await response.aread()
        if response.is_success:
            self._last = body
        headers = {}
        if "content-type" in response.headers:
            headers["content-type"] = response.headers["content-type"]
        return httpx.Response(response.status_code, headers=headers, content=body)

    def take(self) -> bytes:
        """The last successful body, read right after the call that made it."""
        body, self._last = self._last, b""
        return body

    async def aclose(self) -> None:
        await self._inner.aclose()


def new_folder(root: Path, name: str) -> Path:
    """``root/name`` for a new recording. Refuses a bad name and a folder that
    exists: a recording never replaces one."""
    if not _NAME.fullmatch(name):
        raise RecordError(
            f"{name!r} is not a folder name: letters, digits, - and _ only"
        )
    folder = root / name
    if folder.exists():
        raise RecordError(f"{folder} exists already; a recording never replaces it")
    return folder


async def record(
    client: JobsucheClient,
    capture: CaptureTransport,
    folder: Path,
    *,
    what: str,
    where: str,
    radius_km: int,
) -> Recorded:
    """One search, then the details of up to ``RECORD_ADS`` of its refs, one
    after another. Writes ``folder`` only at the end, so a failed search (a
    ``JobsucheError``) writes nothing."""
    result = await client.search(what, where, radius_km=radius_km, size=RECORD_ADS)
    search = capture.take()
    details: dict[str, bytes] = {}
    gone = failed = skipped = 0
    for job in result.jobs[:RECORD_ADS]:
        ref = job.reference_number
        if not REF_PATTERN.fullmatch(ref):
            skipped += 1
            continue
        if ref in details:
            continue
        try:
            await client.details(ref)
        except JobsucheError as exc:
            if exc.status_code == NOT_FOUND:
                gone += 1
            else:
                failed += 1
            continue
        details[ref] = capture.take()
    _write(folder, search, details)
    return Recorded(folder, len(result.jobs), len(details), gone, failed, skipped)


def _write(folder: Path, search: bytes, details: dict[str, bytes]) -> None:
    folder.mkdir(parents=True, exist_ok=False)  # never into an existing one
    (folder / SEARCH_FILE).write_bytes(search)
    (folder / DETAILS_DIR).mkdir()
    for ref, body in details.items():
        (folder / DETAILS_DIR / f"{ref}.json").write_bytes(body)
