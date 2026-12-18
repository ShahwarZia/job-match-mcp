"""Record a replay folder from the live BA job board.

One search, then the raw details of up to 30 of its ads, saved into a new
folder under data/replay/ (never replacing one). Arguments, the client and
printing only; the logic is in job_match_mcp.record.

I run it myself; Claude Code never does:

    uv run python scripts/record_replay.py --what Python --where Kiel
    JOB_MATCH_MCP_REPLAY=data/replay/NAME uv run job-match-mcp
"""

import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

import httpx
from job_match_agent.profile import DEFAULT_RADIUS_KM
from jobsuche_client import JobsucheClient, JobsucheError

from job_match_mcp.limits import BA_MAX_RETRIES, BA_TIMEOUT_S
from job_match_mcp.record import (
    REPLAY_ROOT,
    CaptureTransport,
    Recorded,
    RecordError,
    new_folder,
    record,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--what", required=True, help="search term")
    parser.add_argument("--where", required=True, help="city")
    parser.add_argument("--radius", type=int, default=DEFAULT_RADIUS_KM, help="km")
    parser.add_argument("--name", help="folder name (default: date and time)")
    args = parser.parse_args()

    name = args.name or datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        folder = new_folder(REPLAY_ROOT, name)
    except RecordError as exc:
        print(f"record_replay: {exc}", file=sys.stderr)
        return 2
    try:
        recorded = asyncio.run(_record(folder, args.what, args.where, args.radius))
    except JobsucheError as exc:
        status = "no response" if exc.status_code is None else f"HTTP {exc.status_code}"
        print(
            f"record_replay: the search failed ({status}); nothing written",
            file=sys.stderr,
        )
        return 1
    print(
        f"{recorded.folder}: {recorded.found} found, {recorded.saved} details saved, "
        f"{recorded.gone} gone, {recorded.failed} failed, {recorded.skipped} skipped"
    )
    return 0


async def _record(folder: Path, what: str, where: str, radius_km: int) -> Recorded:
    capture = CaptureTransport(httpx.AsyncHTTPTransport())
    async with JobsucheClient(
        transport=capture, timeout=BA_TIMEOUT_S, max_retries=BA_MAX_RETRIES
    ) as client:
        return await record(
            client, capture, folder, what=what, where=where, radius_km=radius_km
        )


if __name__ == "__main__":
    sys.exit(main())
