# job-match-mcp

MCP server that lets Claude Desktop and Claude Code use job-match-agent's code
steps (BA search, fetching ads, language check, pre-score) while Claude judges
the fit. Built on mcp 2.x, job-match-agent and jobsuche-client.

## Commands
- Install: `uv sync`
- Lint: `uv run ruff check`
- Format: `uv run ruff format`
- Type check: `uv run mypy src tests`
- Tests: `uv run pytest`
- Coverage: `uv run pytest --cov=job_match_mcp --cov-branch --cov-report=term-missing --cov-fail-under=100`

## Workflow rules
- Propose a plan before editing files. Wait for my approval.
- After every change run `ruff check`, `ruff format`, `mypy` and `pytest` with the coverage gate. All must pass.
- Never commit, push or open PRs. Leave changes uncommitted and suggest one commit message per logical change.
- Never put Claude session links in commit messages or PR descriptions.
- Do not add dependencies without asking.
- Type hints on every function (mypy strict). No `Any` without a comment explaining why.
- Edit files with the edit tool, never with shell scripts.
- Every loop and retry is bounded (`for ... in range`).
- Every HTTP call has an explicit timeout.

## Pinned on purpose
- Python 3.14: everything is tested on 3.14, while uv 0.13 defaults to 3.15. Moving to 3.15 is a change of its own.
- jobsuche-client and job-match-agent are pinned at tag `v0.1.0` via `[tool.uv.sources]`. Add them with `uv add "git+URL" --tag v0.1.0`, never with `@v0.1.0` in the URL: that fails with "conflicting URLs for package jobsuche-client", because job-match-agent pins it with `tag = "v0.1.0"`.
- job-match-agent v0.1.0 ships no `py.typed`, so a mypy override sets `follow_untyped_imports` for it: mypy still checks its code. Drop the override once a tag with `py.typed` is pinned.
- mcp 2.x (`mcp>=2.3,<3`): the server is `MCPServer` (`from mcp.server import MCPServer`), the client `mcp.Client`. Never v1's `mcp.server.fastmcp` or `FastMCP`.
- Change none of these without asking.

## Planned tools
None exists yet.
- `find_jobs` (planned): search the BA, fetch the ads, run the language check and pre-score; Claude judges the fit.
- `get_job` (planned): one ad by its ref, with its BA link and language check.
- `get_profile` (planned): read the saved profile.
- `save_profile` (planned): validate and save the profile Claude drafted with the job seeker.

## Layout
One responsibility per file, under `src/job_match_mcp/`.

## Privacy
- Never put a real CV or profile in the repo.
- Tests use fictional data only.
- The saved profile will live outside the repo, in `~/.local/share/job-match-mcp/profile.json`.

## Tests
- Unit tests never touch the network. Async tests use `@pytest.mark.anyio`; `tests/conftest.py` runs them on asyncio.
- Test the server in memory: build an `MCPServer` and connect with `mcp.Client(server)`.
