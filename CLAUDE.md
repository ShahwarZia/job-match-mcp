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

## Server
- Claude Desktop or Claude Code starts it over stdio (`job-match-mcp`, `main()` in `server.py`). Nothing may print to stdout: it carries the JSON-RPC stream. The SDK logs to stderr.
- First run: `get_profile` finds no file and returns `next_step`; Claude asks for the CV (PDF or DOCX), extracts a profile in `save_profile`'s schema, shows it, and saves it only after the user confirms. Later chats read the saved file.
- The server instructions tell Claude to call `get_profile` first, never to save without the user's confirmation, and never to put a name, contact details, address, date of birth, nationality or employer into a profile.
- Tool docstrings are what Claude reads: what the tool does and when to call it, 1 to 3 sentences. Pydantic models used as schemas get no docstring (it would become the schema's description); a comment above them instead.
- Annotations: read-only tools set `read_only_hint`; a tool that can replace data sets `destructive_hint`.

## Tools
- `get_profile`: returns `ProfileResult` (`profile`, `next_step`). No saved file is the normal first run: `profile` null and `next_step` with the extraction steps, not an error. A damaged file is a `ToolError` naming the problem (never file content) and suggesting a new save with `replace=true`.
- `save_profile(profile, replace=False)`: validated through job-match-agent's `Profile`. An existing profile without `replace` is a `ToolError` telling Claude to ask the user and retry with `replace=true`; the file stays unchanged.
- `find_jobs` (planned): search the BA, fetch the ads, run the language check and pre-score; Claude judges the fit.
- `get_job` (planned): one ad by its ref, with its BA link and language check.

## Layout
One responsibility per file, under `src/job_match_mcp/`. Import job-match-agent's names from its public packages (`from job_match_agent.profile import Profile`), not from the defining module.
- `store.py`: `default_profile_path` (XDG), `ProfileStore` (`load`, `save`), `ProfileExistsError`. Saving and validation are job-match-agent's `save_profile` and `load_profile`; never rewrite them.
- `server.py`: the instructions and step texts, `ProfileResult`, `build_server(store)` with the tools, `main()`.

## Privacy
- Never put a real CV or profile in the repo, and never read the real saved profile.
- Tests use fictional data only (Alex Muster, the `profile` fixture in `tests/conftest.py`).
- The saved profile lives outside the repo, in `$XDG_DATA_HOME/job-match-mcp/profile.json`, or `~/.local/share/job-match-mcp/profile.json` when XDG_DATA_HOME is unset, empty or relative.

## Tests
- Unit tests never touch the network or the real home folder: build a `ProfileStore` under `tmp_path`, and monkeypatch `XDG_DATA_HOME` and `HOME` for the default path.
- Async tests use `@pytest.mark.anyio`; `tests/conftest.py` runs them on asyncio.
- Test the server in memory: `mcp.Client(build_server(store))`.
- One test starts the server over stdio with `sys.executable` (never `uv`), so it runs in the same venv locally and in CI, inside `anyio.fail_after`.
