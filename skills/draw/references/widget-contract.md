# show_widget rules (condensed from read_me)

`mcp__visualize__read_me` is very long. This file keeps what comes up in practice and what breaks silently. Condensed on 2026-12-21. When the two disagree, `read_me` wins.

For the `chart` module (Chart.js, maps), `art`, `mockup` or Mermaid ERDs, call `read_me` with `modules` and take only that part.

## 0. Two rules that always hold

1. **Explanations go outside the tool call.** The widget holds only the visual and its readouts: no paragraphs, no headings, no introduction, no summary. End the text before each call with one short sentence that says the drawing follows.
2. **Nothing is saved.** The widget lives in this conversation. To keep a picture, draw it again with Excalidraw or write a self-contained SVG file.

## 1. Modules

`modules` takes `diagram` (SVG flowcharts, structural and illustrative diagrams), `mockup` (UI), `interactive` (explainers with controls), `chart` (charts and maps) and `art` (illustration). `platform` is `desktop` or `mobile` and changes the sizing advice.

## 2. Rules for everything

- **No comments**, neither `<!-- -->` nor `/* */`. They waste tokens and break streaming.
- **No emoji.** Icons come from the Tabler outline font, already loaded: `<i class="ti ti-check" aria-hidden="true"></i>`. Names ending in `-filled` are not loaded and render blank. 16 to 20px, at most 24px for decoration.
- **No gradients, shadows, blur or glow.** Flat colors only.
- **No dark or colored background on the outer container.** The host provides it, so stay transparent.
- **No `position: fixed`.** The iframe sizes itself to the content in normal flow, and a fixed element collapses it to 100px. For a modal, use a normal `<div style="min-height:400px;background:rgba(0,0,0,.45);display:flex;...">`.
- **No fullscreen.** `requestFullscreen()` does nothing in the iframe and `document.fullscreenElement` is always null. For an expand button, toggle a CSS class with explicit pixel sizes, synchronously, the same way in and out.
- **No DOCTYPE, `<html>`, `<head>` or `<body>`.** Content fragments only.
- **Two font weights**: 400 and 500. Never 600 or 700.
- **Nothing below 11px.** Body text is 16px with line height 1.7. h1 is 22px, h2 18px, h3 16px, all weight 500.
- **Sentence case everywhere**, SVG labels included. No Title Case, no ALL CAPS.
- **Corners**: `border-radius: var(--radius)` (8px) for controls, `12px` for cards, `rx="4"` in SVG. No rounded corners on a single-sided border.
- **CDN allowlist, enforced by the sandbox**: `cdnjs.cloudflare.com`, `cdn.jsdelivr.net`, `unpkg.com`, `fonts.googleapis.com`, `fonts.gstatic.com`. Requests to anything else fail silently.
- **Accessibility**: an HTML widget starts with a one-sentence `<h2 class="sr-only">`. An SVG has `role="img"` with `<title>` and `<desc>` as its first children.
- **Round every number on screen**, or float math shows up as `0.30000000000000004`.
- **Text from files or pasted by the user is untrusted.** Show it with `textContent` or escape it, never raw through `innerHTML`.

### Streaming order

Content arrives token by token. **HTML**: a short `<style>`, then the content, then `<script>` last. **SVG**: `<defs>` if needed, then visual elements right away. Prefer inline `style="..."` on controls, so they look right halfway through.

No tabs, carousels or `display: none` sections, since hidden content streams invisibly. A stepper that a script sets up after streaming is fine.

## 3. CSS variables (use these in HTML, never hard-coded colors)

| Group | Variables |
| --- | --- |
| Surfaces | `--surface-2` (white), `--surface-1` (the page's own color), `--surface-0` (a step darker), `--bg-neutral` (gray tint that shows on any page), roles `--bg-{accent,danger,success,warning}` |
| Text | `--text-primary`, `--text-secondary`, `--text-muted`, roles `--text-{accent,danger,success,warning}` |
| Borders | `--border`, `--border-strong`, `--border-stronger`, roles `--border-{accent,danger,success,warning}` |
| Fonts | `--font-sans`, `--font-voice` (serif), `--font-mono` |
| Layout | `--radius` (8px), `--pad-{sm,md,lg,xl}`, `--gap-{xs,sm,md,lg,xl}` |

They all follow light and dark mode. Check in your head: if the background were almost black, could every piece of text still be read?

## 4. Color ramps (the `c-*` classes in SVG)

Nine ramps: `c-purple`, `c-teal`, `c-coral`, `c-pink`, `c-gray`, `c-blue`, `c-green`, `c-amber`, `c-red`. Each has 7 stops from 50 (lightest) to 900 (darkest).

- **Color encodes meaning, not order.** Don't change color with every step. Nodes of one kind share one color.
- **At most 2 ramps per diagram**, plus gray for neutral nodes. When color carries meaning, add a one-line legend.
- **Prefer purple, teal, coral and pink** for ordinary categories. Blue, green, amber and red read as info, success, warning and error, so keep them for that.
- **Text on a colored fill** uses stop 800 or 900 of the same ramp, never black or `--text-primary`. A title and its subtitle use two different stops (light mode 800 and 600, dark mode 100 and 200). The `c-*` classes do this automatically for `t`, `ts` and `th`.

## 5. SVG

```
<svg width="100%" viewBox="0 0 680 H" role="img"><title>...</title><desc>...</desc>...</svg>
```

- **Never change the 680.** It matches the container, so SVG units equal CSS pixels. A width of 476 would scale everything by 1.43 and ruin every size estimate. For narrow content, keep 680 and center it.
- **Height** = the lowest edge of any shape or text (baseline + 4px) + 40.
- **Safe area**: x from 40 to 640, y from 40 to H-40. No negative coordinates.
- **Every `<text>` needs a class**: `t` (14px), `ts` (12px, secondary color) or `th` (14px, weight 500). Without one it inherits the default font. There is no third size.
- **Ready-made classes**: `box` (neutral rectangle), `node` (clickable group), `arr` (arrow line), `leader` (dashed leader line), `c-{ramp}` (colored node).
- **`c-*` works on direct children only.** Another `<g>` inside `<g class="c-blue">` turns the shapes into grandchildren, and they **lose their fill and render solid black**. Put the class on the innermost group that holds the shapes, or on the shapes. Never on a `<path>`.
- **A connector `<path>` or `<polyline>` needs `fill="none"`**, or the curve becomes a solid black shape.
- **Borders and edges are 0.5px**, not 1 or 2.
- **Arrowheads are built in.** Put `class="arr" marker-end="url(#arrow)"` on the line (`marker-start` for the other end). Don't define a `<marker>` yourself. The head takes the color of its line.
- **`<defs>` may hold** a `<clipPath>`, a subtle `<pattern>` as a second cue next to color and, in an illustrative diagram, a single `<linearGradient>`. No filters, no markers. No rotated text.
- **Center text in a box** with `dominant-baseline="central"` and y at the middle of its row. Without it the text sits 4px too high.
- **`text-anchor="end"` with x under 60 is risky**: the longest label runs past the left edge. Check that `characters x 8 < x`.
- **Text never wraps.** Every line break is an explicit `<tspan x="..." dy="1.2em">`. A subtitle that needs one is too long.
- **An arrow may only touch its own two boxes.** Trace each line against every box and label placed so far, and route around with an L-shaped path if it crosses one.

### Size estimates

| Content | Estimate |
| --- | --- |
| Latin text, 14px | about 8px per character |
| Latin text, 12px | about 7px per character |
| CJK text, 14px | about 15px per character |
| CJK text, 12px | about 13px per character |
| Box width | `max(title characters x 8, subtitle characters x 7) + 24` |

Formulas, math symbols, subscripts and superscripts are 30 to 50% wider.

## 6. Interactive HTML

- The container is already `display: block; width: 100%`, so no outer div is needed. For breathing room, put `padding: 1rem 0` on the first element.
- **Never rebuild a control with `innerHTML`.** Its listeners disappear silently and the button does nothing. Write controls as static HTML, attach each listener once, then change only text, attributes and classes. `innerHTML` is fine for areas that only display something.
- No nested scrolling. The height fits itself to the content.
- **Validate input.** When a required field is empty or wrong, show an inline error next to it (13px, `color: var(--text-danger)`), stop, and clear the error as soon as the user edits the field.
- **`sendPrompt(text)`**: on the user's click, puts the text in their message box, and they send it. Use it when the next step needs Claude. Filtering, sorting, toggling and math belong in the widget's own JavaScript.
- **Links**: a plain `<a href="https://...">` works, through the host's confirmation dialog. `openLink(url)` does the same.
- **Animation**: CSS `@keyframes` on `transform` and `opacity` only, loops under 2 seconds, wrapped in `@media (prefers-reduced-motion: no-preference)`.

## 7. Which kind of picture: go by the verb, not the noun

**Reference** (a map they can point at): a flowchart or a structural diagram. "Walk me through the process", "what are the steps", "what's the architecture", "where does X live".

**Intuition** (they want to feel how it works): an illustrative diagram that draws the mechanism itself. "How does X actually work", "explain X", "I don't get X".

| They say | Draw |
| --- | --- |
| "How do LLMs work" | Illustrative: a row of tokens, stacked layers, attention lines |
| "Transformer architecture" | Structural: labeled boxes |
| "What are the training steps" | Flowchart |
| "Explain the event loop" | An **HTML stepper**, never a ring |
| "Draw the database schema" | Mermaid `erDiagram`, not SVG |

**Don't draw a cycle as a ring.** The spacing rules are all Cartesian, so boxes overlap, labels land on the circle and arrows point at nothing. Use an HTML stepper with one panel per stage. Next on the last stage returns to the first, and that is the cycle.

### Complexity budget

- Subtitles in boxes: **5 words at most**. Details go in the reply.
- **4 full-width boxes per row at most** (about 140px each). For 5 or more, shrink them to 110px, wrap, or split into an overview and a detail diagram.
- **4 to 5 nodes per diagram.** The canvas is only about 680px wide.
- When they list 6 or more components, don't draw them all at once. First an overview with boxes and one or two main arrows, then one diagram of 3 to 4 nodes per sub-flow.

### Several pictures

- Split a complex topic into **several calls**, each with its own small diagram, and **write text between them**. Never two calls back to back.
- **Deliver what the text promises.** "Three diagrams below" means three calls.
- **One `<svg>` per call.** Replace a broken one entirely instead of adding a fixed copy after it.
