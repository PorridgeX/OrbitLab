"""Procedural artwork for the arcade renderer. All geometry uses logical screen pixels."""

import itertools
import math
import random
from functools import lru_cache
from pathlib import Path

import pygame as pg

from .zones import center, locate

W, H = 1280, 900
X, Y, R = W // 2, 398, 297
C = X, Y
WHITE, CYAN, PINK, GOLD = "#fffaff", "#56faff", "#ff3798", "#ffcf12"
INK, DIM = "#101031", "#c5c4ec"
TAU = math.tau


def clamp(x):
    return min(1.0, max(0.0, x))


def mix(a, b, t):
    return pg.Color(a).lerp(pg.Color(b), clamp(t))


def polar(lane, radius):
    a = lane * math.pi / 4
    return round(X + radius * math.sin(a)), round(Y - radius * math.cos(a))


def point(z):
    x, y = center(z.partition("|")[0])
    return round(X + x * R), round(Y + y * R)


def hit(x, y):
    u, v = (x - X) / R, (y - Y) / R
    if 1 < math.hypot(u, v) <= 1.145:
        return "K" + str(int(math.atan2(u, -v) * 4 / math.pi % 8) + 1)
    return locate(u, v)


def arc(s, c, r, a=0, b=8, width=1, scale=1):
    n = max(3, int(abs(b - a) * 44))
    pts = []
    for i in range(n + 1):
        angle = (a + (b - a) * i / n) * math.pi / 4
        pts.append(
            (round((X + r * math.sin(angle)) * scale), round((Y - r * math.cos(angle)) * scale))
        )
    if width * scale == 1:
        pg.draw.aalines(s, c, False, pts)
    else:
        pg.draw.lines(s, c, False, pts, round(width * scale))


def put(s, img, pos):
    s.blit(img, img.get_rect(center=pos))


@lru_cache(128)
def font(size, style="b"):
    name = {
        "b": "msyhbd.ttc",
        "r": "msyh.ttc",
        "j": "YuGothB.ttc",
        "i": "seguibli.ttf",
        "s": "seguibl.ttf",
        "n": "bahnschrift.ttf",
        "a": "arialbi.ttf",
        "m": "consolab.ttf",
        "t": "consola.ttf",
    }[style]
    f = Path("C:/Windows/Fonts") / name
    return pg.font.Font(str(f) if f.is_file() else None, size)


@lru_cache(650)
def render(text, size, color, style, maxw):
    f = font(size, style)
    im = f.render(text, True, color)
    if maxw and im.width > maxw:
        im = pg.transform.smoothscale(im, (maxw, max(12, round(im.height * maxw / im.width))))
    return im


def label(s, text, x, y, size=16, c=WHITE, style="b", align="midleft", limit=0):
    im = render(str(text), size, tuple(pg.Color(c)), style, limit)
    s.blit(im, im.get_rect(**{align: (x, y)}))


@lru_cache(120)
def glow(radius, color, intensity):
    g = pg.Surface((2 * radius, 2 * radius))
    col = pg.Color(color)
    for i in range(radius, 0, -1):
        a = (1 - i / radius) ** 2 * intensity
        pg.draw.circle(g, [min(255, int(k * a)) for k in col[:3]], (radius, radius), i)
    return g


def light(s, p, r, c, k=0.5):
    g = glow(r, c, k)
    s.blit(g, (p[0] - r, p[1] - r), special_flags=pg.BLEND_RGB_ADD)


def sparkle(s, pt, r, color):
    x, y = pt
    d = r * 0.21
    pg.draw.polygon(
        s,
        color,
        [
            (x, y - r),
            (x + d, y - d),
            (x + 0.8 * r, y),
            (x + d, y + d),
            (x, y + r),
            (x - d, y + d),
            (x - 0.8 * r, y),
            (x - d, y - d),
        ],
    )


def jacket(seed):
    """An original, seed-dependent planet and mountain print for each song."""
    rng = random.Random(seed)
    s = pg.Surface((420, 420))
    col = rng.choice(["#ff4598", "#ff6952", "#fb59cf"])
    for y in range(420):
        c = mix("#211769", "#8250fd", y / 190) if y < 190 else mix("#8250fd", col, (y - 190) / 120)
        pg.draw.line(s, c, (0, y), (419, y))
    for i in range(215):
        sparkle(s, (rng.randrange(420), rng.randrange(300)), rng.choice((1, 2, 3, 5)), WHITE)
    for i in range(5):
        x, y = rng.randrange(430), rng.randrange(200)
        pg.draw.aaline(s, "#bcbeff", (x, y), (x - 90, y + 68))
    light(s, (211, 184), 207, col, 0.92)
    for y in range(-121, 122):
        r = round(math.sqrt(121**2 - y * y))
        c = mix("#fffcc0", "#ff548e", (y + 121) / 242)
        if y < 20 or y % 16 < 12:
            pg.draw.line(s, c, (211 - r, 178 + y), (211 + r, 178 + y))
    pg.draw.circle(s, "#fefbea", (211, 178), 131, 2)
    for j in range(4):
        y0 = 278 + j * 38
        v = [
            (x, y0 + rng.randint(-24, 26) - abs(x - 214) * rng.uniform(0.15, 0.51))
            for x in range(-10, 470, 44)
        ]
        d = ["#883cb0", "#532883", "#251959", "#120e36"][j]
        pg.draw.polygon(s, d, v + [(450, 430), (-10, 430)])
        pg.draw.lines(s, mix(d, "#ffc8ec", 0.43), False, v, 3)
        for (x, y), (xx, yy) in itertools.pairwise(v):
            if yy > y:
                pg.draw.polygon(s, mix(d, "#fc7fff", 0.25), [(x, y), (xx, yy), (xx + 32, yy + 72)])
    for i in range(35):
        x = rng.randrange(420)
        pg.draw.line(s, "#191643", (x, 420), (x, 403 - rng.randrange(18)), 5)
    sparkle(s, (325, 81), 24, WHITE)
    sparkle(s, (92, 162), 12, WHITE)
    return s
