"""The 3-D quad primitive in software (§2.65): textured quads under one fixed perspective camera.

The original draws seven placed objects this way (``0x4326D0`` -> ``0x40B9D0`` -> Direct3D); this
module is the port of the integer node pipeline and of the formula §2.65.f derives from the
Direct3D set-up.  User: ``Bridge`` (:mod:`bridge`).  The model lists and the sine table are read
from the user's own ``LOMAX.EXE`` at run time; none is stored here.

Named guesses (Q118): a pixel is covered when its centre is inside the triangle, a texel is the
floor of the interpolated coordinate, a transparent texel writes neither colour nor depth.
"""

from __future__ import annotations

from array import array
from dataclasses import dataclass
from math import ceil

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
        trunc_div(cos * p, 16384) + trunc_div(sin * q, 16384),
        trunc_div(cos * q, 16384) - trunc_div(sin * p, 16384),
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
    return _TURNED.get(
        (id(quads), id(sine), rotation),
        (quads, sine),
        lambda: [(pose, [_turn_vertex(v, rotation, sine) for v in verts]) for pose, verts in quads],
    )


def queue_list(
    quads, rotation, base, w: int, sine, *, bias: int = 0, centre_x: int = 160
) -> list[Node]:
    """The nodes of one model list; the bucket is the first quad's (the latch ``0x461CBC``)."""
    out: list[Node] = []
    bucket = None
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
    return out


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


def _raster_quad(node: Node, tex: Texture, vw: int, vh: int, depth: list, runs: list) -> None:
    if any(v[2] <= 1 - EYE for v in node.verts):  # behind the near plane; no model comes there
        return
    pts = [project(v, vw // 2) for v in node.verts]
    sides = [p[0] for p in pts]
    if max(sides) < -1 or min(sides) > vw + 1:  # beside the view (a bridge that is not in it yet)
        return
    um, vm = tex.width - 3, tex.height - 3  # [V] 0x408E80: columns 0 ... W - 3
    uv = ((0, 0), (um, 0), (um, vm), (0, vm))
    words, stride = tex.words, tex.width
    for tri in ((0, 2, 3), (0, 1, 2)):
        (ax, ay, ad), (bx, by, bd), (cx, cy, cd) = (pts[i] for i in tri)
        e1x, e1y, e2x, e2y = bx - ax, by - ay, cx - ax, cy - ay
        area = e1x * e2y - e2x * e1y
        if area <= 0:  # the Direct3D default cull: a face that is counter-clockwise on screen
            continue
        rows = range(max(0, ceil(min(ay, by, cy) - 0.5)), min(vh, ceil(max(ay, by, cy) - 0.5)))
        if not rows:
            continue
        grads = []
        for a, b, c in (*zip(*(uv[i] for i in tri)), (ad, bd, cd)):
            d1, d2 = b - a, c - a
            grads.append((a, (d1 * e2y - d2 * e1y) / area, (d2 * e1x - d1 * e2x) / area))
        (u0, ux, uy), (v0, vx, vy), (d0, dx, dy) = grads
        e3x, e3y, e4x, e4y = cx - bx, cy - by, ax - cx, ay - cy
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
            if lo >= hi:
                continue
            rx, ry = lo + 0.5 - ax, py - ay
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
