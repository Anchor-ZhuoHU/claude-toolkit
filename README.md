# Draw

v0.1.0

Excalidraw diagrams for Claude Code. Claude draws `.excalidraw` files that you can open and edit, reads back what you changed, and answers with notes on top of your drawing.

## Using it

It needs Python 3.9 or later and no packages. On Windows, install Python from [python.org/downloads](https://www.python.org/downloads/) and make sure `python --version` works in a new PowerShell window.

**Windows**, in PowerShell:

```powershell
git clone https://github.com/Anchor-ZhuoHU/draw-skill.git "$HOME\.claude\skills\draw"
python "$HOME\.claude\skills\draw\server\check.py"
```

Without Git, download the ZIP from this page and extract it so that `SKILL.md` ends up at `.claude\skills\draw\SKILL.md` in your home folder.

**macOS and Linux**: clone to `~/.claude/skills/draw`, change `python` to `python3` in `.mcp.json`, then run `python3 ~/.claude/skills/draw/server/check.py`.

The check draws a test diagram and ends with `All checks passed.` Quit Claude Code, open it again and start a new session. Ask for a diagram, or type `/draw`.

Drawings are saved in `excalidraw-draws` in your home folder. Open them with the Excalidraw extension for VS Code (`pomdtr.excalidraw-editor`) or on [excalidraw.com](https://excalidraw.com). Rendering to PNG needs Chrome, Edge, Chromium or Brave. Without one of them you get an SVG.

To update, run `git pull` in the `draw` folder and restart Claude Code.

### If Claude has no drawing tools

Run the check again. When Python or the server is the problem, it says so.

When the check passes, your organization may be blocking plugins that don't come from an approved marketplace. The skill still loads, but its server doesn't. In the desktop app, add the server to `claude_desktop_config.json` yourself, with your own path, and restart the app:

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

Both are optional environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `EXCALIDRAW_MCP_DRAW_DIR` | `~/excalidraw-draws` | Where drawings are saved. An absolute path, or one that starts with `~` |
| `EXCALIDRAW_MCP_CHROME` | the first browser found in the usual places | The browser that renders PNGs |

## Running it yourself

Load your working copy for one session:

```bash
claude --plugin-dir .
```

Start the server the way Claude Code does, call its tools, and keep the test drawing in a folder:

```bash
python server/check.py drawings
```

Render a drawing without the server:

```bash
python server/excalidraw_render.py drawing.excalidraw drawing.png
```
