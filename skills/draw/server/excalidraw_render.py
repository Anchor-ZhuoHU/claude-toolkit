"""excalidraw scene -> SVG, matching the official exportToSvg path by path.

The rules come from the excalidraw source (packages/element/src/shape.ts, bounds.ts,
packages/excalidraw/renderer/staticSvgScene.ts) and from rough.js.
"""

import json
import math
import re
from pathlib import Path

import roughpy as R


ROUGHNESS_CARTOONIST = 2
DEFAULT_PROPORTIONAL_RADIUS = 0.25
DEFAULT_ADAPTIVE_RADIUS = 32
EXPORT_PADDING = 10

FONT_FAMILY = {1: 'Virgil', 2: 'Helvetica', 3: 'Cascadia', 4: 'Assistant',
               5: 'Excalifont', 6: 'Nunito', 7: 'Lilita One', 8: 'Comic Shanns'}

# unitsPerEm / ascender / descender, for the first baseline (getVerticalOffset)
FONT_METRICS = {
    1: (1000, 886, -374),
    2: (2048, 1577, -471),
    3: (2048, 1900, -480),
    5: (1000, 886, -374),
    6: (1000, 1011, -353),
    7: (1000, 923, -220),
    8: (1000, 750, -250),
}

FONT_STACK = {
    1: 'Virgil, Segoe UI Emoji',
    2: 'Helvetica, Segoe UI Emoji',
    3: 'Cascadia, Segoe UI Emoji',
    5: 'Excalifont, Xiaolai, Segoe UI Emoji',
    6: 'Nunito, Segoe UI Emoji',
    7: 'Lilita One, Segoe UI Emoji',
    8: 'Comic Shanns, monospace, Segoe UI Emoji',
}


def dash_array_dashed(w):
    return [8, 8 + w]


def dash_array_dotted(w):
    return [1.5, 6 + w]


def is_transparent(color):
    if color in (None, '', 'transparent'):
        return True

    c = str(color).strip().lower()
    if c.startswith('#') and len(c) in (5, 9):
        return int(c[-1] * 2 if len(c) == 5 else c[-2:], 16) == 0

    m = re.match(r'rgba?\(([^)]*)\)', c)
    if m:
        parts = [x.strip() for x in m.group(1).replace('/', ',').split(',')]
        if len(parts) == 4:
            try:
                return float(parts[3].rstrip('%')) == 0
            except ValueError:
                return False

    return False


# canChangeRoundness (comparisons.ts). arrow is not in the list: adding it would double the
# jitter of small arrowheads
CAN_CHANGE_ROUNDNESS = ('rectangle', 'iframe', 'embeddable', 'line', 'diamond', 'image')


def adjust_roughness(el):
    roughness = el.get('roughness', 1)
    w, h = el.get('width', 0), el.get('height', 0)
    max_size, min_size = max(w, h), min(w, h)
    linear = el['type'] in ('line', 'arrow')
    if ((min_size >= 20 and max_size >= 50)
            or (min_size >= 15 and el.get('roundness')
                and el['type'] in CAN_CHANGE_ROUNDNESS)
            or (linear and max_size >= 50)):
        return roughness

    return min(roughness / (3 if max_size < 10 else 2), 2.5)


def rough_options(el, continuous_path=False):
    solid = el.get('strokeStyle', 'solid') == 'solid'
    sw = el.get('strokeWidth', 1)
    o = {
        'seed': el.get('seed', 1),
        'disableMultiStroke': not solid,
        'strokeWidth': sw if solid else sw + 0.5,
        'fillWeight': sw / 2,
        'hachureGap': sw * 4,
        'roughness': adjust_roughness(el),
        'stroke': el.get('strokeColor', '#1e1e1e'),
        'preserveVertices': continuous_path or el.get('roughness', 1) < ROUGHNESS_CARTOONIST,
    }
    if not solid:
        o['strokeLineDash'] = (dash_array_dashed(sw) if el['strokeStyle'] == 'dashed'
                               else dash_array_dotted(sw))

    t = el['type']
    if t in ('rectangle', 'diamond', 'ellipse', 'iframe', 'embeddable'):
        o['fillStyle'] = el.get('fillStyle', 'hachure')
        o['fill'] = None if is_transparent(el.get('backgroundColor')) else el['backgroundColor']
        if t == 'ellipse':
            o['curveFitting'] = 1
    elif t in ('line', 'freedraw'):
        if _is_loop(el.get('points') or []):
            o['fillStyle'] = el.get('fillStyle', 'hachure')
            o['fill'] = None if is_transparent(el.get('backgroundColor')) else el['backgroundColor']

    return o


def _is_loop(points, tol=None):
    if len(points) < 3:
        return False

    first, last = points[0], points[-1]
    d = math.dist(first[:2], last[:2])

    return d <= (tol if tol is not None else 10)


def corner_radius(x, el):
    r = el.get('roundness')
    if not r:
        return 0

    if r.get('type') in (1, 2):
        return x * DEFAULT_PROPORTIONAL_RADIUS

    if r.get('type') == 3:
        fixed = r.get('value') or DEFAULT_ADAPTIVE_RADIUS
        cutoff = fixed / DEFAULT_PROPORTIONAL_RADIUS

        return x * DEFAULT_PROPORTIONAL_RADIUS if x <= cutoff else fixed

    return 0


def diamond_points(el):
    # bounds.ts: Math.floor(w/2) + 1 (there, the +1 keeps these numbers from being 0)
    w, h = el.get('width', 0), el.get('height', 0)
    hw = math.floor(w / 2) + 1
    hh = math.floor(h / 2) + 1

    return (hw, 0, w, hh, hw, h, 0, hh)


def generate_shape(el):
    t = el['type']
    if t in ('rectangle', 'iframe', 'embeddable'):
        w, h = el.get('width', 0), el.get('height', 0)
        if el.get('roundness'):
            r = corner_radius(min(w, h), el)
            o = R.resolve(rough_options(el, True))
            d = (f'M {r} 0 L {w - r} 0 Q {w} 0, {w} {r} L {w} {h - r} '
                 f'Q {w} {h}, {w - r} {h} L {r} {h} Q 0 {h}, 0 {h - r} '
                 f'L 0 {r} Q 0 0, {r} 0')

            return [(_fill_and_stroke_path(d, o), o)]

        o = R.resolve(rough_options(el, False))

        return [(_fill_and_stroke_rect(w, h, o), o)]

    if t == 'diamond':
        tx, ty, rx, ry, bx, by, lx, ly = diamond_points(el)
        if el.get('roundness'):
            vr = corner_radius(abs(tx - lx), el)
            hr = corner_radius(abs(ry - ty), el)
            o = R.resolve(rough_options(el, True))
            d = (f'M {tx + vr} {ty + hr} L {rx - vr} {ry - hr}\n'
                 f'            C {rx} {ry}, {rx} {ry}, {rx - vr} {ry + hr}\n'
                 f'            L {bx + vr} {by - hr}\n'
                 f'            C {bx} {by}, {bx} {by}, {bx - vr} {by - hr}\n'
                 f'            L {lx + vr} {ly + hr}\n'
                 f'            C {lx} {ly}, {lx} {ly}, {lx + vr} {ly - hr}\n'
                 f'            L {tx - vr} {ty + hr}\n'
                 f'            C {tx} {ty}, {tx} {ty}, {tx + vr} {ty + hr}')

            return [(_fill_and_stroke_path(d, o), o)]

        o = R.resolve(rough_options(el, False))
        pts = [[tx, ty], [rx, ry], [bx, by], [lx, ly]]

        return [(_fill_and_stroke_poly(pts, o), o)]

    if t == 'ellipse':
        o = R.resolve(rough_options(el, False))
        w, h = el.get('width', 0), el.get('height', 0)
        params = R.generate_ellipse_params(w, h, o)
        ops, core = R.ellipse_with_params(w / 2, h / 2, o, params)
        sets = []
        if o.get('fill'):
            if o.get('fillStyle') == 'solid':
                fill_ops, _ = R.ellipse_with_params(w / 2, h / 2, o, params)
                sets.append(('fillPath', fill_ops))
            else:
                sets.append(('fillSketch', _pattern_fill([core], o)))
        sets.append(('path', ops))

        return [(sets, o)]

    if t in ('line', 'arrow'):
        o = R.resolve(rough_options(el, False))
        points = [list(p) for p in (el.get('points') or [[0, 0]])] or [[0, 0]]
        if not el.get('roundness'):
            ops = (R.polygon(points, o) if o.get('fill') else R.linear_path(points, False, o))
        else:
            ops = R.curve(points, o)
        shapes = [([('path', ops)], o)]

        if t == 'arrow':
            start = el.get('startArrowhead', None)
            end = el.get('endArrowhead', 'arrow')
            for pos, head in (('start', start), ('end', end)):
                if head:
                    shapes += _arrowhead_shapes(el, ops, pos, head, o)

        return shapes

    return []


# rough's generator always computes the outline first and the fill second, both from one PRNG
# stream, and only puts the fill first on output (z order). Reversed, both get the wrong jitter.


def _fill_and_stroke_rect(w, h, o):
    outline = R.rectangle(0, 0, w, h, o)
    sets = []
    pts = [[0, 0], [w, 0], [w, h], [0, h]]
    if o.get('fill'):
        sets.append(('fillPath', R.solid_fill_polygon([pts], o)) if o.get('fillStyle') == 'solid'
                    else ('fillSketch', _pattern_fill([pts], o)))
    sets.append(('path', outline))

    return sets


def _fill_and_stroke_poly(pts, o):
    outline = R.polygon(pts, o)
    sets = []
    if o.get('fill'):
        sets.append(('fillPath', R.solid_fill_polygon([pts], o), True)
                    if o.get('fillStyle') == 'solid'
                    else ('fillSketch', _pattern_fill([pts], o)))
    sets.append(('path', outline))

    return sets


def _fill_and_stroke_path(d, o):
    outline = R.svg_path(d, o)
    sets = []
    if o.get('fill'):
        if o.get('fillStyle') == 'solid':
            # JS's {...o} copies the randomizer reference too, so the fill continues the outline's stream
            fo = dict(o)
            fo['disableMultiStroke'] = True
            fo['roughness'] = (o['roughness'] + o['fillShapeRoughnessGain']) if o['roughness'] else 0
            sets.append(('fillPath', _merged(R.svg_path(d, fo))))
        else:
            sets.append(('fillSketch', _pattern_fill(_path_polygons(d, o), o)))
    sets.append(('path', outline))

    return sets


def _merged(ops):
    return [op for i, op in enumerate(ops) if i == 0 or op[0] != 'move']


def _arrowhead_shapes(el, line_ops, position, head, options):
    pts = arrowhead_points(el, line_ops, position, head)
    if pts is None:
        return []

    lo = dict(options)
    lo.pop('randomizer', None)
    lo.pop('strokeLineDash', None)
    if el.get('strokeStyle') == 'dotted':
        d = dash_array_dotted(el.get('strokeWidth', 1) - 1)
        lo['strokeLineDash'] = [d[0], d[1] - 1]
    lo['roughness'] = min(1, lo.get('roughness') or 0)

    out = []
    if head in ('arrow', 'bar'):
        x2, y2, x3, y3, x4, y4 = pts
        for a, b, c, d2 in ((x3, y3, x2, y2), (x4, y4, x2, y2)):
            oo = R.resolve(lo)
            out.append(([('path', R.line(a, b, c, d2, oo))], oo))
    elif head in ('triangle', 'triangle_outline'):
        x, y, x2, y2, x3, y3 = pts[:6]
        to = dict(lo)
        to.pop('strokeLineDash', None)
        to['fill'] = el.get('strokeColor') if head == 'triangle' else '#ffffff'
        to['fillStyle'] = 'solid'
        to['roughness'] = min(1, lo.get('roughness') or 0)
        oo = R.resolve(to)
        poly = [[x, y], [x2, y2], [x3, y3], [x, y]]
        out.append(([('fillPath', R.solid_fill_polygon([poly], oo), True),
                     ('path', R.polygon(poly, oo))], oo))

    return out


def arrowhead_points(el, line_ops, position, head, offset_multiplier=0):
    ops = [op for op in line_ops]
    if len(ops) < 1:
        return None

    index = 1 if position == 'start' else len(ops) - 1
    if index < 1 or index >= len(ops):
        return None

    op, data = ops[index]
    if len(data) != 6:
        return None

    p3 = (data[4], data[5])
    p2 = (data[2], data[3])
    p1 = (data[0], data[1])
    prev_op, prev_data = ops[index - 1]
    p0 = (prev_data[0], prev_data[1]) if prev_op == 'move' else (prev_data[4], prev_data[5])

    def equation(t, i):
        return ((1 - t) ** 3 * p3[i] + 3 * t * (1 - t) ** 2 * p2[i]
                + 3 * t ** 2 * (1 - t) * p1[i] + p0[i] * t ** 3)

    x2, y2 = p0 if position == 'start' else p3
    x1, y1 = equation(0.3, 0), equation(0.3, 1)
    distance = math.hypot(x2 - x1, y2 - y1)
    if distance == 0:
        return None

    nx, ny = (x2 - x1) / distance, (y2 - y1) / distance
    size = {'arrow': 25, 'diamond': 12, 'diamond_outline': 12}.get(head, 15)

    pts = el.get('points') or [[0, 0]]
    if position == 'end':
        cx, cy = pts[-1][0], pts[-1][1]
        px, py = (pts[-2][0], pts[-2][1]) if len(pts) > 1 else (0, 0)
    else:
        cx, cy = pts[0][0], pts[0][1]
        px, py = (pts[1][0], pts[1][1]) if len(pts) > 1 else (0, 0)
    length = math.hypot(cx - px, cy - py)

    mult = 0.25 if head in ('diamond', 'diamond_outline') else 0.5
    min_size = min(size, length * mult)
    tx = x2 - nx * min_size * offset_multiplier
    ty = y2 - ny * min_size * offset_multiplier
    xs = tx - nx * min_size
    ys = ty - ny * min_size

    if head in ('circle', 'circle_outline'):
        diameter = math.hypot(ys - ty, xs - tx) + el.get('strokeWidth', 1) - 2

        return [tx, ty, diameter]

    angle = 90 if head == 'bar' else (20 if head == 'arrow' else 25)
    x3, y3 = _rotate(xs, ys, tx, ty, math.radians(-angle))
    x4, y4 = _rotate(xs, ys, tx, ty, math.radians(angle))

    return [tx, ty, x3, y3, x4, y4]


def _rotate(x, y, cx, cy, angle):
    return (cx + (x - cx) * math.cos(angle) - (y - cy) * math.sin(angle),
            cy + (x - cx) * math.sin(angle) + (y - cy) * math.cos(angle))


def _pattern_fill(polys, o):
    from hachure import hachure_fill

    return hachure_fill(polys, o)


def _path_polygons(d, o):
    distance = (1 + o['roughness']) / 2

    return R.points_on_path(d, 1, distance)


def cubic_bounds(p0, p1, p2, p3):
    out = []
    for i in (0, 1):
        a = -p0[i] + 3 * p1[i] - 3 * p2[i] + p3[i]
        b = 2 * (p0[i] - 2 * p1[i] + p2[i])
        c = p1[i] - p0[i]
        vals = [p0[i], p3[i]]
        ts = []
        if abs(a) < 1e-12:
            if abs(b) > 1e-12:
                ts.append(-c / b)
        else:
            disc = b * b - 4 * a * c
            if disc >= 0:
                sq = math.sqrt(disc)
                ts += [(-b + sq) / (2 * a), (-b - sq) / (2 * a)]
        for t in ts:
            if 0 < t < 1:
                mt = 1 - t
                vals.append(mt ** 3 * p0[i] + 3 * mt * mt * t * p1[i]
                            + 3 * mt * t * t * p2[i] + t ** 3 * p3[i])
        out.append((min(vals), max(vals)))

    return [out[0][0], out[1][0], out[0][1], out[1][1]]


def curve_ops_bounds(ops):
    minx = miny = float('inf')
    maxx = maxy = float('-inf')
    cur = (0, 0)
    for op, data in ops:
        if op == 'move':
            cur = (data[0], data[1])
        elif op == 'bcurveTo':
            b = cubic_bounds(cur, (data[0], data[1]), (data[2], data[3]), (data[4], data[5]))
            minx, miny = min(minx, b[0]), min(miny, b[1])
            maxx, maxy = max(maxx, b[2]), max(maxy, b[3])
            cur = (data[4], data[5])

    return [minx, miny, maxx, maxy]


def element_abs_coords(el, shape_cache):
    if el['type'] in ('line', 'arrow') and len(el.get('points') or []) >= 2:
        sets = shape_cache.get(el['id'])
        if sets:
            ops = None
            for kind, o in sets[0][0]:
                if kind == 'path':
                    ops = o
                    break
            if ops:
                b = curve_ops_bounds(ops)

                return [b[0] + el['x'], b[1] + el['y'], b[2] + el['x'], b[3] + el['y']]

    return [el['x'], el['y'], el['x'] + el.get('width', 0), el['y'] + el.get('height', 0)]


def element_bounds(el, shape_cache):
    x1, y1, x2, y2 = element_abs_coords(el, shape_cache)
    angle = el.get('angle') or 0
    if not angle:
        return [x1, y1, x2, y2]

    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2

    if el['type'] == 'ellipse':
        w, h = (x2 - x1) / 2, (y2 - y1) / 2
        cos, sin = math.cos(angle), math.sin(angle)
        ww = math.hypot(w * cos, h * sin)
        hh = math.hypot(h * cos, w * sin)

        return [cx - ww, cy - hh, cx + ww, cy + hh]

    if el['type'] == 'diamond':
        corners = ((cx, y1), (x1, cy), (x2, cy), (cx, y2))
    else:
        corners = ((x1, y1), (x1, y2), (x2, y2), (x2, y1))

    xs, ys = [], []
    for px, py in corners:
        rx, ry = _rotate(px, py, cx, cy, angle)
        xs.append(rx)
        ys.append(ry)

    return [min(xs), min(ys), max(xs), max(ys)]


def line_height_px(el):
    return el.get('fontSize', 20) * el.get('lineHeight', 1.25)


def vertical_offset(el):
    fam = el.get('fontFamily', 5)
    upm, asc, desc = FONT_METRICS.get(fam, FONT_METRICS[5])
    fs = el.get('fontSize', 20)
    em = fs / upm
    lh = line_height_px(el)
    line_gap = (lh - em * asc + em * desc) / 2

    return em * asc + line_gap


BOUND_TEXT_PADDING = 5
ARROW_LABEL_WIDTH_FRACTION = 0.7
ARROW_LABEL_FONT_SIZE_TO_MIN_WIDTH_RATIO = 11


def _js_round(x):
    """JS Math.round rounds half up (toward +inf), Python's round rounds half to even."""
    return math.floor(x + 0.5)


def container_coords(c):
    ox = oy = BOUND_TEXT_PADDING
    if c['type'] == 'ellipse':
        ox += (c.get('width', 0) / 2) * (1 - math.sqrt(2) / 2)
        oy += (c.get('height', 0) / 2) * (1 - math.sqrt(2) / 2)
    if c['type'] == 'diamond':
        ox += c.get('width', 0) / 4
        oy += c.get('height', 0) / 4

    return c['x'] + ox, c['y'] + oy


def bound_text_max_width(c, el):
    w = c.get('width', 0)
    if c['type'] in ('arrow', 'line'):
        min_w = el.get('fontSize', 20) * ARROW_LABEL_FONT_SIZE_TO_MIN_WIDTH_RATIO

        return max(ARROW_LABEL_WIDTH_FRACTION * w, min_w)

    if c['type'] == 'ellipse':
        return _js_round(w / 2 * math.sqrt(2)) - BOUND_TEXT_PADDING * 2

    if c['type'] == 'diamond':
        return _js_round(w / 2) - BOUND_TEXT_PADDING * 2

    return w - BOUND_TEXT_PADDING * 2


def bound_text_max_height(c, el):
    h = c.get('height', 0)
    if c['type'] in ('arrow', 'line'):
        return el.get('height', 0) if h - BOUND_TEXT_PADDING * 16 <= 0 else h

    if c['type'] == 'ellipse':
        return _js_round(h / 2 * math.sqrt(2)) - BOUND_TEXT_PADDING * 2

    if c['type'] == 'diamond':
        return _js_round(h / 2) - BOUND_TEXT_PADDING * 2

    return h - BOUND_TEXT_PADDING * 2


def bound_label_origin(el, container, shape_cache):
    w, h = el.get('width', 0), el.get('height', 0)
    if container['type'] in ('arrow', 'line'):
        pts = [(container['x'] + p[0], container['y'] + p[1])
               for p in (container.get('points') or [])]
        if len(pts) < 2:
            return el['x'], el['y']

        if len(pts) == 2:
            cx = (pts[0][0] + pts[1][0]) / 2
            cy = (pts[0][1] + pts[1][1]) / 2
        else:
            mid = (len(pts) - 1) // 2
            if len(pts) % 2 == 0:
                cx = (pts[mid][0] + pts[mid + 1][0]) / 2
                cy = (pts[mid][1] + pts[mid + 1][1]) / 2
            else:
                cx, cy = pts[mid]

        return cx - w / 2, cy - h / 2

    # Shape containers: place by textAlign / verticalAlign inside the inscribed rectangle. It is
    # not concentric with the outer box (Math.round, uneven padding), so centering on the outer
    # box would be off by a fraction of a pixel.
    x0, y0 = container_coords(container)
    max_w = bound_text_max_width(container, el)
    max_h = bound_text_max_height(container, el)

    valign = el.get('verticalAlign', 'top')
    if valign == 'top':
        y = y0
    elif valign == 'bottom':
        y = y0 + (max_h - h)
    else:
        y = y0 + (max_h / 2 - h / 2)

    talign = el.get('textAlign', 'left')
    if talign == 'left':
        x = x0
    elif talign == 'right':
        x = x0 + (max_w - w)
    else:
        x = x0 + (max_w / 2 - w / 2)

    angle = container.get('angle') or 0
    if angle:
        ccx, ccy = x0 + max_w / 2, y0 + max_h / 2
        rx, ry = _rotate(x + w / 2, y + h / 2, ccx, ccy, angle)

        return rx - w / 2, ry - h / 2

    return x, y


def esc(s):
    return (s.replace('&', '&amp;').replace('<', '&lt;')
             .replace('>', '&gt;').replace('"', '&quot;'))


def _n(v):
    if isinstance(v, int):
        return str(v)

    if v == int(v) and abs(v) < 1e15:
        return str(int(v))

    return repr(v)


def render_svg(scene, embed_font=True, background=None, padding=EXPORT_PADDING, scale=1):
    els = [dict(e) for e in scene.get('elements', []) if not e.get('isDeleted')]
    els.sort(key=lambda e: str(e.get('index') or ''))
    by_id = {e['id']: e for e in els}

    for el in els:
        cid = el.get('containerId')
        if el['type'] == 'text' and cid and cid in by_id:
            el['x'], el['y'] = bound_label_origin(el, by_id[cid], None)

    shape_cache = {}
    for el in els:
        if el['type'] in ('rectangle', 'diamond', 'ellipse', 'line', 'arrow',
                          'iframe', 'embeddable'):
            shape_cache[el['id']] = generate_shape(el)

    xs1 = [element_bounds(e, shape_cache) for e in els]
    if not xs1:
        w = h = padding * 2
        bg = f'<rect x="0" y="0" width="{_n(w)}" height="{_n(h)}" fill="{background}"/>' if background else ''

        return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<svg version="1.1" xmlns="http://www.w3.org/2000/svg"'
                f' viewBox="0 0 {_n(w)} {_n(h)}" width="{_n(w * scale)}"'
                f' height="{_n(h * scale)}">\n<!-- svg-source:excalidraw-mcp -->\n'
                f'{bg}\n</svg>\n')

    min_x = min(b[0] for b in xs1)
    min_y = min(b[1] for b in xs1)
    max_x = max(b[2] for b in xs1)
    max_y = max(b[3] for b in xs1)
    w = max_x - min_x + padding * 2
    h = max_y - min_y + padding * 2
    off_x = -min_x + padding
    off_y = -min_y + padding

    parts = []
    if background:
        parts.append(f'<rect x="0" y="0" width="{_n(w)}" height="{_n(h)}" fill="{background}"/>')

    for el in els:
        parts.append(render_element(el, off_x, off_y, shape_cache, by_id))

    style = ''
    if embed_font:
        css = _font_css({e.get('fontFamily', 5) for e in els if e['type'] == 'text'})
        if css:
            style = f'<defs><style class="style-fonts">\n{css}\n</style></defs>'

    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg version="1.1" xmlns="http://www.w3.org/2000/svg"'
            f' viewBox="0 0 {_n(w)} {_n(h)}" width="{_n(w * scale)}"'
            f' height="{_n(h * scale)}">\n<!-- svg-source:excalidraw-mcp -->\n'
            f'{style}\n' + '\n'.join(parts) + '\n</svg>\n')


FONT_DIR = Path(__file__).resolve().parent / 'fonts'

# These are excalidraw's own subset files, so unicode-range has to come along. Without it, a browser
# uses the subset for characters it doesn't have (CJK, for example) and shows empty boxes
# instead of falling back to a system font.
_FONT_FILES = {
    8: [('ComicShanns-latin.woff2',
         'U+20-7e,U+a1-a6,U+a8,U+ab-ac,U+af-b1,U+b4,U+b8,U+bb-bc,U+bf-cf,U+d1-d7,'
         'U+d9-de,U+e0-ef,U+f1-f7,U+f9-ff,U+131,U+152-153,U+2c6,U+2da,U+2dc,'
         'U+2013-2014,U+2018-201a,U+201c-201d,U+2020-2022,U+2026,U+2039-203a,'
         'U+2044,U+20ac,U+2191,U+2193,U+2212'),
        ('ComicShanns-math.woff2',
         'U+2c7,U+2d8-2d9,U+2db,U+2dd,U+315,U+2190,U+2192,U+2200,U+2203-2204,'
         'U+2264-2265,U+f6c3')],
    5: [('Excalifont-latin.woff2',
         'U+20-7e,U+a0-a3,U+a5-a6,U+a8-ab,U+ad-b1,U+b4,U+b6-b8,U+ba-ff,U+131,'
         'U+152-153,U+2bc,U+2c6,U+2da,U+2dc,U+304,U+308,U+2013-2014,U+2018-201a,'
         'U+201c-201e,U+2020,U+2022,U+2024-2026,U+2030,U+2039-203a,U+20ac,U+2122,'
         'U+2212')],
}


def _font_css(families):
    import base64
    out = []
    for fam in sorted(f for f in families if f in _FONT_FILES):
        for name, rng in _FONT_FILES[fam]:
            p = FONT_DIR / name
            if not p.exists():
                continue

            b64 = base64.b64encode(p.read_bytes()).decode()
            out.append(f'      @font-face {{ font-family: "{FONT_FAMILY[fam]}";'
                       f' src: url(data:font/woff2;base64,{b64});'
                       f' unicode-range: {rng}; }}')

    return '\n'.join(out)


def render_element(el, off_x, off_y, shape_cache, by_id):
    t = el['type']
    angle_deg = (180 * (el.get('angle') or 0)) / math.pi
    opacity = el.get('opacity', 100) / 100
    op_attr = (f' stroke-opacity="{_n(opacity)}" fill-opacity="{_n(opacity)}"'
               if opacity != 1 else '')

    if t == 'text':
        w, h = el.get('width', 0), el.get('height', 0)
        cx, cy = _rotate_center(el, shape_cache)
        container = by_id.get(el.get('containerId') or '')
        if container is not None and container['type'] == 'arrow':
            b = element_abs_coords(container, shape_cache)
            cx = (b[2] - b[0]) / 2 - (el['x'] - b[0])
            cy = (b[3] - b[1]) / 2 - (el['y'] - b[1])
        op_attr = (f' stroke-opacity="{_n(opacity)}" fill-opacity="{_n(opacity)}"'
                   if opacity != 1 else '')
        tx, ty = el['x'] + off_x, el['y'] + off_y
        lh = line_height_px(el)
        vo = vertical_offset(el)
        fam = el.get('fontFamily', 5)
        stack = FONT_STACK.get(fam, FONT_STACK[5])
        align = el.get('textAlign', 'left')
        anchor = {'left': 'start', 'center': 'middle', 'right': 'end'}.get(align, 'start')
        anchor_x = 0 if anchor == 'start' else (w / 2 if anchor == 'middle' else w)
        lines = re.sub(r'\r\n?', '\n', el.get('text', '')).split('\n')
        inner = []
        for i, line in enumerate(lines):
            inner.append(
                f'<text x="{_n(anchor_x)}" y="{_n(i * lh + vo)}" font-family="{stack}"'
                f' font-size="{_n(el.get("fontSize", 20))}px" fill="{el.get("strokeColor", "#1e1e1e")}"'
                f' text-anchor="{anchor}" style="white-space: pre;" direction="ltr"'
                f' dominant-baseline="alphabetic">{esc(line)}</text>')

        return (f'<g{op_attr} transform="translate({_n(tx)} {_n(ty)})'
                f' rotate({_n(angle_deg)} {_n(cx)} {_n(cy)})">'
                + ''.join(inner) + '</g>')

    if t == 'freedraw':
        cx, cy = _rotate_center(el, shape_cache)
        d = freedraw_path(el)
        if not d:
            return ''

        return (f'<g stroke="none"{op_attr}'
                f' transform="translate({_n(el["x"] + off_x)} {_n(el["y"] + off_y)})'
                f' rotate({_n(angle_deg)} {_n(cx)} {_n(cy)})">'
                f'<path fill="{el.get("strokeColor", "#1e1e1e")}" d="{d}"></path></g>')

    sets_list = shape_cache.get(el['id'])
    if not sets_list:
        return ''

    if t in ('line', 'arrow'):
        cx, cy = _rotate_center(el, shape_cache)
        op_attr = (f' stroke-opacity="{_n(opacity)}" fill-opacity="{_n(opacity)}"'
                   if opacity != 1 else '')
        inner = []
        for sets, o in sets_list:
            paths = _sets_to_paths(sets, o, el)
            inner.append(f'<g{op_attr} transform="translate({_n(el["x"] + off_x)}'
                         f' {_n(el["y"] + off_y)})'
                         f' rotate({_n(angle_deg)} {_n(cx)} {_n(cy)})">{paths}</g>')

        # Labeled arrows: excalidraw masks out the line under the label, or it would cross the text
        bound = _bound_text_of(el, by_id)
        mask = '<mask></mask>'
        mask_attr = ''
        if bound is not None:
            eox, eoy = el['x'] + off_x, el['y'] + off_y
            mw = el.get('width', 0) + 100 + eox
            mh = el.get('height', 0) + 100 + eoy
            mask_x = eox + bound['x'] - el['x']
            mask_y = eoy + bound['y'] - el['y']
            mask_attr = f' mask="url(#mask-{esc(el["id"])})"'
            mask = (f'<mask id="mask-{esc(el["id"])}" maskUnits="userSpaceOnUse" x="0"'
                    f' y="0" width="{_n(mw)}" height="{_n(mh)}">'
                    f'<rect x="0" y="0" fill="#fff" width="{_n(mw)}" height="{_n(mh)}"></rect>'
                    f'<rect x="{_n(mask_x)}" y="{_n(mask_y)}" fill="#000"'
                    f' width="{_n(bound.get("width", 0))}"'
                    f' height="{_n(bound.get("height", 0))}" opacity="1"></rect></mask>')

        return (f'<g{mask_attr} stroke-linecap="round">' + ''.join(inner) + '</g>' + mask)

    cx, cy = _rotate_center(el, shape_cache)
    inner = ''.join(_sets_to_paths(sets, o, el) for sets, o in sets_list)

    return (f'<g stroke-linecap="round"{op_attr}'
            f' transform="translate({_n(el["x"] + off_x)} {_n(el["y"] + off_y)})'
            f' rotate({_n(angle_deg)} {_n(cx)} {_n(cy)})">{inner}</g>')


def freedraw_path(el):
    """Approximate freehand strokes.

    excalidraw uses perfect-freehand (pressure) or @excalidraw/laser-pointer (constant width), two
    separate libraries. This widens the polyline by a constant amount instead: position, direction
    and weight are right, end caps and corners are not exact.
    """
    pts = [(float(q[0]), float(q[1])) for q in (el.get('points') or [])]
    r = el.get('strokeWidth', 1) * 1.4 / 2
    if len(pts) < 2:
        if not pts:
            return ''

        x, y = pts[0]

        return (f'M {_r2(x - r)} {_r2(y)} A {_r2(r)} {_r2(r)} 0 1 0 {_r2(x + r)} {_r2(y)}'
                f' A {_r2(r)} {_r2(r)} 0 1 0 {_r2(x - r)} {_r2(y)} Z')

    left, right = [], []
    for i, (x, y) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - x, pts[1][1] - y
        elif i == len(pts) - 1:
            dx, dy = x - pts[-2][0], y - pts[-2][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]

        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * r, dx / length * r
        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))

    ring = left + right[::-1]

    return ('M ' + ' L '.join(f'{_r2(x)} {_r2(y)}' for x, y in ring) + ' Z')


def _r2(v):
    return _n(round(v, 2))


def _bound_text_of(el, by_id):
    for b in (el.get('boundElements') or []):
        if b.get('type') == 'text':
            t = by_id.get(b.get('id'))
            if t is not None and not t.get('isDeleted'):
                return t

    return None


def _rotate_center(el, shape_cache):
    """excalidraw's rotation center: cx = (x2-x1)/2 - (x - x1).

    Not simply width/2: the subtraction loses precision (225 becomes 224.99999999999994), and that
    number goes into the SVG as is.
    """
    b = element_abs_coords(el, shape_cache)

    return ((b[2] - b[0]) / 2 - (el['x'] - b[0]),
            (b[3] - b[1]) / 2 - (el['y'] - b[1]))


def _sets_to_paths(sets, o, el):
    out = []
    for item in sets:
        kind, ops = item[0], item[1]
        evenodd = len(item) > 2 and item[2]
        d = R.ops_to_path(ops, 2)
        if not d:
            continue

        if kind == 'path':
            dash = ''
            if o.get('strokeLineDash'):
                dash = f' stroke-dasharray="{" ".join(_n(v) for v in o["strokeLineDash"])}"'
            out.append(f'<path d="{d}" stroke="{o["stroke"]}"'
                       f' stroke-width="{_n(o["strokeWidth"])}" fill="none"{dash}></path>')
        elif kind == 'fillPath':
            rule = ' fill-rule="evenodd"' if evenodd else ''
            out.append(f'<path d="{d}" stroke="none" stroke-width="0"'
                       f' fill="{o.get("fill") or "none"}"{rule}></path>')
        elif kind == 'fillSketch':
            fw = o.get('fillWeight', -1)
            if fw < 0:
                fw = o['strokeWidth'] / 2
            out.append(f'<path d="{d}" stroke="{o.get("fill") or "none"}"'
                       f' stroke-width="{_n(fw)}" fill="none"></path>')

    return ''.join(out)


def load_scene(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


CHROME_CANDIDATES = [
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',
    '/usr/bin/chromium', '/usr/bin/google-chrome',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
    '~/AppData/Local/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
]


def find_chrome():
    import os
    env = os.environ.get('EXCALIDRAW_MCP_CHROME')
    if env and Path(env).exists():
        return env

    for c in CHROME_CANDIDATES:
        browser = Path(c).expanduser()
        if browser.exists():
            return str(browser)

    return None


def svg_size(svg):
    m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)

    return (float(m.group(1)), float(m.group(2))) if m else (800.0, 600.0)


def render(scene, out_path, fmt='png', scale=2, background=True, padding=EXPORT_PADDING):
    import shutil
    import subprocess
    import tempfile

    bg = None
    if background:
        bg = (scene.get('appState') or {}).get('viewBackgroundColor') or '#ffffff'
    svg = render_svg(scene, embed_font=True, background=bg, padding=padding)
    w, h = svg_size(svg)
    out = Path(out_path).absolute()
    out.parent.mkdir(parents=True, exist_ok=True)

    if fmt == 'svg':
        out.write_text(svg, encoding='utf-8')

        return {'path': str(out), 'width': w, 'height': h, 'format': 'svg'}

    chrome = find_chrome()
    if chrome is None:
        alt = out.with_suffix('.svg')
        alt.write_text(svg, encoding='utf-8')

        return {'path': str(alt), 'width': w, 'height': h, 'format': 'svg',
                'note': 'Chrome not found, so only the SVG was written. Set '
                        'EXCALIDRAW_MCP_CHROME to a Chromium-based browser executable to get PNGs.'}

    tmp = Path(tempfile.mkdtemp())
    try:
        src = tmp / 'scene.svg'
        src.write_text(svg, encoding='utf-8')
        out.unlink(missing_ok=True)
        # A profile of its own: with the default one, a browser that is already open can take over
        # the command, and no screenshot is written.
        cmd = [chrome, '--headless', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
               f'--user-data-dir={tmp / "profile"}',
               f'--force-device-scale-factor={scale}',
               f'--window-size={math.ceil(w)},{math.ceil(h)}',
               f'--screenshot={out}', src.as_uri()]
        r = subprocess.run(cmd, capture_output=True, timeout=120)
        if not out.exists():
            raise RuntimeError(f'Chrome produced no PNG: {r.stderr.decode(errors="replace")[-400:]}')
    finally:
        # Windows can still hold files of the profile for a moment
        shutil.rmtree(tmp, ignore_errors=True)

    return {'path': str(out), 'width': math.ceil(w * scale),
            'height': math.ceil(h * scale), 'format': 'png'}


def describe(scene):
    els = [e for e in scene.get('elements', []) if not e.get('isDeleted')]
    els.sort(key=lambda e: str(e.get('index') or ''))
    by_id = {e['id']: e for e in els}
    label_of = {}
    name_of = {}
    for e in els:
        if e['type'] == 'text' and e.get('containerId'):
            label_of[e['containerId']] = e.get('originalText') or e.get('text', '')

        n = e.get('name')
        if isinstance(n, str) and n.strip():
            name_of[e['id']] = n

    inferred = {}
    free_texts = [e for e in els if e['type'] == 'text' and not e.get('containerId')]
    for sh in els:
        if sh['type'] not in ('rectangle', 'ellipse', 'diamond') or label_of.get(sh['id']):
            continue

        best, best_d = None, None
        scx = sh['x'] + sh.get('width', 0) / 2
        scy = sh['y'] + sh.get('height', 0) / 2
        for t in free_texts:
            tcx = t['x'] + t.get('width', 0) / 2
            tcy = t['y'] + t.get('height', 0) / 2
            if not (sh['x'] <= tcx <= sh['x'] + sh.get('width', 0)
                    and sh['y'] <= tcy <= sh['y'] + sh.get('height', 0)):
                continue

            if t.get('height', 0) > sh.get('height', 0):
                continue

            d = math.hypot(tcx - scx, tcy - scy)
            if best_d is None or d < best_d:
                best, best_d = t, d
        if best is not None:
            inferred[sh['id']] = best.get('originalText') or best.get('text', '')

    def _label(eid):
        # No fallback to the element's own name (a frame's name). excalidraw_build indexes these
        # labels as "@label" with setdefault, so a frame named Storage would take "@Storage" from
        # the box that is labeled Storage, and an edge would silently connect to the frame.
        # Names are reported separately in d['names'].
        if label_of.get(eid):
            return label_of[eid]

        return ('~' + inferred[eid]) if eid in inferred else ''

    shapes, arrows, notes = [], [], []
    for e in els:
        t = e['type']
        if t in ('rectangle', 'ellipse', 'diamond', 'image', 'frame'):
            sh = {
                'id': e['id'], 'type': t, 'label': _label(e['id']),
                'x': round(e['x']), 'y': round(e['y']),
                'w': round(e.get('width', 0)), 'h': round(e.get('height', 0)),
                'stroke': e.get('strokeColor'), 'bg': e.get('backgroundColor'),
            }
            if e['id'] in name_of:
                sh['name'] = name_of[e['id']]

            shapes.append(sh)
        elif t in ('arrow', 'line'):
            sb, eb = e.get('startBinding'), e.get('endBinding')
            arrows.append({
                'id': e['id'], 'type': t, 'label': label_of.get(e['id'], ''),
                'from': (sb or {}).get('elementId'), 'to': (eb or {}).get('elementId'),
                'x': round(e['x']), 'y': round(e['y']),
                'points': [[round(p[0]), round(p[1])] for p in (e.get('points') or [])],
                'stroke': e.get('strokeColor'), 'style': e.get('strokeStyle'),
            })
        elif t == 'text':
            note = {'id': e['id'], 'x': round(e['x']), 'y': round(e['y']),
                    'text': e.get('text', '')}

            original = e.get('originalText')
            if isinstance(original, str) and original != note['text']:
                note['originalText'] = original

            if e.get('containerId'):
                note['of'] = e['containerId']

            notes.append(note)
        elif t == 'freedraw':
            shapes.append({'id': e['id'], 'type': 'freedraw (rendered approximately)',
                           'label': '', 'x': round(e['x']), 'y': round(e['y']),
                           'w': round(e.get('width', 0)), 'h': round(e.get('height', 0)),
                           'stroke': e.get('strokeColor'), 'bg': None})

    def name(eid):
        el = by_id.get(eid)
        if not el:
            return None

        return _label(eid) or f'{el["type"]}@{round(el["x"])},{round(el["y"])}'

    def nearest_shape(px, py, limit=60):
        best, best_d = None, None
        for sh in els:
            if sh['type'] not in ('rectangle', 'ellipse', 'diamond'):
                continue

            dx = max(sh['x'] - px, 0, px - (sh['x'] + sh.get('width', 0)))
            dy = max(sh['y'] - py, 0, py - (sh['y'] + sh.get('height', 0)))
            d = math.hypot(dx, dy)
            if d <= limit and (best_d is None or d < best_d):
                best, best_d = sh, d

        return best

    for a in arrows:
        el = by_id[a['id']]
        pts = el.get('points') or [[0, 0]]
        for side, idx in (('from', 0), ('to', -1)):
            if a[side] is None:
                sh = nearest_shape(el['x'] + pts[idx][0], el['y'] + pts[idx][1])
                if sh is not None:
                    a[side] = sh['id']
                    a[side + 'Inferred'] = True
        a['fromName'] = name(a['from'])
        a['toName'] = name(a['to'])
        if a.get('fromInferred') and a['fromName']:
            a['fromName'] = '~' + a['fromName'].lstrip('~')
        if a.get('toInferred') and a['toName']:
            a['toName'] = '~' + a['toName'].lstrip('~')

    xs = [e['x'] for e in els] + [e['x'] + e.get('width', 0) for e in els]
    ys = [e['y'] for e in els] + [e['y'] + e.get('height', 0) for e in els]
    bounds = ({'x': round(min(xs)), 'y': round(min(ys)),
               'w': round(max(xs) - min(xs)), 'h': round(max(ys) - min(ys))}
              if xs else {'x': 0, 'y': 0, 'w': 0, 'h': 0})

    names = [{'id': e['id'], 'type': e['type'], 'x': round(e['x']), 'y': round(e['y']),
              'name': name_of[e['id']]} for e in els if e['id'] in name_of]

    return {
        'elements': len(els),
        'bounds': bounds,
        'shapes': shapes, 'arrows': arrows, 'texts': notes, 'names': names,
    }


if __name__ == '__main__':
    import sys
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else str(Path(src).with_suffix('.svg'))
    if dst.endswith('.png'):
        print(render(load_scene(src), dst, 'png',
                     scale=2, background='--nobg' not in sys.argv))
    else:
        bg = None
        if '--bg' in sys.argv:
            bg = (load_scene(src).get('appState') or {}).get('viewBackgroundColor', '#ffffff')
        svg = render_svg(load_scene(src), embed_font='--nofont' not in sys.argv,
                         background=bg)
        Path(dst).write_text(svg, encoding='utf-8')
        print(dst, len(svg), 'bytes')
