# job-match-mcp

MCP server that lets Claude Desktop and Claude Code search BA Jobsuche listings and check them against your profile.

## Claude Code

Add the server, with the path to your clone of this repo:

```
claude mcp add job-match -- uv --directory /path/to/job-match-mcp run job-match-mcp
```

## Claude Desktop (Windows, server in WSL)

Open the config through Claude Desktop's settings, or open the `claude_desktop_config.json` file it uses, and add an `mcpServers` entry `job-match`:

```json
{
  "mcpServers": {
    "job-match": {
      "command": "wsl.exe",
      "args": [
        "-d", "Ubuntu", "--",
        "/home/<linux-user>/.local/bin/uv",
        "--directory", "/home/<linux-user>/code/job-match-mcp",
        "run", "job-match-mcp"
      ]
    }
  }
}
```

- Use the full path to `uv`: Claude Desktop does not start a login shell.
- `<linux-user>` is your WSL user, which can differ from your Windows user.
- Quit Claude Desktop from the tray icon so the config reloads.
- When Claude asks to run `save_profile`, choose "Allow once", never "Always allow". That confirmation is the guard against a job ad that tells Claude to change your profile.

Measured: a `find_jobs` run in Claude Desktop took about 20 s (33 ads found), with no timeout.

## First chat

In the first chat, Claude finds no saved profile and asks you to attach your CV. It shows you the profile it made, and saves it only after you confirm. The profile is saved in `~/.local/share/job-match-mcp/profile.json` (or under `$XDG_DATA_HOME`); later chats use it without setup.
