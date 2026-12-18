# job-match-mcp

MCP server that lets Claude Desktop and Claude Code search BA Jobsuche listings and check them against your profile.

## Claude Code

Add the server, with the path to your clone of this repo:

```
claude mcp add job-match -- uv --directory /path/to/job-match-mcp run job-match-mcp
```

In the first chat, Claude finds no saved profile and asks you to attach your CV. It shows you the profile it made, and saves it only after you confirm. The profile is saved in `~/.local/share/job-match-mcp/profile.json` (or under `$XDG_DATA_HOME`); later chats use it without setup.
