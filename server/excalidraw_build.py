import hashlib
import json
import math

COLORS = {
    'black': '#1e1e1e', 'red': '#e03131', 'green': '#2f9e44', 'blue': '#1971c2',
    'orange': '#f08c00', 'violet': '#9c36b5', 'grey': '#868e96', 'gray': '#868e96',
    'teal': '#0c8599', 'yellow': '#f08c00',
}
BG_COLORS = {
    'red': '#ffc9c9', 'green': '#b2f2bb', 'blue': '#a5d8ff', 'yellow': '#ffec99',
    'violet': '#eebefa', 'orange': '#ffd8a8', 'grey': '#e9ecef', 'gray': '#e9ecef',
    'transparent': 'transparent',
}

# Advance width of one character / fontSize. Comic Shanns (8) is monospaced, so 0.55 is exact
# (11px per character at fontSize 20). The others are approximations: excalidraw measures again with
# the real font when it opens the file, so they only affect images rendered here.
CHAR_W = {8: 0.55, 3: 0.6, 2: 0.5, 5: 0.5, 6: 0.5, 7: 0.5, 1: 0.5}
DEFAULT_FONT = 8
DEFAULT_FONT_SIZE = 20
LINE_HEIGHT = 1.25
PADDING = 12
BIND_GAP = 4
EPOCH = 1782500000000  # fixed timestamp, so the same spec always gives a byte-identical file

_ID_ALPHABET = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_'
_INDEX_ALPHABET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'


def _mk_id(namespace, key):
    h = hashlib.sha256(f'{namespace}:{key}'.encode()).digest()

    return ''.join(_ID_ALPHABET[b % 64] for b in h[:21])


def _mk_seed(namespace, key):
    h = hashlib.sha256(f'seed:{namespace}:{key}'.encode()).digest()

    return int.from_bytes(h[:4], 'big') % (2 ** 31 - 1) + 1


def _index_key(i):
    if i < 62:
        return 'a' + _INDEX_ALPHABET[i]

    i -= 62
    if i < 62 * 62:
        return 'b' + _INDEX_ALPHABET[i // 62] + _INDEX_ALPHABET[i % 62]

    i -= 62 * 62

    return ('c' + _INDEX_ALPHABET[i // 3844] + _INDEX_ALPHABET[(i // 62) % 62]
            + _INDEX_ALPHABET[i % 62])


def text_width(text, font=DEFAULT_FONT, size=DEFAULT_FONT_SIZE):
    adv = CHAR_W.get(font, 0.5)
    widest = 0.0
    for line in text.split('\n'):
        w = 0.0
        for ch in line:
            w += size * (1.0 if _is_wide(ch) else adv)
        widest = max(widest, w)

    return widest


def _is_wide(ch):
    o = ord(ch)

    return (0x1100 <= o <= 0x115F or 0x2E80 <= o <= 0xA4CF or 0xAC00 <= o <= 0xD7A3
            or 0xF900 <= o <= 0xFAFF or 0xFE30 <= o <= 0xFE6F or 0xFF00 <= o <= 0xFF60
            or 0xFFE0 <= o <= 0xFFE6 or 0x1F300 <= o <= 0x1FAFF)


def text_height(text, size=DEFAULT_FONT_SIZE):
    return len(text.split('\n')) * size * LINE_HEIGHT


BOUND_TEXT_PADDING = 5


def _fit_for_label(kind, tw, th):
    """How large a shape must be so excalidraw doesn't wrap its bound label.

    The usable width is not the shape's width but that of its inscribed rectangle
    (textElement.ts getBoundTextMaxWidth):
      rectangle  w - 10
      ellipse    round(w/2 * sqrt(2)) - 10   -> about 0.707w
      diamond    round(w/2) - 10             -> only half
    Getting this wrong shows: the app wraps the text, the image rendered here doesn't.
    """
    if not tw:
        return 0, 0

    need_w = tw + BOUND_TEXT_PADDING * 2 + 2
    need_h = th + BOUND_TEXT_PADDING * 2 + 2
    if kind == 'ellipse':
        return need_w * math.sqrt(2), need_h * math.sqrt(2)

    if kind == 'diamond':
        return need_w * 2, need_h * 2

    return tw + PADDING * 2, th + PADDING * 2


def _color(name, table=COLORS, default='#1e1e1e'):
    if not name:
        return default

    return table.get(name, name if name.startswith('#') else default)


def _base_element(kind, idx, eid, seed, x, y, w, h, spec):
    return {
        'id': eid,
        'type': kind,
        'x': x,
        'y': y,
        'width': w,
        'height': h,
        'angle': spec.get('angle', 0),
        'strokeColor': _color(spec.get('color')),
        'backgroundColor': _color(spec.get('bg'), BG_COLORS, 'transparent'),
        'fillStyle': spec.get('fill', 'solid'),
        'strokeWidth': 4 if spec.get('bold') else 2,
        'strokeStyle': 'dashed' if spec.get('dashed') else (
            'dotted' if spec.get('dotted') else 'solid'),
        'roughness': spec.get('roughness', 1),
        'opacity': spec.get('opacity', 100),
        'groupIds': [],
        'frameId': None,
        'index': _index_key(idx),
        'roundness': None,
        'seed': seed,
        'version': 1,
        'versionNonce': seed,
        'isDeleted': False,
        'boundElements': [],
        'updated': EPOCH,
        'link': None,
        'locked': False,
    }


def _text_element(idx, eid, seed, text, x, y, spec, font, size, container_id=None,
                  align='left', valign='top'):
    el = _base_element('text', idx, eid, seed, x, y,
                       text_width(text, font, size), text_height(text, size), spec)
    el.update({
        'text': text,
        'fontSize': size,
        'fontFamily': font,
        'textAlign': align,
        'verticalAlign': valign,
        'containerId': container_id,
        'originalText': text,
        'autoResize': True,
        'lineHeight': LINE_HEIGHT,
        'backgroundColor': 'transparent',
        'fillStyle': 'solid',
        'strokeWidth': 2,
        'strokeStyle': 'solid',
    })

    return el


def _boundary_point(node, tx, ty, gap=BIND_GAP):
    cx = node['x'] + node['width'] / 2
    cy = node['y'] + node['height'] / 2
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy

    hw, hh = node['width'] / 2, node['height'] / 2
    kind = node['type']

    if kind == 'ellipse':
        denom = math.hypot(dx / hw, dy / hh) if hw and hh else 1
        t = 1 / denom if denom else 0
    elif kind == 'diamond':
        denom = abs(dx) / hw + abs(dy) / hh if hw and hh else 1
        t = 1 / denom if denom else 0
    else:
        tx_ = hw / abs(dx) if dx else float('inf')
        ty_ = hh / abs(dy) if dy else float('inf')
        t = min(tx_, ty_)

    px, py = cx + dx * t, cy + dy * t
    length = math.hypot(dx, dy)
    if length:
        px += dx / length * gap
        py += dy / length * gap

    return px, py


def _fixed_point(node, px, py):
    """Convert an absolute point to the 0..1 ratio that bindings store.

    It must be clamped to [0, 1]. Endpoints sit outside the shape to leave a gap, so the plain
    ratio goes out of range, and because excalidraw stores a ratio, the gap would grow with the
    shape when someone resizes it.
    """
    w = node['width'] or 1
    h = node['height'] or 1
    fx = min(1.0, max(0.0, (px - node['x']) / w))
    fy = min(1.0, max(0.0, (py - node['y']) / h))

    return [fx, fy]


def build(spec, base=None):
    font = spec.get('font', DEFAULT_FONT)
    size = spec.get('fontSize', DEFAULT_FONT_SIZE)
    ns = spec.get('ns', 'v1')

    elements = []
    by_key = {}
    if base:
        elements = [e for e in base.get('elements', []) if not e.get('isDeleted')]
        elements.sort(key=lambda e: str(e.get('index') or ''))
        for e in elements:
            by_key[e['id']] = e
        try:
            import excalidraw_render as _R
            for s in _R.describe(base)['shapes']:
                if s['label']:
                    by_key.setdefault('@' + s['label'].lstrip('~'), by_key[s['id']])
        except Exception:  # noqa: BLE001
            pass

    idx = len(elements)

    def next_index():
        nonlocal idx
        k = _index_key(idx + 1000 if base else idx)
        idx += 1

        return k

    deferred = []
    for i, n in enumerate(spec.get('nodes', [])):
        if n.get('around'):
            deferred.append((i, n))
            continue

        _add_node(elements, by_key, n, i, ns, font, size, next_index)

    for i, n in deferred:
        _add_node(elements, by_key, n, i, ns, font, size, next_index, by_key)

    for i, t in enumerate(spec.get('texts', [])):
        key = t.get('id') or f'text{i}'
        eid = _mk_id(ns, f'text:{key}')
        el = _text_element(0, eid, _mk_seed(ns, f'text:{key}'), t['text'],
                           t['x'], t['y'], t, t.get('font', font),
                           t.get('size', size), align=t.get('align', 'left'))
        el['index'] = next_index()
        elements.append(el)
        by_key[key] = el

    for i, e in enumerate(spec.get('edges', [])):
        _add_edge(elements, by_key, e, i, ns, font, size, next_index)

    return {
        'type': 'excalidraw',
        'version': 2,
        'source': 'https://excalidraw.com',
        'elements': elements,
        'appState': {
            'gridSize': 20,
            'gridStep': 5,
            'gridModeEnabled': False,
            'viewBackgroundColor': spec.get('background', '#ffffff'),
        },
        'files': base.get('files', {}) if base else {},
    }


def _add_node(elements, by_key, n, i, ns, font, size, next_index, resolved=None):
    key = n.get('id') or f'node{i}'
    eid = _mk_id(ns, f'node:{key}')
    seed = _mk_seed(ns, f'node:{key}')
    text = n.get('text', '')
    shape = n.get('shape', 'rect')
    kind = {'rect': 'rectangle', 'sharp': 'rectangle', 'box': 'rectangle',
            'ellipse': 'ellipse', 'circle': 'ellipse',
            'diamond': 'diamond'}.get(shape, 'rectangle')

    if n.get('around') and resolved is not None:
        members = [resolved[k] for k in n['around'] if k in resolved]
        if not members:
            return

        pad = n.get('pad', 24)
        x = min(m['x'] for m in members) - pad
        y = min(m['y'] for m in members) - pad
        w = max(m['x'] + m['width'] for m in members) + pad - x
        h = max(m['y'] + m['height'] for m in members) + pad - y
    else:
        tw = text_width(text, font, size) if text else 0
        th = text_height(text, size) if text else 0
        need_w, need_h = _fit_for_label(kind, tw, th)
        # A given w/h is a lower bound: excalidraw wraps a label that doesn't fit, the renderer
        # here doesn't, and the two pictures would differ
        w = max(n.get('w', 0), need_w, 60 if text else 100)
        h = max(n.get('h', 0), need_h, 50 if text else 60)
        x, y = n.get('x', 0), n.get('y', 0)

    el = _base_element(kind, 0, eid, seed, x, y, w, h, n)
    el['index'] = next_index()
    if shape != 'sharp' and kind in ('rectangle', 'diamond'):
        el['roundness'] = {'type': 3}
    elif kind == 'ellipse':
        el['roundness'] = {'type': 2}
    elements.append(el)
    by_key[key] = el

    if text:
        label_at = n.get('labelAt', 'bottom' if n.get('around') else 'center')
        tid = _mk_id(ns, f'label:{key}')
        tseed = _mk_seed(ns, f'label:{key}')
        if label_at == 'center':
            tel = _text_element(0, tid, tseed, text, 0, 0, n, n.get('font', font),
                                n.get('size', size), container_id=eid,
                                align='center', valign='middle')
            tel['x'] = x + w / 2 - tel['width'] / 2
            tel['y'] = y + h / 2 - tel['height'] / 2
            el['boundElements'] = [{'id': tid, 'type': 'text'}]
        else:
            tel = _text_element(0, tid, tseed, text, 0, 0, n, n.get('font', font),
                                n.get('size', size), align='center')
            tel['x'] = x + w / 2 - tel['width'] / 2
            tel['y'] = (y + h - tel['height'] - 6 if label_at == 'bottom'
                        else y + 6)
        tel['index'] = next_index()
        tel['strokeColor'] = _color(n.get('textColor') or n.get('color'))
        elements.append(tel)


def _add_edge(elements, by_key, e, i, ns, font, size, next_index):
    src = by_key.get(e.get('from'))
    dst = by_key.get(e.get('to'))
    if src is None or dst is None:
        return

    key = e.get('id') or f'edge{i}:{e.get("from")}->{e.get("to")}'
    eid = _mk_id(ns, f'edge:{key}')
    seed = _mk_seed(ns, f'edge:{key}')

    scx, scy = src['x'] + src['width'] / 2, src['y'] + src['height'] / 2
    dcx, dcy = dst['x'] + dst['width'] / 2, dst['y'] + dst['height'] / 2
    via = e.get('via') or []
    first_target = via[0] if via else (dcx, dcy)
    last_target = via[-1] if via else (scx, scy)

    x1, y1 = _boundary_point(src, first_target[0], first_target[1], e.get('gap', BIND_GAP))
    x2, y2 = _boundary_point(dst, last_target[0], last_target[1], e.get('gap', BIND_GAP))

    pts = [[0, 0]] + [[v[0] - x1, v[1] - y1] for v in via] + [[x2 - x1, y2 - y1]]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]

    el = _base_element('arrow', 0, eid, seed, x1, y1,
                       max(xs) - min(xs), max(ys) - min(ys), e)
    el['index'] = next_index()
    el['points'] = pts
    el['roundness'] = {'type': 2}
    el['elbowed'] = False
    el['startArrowhead'] = 'arrow' if (e.get('both') or e.get('reverse')) else None
    el['endArrowhead'] = None if (e.get('none') or e.get('reverse')) else 'arrow'
    el['startBinding'] = {'elementId': src['id'], 'mode': 'orbit',
                          'fixedPoint': _fixed_point(src, x1, y1)}
    el['endBinding'] = {'elementId': dst['id'], 'mode': 'orbit',
                        'fixedPoint': _fixed_point(dst, x2, y2)}
    src.setdefault('boundElements', []).append({'id': eid, 'type': 'arrow'})
    dst.setdefault('boundElements', []).append({'id': eid, 'type': 'arrow'})
    elements.append(el)

    label = e.get('label')
    if label:
        tid = _mk_id(ns, f'edgelabel:{key}')
        tel = _text_element(0, tid, _mk_seed(ns, f'edgelabel:{key}'), label, 0, 0,
                            e, e.get('font', font), e.get('size', size),
                            container_id=eid, align='center', valign='middle')
        mid = len(pts) // 2
        if len(pts) % 2 == 0:
            mx = x1 + (pts[mid - 1][0] + pts[mid][0]) / 2
            my = y1 + (pts[mid - 1][1] + pts[mid][1]) / 2
        else:
            mx, my = x1 + pts[mid][0], y1 + pts[mid][1]
        tel['x'] = mx - tel['width'] / 2
        tel['y'] = my - tel['height'] / 2
        tel['index'] = next_index()
        tel['strokeColor'] = _color(e.get('textColor') or e.get('color'))
        el['boundElements'] = [{'id': tid, 'type': 'text'}]
        elements.append(tel)


def dumps(scene):
    return json.dumps(scene, indent=2, ensure_ascii=False)
