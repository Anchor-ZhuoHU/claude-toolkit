# Claude toolkit

v0.2.0

Skills for Claude Code, installed together as one plugin.

| Skill | What it does |
| --- | --- |
| `/draw` | Excalidraw diagrams. Claude draws `.excalidraw` files that you can open and edit, reads back what you changed, and answers with notes on top of your drawing |
| `/my-compact` | Saves what exists only in the conversation before its context is compacted, and writes a `/compact` instruction for you to paste. A hook reports how full the context is from 85% on and asks for this skill at 90% |

Claude also uses both on its own when they fit.

## Using it

It needs Python 3.9 or later and no packages. On Windows, install Python from [python.org/downloads](https://www.python.org/downloads/) and make sure `python --version` works in a new PowerShell window.

**Windows**, in PowerShell:

```powershell
git clone https://github.com/Anchor-ZhuoHU/claude-toolkit.git "$HOME\.claude\skills\toolkit"
```

Without Git, download the ZIP from this page and extract it so that this README ends up at `.claude\skills\toolkit\README.md` in your home folder.

**macOS and Linux**: clone to `~/.claude/skills/toolkit`, then change `python` to `python3` in `.mcp.json` and in `hooks/hooks.json`.

Next, let sessions use the full context window by adding this line to `.claude/settings.json` in your home folder:

```json
{
  "autoCompactWindow": 1000000
}
```

By default, Claude Code compacts sessions on 1M models near 400K tokens. The reminders for `/my-compact` start at 850K, so without this line they never appear. The skill itself works either way. Longer sessions use more tokens per request.

Then check the setup:

```powershell
python "$HOME\.claude\skills\toolkit\check.py"
```

It draws a test diagram, tries the hook and ends with `All checks passed.` Quit Claude Code and open it again.

Drawings are saved in `excalidraw-draws` in your home folder. Open them with the Excalidraw extension for VS Code (`pomdtr.excalidraw-editor`) or on [excalidraw.com](https://excalidraw.com). Rendering to PNG needs Chrome, Edge, Chromium or Brave. Without one of them you get an SVG.

To update, run `git pull` in the `toolkit` folder and restart Claude Code.

### If the skills don't appear

Run the check again. When Python, the drawing server or the hook is the problem, it says so.

When the check passes, your organization may be blocking plugins that don't come from an approved marketplace. Copy the folders in `skills` to `.claude/skills` in your home folder. Both skills then load, without the hook and the drawing server. In the desktop app, add the server to `claude_desktop_config.json` yourself, with your own path, and restart the app:

```json
{
  "mcpServers": {
    "excalidraw": {
      "command": "python",
      "args": ["C:/Users/you/.claude/skills/draw/server/excalidraw_server.py"]
    }
  }
}
```

In the terminal, run this instead:

```bash
claude mcp add --scope user excalidraw -- python3 ~/.claude/skills/draw/server/excalidraw_server.py
```

### Settings

All are optional environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `EXCALIDRAW_MCP_DRAW_DIR` | `~/excalidraw-draws` | Where drawings are saved. An absolute path, or one that starts with `~` |
| `EXCALIDRAW_MCP_CHROME` | the first browser found in the usual places | The browser that renders PNGs |
| `CLAUDE_CONTEXT_LIMIT` | the size Claude Code reports, or 1,000,000 | The context window in tokens that the percentages refer to |

## Running it yourself

Load your working copy for one session:

```bash
claude --plugin-dir .
```

Start the server and the hook the way Claude Code does, and keep the test drawing in a folder:

```bash
python check.py drawings
```

Render a drawing without the server:

```bash
python skills/draw/server/excalidraw_render.py drawing.excalidraw drawing.png
```
