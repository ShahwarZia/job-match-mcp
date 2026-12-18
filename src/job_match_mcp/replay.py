"""Replay mode: the BA's raw responses served from a local folder.

``JobsucheClient`` keeps its parsing and errors; only its transport changes.
The folder holds ``search.json`` (a raw v6 search response, served for every
search) and ``details/<ref>.json`` (raw v4 details). Anything else is a 404.
"""

import base64
import re
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from jobsuche_client import JobsucheClient
from jobsuche_client.client import BASE_URL, DETAILS_PATH, SEARCH_PATH

from job_match_mcp.limits import BA_MAX_RETRIES, BA_TIMEOUT_S, MAX_REF_CHARS

REPLAY_ENV = "JOB_MATCH_MCP_REPLAY"  # the folder; unset or empty: the live BA
SEARCH_FILE = "search.json"
DETAILS_DIR = "details"

# The BA's ref characters: letters, digits, "-", "_" and "." (real refs such
# as "19047-k61473.2021-S" have one), never "." first, so never "." or "..";
# never "/". A ref names one file in details/, and _inside checks that too.
REF_PATTERN = re.compile(rf"[A-Za-z0-9_-][A-Za-z0-9._-]{{0,{MAX_REF_CHARS - 1}}}")

_PREFIX = urlsplit(BASE_URL).path
_SEARCH = _PREFIX + SEARCH_PATH
_DETAILS = _PREFIX + DETAILS_PATH.removesuffix("{encoded}")
_JSON = {"content-type": "application/json"}


class ReplayTransport(httpx.AsyncBaseTransport):
    """Answers the client's requests from ``folder``, never from the network."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder.resolve()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        file = self._file(request.url.path)
        if file is None:
            return httpx.Response(404)
        return httpx.Response(200, content=file.read_bytes(), headers=_JSON)

    def _file(self, path: str) -> Path | None:
        """The file for a request path, or None. ``path`` is decoded by httpx,
        so an encoded slash ("%2F") arrives as "/"."""
        if path == _SEARCH:
            return _inside(self._folder / SEARCH_FILE, self._folder)
        if not path.startswith(_DETAILS):
            return None
        ref = _decode_ref(path.removeprefix(_DETAILS))
        if ref is None:
            return None
        details = self._folder / DETAILS_DIR
        return _inside(details / f"{ref}.json", details)


def _decode_ref(segment: str) -> str | None:
    """The ref the client encoded as base64, if it is one path segment and
    uses only the BA's characters."""
    if "/" in segment:
        return None
    try:
        ref = base64.b64decode(segment, validate=True).decode("ascii")
    except ValueError:  # bad base64 (binascii.Error) or not ASCII
        return None
    return ref if REF_PATTERN.fullmatch(ref) else None


def _inside(file: Path, root: Path) -> Path | None:
    """``file`` if it exists and, with every link followed, stays inside
    ``root``."""
    resolved = file.resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        return None
    return resolved


def replay_problem(folder: Path) -> str | None:
    """Why ``folder`` cannot serve replay mode, or None if it can."""
    if not folder.is_dir():
        return f"{folder} is not a folder"
    if not (folder / SEARCH_FILE).is_file():
        return f"{folder} has no {SEARCH_FILE}"
    return None


def replay_board(folder: Path) -> Callable[[], JobsucheClient]:
    """A board factory: the real client, answered from ``folder``."""

    def board() -> JobsucheClient:
        return JobsucheClient(
            transport=ReplayTransport(folder),
            timeout=BA_TIMEOUT_S,
            max_retries=BA_MAX_RETRIES,
        )

    return board
