"""The BA job board: one client per server process, opened in the lifespan."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from job_match_agent.board import JobBoard
from jobsuche_client import JobsucheClient
from mcp.server import MCPServer

from job_match_mcp.limits import BA_MAX_RETRIES, BA_TIMEOUT_S

# Makes the board the server uses; tests pass a fake board.
type BoardFactory = Callable[[], AbstractAsyncContextManager[JobBoard]]
type Lifespan = Callable[[MCPServer[JobBoard]], AbstractAsyncContextManager[JobBoard]]


def default_board() -> JobsucheClient:
    """The real BA client, with an explicit timeout and one retry."""
    return JobsucheClient(timeout=BA_TIMEOUT_S, max_retries=BA_MAX_RETRIES)


def board_lifespan(factory: BoardFactory) -> Lifespan:
    """Opens the board when the server starts and closes it when it stops.
    Tools read it as ``ctx.request_context.lifespan_context``."""

    @asynccontextmanager
    async def lifespan(_: MCPServer[JobBoard]) -> AsyncIterator[JobBoard]:
        async with factory() as board:
            yield board

    return lifespan
