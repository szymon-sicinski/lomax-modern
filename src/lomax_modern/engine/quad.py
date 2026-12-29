"""The 3-D quad primitive in software (§2.65): textured quads under one fixed perspective camera.

The original draws seven placed objects this way (``0x4326D0`` -> ``0x40B9D0`` -> Direct3D); this
module is the port of the integer node pipeline and of the formula §2.65.f derives from the
Direct3D set-up.  Users: ``Bridge`` (:mod:`bridge`), ``Turm`` and ``Tumble`` (:mod:`tower`) and the
``Clock`` (:mod:`clock`).  The model lists and the sine table are read from the user's own
``LOMAX.EXE`` at run time; none is stored here.

Two rasterisers give the same picture: :func:`raster` tests a depth per pixel, as Direct3D does;
:func:`paint` takes quads that are already in back-to-front order and copies whole rows, several
times faster, for the tall columns that move across the screen with every step of the hero.

Named guesses (Q118): a pixel is covered when its centre is inside the triangle, a texel is the
floor of the interpolated coordinate, a transparent texel writes neither colour nor depth.
"""

from __future__ import annotations

from array import array
from dataclasses import dataclass
from itertools import repeat
from math import ceil
from operator import itemgetter

from ..renderer import StampCache
from .backdrop_geom import trunc_div

DEPTH_MIN, DEPTH_MAX = 77, 200  # [V] 0x40C1B0: a quad is queued only strictly between them
EYE = 160.0  # [V] the view matrix's z shift
Y_SCALE = 120 * 1.3300000429153442  # [V] 0x461BE0: y x 1.33 as a float32

Vertex = tuple[int, int, int]
#: ``(pose, four vertices)``.
Quad = tuple[int, tuple[Vertex, ...]]
#: One horizontal piece of a drawn quad: ``(y, x, words)``.
Run = tuple[int, int, array]


@dataclass(frozen=True)
class Texture:
    """A pose's sprite: pixel words by row, ``-1`` = transparent."""

    width: int
    height: int
    words: tuple[int, ...]


@dataclass(frozen=True)
class Node:
    """One queued quad: its draw bucket, pose and four screen-space words (z already scaled)."""

    bucket: int
    pose: int
    verts: tuple[Vertex, ...]


def _turn(p: int, q: int, angle: int, sine) -> tuple[int, int]:
    """``(p cos + q sin, q cos - p sin)``, each product truncated (``0x40BB09``-``0x40BB6A``)."""
    sin, cos = sine[angle], sine[(angle + 256) & 1023]
    return (
        int(cos * p / 16384) + int(sin * q / 16384),  # exact: words over a power of two
        int(cos * q / 16384) - int(sin * p / 16384),
    )


def _angle(word: int) -> int:
    return -trunc_div(word, 4) & 1023


def _turn_vertex(v: Vertex, rotation, sine) -> Vertex:
    """One model vertex after the three turns (``0x40BACD``-``0x40C151``)."""
    x, y, z = v
    if a := _angle(rotation[2]):
        x, y = _turn(x, y, a, sine)
    if a := _angle(rotation[0]):
        y, z = _turn(y, z, a, sine)
    if a := _angle(rotation[1]):
        z, x = _turn(z, x, a, sine)
    return x, y, z


#: Model lists turned to one rotation: a bridge never turns, so only its translation changes.
_TURNED = StampCache(64)


def _turned_quads(quads, rotation, sine) -> list[tuple[int, list[Vertex]]]:
    def turn():
        turned = {v: _turn_vertex(v, rotation, sine) for v in {v for _p, vs in quads for v in vs}}
        return [(pose, [turned[v] for v in verts]) for pose, verts in quads]

    return _TURNED.get((id(quads), id(sine), rotation), (quads, sine), turn)


def queue_list(
    quads, rotation, base, w: int, sine, *, bias: int = 0, centre_x: int = 160
) -> list[Node]:
    """The nodes of one model list; the bucket is the first quad's (the latch ``0x461CBC``)."""
    return queue_model(((quads, 0, 0),), rotation, base, w, sine, bias=bias, centre_x=centre_x)


def queue_model(
    parts, rotation, base, w: int, sine, *, bias: int = 0, centre_x: int = 160
) -> list[Node]:
    """The nodes of several lists drawn without a latch reset between them: one bucket for all.

    ``parts`` are ``(quads, dy, dz)``, the offsets the draw adds to the model base for that list.
    """
    out: list[Node] = []
    bucket = None
    for quads, dy, dz in parts:
        at = base[0], base[1] + dy, base[2] + dz
        bucket = _queue(out, quads, rotation, at, w, sine, bias, centre_x, bucket)
    return out


def _queue(out, quads, rotation, base, w, sine, bias, centre_x, bucket):
    tx = centre_x + base[0]  # the translation of the same routine
    ty = base[1] + trunc_div(47 * w, -1000) + 120
    tz = base[2] + trunc_div(53 * w, 100)
    for pose, verts in _turned_quads(quads, rotation, sine):
        words = [(x + tx, y + ty, z + tz) for x, y, z in verts]
        if bucket is None:
            bucket = 8 - trunc_div(sum(v[2] for v in words) * 288, 4000) + bias + 144
        if DEPTH_MIN < bucket < DEPTH_MAX:
            scaled = tuple((x, y, trunc_div(z * 29, 100)) for x, y, z in words)
            out.append(Node(bucket, pose, scaled))
    return bucket


def project(v: Vertex, centre_x: int = 160) -> tuple[float, float, float]:
    """``(sx, sy, depth)`` of a node vertex (§2.65.d): z = 0 is the 2-D screen."""
    x, y, z = v
    w = z + EYE
    return centre_x + 160.0 * (x - centre_x) / w, 120.0 - Y_SCALE * (120 - y) / w, (w - 1) / w


def raster(nodes, textures, view_w: int, view_h: int = 240) -> list[tuple[int, list[Run]]]:
    """``(bucket, runs)`` per bucket, back to front; ``nodes`` share one depth buffer.

    Within a bucket the last queued quad is drawn first (the bucket lists are LIFO).
    """
    depth = [2.0] * (view_w * view_h)
    out: list[tuple[int, list[Run]]] = []
    for bucket in sorted({n.bucket for n in nodes}):
        runs: list[Run] = []
        for node in reversed([n for n in nodes if n.bucket == bucket]):
            _raster_quad(node, textures[node.pose], view_w, view_h, depth, runs)
        out.append((bucket, runs))
    return out


def _triangles(node: Node, tex: Texture, vw: int, vh: int, shift=(0, 0), top: int = 0):
    """``(rows, gradients)`` of each triangle of ``node`` that faces the viewer and meets the view.

    ``rows`` are ``(y, first x, end x)``; ``gradients`` are ``(value at the corner, step in x, step
    in y)`` for u, v and depth, the corner's place last.
    """
    if any(v[2] <= 1 - EYE for v in node.verts):  # behind the near plane; no model comes there
        return
    sx, sy = shift
    pts = [project((x + sx, y + sy, z), vw // 2) for x, y, z in node.verts]
    sides = [p[0] for p in pts]
    if max(sides) < -1 or min(sides) > vw + 1:  # beside the view (a bridge that is not in it yet)
        return
    um, vm = tex.width - 3, tex.height - 3  # [V] 0x408E80: columns 0 ... W - 3
    uv = ((0, 0), (um, 0), (um, vm), (0, vm))
    for tri in ((0, 2, 3), (0, 1, 2)):
        (ax, ay, ad), (bx, by, bd), (cx, cy, cd) = (pts[i] for i in tri)
        e1x, e1y, e2x, e2y = bx - ax, by - ay, cx - ax, cy - ay
        area = e1x * e2y - e2x * e1y
        if area <= 0:  # the Direct3D default cull: a face that is counter-clockwise on screen
            continue
        rows = range(max(top, ceil(min(ay, by, cy) - 0.5)), min(vh, ceil(max(ay, by, cy) - 0.5)))
        if not rows:
            continue
        grads = []
        for a, b, c in (*zip(*(uv[i] for i in tri)), (ad, bd, cd)):
            d1, d2 = b - a, c - a
            grads.append((a, (d1 * e2y - d2 * e1y) / area, (d2 * e1x - d1 * e2x) / area))
        e3x, e3y, e4x, e4y = cx - bx, cy - by, ax - cx, ay - cy
        spans = []
        for y in rows:
            py = y + 0.5
            # a row crosses two of the three edges: where one end is above it and the other not
            a_in, b_in, c_in = ay <= py, by <= py, cy <= py
            if a_in == b_in:
                if b_in == c_in:
                    continue
                x1, x2 = bx + (py - by) * e3x / e3y, cx + (py - cy) * e4x / e4y
            elif b_in == c_in:
                x1, x2 = ax + (py - ay) * e1x / e1y, cx + (py - cy) * e4x / e4y
            else:
                x1, x2 = ax + (py - ay) * e1x / e1y, bx + (py - by) * e3x / e3y
            if x1 > x2:
                x1, x2 = x2, x1
            lo, hi = ceil(x1 - 0.5), ceil(x2 - 0.5)
            if lo < 0:  # noqa: PLR1730 (hot loop)
                lo = 0
            if hi > vw:  # noqa: PLR1730
                hi = vw
            if lo < hi:
                spans.append((y, lo, hi))
        yield spans, (*grads, (ax, ay))


def _raster_quad(node: Node, tex: Texture, vw: int, vh: int, depth: list, runs: list) -> None:
    um, vm = tex.width - 3, tex.height - 3
    words, stride = tex.words, tex.width
    for spans, ((u0, ux, uy), (v0, vx, vy), (d0, dx, dy), (ax, ay)) in _triangles(
        node, tex, vw, vh
    ):
        for y, lo, hi in spans:
            rx, ry = lo + 0.5 - ax, y + 0.5 - ay
            u, v, d = u0 + ux * rx + uy * ry, v0 + vx * rx + vy * ry, d0 + dx * rx + dy * ry
            at = y * vw
            run: list[int] = []
            for i in range(at + lo, at + hi):
                iu, iv = int(u), int(v)
                iu = 0 if iu < 0 else um if iu > um else iu  # noqa: FURB136 (min() is a call per pixel)
                iv = 0 if iv < 0 else vm if iv > vm else iv  # noqa: FURB136
                word = words[iv * stride + iu]
                if word >= 0 and d <= depth[i]:
                    depth[i] = d
                    run.append(word)
                elif run:
                    runs.append((y, i - at - len(run), array("H", run)))
                    run = []
                u += ux
                v += vx
                d += dx
            if run:
                runs.append((y, hi - len(run), array("H", run)))


def draw_runs(fb, runs) -> None:
    """Paint rasterised rows; at an upscaled view each pixel is a block."""
    if fb.scale == 1:
        pix, width = fb.pixels, fb.width
        for y, x, words in runs:
            at = y * width + x
            pix[at : at + len(words)] = words
        return
    for y, x, words in runs:
        fb.write_row(y, x, words)


# --- the fast painter ----------------------------------------------------------------------------

_ONE = 1 << 20  # texel coordinates in fixed point

#: Texture rows stretched to one set of columns.  A tower's front stands at the same few dozen
#: places between two pixels again and again while the camera moves, so a walk soon finds them all.
_STRETCHED = StampCache(512)


def paint(
    nodes, textures, view_w: int, view_h: int = 240, *, shift=(0, 0), scale: int = 1
) -> list[tuple[int, list[Run]]]:
    """``(bucket, runs)`` per bucket, back to front, for ``nodes`` given in back-to-front order.

    No depth is kept: where two quads of a bucket meet, the later one covers the earlier.
    ``shift`` is added to the nodes' x and y, so a model that only slides is queued once.  The
    words of a run are ``scale`` times as wide as its pixels (:func:`draw_wide`).
    """
    out: dict[int, list[Run]] = {}
    for _node in painting(out, nodes, textures, view_w, (0, view_h), shift, scale):
        pass
    return sorted(out.items())


def painting(out: dict, nodes, textures, view_w: int, rows: tuple[int, int], shift, scale: int):
    """:func:`paint` in steps: fills ``out`` (``bucket -> runs``) and yields after every quad.

    ``rows`` are the first and the end line of the picture.
    """
    top, view_h = rows
    for node in nodes:
        runs = out.setdefault(node.bucket, [])
        tex = textures[node.pose]
        a, b, c, d = node.verts
        # a wall: its left and right edges stay upright on the screen
        if a[0] == d[0] and a[2] == d[2] and b[0] == c[0] and b[2] == c[2] and (
            a[1] == b[1] and c[1] == d[1] and min(a[2], b[2]) > 1 - EYE and a[1] < d[1]
        ):
            _paint_wall(node, tex, view_w, view_h, shift, runs, scale, top)
        else:
            _paint_quad(node, tex, view_w, view_h, shift, runs, scale, top)
        yield node


def moved(runs, dx: int, dy: int, view_w: int, view_h: int, k: int) -> list[Run]:
    """The runs of :func:`paint` ``(dx, dy)`` further on, cut at the edges of the view."""
    out = []
    for y, x, words in runs:
        y += dy
        x += dx
        if 0 <= y < view_h and x < view_w:
            n = len(words) // k
            if x < 0:
                words = words[-x * k :]
                x = 0
                n = len(words) // k
            if x + n > view_w:
                words = words[: (view_w - x) * k]
            if words:
                out.append((y, x, words))
    return out


def draw_wide(fb, runs) -> None:
    """Copy the runs of :func:`paint` made for ``fb``'s scale."""
    pix, k = fb.pixels, fb.scale
    width = fb.width * k
    if k == 1:
        for y, x, words in runs:
            at = y * width + x
            pix[at : at + len(words)] = words
        return
    down = range(0, k * width, width)
    for y, x, words in runs:
        at, n = (y * width + x) * k, len(words)
        for line in down:
            pix[at + line : at + line + n] = words


def _wide(row, k: int) -> array:
    words = array("H", row)
    if k == 1:
        return words
    out = array("H", bytes(2 * k * len(words)))
    for j in range(k):
        out[j::k] = words
    return out


def _pieces(row, k: int) -> list[tuple[int, array]]:
    """The opaque stretches of a row of words: ``(offset, words)``, each word ``k`` times."""
    if -1 not in row:
        return [(0, _wide(row, k))]
    out, start = [], None
    for i, word in enumerate((*row, -1)):
        if word >= 0:
            if start is None:
                start = i
        elif start is not None:
            out.append((start, _wide(row[start:i], k)))
            start = None
    return out


def _paint_wall(node, tex: Texture, vw: int, vh: int, shift, runs: list, k: int, y_min: int) -> None:
    """An upright rectangle, seen from the front (every row is one of the texture's, stretched) or
    from the side (every column is)."""
    sx, sy = shift
    a, _b, c, _d = node.verts
    mid, x, y = vw // 2, a[0] + sx, a[1] + sy
    w = a[2] + EYE
    left, top0 = mid + EYE * (x - mid) / w, 120.0 - Y_SCALE * (120 - y) / w
    foot0 = 120.0 - Y_SCALE * (120 - c[1] - sy) / w
    w = c[2] + EYE
    right, top1 = mid + EYE * (c[0] + sx - mid) / w, 120.0 - Y_SCALE * (120 - y) / w
    lo, hi = max(0, ceil(left - 0.5)), min(vw, ceil(right - 0.5))
    if lo >= hi:  # beside the view, or turned away
        return
    um, vm, stride = tex.width - 3, tex.height - 3, tex.width
    step = um / (right - left)
    columns = tuple([int((x + 0.5 - left) * step) for x in range(lo, hi)])
    if a[2] != c[2]:
        foot1 = 120.0 - Y_SCALE * (120 - c[1] - sy) / w
        _paint_side(tex, columns, lo, left, right, (top0, top1, foot0, foot1), y_min, vh, runs, k)
        return
    y0, y1 = max(y_min, ceil(top0 - 0.5)), min(vh, ceil(foot0 - 0.5))
    if y0 >= y1:
        return
    rows = _STRETCHED.get((id(tex), columns, k), (tex,), dict)
    pick = itemgetter(*columns) if len(columns) > 1 else lambda row: (row[columns[0]],)
    step = vm / (foot0 - top0)
    for y in range(y0, y1):
        iv = int((y + 0.5 - top0) * step)
        row = rows.get(iv)
        if row is None:
            at = iv * stride
            row = rows[iv] = _pieces(pick(tex.words[at : at + stride]), k)
        for dx, words in row:
            runs.append((y, lo + dx, words))


def _paint_side(tex: Texture, columns, lo, left, right, ys, y_min, vh, runs: list, k: int) -> None:
    """A wall that runs into the distance, column by column: down to the quad's diagonal the
    texture is stretched by one triangle's rate, below it by the other's (§2.65.f)."""
    top0, top1, foot0, foot1 = ys
    y0, y1 = max(y_min, ceil(min(top0, top1) - 0.5)), min(vh, ceil(max(foot0, foot1) - 0.5))
    if y0 >= y1:
        return
    vm, stride, words = tex.height - 3, tex.width, tex.words
    last = vm * _ONE
    lines = []
    for x, iu in enumerate(columns, lo):
        t = (x + 0.5 - left) / (right - left)
        top, foot = top0 + (top1 - top0) * t, foot0 + (foot1 - foot0) * t
        bend = top0 + (foot1 - top0) * t
        texels = words[iu::stride]
        ya, yb = ceil(top - 0.5), ceil(foot - 0.5)
        ym = min(max(ceil(bend - 0.5), ya), yb)
        ya, ym, yb = (min(max(y, y0), y1) for y in (ya, ym, yb))
        line = [-1] * (ya - y0)
        for p, q, corner, v, height in (
            (ya, ym, top, 0.0, bend - top),
            (ym, yb, bend, vm * t, foot - bend),
        ):
            if p < q:
                rate = (vm * t if corner is top else vm - v) / height
                step = round(rate * _ONE)
                at = min(max(int((v + (p + 0.5 - corner) * rate) * _ONE), 0), last)
                if at + step * (q - p - 1) > last + _ONE - 1:
                    at = last + _ONE - 1 - step * (q - p - 1)
                line += [texels[i >> 20] for i in _ramp(at, step, q - p)]
        line += [-1] * (y1 - yb)
        lines.append(line)
    for y, row in enumerate(zip(*lines), y0):
        if -1 in row:
            runs += [(y, lo + dx, piece) for dx, piece in _pieces(row, k)]
        else:
            runs.append((y, lo, _wide(row, k)))


def _ramp(start: int, step: int, n: int):
    return range(start, start + step * n, step) if step else repeat(start, n)


def _paint_quad(node: Node, tex: Texture, vw: int, vh: int, shift, runs: list, k: int, top: int) -> None:
    ut, vt = (tex.width - 2) * _ONE - 1, (tex.height - 2) * _ONE - 1  # the last texel's far edge
    words, stride = tex.words, tex.width
    for spans, ((u0, ux, uy), (v0, vx, vy), _depth, (ax, ay)) in _triangles(
        node, tex, vw, vh, shift, top
    ):
        us, vs = round(ux * _ONE), round(vx * _ONE)
        ax, ay = ax - 0.5, ay - 0.5
        for y, lo, hi in spans:
            rx, ry, n = lo - ax, y - ay, hi - lo
            u, v = int((u0 + ux * rx + uy * ry) * _ONE), int((v0 + vx * rx + vy * ry) * _ONE)
            ue, ve = u + us * (n - 1), v + vs * (n - 1)
            if not (0 <= u <= ut and 0 <= ue <= ut and 0 <= v <= vt and 0 <= ve <= vt):
                # rounding may leave the texture by a hair at either end of the row
                u += max(0, -u, -ue) - max(0, u - ut, ue - ut)
                v += max(0, -v, -ve) - max(0, v - vt, ve - vt)
            row = [
                words[(q >> 20) * stride + (p >> 20)]
                for p, q in zip(_ramp(u, us, n), _ramp(v, vs, n))
            ]
            if -1 in row:
                runs += [(y, lo + dx, piece) for dx, piece in _pieces(row, k)]
            else:
                runs.append((y, lo, _wide(row, k)))
