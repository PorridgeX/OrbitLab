"""Arcade note sprites, smooth trails and transient effects (no gameplay mutations)."""

import itertools
import math
from collections import defaultdict
from functools import lru_cache

import pygame as pg

from .stage import (
    GOLD,
    INK,
    PINK,
    TAU,
    WHITE,
    R,
    arc,
    clamp,
    font,
    light,
    mix,
    point,
    polar,
    put,
    sparkle,
)

RED = "#ff8a1b"
BLUE = "#0deafb"
MINT = "#23edff"
JUDGES = {
    "CRITICAL": "#ffe96b",
    "PERFECT": "#ffc043",
    "GREAT": "#ff66b8",
    "GOOD": "#6df798",
    "MISS": "#bcc2e9",
}
TINT = {PINK: "#b60066", GOLD: "#da7108", RED: "#ba122a", BLUE: "#135ed7", MINT: "#078c90"}


def rad(note_time, t, flight):
    return R * max(0.255, min(1, 1 - (note_time - t) * 0.745 / flight))


@lru_cache(60)
def jewel(kind, c, ex=False):
    # Draw sprites in straight RGBA at 4x and downsample with premultiplied alpha.
    z = 4
    a = 44 * z
    img = pg.Surface((a * 2, a * 2), pg.SRCALPHA)
    dark = TINT[c]

    def shape(r, col, width=0):
        if kind == "star":
            pts = []
            for k in range(10):
                f = z * r * (0.56 if k % 2 else 1.0)
                pts.append(
                    (round(a + f * math.sin(k * TAU / 10)), round(a - f * math.cos(k * TAU / 10)))
                )
            pg.draw.polygon(img, col, pts)
            if width:
                for pt in pts:
                    pg.draw.circle(img, col, pt, width)
        else:
            pg.draw.circle(img, col, (a, a), round(z * r))

    if kind == "star":
        for r, col in [
            (41, INK),
            (39, WHITE),
            (34, dark),
            (32, c),
            (23, WHITE),
            (19, INK),
            (16, (0, 0, 0, 0)),
        ]:
            shape(r, col)
    elif kind == "petal":
        for h, col in [(18, INK), (16, WHITE), (13, dark), (11, c), (7, WHITE)]:
            pg.draw.polygon(
                img,
                col,
                [(a + z * x, a + z * y) for x, y in [(-h, 0), (0, -h), (h, 0), (0, h * 0.6)]],
            )
    else:
        for radius, col in [
            (27, INK),
            (26, WHITE),
            (24, dark),
            (23, c),
            (17, dark),
            (16, WHITE),
            (15, INK),
            (14, (0, 0, 0, 0)),
        ]:
            shape(radius, col)
        rect = pg.Rect(0, 0, 40 * z, 40 * z)
        rect.center = (a, a)
        for start, end in [(0.25, 1.9), (2.02, 2.52), (3.9, 5.62)]:
            pg.draw.arc(img, mix(c, WHITE, 0.68), rect, start, end, 2 * z)
        for k in range(4):
            phi = math.pi * 0.5 * k + math.pi / 8
            pg.draw.line(
                img,
                mix(c, WHITE, 0.45),
                (a + 17 * z * math.sin(phi), a + 17 * z * math.cos(phi)),
                (a + 23 * z * math.sin(phi), a + 23 * z * math.cos(phi)),
                z,
            )
        for i in range(10, 0, -1):
            col = (*mix(c, WHITE, 0.55)[:3], round(140 * (1 - i / 10)))
            pg.draw.ellipse(img, col, (a - i * z, a - 0.6 * i * z, 2 * z * i, 1.2 * z * i))
        if ex:
            pg.draw.circle(img, WHITE, (a, a), 32 * z, 2 * z)
            sparkle(img, (a, a), 8 * z, WHITE)
        if c == RED:
            for k in range(4):
                angle = math.pi * 0.5 * k
                sparkle(
                    img, (a + math.sin(angle) * 25 * z, a + math.cos(angle) * 25 * z), 8 * z, GOLD
                )
    return pg.transform.smoothscale(img.premul_alpha(), (88, 88))


def gem(s, p, c, kind="tap", size=1.0, angle=0, ex=False):
    img = jewel(kind, c, ex)
    if size < 0.05:
        return
    if angle or size != 1:
        img = pg.transform.rotozoom(img, angle, size)
    s.blit(img, img.get_rect(center=p), special_flags=pg.BLEND_PREMULTIPLIED)


@lru_cache(220)
def capsule(length, c):
    # Rotate once per drawn hold; the body is independent of lane angle.
    w = 58
    tube = pg.Surface((2 * w, 2 * (length + w)), pg.SRCALPHA)
    for radius, col in [
        (28, INK),
        (27, WHITE),
        (25, TINT[c]),
        (24, c),
        (19, WHITE),
        (17, (0, 0, 0, 0)),
    ]:
        r = radius * 2
        pg.draw.rect(tube, col, (w - r, w - r, 2 * r, length * 2 + 2 * r), border_radius=r)
    pg.draw.line(tube, WHITE, (w - 44, w), (w - 44, w + 2 * length), 3)
    return pg.transform.smoothscale(tube.premul_alpha(), (w, length + w))


def hold(s, p, tail, c, lane, scale, ex, size):
    length = round(math.dist(p, tail))
    if length >= 7 and scale > 0.94:
        length = round(length / size)
        tube = pg.transform.rotozoom(capsule(length, c), -45 * lane, size)
        center = ((p[0] + tail[0]) // 2, (p[1] + tail[1]) // 2)
        s.blit(tube, tube.get_rect(center=center), special_flags=pg.BLEND_PREMULTIPLIED)
        if ex:
            pg.draw.aacircle(s, WHITE, p, round(34 * size), 2)
    else:
        gem(s, p, c, size=size * scale, ex=ex)


@lru_cache(300)
def arrow(c, angle):
    tile = pg.Surface((96, 96), pg.SRCALPHA)
    for w, col in [(22, INK), (21, TINT[c]), (20, c)]:
        pts = [(-0.71, -1), (0.13, -1), (0.79, 0), (0.13, 1), (-0.71, 1), (-0.04, 0)]
        pg.draw.polygon(tile, col, [(48 + round(w * x * 2), 48 + round(w * y * 2)) for x, y in pts])
    return pg.transform.rotozoom(tile.premul_alpha(), angle, 0.5)


def path_pt(z):
    return polar(int(z[1]) - 0.5, R) if z.startswith("A") else point(z)


@lru_cache(750)
def trail(path):
    """Sample splines through logical sensor centres and place equal-distance chevrons."""
    pts = [path_pt(z) for z in path]
    dense = []
    arc_path = all(k.startswith("A") and "|" not in k for k in path)
    for j, (b, c) in enumerate(itertools.pairwise(pts)):
        a, d = pts[max(0, j - 1)], pts[min(j + 2, len(pts) - 1)]
        for l in range(16):
            t = l / 16
            if arc_path:
                u = int(path[j][1]) - 0.5
                sign = 1 if (int(path[j + 1][1]) - int(path[j][1])) % 8 == 1 else -1
                x, y = polar(u + t * sign, R * 0.964)
            else:
                x, y = [
                    round(
                        v
                        + (w - u) * 0.5 * t
                        + (2 * u - 5 * v + 4 * w - q) * 0.5 * t * t
                        + (-u + 3 * v - 3 * w + q) * 0.5 * t**3
                    )
                    for u, v, w, q in zip(a, b, c, d)
                ]
            dense.append((x, y))
    dense.append(pts[-1])
    marks = []
    travel = -17
    for i, (a, b) in enumerate(itertools.pairwise(dense)):
        seg = math.dist(a, b)
        travel += seg
        while travel >= 0 and seg > 0:
            t = travel / seg
            x, y = (round(q + (p - q) * t) for p, q in zip(a, b))
            angle = round(math.degrees(math.atan2(a[1] - b[1], b[0] - a[0])) / 5) * 5
            marks.append(((x, y), angle, (i + 1 - t) / 16))
            travel -= 23
    return dense, marks


def slide(s, n, q, t, flight, size, each):
    c = RED if n.br else GOLD if each else BLUE
    alpha = clamp((t - n.t + flight * 1.4) / 170)
    if alpha <= 0:
        return
    for path, marks, k, lit in zip(n.paths, n.marks, q.cursors, q.on):
        if k >= len(path):
            continue
        dense, arrows = trail(path)
        for p, angle, u in arrows:
            if u < k - (0.30 if lit else 0.72):
                continue
            tile = arrow(c, angle)
            if alpha < 1 or size != 1.2:
                tile = pg.transform.scale_by(tile, max(0.05, alpha * size / 1.2))
            s.blit(tile, tile.get_rect(center=p), special_flags=pg.BLEND_PREMULTIPLIED)
        if t < n.t:
            continue
        current = len(dense) - 1
        for j, end in enumerate(marks[1:]):
            if t < end:
                current = round((j + clamp((t - marks[j]) / max(0.001, end - marks[j]))) * 16)
                break
        p = dense[current]
        light(s, p, 58, c, 0.9)
        gem(s, p, c, "star", 0.94 * size, -(t - n.t) * 0.28)


def touch(s, n, t, c, flight, factor):
    p = point(n.zone)
    remain = clamp((n.t - t) / flight)
    size = clamp((1 - remain) * 5)
    if size <= 0:
        return
    is_hold = n.kind == "touchhold"
    light(s, p, 55, c, 0.44)
    if is_hold:
        ratio = clamp((n.end - t) / max(1, n.end - n.t))
        pg.draw.aacircle(s, INK, p, 38, 9)
        pg.draw.aacircle(s, WHITE, p, 36, 5)
        pg.draw.arc(
            s, GOLD, pg.Rect(p[0] - 35, p[1] - 35, 70, 70), math.pi / 2, math.pi / 2 + TAU * ratio, 5
        )
    gap = 17 + 32 * (1 - math.exp(-3.3 * remain))
    for i in range(4):
        angle = i * math.pi / 2
        q = (p[0] + round(gap * math.sin(angle)), p[1] - round(gap * math.cos(angle)))
        gem(
            s, q, [PINK, GOLD, MINT, BLUE][i] if is_hold else c, "petal", 0.9 * size * factor, -90 * i
        )
    pg.draw.aacircle(s, WHITE, p, 7)
    pg.draw.aacircle(s, c, p, 5)


@lru_cache(16)
def callout(rank):
    color = JUDGES[rank]
    text = "PERFECT" if rank == "CRITICAL" else rank
    w = font(23, "i").size(text)[0] + 14
    im = pg.Surface((w, 55), pg.SRCALPHA)
    face = font(23, "i")
    shadow = face.render(text, True, "#ad5306" if rank in ("CRITICAL", "PERFECT") else INK)
    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 3), (-2, 2), (2, 2)):
        put(im, shadow, (w // 2 + dx, 33 + dy))
    put(im, face.render(text, True, "#fff3ac" if rank == "CRITICAL" else color), (w // 2, 33))
    if rank == "CRITICAL":
        put(im, font(12, "i").render("C R I T I C A L", True, WHITE), (w // 2, 14))
    return im


@lru_cache(70)
def flash(step, br):
    t = step / 30
    a = 1 - t
    motion = 1 - a * a
    im = pg.Surface((156, 156), pg.SRCALPHA)
    p = (78, 78)
    for i in range(58, 0, -1):
        col = (255, 211, 90, int(160 * a * (1 - i / 58) ** 2))
        pg.draw.circle(im, col, p, i)
    for l, tint in enumerate(("#ffdf4b", "#fff5a4")):
        phase = l * 0.6 + (1 if l else -1) * motion * 0.45
        r = (11 + motion * 32) * (1 - 0.22 * l)
        pts = [
            (78 + r * math.cos(phase + j * TAU / 6), 78 + r * math.sin(phase + j * TAU / 6))
            for j in range(6)
        ]
        col = (*pg.Color(tint)[:3], int(252 * a))
        pg.draw.lines(im, col, True, pts, max(1, round(a * 4)))
    count = 12 if br else 7
    for k in range(count):
        ang = k * TAU / count + 0.2
        r = 10 + motion * ((53 if br else 42) + k % 3 * 5)
        x, y = 78 + r * math.cos(ang), 78 + r * math.sin(ang)
        sparkle(im, (x, y), max(1, a * (10 if br else 7)), (255, 241, 156, int(a * 255)))
    if t < 0.25:
        sparkle(im, p, 20 * (1 - 4 * t), (255, 255, 226, 238))
    return im


def burst(s, env, res):
    age = env.time - res["ms"]
    u = clamp(age / 315)
    n = env.notes[res["id"]]
    z = n.paths[0][-1] if n.paths else n.zone
    is_touch = n.kind.startswith("touch")
    p = point(z) if is_touch else path_pt(z)
    if res["rank"] != "MISS" and u < 1:
        step = round(u * 30)
        put(s, flash(step, n.br), p)
    text = callout(res["rank"])
    if is_touch:
        dest = (p[0], p[1] - 48 - 14 * u)
        tilt = 0
    else:
        lane = int(z[1]) - 0.5
        dest = polar(lane, R - 49 - 10 * u)
        tilt = -((lane * 45 + 90) % 180 - 90)
    im = pg.transform.rotozoom(text, tilt, 1 + 0.28 * math.exp(-u * 13))
    im.set_alpha(round(255 * clamp((1 - u) * 3.5)))
    put(s, im, dest)


@lru_cache(64)
def hint(c):
    # Base arc centred on the right, local coordinates within the right semicircle.
    s = pg.Surface((R + 6, 2 * R + 12), pg.SRCALPHA)
    for i in range(-90, 90):
        a = math.radians(i)
        b = math.radians(i + 1)
        color = (*pg.Color(c)[:3], round(230 * math.exp(-(((i + 0.5) / 39) ** 2))))
        pts = [
            (round(r * math.cos(phi)), round(R + 6 + r * math.sin(phi)))
            for phi, r in [(a, R - 2), (b, R - 2), (b, R + 2), (a, R + 2)]
        ]
        pg.draw.polygon(s, color, pts)
    return s.premul_alpha()


def guide(s, lane, r, scale, c, size):
    g = pg.transform.rotozoom(hint(c), 90 - lane * 45, r / R)
    dest = polar(lane, r * 0.51)
    px, py = polar(lane, r)
    rect = g.get_rect(center=dest)
    pg.draw.circle(g, (0, 0, 0, 0), (px - rect.x, py - rect.y), max(2, round(20 * scale * size)))
    if scale < 0.6:
        f = round(255 * (scale - 0.3) / 0.3)
        g.fill((f, f, f, f), special_flags=pg.BLEND_RGBA_MULT)
    s.blit(g, g.get_rect(center=dest), special_flags=pg.BLEND_PREMULTIPLIED)


class Notes:
    def __init__(self, chart):
        self.chords = defaultdict(list)
        for n in chart.notes:
            if not n.paths:
                self.chords[n.t].append(n)

    def draw(self, s, env, flight, touch_lead, size=1, spin=True):
        t = env.time
        ids = env.visible(max(flight * 2, touch_lead))
        for i in ids:
            n, q = env.notes[i], env.states[i]
            if n.paths and q.result is None:
                slide(s, n, q, t, flight, size, len(self.chords[n.t]) > 1)
        drawn = set()
        for i in reversed(ids):
            n, q = env.notes[i], env.states[i]
            if n.paths or q.result is not None:
                continue
            group = self.chords[n.t]
            each = len(group) > 1
            if n.kind.startswith("touch"):
                touch(s, n, t, GOLD if each else MINT, touch_lead, size)
                continue
            scale = clamp(2 + (t - n.t) / flight)
            if scale <= 0.03:
                continue
            lane = int(n.zone[1]) - 0.5
            r = rad(n.t, t, flight)
            p = polar(lane, r)
            star = n.star_dps is not None
            c = RED if n.br else GOLD if each else BLUE if star else PINK
            if scale > 0.3:
                guide(s, lane, r, scale, c, size)
            if each and n.t not in drawn and t < n.t and scale > 0.6:
                drawn.add(n.t)
                lanes = sorted(int(o.zone[1]) - 0.5 for o in group if o.kind in ("tap", "hold"))
                if len(lanes) > 1:
                    gaps = [(lanes[(i + 1) % len(lanes)] - l) % 8 for i, l in enumerate(lanes)]
                    start = lanes[(gaps.index(max(gaps)) + 1) % len(lanes)]
                    pad = min(0.42, 20 * size * scale / r * 4 / math.pi)
                    end = start + 8 - max(gaps) - pad
                    arc(s, "#e0a106", r, start + pad, end, 3)
                    arc(s, "#ffe178", r, start + pad, end, 1)
            if n.br:
                light(s, p, 50, RED, 0.65)
            if star:
                gem(s, p, c, "star", 0.94 * scale * size, -(t - n.t) * n.star_dps / 1000 if spin else 0, n.ex)
            elif n.kind == "hold":
                tail = polar(lane, rad(n.end, t, flight))
                hold(s, p, tail, c, lane, scale, n.ex, size)
            else:
                gem(s, p, c, size=scale * size, ex=n.ex)
        seen = set()
        for res in reversed(env.results[-22:]):
            if t - res["ms"] >= 315:
                break
            n = env.notes[res["id"]]
            zone = n.paths[0][-1].split("|")[0] if n.paths else n.zone
            if zone not in seen:
                burst(s, env, res)
                seen.add(zone)
