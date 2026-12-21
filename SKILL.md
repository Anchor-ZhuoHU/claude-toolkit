---
name: draw
description: Draw a diagram, or build a visual explanation the user can click through. Use whenever the user says draw, diagram, sketch, visualize, 画个图, 画一下, 帮我画, 图解一下, 可视化一下, 演示一下, 做个动画 or 让我点着看, or hands over an architecture, a flow, a data model, a mechanism, an algorithm or a data structure and wants to see it rather than read about it. Also use it when an explanation isn't landing (这个我没看懂, how does this work) and the thing changes state step by step. Two routes. Excalidraw, through the bundled excalidraw_* tools, writes an editable .excalidraw file that the user can reopen, change and annotate, and that can go into docs and repos. show_widget draws an inline SVG or interactive HTML in the chat and saves nothing. If the picture will be looked at again, use Excalidraw. If the thing has a next step, use a show_widget stepper.
---

# Draw: pick the medium, then draw

The user wants to understand something, not a picture for its own sake. So choose the medium first.

## Two routes

| Route | What it is | Tools |
| --- | --- | --- |
| **Excalidraw** | Draws, reads, renders and annotates `.excalidraw` files. Bundled with this skill | `excalidraw_draw`, `excalidraw_read`, `excalidraw_render`, `excalidraw_verify_text` |
| **show_widget** | The Claude app's own `visualize` server: an inline SVG or interactive HTML in the chat | `mcp__visualize__show_widget`, with its rules in `mcp__visualize__read_me` |

show_widget exists only in some Claude apps. When it is not in the tool list, for example in a terminal session, use Excalidraw for everything.

## How to choose

### 1. Will they look at this picture again?

- **Yes**: Excalidraw. It is a file, so they can reopen it, keep editing it, and render it for a document or a repository.
- **No, it only has to make sense right now**: show_widget. It lives in this conversation and nowhere else.

### 2. Does the thing have a next step?

- **Yes** (pointers move, a range shrinks, a queue fills, a request travels, a state machine changes state): a show_widget **HTML stepper**. A static picture is much weaker here.
- **No** (what the architecture looks like, how classes relate, where data lives, a comparison): a static picture. Excalidraw if it should last, a show_widget SVG for a quick look.

When they want it both interactive and lasting, build the stepper first, then ask whether to save an Excalidraw version. Don't build both unasked.

### Defaults

- Architecture, system design, data flow, anything they will keep editing: Excalidraw
- Figures for a document, slides or a repository: Excalidraw
- Algorithms, data structures, protocols: a show_widget stepper

## Excalidraw

Draw whenever a picture is clearer than prose, without waiting to be asked. The file is the conversation: they open it, change it or write notes on it, and you read it back.

### Tools

| Tool | What it does |
| --- | --- |
| `excalidraw_draw(spec, title= / reply_to= / path=)` | Draws from a compact spec and saves an `.excalidraw` file. `base=` annotates an existing drawing, `png=True` also renders a PNG |
| `excalidraw_read(path)` | Structured summary: which boxes there are, what they say, which arrow connects what (`A -> B`). `full_text=True` gives every piece of text verbatim |
| `excalidraw_render(path, out=, fmt=)` | Renders to PNG (the default, about 3 seconds, needs a Chromium-based browser) or SVG (instant, no browser) |
| `excalidraw_verify_text(path, target)` | Checks that every piece of text in the drawing appears whole in another file |

Only a PNG comes back to you as an image. An SVG render returns just its path, so render a PNG when you need to check a layout yourself. On a machine without a browser, a PNG request writes an SVG instead and the reply says so. Renders leave out images, frames and uncommon arrowheads. The `.excalidraw` file itself keeps everything.

**If these tools are missing**, ask the user to open `/mcp`, where the server is listed as `plugin:draw:excalidraw`. Usual causes: the session started before the skill was installed, Python is not on the PATH, or the organization blocks plugins or MCP servers. Run `server/check.py` from this skill's folder with Python: it names the problem. The README in the same folder covers the blocked case. Until it works, use the Mermaid fallback below.

### Where files go

- **A quick drawing**: pass `title=`. The server saves it in the drawings folder (`EXCALIDRAW_MCP_DRAW_DIR`, default `~/excalidraw-draws`) as `MMDD HH-MM <title>` and never overwrites.
- **A reply to the user's drawing**: pass `reply_to=<their file>` to get `Reply_<N> <original name>`. The number goes up by itself, and replies carry no timestamp.
- **A drawing for a repository or a document**: pass `path=`. An explicit path **overwrites an existing file without warning**, so put a version in the name (`design.v1.excalidraw`, then `design.v2.excalidraw`), check that it doesn't exist yet, never reuse an old path, and tell the user which version is current.
- One canvas per file.

### Spec reference

```json
{
  "nodes": [
    {"id": "client", "text": "Client", "x": 0, "y": 0},
    {"id": "api", "text": "API\nrouter", "x": 340, "y": 0, "w": 200, "h": 90, "color": "blue"},
    {"id": "db", "text": "Postgres", "x": 680, "y": 0, "shape": "ellipse", "bg": "yellow"},
    {"id": "lane", "around": ["api", "db"], "text": "Backend", "pad": 40, "dashed": true}
  ],
  "edges": [
    {"from": "client", "to": "api", "label": "POST /items"},
    {"from": "api", "to": "db", "dashed": true}
  ],
  "texts": [{"x": 0, "y": -140, "text": "Legend\nYellow: new in this change"}]
}
```

- Node fields: `shape` (`rect`, `ellipse`, `diamond`, or `sharp` for square corners), `w`, `h`, `color` (`red`, `blue`, `green`, `orange`, `violet`, `grey` or hex), `bg` (`blue`, `green`, `yellow` or hex), `dashed`, `bold`. A node with `around` is a frame around the listed nodes (`pad`, `dashed`, `labelAt`: `top` or `bottom`, default `bottom`). Give a labeled frame a `pad` of 40 or more, or its label touches the boxes inside.
- Edge fields: `label`, `both` (arrowheads on both ends), `none` (no arrowhead), `reverse`, `dashed`, `color`, `via` (bend points, `[[x, y], ...]`).
- Canvas coordinates, y grows downward, the grid is 20. At font size 20 a character is 11 wide, and boxes grow to fit their text. Leave 200 or more between nodes horizontally (about 340 for wide boxes) and 120 or more vertically.

### Layout: readable at a glance

- Flow left to right, one lane per row (a group of components, a team, a phase).
- Give frames short labels ("Backend", "Main build") and collect explanations in one legend block in a corner. Long labels on frames and edges run into arrows.
- Keep labels off short edges: a label masks part of the line, and one longer than its edge looks broken. Route a long edge around a box in the way with one `via` point.
- Two or three colors, each with one meaning, explained in the legend (for example: neutral = exists already, yellow = new in this change, dashed = optional).
- Look at it once before handing it over: render a PNG, fix overlaps, then deliver. Write that check PNG to a temporary folder (`excalidraw_render(path, out=<temp folder>/check.png)`), not next to the user's drawings.

### Going back and forth

1. Tell the user the file path. They open it with the Excalidraw extension for VS Code (`pomdtr.excalidraw-editor`; ask before installing it) or on excalidraw.com.
2. They move things, edit, write notes on the canvas, and tell you.
3. Read it back with `excalidraw_read`, update whatever document depends on it, and write the next version to a new file.
4. To answer **on top of their version**, pass `base=<their file>` (with only `base`, the name follows the `Reply_N` rule) and use red for the notes. None of their elements change. New edges can point at elements in their drawing, by id (`"to": "<element id>"`) or by label (`"to": "@Redis Cache"`).
5. An edge whose `from` or `to` matches nothing is **skipped without an error**. Check the element count in the reply: a low count means an edge is missing.
6. Repeat until they say it is final.

### Copying text from a drawing into a document

Copy it from `excalidraw_read(path, full_text=True)`, which prints each piece verbatim between `<<<` and `>>>`. Afterwards run `excalidraw_verify_text(path, <the document>)`. Only a PASS means nothing was lost.

### Fallback without the tools

Write a Mermaid `flowchart LR` in a markdown document. VS Code's markdown preview renders it. The back and forth works the same way, minus the annotations.

## show_widget

1. Read `references/widget-contract.md` first. It condenses `read_me`, which is very long.
2. For details it leaves out (Chart.js charts, generative art, Mermaid ERDs), call `read_me` with `modules` and take only that part.
3. For a step-by-step explanation, copy the skeleton in `references/stepper.md` and change its data and its `build` function.
4. Explanations go in the normal reply, outside the tool call. The widget holds only the visual and its readouts: no paragraphs, no headings, no introduction.

show_widget is in beta and its rules can change. When a widget looks wrong, call `read_me` and compare it with the reference file instead of trusting the file.

### Mistakes that fail silently

None of these raises an error. The picture is just broken.

| Mistake | Result |
| --- | --- |
| An SVG `viewBox` that is not 680 wide | The whole coordinate system scales, so 14px text comes out at 20px and every size estimate is off |
| A `<text>` without class `t`, `ts` or `th` | It inherits the default font and may be invisible in dark mode |
| A color class such as `c-blue` with another `<g>` inside it | The shapes become grandchildren, lose their fill and turn solid black |
| A `<path>` used as a connector without `fill="none"` | It renders as a solid black shape |
| `color: #333` hard-coded in HTML | Invisible in dark mode |
| Rebuilding buttons with `innerHTML` | Their event listeners are gone and the buttons do nothing |
| `position: fixed` | The iframe collapses to 100px |
| A CDN that is not on the allowlist | The request fails and nothing says so |

The full list is in `references/widget-contract.md`.
