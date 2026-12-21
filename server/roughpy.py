"""Python port of rough.js (v4): strokes, plus solid and hachure fills.

Ported from https://github.com/rough-stuff/rough (MIT), src/{math,core,renderer,generator}.ts.
It follows the original line by line: the order and number of random draws and every constant must
match the JS version, or the same seed gives different jitter.
"""

import math
import random as _pyrandom
from decimal import Decimal, ROUND_HALF_UP


class Random:
    """rough's math.ts: ((2**31 - 1) & (seed = Math.imul(48271, seed))) / 2**31

    Math.imul multiplies signed 32-bit integers. This keeps the u32 bit pattern, which is the same.
    """

    def __init__(self, seed):
        self.seed = int(seed) & 0xFFFFFFFF

    def next(self):
        if self.seed:
            self.seed = (48271 * self.seed) & 0xFFFFFFFF
            return (self.seed & 0x7FFFFFFF) / 2 ** 31

        return _pyrandom.random()


DEFAULT_OPTIONS = {
    'maxRandomnessOffset': 2,
    'roughness': 1,
    'bowing': 1,
    'stroke': '#000',
    'strokeWidth': 1,
    'curveTightness': 0,
    'curveFitting': 0.95,
    'curveStepCount': 9,
    'fillStyle': 'hachure',
    'fillWeight': -1,
    'hachureAngle': -41,
    'hachureGap': -1,
    'dashOffset': -1,
    'dashGap': -1,
    'zigzagOffset': -1,
    'seed': 0,
    'disableMultiStroke': False,
    'disableMultiStrokeFill': False,
    'preserveVertices': False,
    'fillShapeRoughnessGain': 0.8,
}


def resolve(options=None):
    o = dict(DEFAULT_OPTIONS)
    if options:
        o.update(options)
    o.pop('randomizer', None)

    return o


def _clone_alter_seed(o):
    r = dict(o)
    r.pop('randomizer', None)
    if o.get('seed'):
        r['seed'] = o['seed'] + 1

    return r


def _random(o):
    if 'randomizer' not in o:
        o['randomizer'] = Random(o.get('seed') or 0)

    return o['randomizer'].next()


def _offset(lo, hi, o, roughness_gain=1):
    return o['roughness'] * roughness_gain * ((_random(o) * (hi - lo)) + lo)


def _offset_opt(x, o, roughness_gain=1):
    return _offset(-x, x, o, roughness_gain)


def _line(x1, y1, x2, y2, o, move, overlay):
    length_sq = (x1 - x2) ** 2 + (y1 - y2) ** 2
    length = math.sqrt(length_sq)
    if length < 200:
        gain = 1
    elif length > 500:
        gain = 0.4
    else:
        gain = (-0.0016668) * length + 1.233334

    offset = o['maxRandomnessOffset'] or 0
    if (offset * offset * 100) > length_sq:
        offset = length / 10
    half_offset = offset / 2
    diverge = 0.2 + _random(o) * 0.2

    mid_x = o['bowing'] * o['maxRandomnessOffset'] * (y2 - y1) / 200
    mid_y = o['bowing'] * o['maxRandomnessOffset'] * (x1 - x2) / 200
    mid_x = _offset_opt(mid_x, o, gain)
    mid_y = _offset_opt(mid_y, o, gain)

    ops = []
    keep = o['preserveVertices']
    rand_half = lambda: _offset_opt(half_offset, o, gain)
    rand_full = lambda: _offset_opt(offset, o, gain)

    if move:
        if overlay:
            ops.append(('move', [x1 + (0 if keep else rand_half()),
                                 y1 + (0 if keep else rand_half())]))
        else:
            ops.append(('move', [x1 + (0 if keep else rand_full()),
                                 y1 + (0 if keep else rand_full())]))

    r = rand_half if overlay else rand_full
    ops.append(('bcurveTo', [
        mid_x + x1 + (x2 - x1) * diverge + r(),
        mid_y + y1 + (y2 - y1) * diverge + r(),
        mid_x + x1 + 2 * (x2 - x1) * diverge + r(),
        mid_y + y1 + 2 * (y2 - y1) * diverge + r(),
        x2 + (0 if keep else r()),
        y2 + (0 if keep else r()),
    ]))

    return ops


def _double_line(x1, y1, x2, y2, o, filling=False):
    single = o['disableMultiStrokeFill'] if filling else o['disableMultiStroke']
    o1 = _line(x1, y1, x2, y2, o, True, False)
    if single:
        return o1

    return o1 + _line(x1, y1, x2, y2, o, True, True)


def _curve(points, close_point, o):
    n = len(points)
    ops = []
    if n > 3:
        s = 1 - o['curveTightness']
        ops.append(('move', [points[1][0], points[1][1]]))
        for i in range(1, n - 2):
            b1 = [points[i][0] + (s * points[i + 1][0] - s * points[i - 1][0]) / 6,
                  points[i][1] + (s * points[i + 1][1] - s * points[i - 1][1]) / 6]
            b2 = [points[i + 1][0] + (s * points[i][0] - s * points[i + 2][0]) / 6,
                  points[i + 1][1] + (s * points[i][1] - s * points[i + 2][1]) / 6]
            ops.append(('bcurveTo', [b1[0], b1[1], b2[0], b2[1],
                                     points[i + 1][0], points[i + 1][1]]))

        if close_point and len(close_point) == 2:
            ro = o['maxRandomnessOffset']
            ops.append(('lineTo', [close_point[0] + _offset_opt(ro, o),
                                   close_point[1] + _offset_opt(ro, o)]))
    elif n == 3:
        ops.append(('move', [points[1][0], points[1][1]]))
        ops.append(('bcurveTo', [points[1][0], points[1][1],
                                 points[2][0], points[2][1],
                                 points[2][0], points[2][1]]))
    elif n == 2:
        ops += _line(points[0][0], points[0][1], points[1][0], points[1][1], o, True, True)

    return ops


def _curve_with_offset(points, offset, o):
    if not points:
        return []

    ps = [[points[0][0] + _offset_opt(offset, o), points[0][1] + _offset_opt(offset, o)],
          [points[0][0] + _offset_opt(offset, o), points[0][1] + _offset_opt(offset, o)]]
    for i in range(1, len(points)):
        ps.append([points[i][0] + _offset_opt(offset, o),
                   points[i][1] + _offset_opt(offset, o)])
        if i == len(points) - 1:
            ps.append([points[i][0] + _offset_opt(offset, o),
                       points[i][1] + _offset_opt(offset, o)])

    return _curve(ps, None, o)


def _bezier_to(x1, y1, x2, y2, x, y, current, o):
    ops = []
    ros = [o['maxRandomnessOffset'] or 1, (o['maxRandomnessOffset'] or 1) + 0.3]
    iterations = 1 if o['disableMultiStroke'] else 2
    keep = o['preserveVertices']
    for i in range(iterations):
        if i == 0:
            ops.append(('move', [current[0], current[1]]))
        else:
            ops.append(('move', [current[0] + (0 if keep else _offset_opt(ros[0], o)),
                                 current[1] + (0 if keep else _offset_opt(ros[0], o))]))

        f = [x, y] if keep else [x + _offset_opt(ros[i], o), y + _offset_opt(ros[i], o)]
        ops.append(('bcurveTo', [x1 + _offset_opt(ros[i], o), y1 + _offset_opt(ros[i], o),
                                 x2 + _offset_opt(ros[i], o), y2 + _offset_opt(ros[i], o),
                                 f[0], f[1]]))

    return ops


def line(x1, y1, x2, y2, o):
    return _double_line(x1, y1, x2, y2, o)


def linear_path(points, close, o):
    n = len(points or [])
    if n > 2:
        ops = []
        for i in range(n - 1):
            ops += _double_line(points[i][0], points[i][1],
                                points[i + 1][0], points[i + 1][1], o)
        if close:
            ops += _double_line(points[n - 1][0], points[n - 1][1],
                                points[0][0], points[0][1], o)

        return ops

    if n == 2:
        return line(points[0][0], points[0][1], points[1][0], points[1][1], o)

    return []


def polygon(points, o):
    return linear_path(points, True, o)


def rectangle(x, y, w, h, o):
    return polygon([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], o)


def curve(points, o):
    if not points:
        return []

    o1 = _curve_with_offset(points, 1 * (1 + o['roughness'] * 0.2), o)
    o2 = [] if o['disableMultiStroke'] else _curve_with_offset(
        points, 1.5 * (1 + o['roughness'] * 0.22), _clone_alter_seed(o))

    return o1 + o2


def generate_ellipse_params(width, height, o):
    psq = math.sqrt(math.pi * 2 * math.sqrt(((width / 2) ** 2 + (height / 2) ** 2) / 2))
    step_count = math.ceil(max(o['curveStepCount'],
                               (o['curveStepCount'] / math.sqrt(200)) * psq))
    increment = (math.pi * 2) / step_count
    rx = abs(width / 2)
    ry = abs(height / 2)
    fit = 1 - o['curveFitting']
    rx += _offset_opt(rx * fit, o)
    ry += _offset_opt(ry * fit, o)

    return {'increment': increment, 'rx': rx, 'ry': ry}


def _compute_ellipse_points(increment, cx, cy, rx, ry, offset, overlap, o):
    core_only = o['roughness'] == 0
    core_points = []
    all_points = []

    if core_only:
        increment = increment / 4
        all_points.append([cx + rx * math.cos(-increment), cy + ry * math.sin(-increment)])
        angle = 0.0
        while angle <= math.pi * 2:
            p = [cx + rx * math.cos(angle), cy + ry * math.sin(angle)]
            core_points.append(p)
            all_points.append(p)
            angle += increment
        all_points.append([cx + rx * math.cos(0), cy + ry * math.sin(0)])
        all_points.append([cx + rx * math.cos(increment), cy + ry * math.sin(increment)])
    else:
        rad_offset = _offset_opt(0.5, o) - (math.pi / 2)
        all_points.append([
            _offset_opt(offset, o) + cx + 0.9 * rx * math.cos(rad_offset - increment),
            _offset_opt(offset, o) + cy + 0.9 * ry * math.sin(rad_offset - increment)])

        end_angle = math.pi * 2 + rad_offset - 0.01
        angle = rad_offset
        while angle < end_angle:
            p = [_offset_opt(offset, o) + cx + rx * math.cos(angle),
                 _offset_opt(offset, o) + cy + ry * math.sin(angle)]
            core_points.append(p)
            all_points.append(p)
            angle += increment

        all_points.append([
            _offset_opt(offset, o) + cx + rx * math.cos(rad_offset + math.pi * 2 + overlap * 0.5),
            _offset_opt(offset, o) + cy + ry * math.sin(rad_offset + math.pi * 2 + overlap * 0.5)])
        all_points.append([
            _offset_opt(offset, o) + cx + 0.98 * rx * math.cos(rad_offset + overlap),
            _offset_opt(offset, o) + cy + 0.98 * ry * math.sin(rad_offset + overlap)])
        all_points.append([
            _offset_opt(offset, o) + cx + 0.9 * rx * math.cos(rad_offset + overlap * 0.5),
            _offset_opt(offset, o) + cy + 0.9 * ry * math.sin(rad_offset + overlap * 0.5)])

    return all_points, core_points


def ellipse_with_params(x, y, o, params):
    ap1, cp1 = _compute_ellipse_points(
        params['increment'], x, y, params['rx'], params['ry'], 1,
        params['increment'] * _offset(0.1, _offset(0.4, 1, o), o), o)
    o1 = _curve(ap1, None, o)
    if (not o['disableMultiStroke']) and o['roughness'] != 0:
        ap2, _ = _compute_ellipse_points(
            params['increment'], x, y, params['rx'], params['ry'], 1.5, 0, o)
        o1 = o1 + _curve(ap2, None, o)

    return o1, cp1


def ellipse(x, y, w, h, o):
    params = generate_ellipse_params(w, h, o)

    return ellipse_with_params(x, y, o, params)[0]


def svg_path(d, o):
    ops = []
    first = [0, 0]
    current = [0, 0]
    for key, data in normalize(absolutize(parse_path(d))):
        if key == 'M':
            current = [data[0], data[1]]
            first = [data[0], data[1]]
        elif key == 'L':
            ops += _double_line(current[0], current[1], data[0], data[1], o)
            current = [data[0], data[1]]
        elif key == 'C':
            x1, y1, x2, y2, x, y = data
            ops += _bezier_to(x1, y1, x2, y2, x, y, current, o)
            current = [x, y]
        elif key == 'Z':
            ops += _double_line(current[0], current[1], first[0], first[1], o)
            current = [first[0], first[1]]

    return ops


def solid_fill_polygon(polygon_list, o):
    ops = []
    for points in polygon_list:
        if len(points) > 2:
            offset = o['maxRandomnessOffset'] or 0
            ops.append(('move', [points[0][0] + _offset_opt(offset, o),
                                 points[0][1] + _offset_opt(offset, o)]))
            for i in range(1, len(points)):
                ops.append(('lineTo', [points[i][0] + _offset_opt(offset, o),
                                       points[i][1] + _offset_opt(offset, o)]))

    return ops


def _js_fixed(x, digits=2):
    """Number(x.toFixed(digits)): JS rounds half up on the exact binary value, Python's default is half-even."""
    if x != x or x in (float('inf'), float('-inf')):
        return 0.0

    q = Decimal(x).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    v = float(q)

    return 0.0 if v == 0 else v


def _num(v):
    if v == int(v):
        return str(int(v))

    return repr(v)


def ops_to_path(ops, fixed_decimals=2):
    out = []
    for op, data in ops:
        d = [_js_fixed(v, fixed_decimals) for v in data] if fixed_decimals is not None else data
        if op == 'move':
            out.append(f'M{_num(d[0])} {_num(d[1])} ')
        elif op == 'bcurveTo':
            out.append(f'C{_num(d[0])} {_num(d[1])}, {_num(d[2])} {_num(d[3])},'
                       f' {_num(d[4])} {_num(d[5])} ')
        elif op == 'lineTo':
            out.append(f'L{_num(d[0])} {_num(d[1])} ')

    return ''.join(out).strip()


_CMD_LEN = {'m': 2, 'l': 2, 'h': 1, 'v': 1, 'c': 6, 's': 4, 'q': 4, 't': 2, 'a': 7, 'z': 0}
_NUM_RE = None


def parse_path(d):
    import re
    global _NUM_RE
    if _NUM_RE is None:
        _NUM_RE = re.compile(r'-?\d*\.?\d+(?:e[-+]?\d+)?', re.I)

    segments = []
    i = 0
    n = len(d)
    while i < n:
        ch = d[i]
        if ch.isalpha():
            key = ch
            i += 1
            need = _CMD_LEN[key.lower()]
            nums = []
            while True:
                j = i
                while j < n and (d[j] in ' ,\t\n\r'):
                    j += 1
                if j >= n or (d[j].isalpha() and d[j].lower() != 'e'):
                    i = j
                    break

                m = _NUM_RE.match(d, j)
                if not m:
                    i = j
                    break

                nums.append(float(m.group()))
                i = m.end()

            if need == 0:
                segments.append([key, []])
            else:
                for k in range(0, len(nums) - need + 1, need):
                    kk = key
                    if k > 0 and key in 'Mm':
                        kk = 'L' if key == 'M' else 'l'
                    segments.append([kk, nums[k:k + need]])
        else:
            i += 1

    return segments


def absolutize(segments):
    cx = cy = 0.0
    sx = sy = 0.0
    out = []
    for key, data in segments:
        if key == 'M':
            out.append(['M', list(data)])
            cx, cy = data[0], data[1]
            sx, sy = cx, cy
        elif key == 'm':
            cx += data[0]
            cy += data[1]
            out.append(['M', [cx, cy]])
            sx, sy = cx, cy
        elif key == 'L':
            out.append(['L', list(data)])
            cx, cy = data[0], data[1]
        elif key == 'l':
            cx += data[0]
            cy += data[1]
            out.append(['L', [cx, cy]])
        elif key == 'C':
            out.append(['C', list(data)])
            cx, cy = data[4], data[5]
        elif key == 'c':
            vals = [v + (cx if i % 2 == 0 else cy) for i, v in enumerate(data)]
            out.append(['C', vals])
            cx, cy = vals[4], vals[5]
        elif key == 'Q':
            out.append(['Q', list(data)])
            cx, cy = data[2], data[3]
        elif key == 'q':
            vals = [v + (cx if i % 2 == 0 else cy) for i, v in enumerate(data)]
            out.append(['Q', vals])
            cx, cy = vals[2], vals[3]
        elif key == 'A':
            out.append(['A', list(data)])
            cx, cy = data[5], data[6]
        elif key == 'a':
            out.append(['A', data[:5] + [cx + data[5], cy + data[6]]])
            cx, cy = cx + data[5], cy + data[6]
        elif key == 'H':
            out.append(['H', list(data)])
            cx = data[0]
        elif key == 'h':
            cx += data[0]
            out.append(['H', [cx]])
        elif key == 'V':
            out.append(['V', list(data)])
            cy = data[0]
        elif key == 'v':
            cy += data[0]
            out.append(['V', [cy]])
        elif key == 'S':
            out.append(['S', list(data)])
            cx, cy = data[2], data[3]
        elif key == 's':
            vals = [v + (cx if i % 2 == 0 else cy) for i, v in enumerate(data)]
            out.append(['S', vals])
            cx, cy = vals[2], vals[3]
        elif key == 'T':
            out.append(['T', list(data)])
            cx, cy = data[0], data[1]
        elif key == 't':
            cx += data[0]
            cy += data[1]
            out.append(['T', [cx, cy]])
        elif key in 'Zz':
            out.append(['Z', []])
            cx, cy = sx, sy

    return out


def normalize(segments):
    out = []
    last_type = ''
    cx = cy = 0.0
    sx = sy = 0.0
    lcx = lcy = 0.0
    for key, data in segments:
        if key == 'M':
            out.append(['M', list(data)])
            cx, cy = data[0], data[1]
            sx, sy = cx, cy
        elif key == 'C':
            out.append(['C', list(data)])
            lcx, lcy = data[2], data[3]
            cx, cy = data[4], data[5]
        elif key == 'L':
            out.append(['L', list(data)])
            cx, cy = data[0], data[1]
        elif key == 'H':
            cx = data[0]
            out.append(['L', [cx, cy]])
        elif key == 'V':
            cy = data[0]
            out.append(['L', [cx, cy]])
        elif key == 'S':
            if last_type in ('C', 'S'):
                cx1, cy1 = cx + (cx - lcx), cy + (cy - lcy)
            else:
                cx1, cy1 = cx, cy
            out.append(['C', [cx1, cy1] + list(data)])
            lcx, lcy = data[0], data[1]
            cx, cy = data[2], data[3]
        elif key == 'T':
            x, y = data
            if last_type in ('Q', 'T'):
                qx, qy = cx + (cx - lcx), cy + (cy - lcy)
            else:
                qx, qy = cx, cy
            cx1 = cx + 2 * (qx - cx) / 3
            cy1 = cy + 2 * (qy - cy) / 3
            cx2 = x + 2 * (qx - x) / 3
            cy2 = y + 2 * (qy - y) / 3
            out.append(['C', [cx1, cy1, cx2, cy2, x, y]])
            lcx, lcy = qx, qy
            cx, cy = x, y
        elif key == 'Q':
            qx, qy, x, y = data
            cx1 = cx + 2 * (qx - cx) / 3
            cy1 = cy + 2 * (qy - cy) / 3
            cx2 = x + 2 * (qx - x) / 3
            cy2 = y + 2 * (qy - y) / 3
            out.append(['C', [cx1, cy1, cx2, cy2, x, y]])
            lcx, lcy = qx, qy
            cx, cy = x, y
        elif key == 'A':
            for seg in _arc_to_cubics(cx, cy, data):
                out.append(['C', seg])
            cx, cy = data[5], data[6]
        elif key == 'Z':
            out.append(['Z', []])
            cx, cy = sx, sy

        last_type = key

    return out


def _arc_to_cubics(x0, y0, data):
    rx, ry, angle, large_arc, sweep, x, y = data
    if rx == 0 or ry == 0:
        return [[x0, y0, x, y, x, y]]

    rad = math.radians(angle)
    cosr, sinr = math.cos(rad), math.sin(rad)
    dx2, dy2 = (x0 - x) / 2, (y0 - y) / 2
    x1 = cosr * dx2 + sinr * dy2
    y1 = -sinr * dx2 + cosr * dy2
    rx, ry = abs(rx), abs(ry)
    lam = (x1 * x1) / (rx * rx) + (y1 * y1) / (ry * ry)
    if lam > 1:
        s = math.sqrt(lam)
        rx, ry = rx * s, ry * s

    denom = rx * rx * y1 * y1 + ry * ry * x1 * x1
    num = max(rx * rx * ry * ry - denom, 0)
    coef = math.sqrt(num / denom) if denom else 0
    if large_arc == sweep:
        coef = -coef
    cx1 = coef * rx * y1 / ry
    cy1 = -coef * ry * x1 / rx
    cx = cosr * cx1 - sinr * cy1 + (x0 + x) / 2
    cy = sinr * cx1 + cosr * cy1 + (y0 + y) / 2

    def ang(ux, uy, vx, vy):
        d = (math.hypot(ux, uy) * math.hypot(vx, vy))
        c = max(-1.0, min(1.0, (ux * vx + uy * vy) / d)) if d else 1.0
        s = 1 if (ux * vy - uy * vx) >= 0 else -1

        return s * math.acos(c)

    theta = ang(1, 0, (x1 - cx1) / rx, (y1 - cy1) / ry)
    dtheta = ang((x1 - cx1) / rx, (y1 - cy1) / ry, (-x1 - cx1) / rx, (-y1 - cy1) / ry)
    if not sweep and dtheta > 0:
        dtheta -= math.pi * 2
    elif sweep and dtheta < 0:
        dtheta += math.pi * 2

    segs = int(math.ceil(abs(dtheta / (math.pi / 2))))
    out = []
    delta = dtheta / segs
    t = 8 / 3 * math.sin(delta / 4) ** 2 / math.sin(delta / 2) if math.sin(delta / 2) else 0
    for i in range(segs):
        th1 = theta + i * delta
        th2 = th1 + delta
        cos1, sin1 = math.cos(th1), math.sin(th1)
        cos2, sin2 = math.cos(th2), math.sin(th2)
        p1 = (cosr * rx * cos1 - sinr * ry * sin1 + cx, sinr * rx * cos1 + cosr * ry * sin1 + cy)
        p2 = (cosr * rx * cos2 - sinr * ry * sin2 + cx, sinr * rx * cos2 + cosr * ry * sin2 + cy)
        d1 = (-rx * cosr * sin1 - ry * sinr * cos1, -rx * sinr * sin1 + ry * cosr * cos1)
        d2 = (-rx * cosr * sin2 - ry * sinr * cos2, -rx * sinr * sin2 + ry * cosr * cos2)
        out.append([p1[0] + t * d1[0], p1[1] + t * d1[1],
                    p2[0] - t * d2[0], p2[1] - t * d2[1], p2[0], p2[1]])

    return out


# rough's generator.path() uses it to flatten a path to polylines before the fillers run.
# Sampling at a fixed step would not do: this is adaptive subdivision (by flatness) plus RDP
# simplification, so the points differ in number and position, and every scan line with them.
# Source: points-on-curve / points-on-path (MIT)

def _pt_dist_sq(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def _lerp_pt(a, b, t):
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]


def _dist_to_segment_sq(p, v, w):
    l2 = _pt_dist_sq(v, w)
    if l2 == 0:
        return _pt_dist_sq(p, v)

    t = ((p[0] - v[0]) * (w[0] - v[0]) + (p[1] - v[1]) * (w[1] - v[1])) / l2
    t = max(0, min(1, t))

    return _pt_dist_sq(p, _lerp_pt(v, w, t))


def _flatness(points, offset):
    p1, p2, p3, p4 = points[offset:offset + 4]
    ux = (3 * p2[0] - 2 * p1[0] - p4[0]) ** 2
    uy = (3 * p2[1] - 2 * p1[1] - p4[1]) ** 2
    vx = (3 * p3[0] - 2 * p4[0] - p1[0]) ** 2
    vy = (3 * p3[1] - 2 * p4[1] - p1[1]) ** 2

    return max(ux, vx) + max(uy, vy)


def _bezier_split(points, offset, tolerance, out):
    if _flatness(points, offset) < tolerance:
        p0 = points[offset]
        if out:
            if math.dist(out[-1], p0) > 1:
                out.append(p0)
        else:
            out.append(p0)
        out.append(points[offset + 3])
    else:
        p1, p2, p3, p4 = points[offset:offset + 4]
        q1, q2, q3 = _lerp_pt(p1, p2, .5), _lerp_pt(p2, p3, .5), _lerp_pt(p3, p4, .5)
        r1, r2 = _lerp_pt(q1, q2, .5), _lerp_pt(q2, q3, .5)
        red = _lerp_pt(r1, r2, .5)
        _bezier_split([p1, q1, r1, red], 0, tolerance, out)
        _bezier_split([red, r2, q3, p4], 0, tolerance, out)

    return out


def _simplify_points(points, start, end, epsilon, out=None):
    out = [] if out is None else out
    s, e = points[start], points[end - 1]
    max_sq, max_ndx = 0, 1
    for i in range(start + 1, end - 1):
        d = _dist_to_segment_sq(points[i], s, e)
        if d > max_sq:
            max_sq, max_ndx = d, i

    if math.sqrt(max_sq) > epsilon:
        _simplify_points(points, start, max_ndx + 1, epsilon, out)
        _simplify_points(points, max_ndx, end, epsilon, out)
    else:
        if not out:
            out.append(s)
        out.append(e)

    return out


def points_on_bezier_curves(points, tolerance=0.15, distance=None):
    out = []
    for i in range((len(points) - 1) // 3):
        _bezier_split(points, i * 3, tolerance, out)
    if distance and distance > 0:
        return _simplify_points(out, 0, len(out), distance)

    return out


def points_on_path(path, tolerance=None, distance=None):
    normalized = normalize(absolutize(parse_path(path)))
    sets, current, pending = [], [], []
    start = [0, 0]

    def flush_curve():
        nonlocal pending
        if len(pending) >= 4:
            current.extend(points_on_bezier_curves(pending, tolerance))
        pending = []

    def flush_points():
        nonlocal current
        flush_curve()
        if current:
            sets.append(current)
            current = []

    for key, data in normalized:
        if key == 'M':
            flush_points()
            start = [data[0], data[1]]
            current.append(start)
        elif key == 'L':
            flush_curve()
            current.append([data[0], data[1]])
        elif key == 'C':
            if not pending:
                last = current[-1] if current else start
                pending.append([last[0], last[1]])
            pending.append([data[0], data[1]])
            pending.append([data[2], data[3]])
            pending.append([data[4], data[5]])
        elif key == 'Z':
            flush_curve()
            current.append([start[0], start[1]])

    flush_points()
    if not distance:
        return sets

    out = []
    for st in sets:
        simplified = _simplify_points(st, 0, len(st), distance)
        if simplified:
            out.append(simplified)

    return out
