"""Fill patterns (hachure, cross-hatch, zigzag, dots, dashed), ported to Python.

Ported line by line from rough.js src/fillers/*.ts and its hachure-fill dependency (both MIT),
including the original's `o.randomizer?.next() || Math.random()`. Before a randomizer exists it
really falls through to Math.random(), so in excalidraw the seed never determined the hachure
skipOffset either. This port keeps that behavior.
"""

import math
import random as _pyrandom

import roughpy as R


def _rotate_points(points, center, degrees):
    if not points:
        return

    cx, cy = center
    a = (math.pi / 180) * degrees
    cos, sin = math.cos(a), math.sin(a)
    for p in points:
        x, y = p[0], p[1]
        p[0] = ((x - cx) * cos) - ((y - cy) * sin) + cx
        p[1] = ((x - cx) * sin) + ((y - cy) * cos) + cy


def _same(p1, p2):
    return p1[0] == p2[0] and p1[1] == p2[1]


def hachure_lines(polygons, gap, angle, step_offset=1):
    gap = max(gap, 0.1)
    polygon_list = [[list(p) for p in poly] for poly in polygons]
    center = (0, 0)
    if angle:
        for poly in polygon_list:
            _rotate_points(poly, center, angle)

    lines = _straight_hachure_lines(polygon_list, gap, step_offset)
    if angle:
        pts = []
        for ln in lines:
            pts.extend(ln)
        _rotate_points(pts, center, -angle)

    return lines


def _straight_hachure_lines(polygons, gap, step_offset):
    vertex_array = []
    for poly in polygons:
        verts = [list(p) for p in poly]
        if not _same(verts[0], verts[-1]):
            verts.append([verts[0][0], verts[0][1]])
        if len(verts) > 2:
            vertex_array.append(verts)

    lines = []
    gap = max(gap, 0.1)

    edges = []
    for verts in vertex_array:
        for i in range(len(verts) - 1):
            p1, p2 = verts[i], verts[i + 1]
            if p1[1] != p2[1]:
                ymin = min(p1[1], p2[1])
                edges.append({
                    'ymin': ymin,
                    'ymax': max(p1[1], p2[1]),
                    'x': p1[0] if ymin == p1[1] else p2[0],
                    'islope': (p2[0] - p1[0]) / (p2[1] - p1[1]),
                })

    edges.sort(key=lambda e: (e['ymin'], e['x'], e['ymax']))
    if not edges:
        return lines

    active = []
    y = edges[0]['ymin']
    iteration = 0
    while active or edges:
        if edges:
            ix = -1
            for i, e in enumerate(edges):
                if e['ymin'] > y:
                    break

                ix = i
            removed = edges[:ix + 1]
            del edges[:ix + 1]
            for e in removed:
                active.append({'s': y, 'edge': e})

        active = [ae for ae in active if ae['edge']['ymax'] > y]
        active.sort(key=lambda ae: ae['edge']['x'])

        if step_offset != 1 or iteration % gap == 0:
            if len(active) > 1:
                for i in range(0, len(active), 2):
                    if i + 1 >= len(active):
                        break

                    ce, ne = active[i]['edge'], active[i + 1]['edge']
                    lines.append([[round(ce['x']), y], [round(ne['x']), y]])

        y += step_offset
        for ae in active:
            ae['edge']['x'] = ae['edge']['x'] + step_offset * ae['edge']['islope']
        iteration += 1

    return lines


def polygon_hachure_lines(polygons, o):
    angle = o['hachureAngle'] + 90
    gap = o['hachureGap']
    if gap < 0:
        gap = o['strokeWidth'] * 4
    gap = round(max(gap, 0.1))

    skip_offset = 1
    if o['roughness'] >= 1:
        rnd = o['randomizer'].next() if o.get('randomizer') else None
        if not rnd:
            rnd = _pyrandom.random()
        if rnd > 0.7:
            skip_offset = gap

    return hachure_lines(polygons, gap, angle, skip_offset or 1)


def _render_lines(lines, o):
    ops = []
    for ln in lines:
        ops += R._double_line(ln[0][0], ln[0][1], ln[1][0], ln[1][1], o, True)

    return ops


def hachure_fill(polygons, o):
    style = o.get('fillStyle') or 'hachure'

    if style == 'cross-hatch':
        lines = polygon_hachure_lines(polygons, o)
        ops = _render_lines(lines, o)
        o2 = dict(o)
        o2['hachureAngle'] = o['hachureAngle'] + 90
        lines2 = polygon_hachure_lines(polygons, o2)

        return ops + _render_lines(lines2, o2)

    if style == 'zigzag':
        lines = polygon_hachure_lines(polygons, o)

        return _render_lines(_zigzag_connect(lines, o), o)

    if style == 'dots':
        return _dots_fill(polygons, o)

    if style == 'dashed':
        return _dashed_fill(polygons, o)

    return _render_lines(polygon_hachure_lines(polygons, o), o)


def _zigzag_connect(lines, o):
    out = []
    for i in range(0, len(lines) - 1, 2):
        a, b = lines[i], lines[i + 1]
        out.append([a[0], a[1]])
        out.append([a[1], b[0]])
        out.append([b[0], b[1]])

    return out


def _dots_fill(polygons, o):
    o2 = dict(o)
    o2['hachureAngle'] = 0
    o2['curveStepCount'] = 4
    o2['roughness'] = 1
    lines = polygon_hachure_lines(polygons, o2)
    gap = o['hachureGap'] if o['hachureGap'] >= 0 else o['strokeWidth'] * 4
    fweight = o['fillWeight'] if o['fillWeight'] >= 0 else o['strokeWidth'] / 2

    ops = []
    for ln in lines:
        length = math.dist(ln[0], ln[1])
        dl = int(length / gap)
        if dl < 1:
            continue

        offset = (length - (dl - 1) * gap) / 2
        for i in range(dl):
            t = (offset + i * gap) / length if length else 0
            x = ln[0][0] + t * (ln[1][0] - ln[0][0]) + R._offset(-gap / 4, gap / 4, o2)
            y = ln[0][1] + t * (ln[1][1] - ln[0][1]) + R._offset(-gap / 4, gap / 4, o2)
            params = R.generate_ellipse_params(fweight, fweight, o2)
            ell, _ = R.ellipse_with_params(x, y, o2, params)
            ops += ell

    return ops


def _dashed_fill(polygons, o):
    lines = polygon_hachure_lines(polygons, o)
    offset = o['dashOffset'] if o['dashOffset'] >= 0 else (
        o['hachureGap'] if o['hachureGap'] >= 0 else o['strokeWidth'] * 4)
    gap = o['dashGap'] if o['dashGap'] >= 0 else (
        o['hachureGap'] if o['hachureGap'] >= 0 else o['strokeWidth'] * 4)

    ops = []
    for ln in lines:
        length = math.dist(ln[0], ln[1])
        count = math.floor(length / (offset + gap))
        if count < 1 or not length:
            continue

        start_offset = (length + gap - count * (offset + gap)) / 2
        for i in range(count):
            lstart = i * (offset + gap)
            lend = lstart + offset
            t1 = (lstart + start_offset) / length
            t2 = (lend + start_offset) / length
            p1 = [ln[0][0] + t1 * (ln[1][0] - ln[0][0]), ln[0][1] + t1 * (ln[1][1] - ln[0][1])]
            p2 = [ln[0][0] + t2 * (ln[1][0] - ln[0][0]), ln[0][1] + t2 * (ln[1][1] - ln[0][1])]
            ops += R._double_line(p1[0], p1[1], p2[0], p2[1], o, True)

    return ops
