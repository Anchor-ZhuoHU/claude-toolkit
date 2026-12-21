#!/usr/bin/env python3

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import excalidraw_build as B  # noqa: E402
import excalidraw_render as Rn  # noqa: E402
from mcp_stdio import Image, StdioServer  # noqa: E402

mcp = StdioServer('excalidraw')


INLINE_BUDGET = 6_000_000

DRAW_DIR_ENV = 'EXCALIDRAW_MCP_DRAW_DIR'
DEFAULT_DRAW_DIR = '~/excalidraw-draws'


def draw_dir():
    raw = (os.environ.get(DRAW_DIR_ENV) or '').strip() or DEFAULT_DRAW_DIR
    p = Path(raw).expanduser()
    if not p.is_absolute():
        raise ValueError(f'{DRAW_DIR_ENV} must be an absolute path or start with ~: {raw!r}')

    return p


def _stamp():
    """The server stamps the time when it writes the file, so the model can't get it wrong.

    HH-MM, not HH:MM: a colon is legal in POSIX file names, but Finder shows it as a slash.
    """
    return datetime.now().strftime('%m%d %H-%M')


def _safe_name(s):
    """Make a string safe to use as a file name.

    '/' separates directories, so a title like "A/B options" would create a subfolder, and Finder
    shows ':' as a slash. Windows refuses the other characters.
    """
    return re.sub(r'[<>"|?*/:\\\x00-\x1f]', '-', str(s)).strip()


def _unique(p):
    if not p.exists():
        return p

    i = 2
    while True:
        q = p.with_name(f'{p.stem} ({i}){p.suffix}')
        if not q.exists():
            return q

        i += 1


def _strip_prefix(stem):
    """Strip only the `Reply_N ` prefix, so names don't grow (Reply_1 Reply_1 my_plan).

    A timestamp already in the name stays: a reply to `0803 14-52 Layout` becomes
    `Reply_1 0803 14-52 Layout`, which still leads back to the original file.
    """
    m = re.match(r'^Reply_\d+ (.+)$', stem)

    return m.group(1) if m else stem


def _next_reply_index(base_stem, folder=None):
    folder = folder or draw_dir()
    n = 0
    if folder.exists():
        for p in folder.glob('Reply_*.excalidraw'):
            m = re.match(rf'^Reply_(\d+) {re.escape(base_stem)}$', p.stem)
            if m:
                n = max(n, int(m.group(1)))

    return n + 1


def resolve_draw_path(title='', reply_to='', path='', folder=None):
    if path:
        p = Path(path).expanduser()

        return p if p.suffix == '.excalidraw' else p.with_suffix('.excalidraw')

    folder = folder or draw_dir()
    if reply_to:
        stem = _safe_name(_strip_prefix(_safe_name(Path(reply_to).stem)))
        if not stem:
            raise ValueError(f'reply_to has no usable file name: {reply_to!r}')

        n = _next_reply_index(stem, folder)

        return _unique(folder / f'Reply_{n} {stem}.excalidraw')

    title = _safe_name(_strip_prefix(_safe_name(title)))
    if not title:
        raise ValueError("Pass title (a new drawing), reply_to (a reply to the user's drawing), "
                         'or path.')

    return _unique(folder / f'{_stamp()} {title}.excalidraw')


def _respond(files, png_path, extra=''):
    out = [f'saved: {" , ".join(files)}']
    if extra:
        out.append(extra)
    if png_path and Path(png_path).exists() and str(png_path).endswith('.png'):
        data = Path(png_path).read_bytes()
        if len(data) > INLINE_BUDGET:
            out.append(f'The PNG is {len(data) // 1024} KB, over the inline limit, so it is not '
                       f'attached. Open {png_path} directly, or render again with a smaller scale.')
        else:
            out.append(Image(data=data, format='png'))

    return out


@mcp.tool()
def excalidraw_draw(spec: dict, title: str = '', reply_to: str = '', base: str = '',
                    png: bool = False, path: str = '', scale: float = 2) -> list:
    """Draw a diagram for the user (excalidraw's hand-drawn style) as an editable .excalidraw file.

    When to use: whenever a picture explains better than prose, without waiting to be asked.
    Architecture, data flow, sequences, state machines, trees and graphs, directory layouts,
    decision trees, timelines, side-by-side options, a sketch of a concept. Draw first, then explain.

    The user and you trade .excalidraw files, so file names follow a convention, applied by the server:

    - **Replying to the user's drawing**: pass `reply_to=<their file's path or name>` to get
      `Reply_<n> <their file name>.excalidraw` (replies carry no timestamp). The user edits that
      reply file directly; when they ask again, reply again and the number goes up.
    - **A new drawing of your own**: pass `title=<title>` to get `MMDD HH-MM <title>.excalidraw`
      (the timestamp only sorts the names by time).
    - Both land in the drawings folder: $EXCALIDRAW_MCP_DRAW_DIR, default ~/excalidraw-draws.
      Neither overwrites anything: a name clash gets " (2)", " (3)".
    - Pass `path` only when the drawing must live at a specific location (a project repository,
      for example). That file is written as given (its suffix becomes .excalidraw) and
      overwritten if it already exists.

    `png` defaults to **False**: unless the user asked to see an image, write only the
    .excalidraw file (they open it themselves). A PNG needs Chrome and takes about 3 seconds;
    without Chrome an SVG is written instead and the reply says so.
    Pass `png=True` when they ask to see the picture.

    `base`, the path of an existing .excalidraw file, means "annotate that drawing": every original
    element is kept and the spec's elements are added on top (red is the clearest color for
    notes). Edges can then also point at the base drawing's elements, by element id or by label as
    "@<label>". With only `base`, `reply_to` defaults to it (an annotation is usually a reply);
    an explicit `title` still wins and names a new drawing.

    The spec (almost every field is optional; canvas coordinates, y grows downward; the grid is 20):
      {
        "background": "#ffffff",
        "nodes": [
          {"id": "client", "text": "Client", "x": 0, "y": 120},
          {"id": "svc", "text": "Ranking\\nService", "x": 240, "y": 100,
           "shape": "rect|ellipse|diamond|sharp", "w": 180, "h": 90,
           "color": "red|blue|green|orange|violet|grey|#hex",
           "bg": "blue|green|yellow|#hex", "dashed": true, "bold": true},
          {"id": "grp", "around": ["svc", "db"], "text": "Storage",
           "pad": 40, "dashed": true, "labelAt": "bottom"}
        ],
        "edges": [
          {"from": "client", "to": "svc", "label": "GET /rank",
           "both": true, "none": true, "reverse": true, "dashed": true,
           "color": "red", "via": [[300, 400]]}
        ],
        "texts": [{"x": -320, "y": 0, "text": "Non-Func Reqs\\n- p95 < 300ms"}]
      }

    Tips: at fontSize 20 a character is 11 units wide, and boxes grow to fit their text. Leave
    200+ between nodes horizontally and 120+ vertically, and give a labeled group a pad of 40 or
    more, or its label touches the boxes inside. An edge label masks part of its line
    (as excalidraw does), so keep long labels off short edges. An edge whose from or to matches
    nothing is skipped without an error; the element count in the reply shows it.
    """
    scene = B.build(spec, base=Rn.load_scene(Path(base).expanduser()) if base else None)
    if not scene['elements']:
        raise ValueError('This spec produced no elements: nodes, edges and texts are empty, or '
                         "none could be placed (an edge's from/to or a group's around matched no "
                         'node). Nothing was written.')

    svg = Rn.render_svg(scene, embed_font=False, background=None)
    w, h = Rn.svg_size(svg)

    p = resolve_draw_path(title=title, reply_to=reply_to or ('' if title else base), path=path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(B.dumps(scene), encoding='utf-8')

    if not png:
        return [f'saved: {p}',
                f'{len(scene["elements"])} elements, {round(w)}x{round(h)} '
                f'(no PNG rendered; pass png=True to see the image)']

    info = Rn.render(scene, p.with_suffix('.png'), 'png', scale=scale)
    result = (f'-> PNG {info["width"]}x{info["height"]}px (scale {scale:g})'
              if info['format'] == 'png' else f'-> {info["note"]}')

    return _respond([str(p), info['path']], info['path'],
                    f'{len(scene["elements"])} elements, {round(w)}x{round(h)} {result}')


@mcp.tool()
def excalidraw_render(path: str, out: str = '', fmt: str = 'png', scale: float = 2,
                      background: bool = True) -> list:
    """Render a .excalidraw file to an image, so the user (and you) can see the drawing.

    Use it when the user hands you a .excalidraw file: render it, look, then discuss it.
    The output matches excalidraw.com's own export, hand-drawn jitter and the Comic Shanns font
    included (freehand strokes are approximated). `out` defaults to the same name with .png or
    .svg. `scale=2` is double resolution; use 3 for a sharper image.
    Only a PNG comes back to you as an image; an SVG render returns just its path.
    fmt='png' needs Chrome (about 3 seconds); without Chrome it writes the SVG and says so.
    fmt='svg' never needs a browser.
    """
    src = Path(path).expanduser()
    scene = Rn.load_scene(src)
    dst = Path(out).expanduser() if out else src.with_suffix('.png' if fmt == 'png' else '.svg')
    info = Rn.render(scene, dst, fmt, scale=scale, background=background)

    return _respond([info['path']], info['path'],
                    f'{info["width"]}x{info["height"]}px' + (
                        '  ' + info['note'] if info.get('note') else ''))


TEXT_PREVIEW = 400


class _Clipper:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.cuts = []

    def __call__(self, body):
        if not self.enabled or len(body) <= TEXT_PREVIEW:
            return body

        n = len(body) - TEXT_PREVIEW
        self.cuts.append(n)

        return body[:TEXT_PREVIEW] + f'\n... [truncated {n} chars; pass full_text=True for the full text]'

    def total(self):
        return sum(self.cuts)


@mcp.tool()
def excalidraw_read(path: str, verbose: bool = False, full_text: bool = False) -> str:
    """Read a .excalidraw file as a structured summary: the boxes, their text, and which arrow connects what.

    Far smaller than the JSON (a 57-element scene: 62 KB of JSON, a 3 KB summary), with bindings
    already resolved to "A -> B". To see the picture, call excalidraw_render.
    verbose=True returns the full summary as JSON; otherwise it is compact text.

    In compact mode, text longer than 400 characters is truncated, and every cut is reported
    (free text, box labels and arrow end names alike).

    To use the drawing's text verbatim (copying it into another file), pass full_text=True. Then:
      - the text is originalText, with the line breaks the user typed, not the auto-wrapped version
      - every piece of text on the canvas comes out: free text, labels bound to boxes and arrows
        (marked `[label on <id>]`) and frame names, each between `<<<` and `>>>` lines with no
        indentation, so it can be copied as a block
      - nothing is cut. Afterwards, run excalidraw_verify_text to check that nothing was lost.

    (Compact mode does not list bound labels separately: SHAPES and ARROWS already include them.)
    """
    scene = Rn.load_scene(Path(path).expanduser())
    d = Rn.describe(scene)
    if verbose:
        return json.dumps(d, ensure_ascii=False, indent=2)

    clip = _Clipper(enabled=not full_text)

    # What each container's line actually prints. Compact mode uses it to decide whether a bound
    # text needs its own entry. The test is "already shown", not "its container exists": a
    # freedraw's label is always empty, a container with two bound texts shows only the last
    # one, and a deleted container shows nothing.
    printed = {s['id']: (s['label'] or s.get('name', '')) for s in d['shapes']}
    printed.update({a['id']: a['label'] for a in d['arrows']})

    lines = [f'{d["elements"]} elements, bounds {d["bounds"]["w"]}x{d["bounds"]["h"]}'
             f' at ({d["bounds"]["x"]},{d["bounds"]["y"]})', '', 'SHAPES:']
    for s in d['shapes']:
        lines.append(f'  [{s["type"]}] {clip(printed[s["id"]])!r}'
                     f' at ({s["x"]},{s["y"]})'
                     f' {s["w"]}x{s["h"]}'
                     + (f' bg={s["bg"]}' if s['bg'] not in ('transparent', None) else '')
                     + (f' stroke={s["stroke"]}' if s['stroke'] != '#1e1e1e' else ''))
    lines.append('')
    lines.append('ARROWS:')
    for a in d['arrows']:
        fn = clip(a['fromName']) if a['fromName'] else a['fromName']
        tn = clip(a['toName']) if a['toName'] else a['toName']
        lines.append(f'  {fn!r} -> {tn!r}'
                     + (f'  label={clip(a["label"])!r}' if a['label'] else '')
                     + (f'  [{a["style"]}]' if a['style'] != 'solid' else '')
                     + (f'  color={a["stroke"]}' if a['stroke'] != '#1e1e1e' else ''))
    lines.append('')
    lines.append('TEXT BLOCKS:')
    for t in d['texts']:
        body = t.get('originalText') or t['text']
        if full_text:
            where = f'  [label on {t["of"]}]' if t.get('of') else ''
            lines.append(f'  at ({t["x"]},{t["y"]}){where}:  {len(body)} chars')
            lines += ['<<<', body, '>>>']
            continue

        if t.get('of') and printed.get(t['of']) == body:
            continue

        body = clip(body)
        lines.append(f'  at ({t["x"]},{t["y"]}):')
        lines += ['    ' + ln for ln in body.split('\n')]

    names = d.get('names') or []
    if not full_text:
        shown_names = {v for v in printed.values() if v}
        names = [n for n in names if n['name'] not in shown_names]

    if names:
        lines.append('')
        lines.append('NAMES:')
        for n in names:
            if full_text:
                lines.append(f'  [{n["type"]}] at ({n["x"]},{n["y"]}):  {len(n["name"])} chars')
                lines += ['<<<', n['name'], '>>>']
            else:
                lines.append(f'  [{n["type"]}] {clip(n["name"])!r} at ({n["x"]},{n["y"]})')

    if clip.total():
        n = len(clip.cuts)
        lines.append('')
        lines.append(f'WARNING: truncated in {n} place{"" if n == 1 else "s"}, {clip.total()} chars '
                     f'in total; pass full_text=True for the verbatim text.')

    return '\n'.join(lines)


def _norm(s):
    """Normalize line breaks, strip trailing spaces, drop blank lines at both ends.

    Extraction and comparison must both use this. Calling .strip() on the whole text instead would
    remove the first line's indentation and make two different blocks ('    if x:' and 'if x:')
    look the same.
    """
    lines = [ln.rstrip() for ln in s.replace('\r\n', '\n').split('\n')]
    while lines and not lines[0]:
        lines.pop(0)

    while lines and not lines[-1]:
        lines.pop()

    return '\n'.join(lines)


def _wordish(ch):
    return ch.isalnum() or ch == '_'


def _find_standalone(hay, needle, start=0):
    """Index of needle as a whole, not glued to word characters at either end, or -1.

    As with `\\b`, a boundary is required only on a side where needle itself ends in a word character.
    A bare substring test would let short labels pass almost anywhere: a flowchart labeled
    Yes / No / OK would pass against any document that says 'Yesterday', 'Note' and 'OKR'.
    """
    if not needle:
        return -1

    need_l, need_r = _wordish(needle[0]), _wordish(needle[-1])
    i = hay.find(needle, start)
    while i >= 0:
        before = hay[i - 1] if i > 0 else ''
        after = hay[i + len(needle)] if i + len(needle) < len(hay) else ''
        if not (need_l and before and _wordish(before)) \
                and not (need_r and after and _wordish(after)):
            return i

        i = hay.find(needle, i + 1)

    return -1


def _collapse(s):
    """Remove all whitespace, to ignore auto-wrap differences between text and originalText.

    Not collapsed to one space: wrapping CJK text inserts none, so that would create differences.
    Exact matching is Tier 1's job.
    """
    return ''.join(s.split())


def _walk_text(node, out):
    """Collect text from the whole JSON tree, assuming nothing about the element structure.

    Deliberately separate from describe(): it catches elements the per-type extraction missed.
    Two rules must match Tier 1 and describe(), or Tier 2 reports text nobody can read:
      - isDeleted is tested for truth, not `is True`, since hand-edited files may hold 1
      - appState and files are skipped: view state and image data, not text on the canvas
    """
    if isinstance(node, list):
        for item in node:
            _walk_text(item, out)
        return

    if not isinstance(node, dict):
        return

    if node.get('isDeleted'):
        return

    for k, v in node.items():
        if k in ('appState', 'files'):
            continue

        if isinstance(v, str) and k in ('text', 'originalText', 'name'):
            t = _norm(v)
            if t:
                out.append(t)
        else:
            _walk_text(v, out)


@mcp.tool()
def excalidraw_verify_text(path: str, target: str) -> str:
    """Check that every text block of this drawing appears, whole, in the target file.

    The guarantee is a subset: the drawing's text is contained in the target, not the other way
    round (the target file says other things too).
    When to use: after copying, quoting or rewriting a drawing's content into any document, run it
    once to confirm nothing was lost.

    Two tiers count the same text in two different ways, on purpose:
      Tier 1  blocks extracted per element must appear whole and byte for byte (the "copied whole" guarantee)
      Tier 2  a recursive walk of the whole JSON tree, compared with all whitespace removed
              (its job is to catch elements Tier 1's extraction missed; ignoring whitespace avoids
              false alarms caused by auto-wrap)

    Tier 1's "appears whole" consumes what it matches and respects word boundaries; it is not a
    bare substring test:
      - longer blocks claim their characters in the target first, so a short block cannot pass on
        characters a longer block already used
      - an occurrence must not be glued to letters, digits or CJK characters ('OK' does not pass on 'OKR')
      Both prevent false PASSes. A checker that can pass falsely is worse than none: without one,
      people check by hand; with one, they trust it.
      (Measured on 820 blocks from 20 real drawings, dropping one block at a time: the bare
      substring check passed falsely 85 times, this one 0 times.)

    Two known limits, kept on purpose:
      - False FAILs: a block fails when its only occurrence in the target touches a letter, digit
        or CJK character (`Client` inside `Clients`, a CJK label inside CJK prose, which has no
        spaces), when a longer block already used those characters, or when its whitespace
        differs: a multi-line block reflowed into a sentence, or written into an indented list
        item or a quote. A false FAIL is obvious at a glance; a false PASS is not.
      - Hyphens and dots count as boundaries (the usual `\\b` meaning): the label `Main` is
        satisfied by `Main-v2.excalidraw` in the target, and `multi` by `multi-agent`. Treating
        `-` and `.` as word characters would close this, but then `Client.` at the end of a
        sentence would fail falsely, which costs more.

    Companion: take what the target file should contain from excalidraw_read(path, full_text=True).
    Every block it prints is exactly a block this check requires, so the loop converges.
    """
    raw = Path(path).expanduser().read_text(encoding='utf-8')
    scene = json.loads(raw)
    markdown = _norm(Path(target).expanduser().read_text(encoding='utf-8'))
    collapsed = _collapse(markdown)

    blocks, seen = [], set()
    for e in scene.get('elements', []):
        if not isinstance(e, dict) or e.get('isDeleted'):
            continue

        for v in (e.get('originalText') or e.get('text'), e.get('name')):
            if not isinstance(v, str):
                continue

            t = _norm(v)
            if t and t not in seen:
                seen.add(t)
                blocks.append(t)

    # Longer blocks claim their characters first, so a short block can't pass on text that a longer
    # one already used ('Main' inside 'Main Reviewer'). Claimed characters become \x00: the length
    # stays the same, and \x00 is not a word character. The cost is a false FAIL when the target only
    # weaves a short label into prose, which is easy to spot, unlike a false PASS.
    remaining, missed = markdown, set()
    for b in sorted(blocks, key=len, reverse=True):
        i = _find_standalone(remaining, b)
        if i < 0:
            missed.add(b)
        else:
            remaining = remaining[:i] + '\x00' * len(b) + remaining[i + len(b):]

    missing_exact = [b for b in blocks if b in missed]

    walked = []
    _walk_text(scene, walked)
    walked = list(dict.fromkeys(walked))
    missing_loose = [t for t in walked if _collapse(t) not in collapsed]
    unseen = [t for t in walked
              if not any(_collapse(t) in _collapse(b) for b in blocks)]

    out = [f'drawing : {path}', f'target  : {target}', '',
           f'Tier 1  blocks                : {len(blocks)}',
           f'Tier 1  missing byte-exact    : {len(missing_exact)}',
           f'Tier 2  strings found by walk : {len(walked)}',
           f'Tier 2  missing (ws-stripped) : {len(missing_loose)}',
           f'cross   walked but not blocked: {len(unseen)}', '']

    for title, items in (('MISSING FROM TARGET (byte-exact)', missing_exact),
                         ('MISSING FROM TARGET (whitespace-stripped)', missing_loose),
                         ('SEEN BY TREE WALK BUT NOT BY BLOCK EXTRACTOR', unseen)):
        if not items:
            continue

        out.append(f'########## {title} ({len(items)}) ##########')
        for t in items:
            out.append('-' * 70)
            out.append(t)
        out.append('')

    ok = not (missing_exact or missing_loose or unseen)
    out.append('PASS - every text block of the drawing appears whole in the target file.' if ok
               else 'FAIL - some text of the drawing is missing from the target file; see above.')
    return '\n'.join(out)


if __name__ == '__main__':
    mcp.run()
