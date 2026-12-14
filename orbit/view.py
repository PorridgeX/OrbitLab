"""Windowed chart player with a centred, independently renderable playfield."""

from collections import Counter
from functools import lru_cache

import pygame as pg

from .notes import JUDGES, Notes
from .stage import (
    C,
    H,
    R,
    W,
    X,
    Y,
    clamp,
    hit,
    jacket,
    label,
    light,
    mix,
    point,
    polar,
    put,
)
from .zones import KEYS, ZONES

__all__ = [
    "BARS",
    "BUTTONS",
    "FIELD",
    "INNER",
    "ROW",
    "SLIDER",
    "STAGE",
    "H",
    "R",
    "View",
    "W",
    "X",
    "Y",
    "hit",
    "point",
]

ROW = "JKL;ASDF"
INNER = "UIOPQWER"
PAPER, INK, MUTED, PURPLE = "#ffffff", "#242037", "#756f86", "#7051df"
GRAY, SOFT, LINE = "#9ca7b8", "#e0e5f0", "#e4e1ed"
FIELD = pg.Rect(0, 54, W, 688)
STAGE = FIELD.copy()
SLIDER = pg.Rect(0, 739, W, 8)
BUTTONS = {
    "open": (609, 10, 110, 34),
    "auto": (730, 10, 105, 34),
    "mute": (846, 10, 89, 34),
    "save": (946, 10, 105, 34),
    "start": (1062, 10, 108, 34),
    "full": (1181, 10, 82, 34),
    "spin": (106, 748, 102, 26),
    "zones": (221, 748, 104, 26),
    "labels": (338, 748, 74, 26),
    "help": (427, 748, 110, 26),
    "touch": (481, 786, 105, 32),
    "size": (738, 786, 96, 32),
    "prev": (1051, 842, 40, 40),
    "next": (1222, 842, 40, 40),
}
BARS = {"flow": (110, 802, 207), "brightness": (1001, 802, 193)}


def unit(u, r):
    return polar(u, R * r)


def sector(u, v, inner, outer):
    return [unit(u + (v - u) * j / 32, outer) for j in range(33)] + [
        unit(v - (v - u) * j / 32, inner) for j in range(33)
    ]


def cell(z):
    i = int(z[1]) - 1
    if z[0] == "K":
        return sector(i + 0.02, i + 0.98, 1.025, 1.13)
    if z[0] == "D":
        return sector(i - 0.24, i + 0.24, 0.782, 1)
    if z[0] == "E":
        return (
            [unit(i, 0.47), unit(i + 0.24, 0.648)]
            + sector(i - 0.24, i + 0.24, 0.782, 0.782)[:33][::-1]
            + [unit(i - 0.24, 0.648)]
        )
    if z[0] == "B":
        return (
            [unit(i, 0.47)]
            + sector(i, i + 1, 0.215, 0.606)[33:][::-1]
            + [unit(i + 1, 0.47)]
            + [unit(i + 0.817 - j * 0.634 / 20, 0.606) for j in range(21)]
        )
    return (
        [unit(i + 0.184, 0.606), unit(i + 0.24, 0.648)]
        + [unit(i + 0.24 + j * 0.52 / 20, 1) for j in range(21)]
        + [unit(i + 0.76, 0.648)]
        + [unit(i + 0.816 - j * 0.632 / 20, 0.606) for j in range(21)]
    )


def stamp(ms):
    t = max(0, int(ms / 1000))
    return f"{t // 60:02}:{t % 60:02}"


def category(n):
    if n.br:
        return "BREAK"
    return "HOLD" if n.kind.endswith("hold") else n.kind.upper()


def control(s, key, text, selected=False):
    rect = pg.Rect(BUTTONS[key])
    pg.draw.rect(s, PURPLE if selected else PAPER, rect, border_radius=7)
    if not selected:
        pg.draw.rect(s, LINE, rect, 1, border_radius=7)
    label(s, text, *rect.center, 14, PAPER if selected else INK, "b", "center", rect.width - 8)


def speed(x):
    return "SONIC" if x > 10 else f"{x:.2f}"


def times(flow, touch):
    v = 60 if flow > 10 else flow
    u = touch or v
    return 7150 / (3 * (v + 1)), 40800 / (7 * u + 17) if u < 4.45 else 2800 / (u - 1.2)


@lru_cache(1)
def background():
    s = pg.Surface((W, H))
    s.fill(PAPER)
    # A muted radial gradient on the player surface.
    g = pg.Surface((192, 104))
    for i in range(g.width):
        for j in range(g.height):
            r = ((i / 96 - 1) ** 2 + (j / 52 - 1) ** 2) ** 0.5
            g.set_at((i, j), mix("#151e29", "#090e15", (r - 0.35) / 0.95))
    pg.transform.smoothscale(g, FIELD.size, s.subsurface(FIELD))
    for x in (228, W - 228):
        for dy in range(29, 140):
            c = mix("#33424f", "#101821", (dy - 29) / 111)
            for y in (Y - dy, Y + dy):
                s.set_at((x, y), c)
        for dy in (-9, 0, 9):
            pg.draw.aaline(s, "#3a515f", (x - 4, Y + dy + 2), (x + 4, Y + dy - 2))
    return s


def load_cover(path, title):
    if path:
        for name in ("bg.png", "bg.jpg", "cover.jpg", "jacket.png", path.stem + ".png"):
            file = path.with_name(name)
            if file.is_file():
                try:
                    im = pg.image.load(str(file))
                    d = min(im.get_size())
                    return im.subsurface(((im.width - d) // 2, (im.height - d) // 2, d, d)).copy()
                except (pg.error, OSError, ValueError):
                    continue
    return jacket(title)


class View:
    def __init__(self):
        self.flow = 8.0
        self.touch = 7.5
        self.size = 1.0
        self.brightness = 30
        self.spin = True
        self.zones = self.labels = self.help = False
        self.chart = None
        self.cells = {z: cell(z) for z in ZONES + KEYS if z != "C"}
        self.cached = None
        self.layers = pg.Surface((W, H))

    def bind(self, chart, path=None, meta=None):
        self.chart = chart
        self.notes = Notes(chart)
        self.cover = load_cover(path, chart.title)
        self.thumb = pg.transform.smoothscale(self.cover, (52, 52))
        self.image = pg.transform.smoothscale(self.cover, (FIELD.h, FIELD.h))
        self.meta = meta or {}
        self.categories = [category(n) for n in chart.notes]
        self.totals = Counter(self.categories)
        self.cached = None
        self.previous = None
        self.previous_count = 0

    def change(self, key):
        if key == "touch":
            self.touch = 0 if self.touch >= 10 else max(1, self.touch + 0.5)
        elif key == "size":
            self.size = {1.0: 1.1, 1.1: 1.2, 1.2: 0.8, 0.8: 0.9, 0.9: 1.0}[self.size]
        elif key in ("spin", "help", "labels", "zones"):
            setattr(self, key, not getattr(self, key))
            if key == "labels" and self.labels:
                self.zones = True
            if key == "zones" and not self.zones:
                self.labels = False

    def drag(self, key, x):
        left, _, length = BARS[key]
        f = clamp((x - left) / length)
        if key == "brightness":
            self.brightness = round(f * 100)
        else:
            self.flow = 1 + round(f * 37) / 4

    def prepare(self):
        key = (self.brightness, self.zones, self.labels)
        if key == self.cached:
            return
        self.cached = key
        s = self.layers
        s.blit(background(), (0, 0))
        self.image.set_alpha(round(255 * self.brightness / 100))
        put(s, self.image, C)
        pg.draw.aacircle(s, "#c0c3c9", C, R, 2)
        if self.zones:
            grid = pg.Surface((W, H), pg.SRCALPHA)
            for z, poly in self.cells.items():
                pg.draw.aalines(grid, (185, 213, 247, 135), True, poly)
            pg.draw.aacircle(grid, (185, 213, 247, 135), C, round(R * 0.215), 1)
            s.blit(grid, (0, 0))
            if self.labels:
                for z in ZONES + KEYS:
                    label(s, z, *point(z), 15, "#cad7ed", "m", "center")
        for i in range(8):
            pg.draw.aacircle(s, "#f8f9ff", polar(i + 0.5, R), 4)

    def stats(self, s, env):
        if self.previous is not env.results or self.previous_count > len(env.results):
            self.counts = Counter()
            self.previous = env.results
            self.previous_count = 0
        for result in env.results[self.previous_count :]:
            self.counts[self.categories[result["id"]]] += 1
        self.previous_count = len(env.results)
        x = W - 31
        label(s, "达成率", x, 215, 14, "#bcb9cd", "r", "midright")
        label(s, f"{env.achievement:.4f}%", x, 249, 31, "#f1ebfd", "m", "midright")
        for i, k in enumerate(("TAP", "HOLD", "TOUCH", "SLIDE", "BREAK")):
            y = 292 + 27 * i
            label(s, k, x - 170, y, 14, GRAY, "n")
            label(s, f"{self.counts[k]} / {self.totals[k]}", x, y, 16, "#cbd1dc", "t", "midright")
        pg.draw.line(s, "#343c4b", (x - 170, 424), (x, 424))
        for i, k in enumerate(JUDGES):
            y = 450 + 27 * i
            label(s, k, x - 170, y, 14, JUDGES[k], "n")
            label(s, env.counts[k], x, y, 16, SOFT, "t", "midright")
        if env.results:
            dt = env.results[-1]["delta"]
            if dt is not None:
                label(s, f"{dt:+.1f} ms", x, 599, 15, GRAY, "t", "midright")

    def controls(self, s, env, mode, status, muted):
        pg.draw.aacircle(s, PURPLE, (29, 27), 11, 2)
        pg.draw.aacircle(s, PURPLE, (29, 27), 4, 2)
        label(s, "圆盘预览", 51, 26, 18, INK)
        for key, caption, on in [
            ("open", "导入谱面  F2", False),
            ("auto", "自动演示  Tab", mode == "演示"),
            ("mute", "静音  M" if muted else "声音  M", False),
            ("save", "保存回放  F4", False),
            ("start", status + "  Enter", True),
            ("full", "全屏  F11", False),
        ]:
            control(s, key, caption, on)
        pg.draw.rect(s, "#121823", (0, 742, W, 34))
        pg.draw.rect(s, "#394155", (0, 740, W, 3))
        x = round(W * clamp(env.time / env.stop))
        if x:
            pg.draw.rect(s, "#9173ff", (0, 740, x, 3))
        pg.draw.aacircle(s, "#b19bff", (max(5, x), 741), 5)
        label(
            s,
            {"暂停": "播放中", "开始": "待播放", "继续": "已暂停", "重玩": "已结束"}[status],
            18,
            760,
            13,
            GRAY,
            "r",
        )
        for key, txt in [
            ("spin", "星头旋转"),
            ("zones", "判定分区"),
            ("labels", "区号"),
            ("help", "按键提示  F1"),
        ]:
            rect = pg.Rect(BUTTONS[key])
            on = getattr(self, key)
            pg.draw.rect(s, "#8865ec" if on else "#414959", (rect.x, 753, 27, 15), border_radius=8)
            pg.draw.aacircle(s, SOFT, (rect.x + (19 if on else 8), 760), 5)
            label(s, txt, rect.x + 34, 760, 13, "#e4e2f7" if on else GRAY, "r")
        label(
            s,
            f"{stamp(env.time)}.{int(max(env.time, 0) / 10) % 100:02d}  /  {stamp(env.stop)}",
            W - 19,
            760,
            15,
            "#bdbcd4",
            "t",
            "midright",
        )
        for xx, txt in [(19, "音符流速"), (399, "Touch 流速"), (654, "音符大小"), (919, "曲绘亮度")]:
            label(s, txt, xx, 802, 14, MUTED, "r")
        for key, v, caption in [
            ("flow", (self.flow - 1) / 9.25, speed(self.flow)),
            ("brightness", self.brightness / 100, f"{self.brightness}%"),
        ]:
            x, y, w = BARS[key]
            q = round(x + v * w)
            pg.draw.rect(s, LINE, (x, y - 2, w, 5), border_radius=3)
            if q > x:
                pg.draw.rect(s, PURPLE, (x, y - 2, q - x, 5), border_radius=3)
            pg.draw.aacircle(s, PURPLE, (q, y), 8)
            label(s, caption, x + w + 12, y, 15, PURPLE, "m")
        control(s, "touch", speed(self.touch) if self.touch else "跟随音符")
        control(s, "size", f"{self.size * 100:.0f}%")
        pg.draw.line(s, LINE, (0, 827), (W, 827))
        s.blit(self.thumb, (18, 838))
        label(s, env.chart.title, 84, 851, 18, INK, "b", limit=568)
        desc = self.meta.get("artist", "Orbit Lab")
        lv = env.chart.difficulty
        des = self.meta.get("des_" + lv) or self.meta.get("des")
        if des:
            desc += "    ·    谱师  " + des
        label(s, desc, 84, 876, 14, MUTED, "r", limit=625)
        control(s, "prev", "<")
        control(s, "next", ">")
        diff = {
            "1": "EASY",
            "2": "BASIC",
            "3": "ADVANCED",
            "4": "EXPERT",
            "5": "MASTER",
            "6": "Re:MASTER",
        }.get(lv, "谱面 " + lv)
        label(s, diff, 1157, 852, 14, PURPLE, "s", "center")
        rating = self.meta.get("lv_" + lv, "?")
        label(s, "Lv. " + rating + (".0" if rating.isdecimal() else ""), 1157, 875, 15, INK, "m", "center")
        label(s, "切换难度   ←  →", 1027, 862, 14, MUTED, "r", "midright")

    def draw(self, s, env, mode, status, notice="", muted=False, hover=None):
        if env.chart is not self.chart:
            self.bind(env.chart)
        self.prepare()
        s.blit(self.layers, (0, 0))
        live = status == "暂停"
        pg.draw.aacircle(s, "#77e0c1" if live else "#a69bcf", (25, 81), 4)
        label(
            s,
            {"手动": "MANUAL", "演示": "AUTO PLAY", "回放": "REPLAY", "训练": "TRAINING"}[mode],
            38,
            81,
            15,
            "#ccc8e3",
            "m",
        )
        bpm = next(
            (b for t, b in reversed(env.chart.tempos) if t <= env.time),
            env.chart.tempos[0][1] if env.chart.tempos else 120,
        )
        label(s, f"{bpm:g} BPM", 20, 106, 15, "#b3b7c9", "m")
        self.stats(s, env)
        if self.help:
            for j, (text, info) in enumerate(
                [
                    ("外键 K", "1 2 3 4 5 6 7 8"),
                    ("A", "J K L ; A S D F"),
                    ("B", "U I O P Q W E R"),
                    ("D / E", "Shift + A / B 排"),
                    ("C", "空格"),
                    ("重来", "Home"),
                    ("单帧", "."),
                    ("打开回放", "F3"),
                    ("流速", "- / +"),
                ]
            ):
                label(s, text, 24, 202 + j * 47, 13, GRAY)
                label(s, info, 24, 222 + j * 47, 15, SOFT, "r")
        s.set_clip(FIELD)
        for z in env.down:
            if self.zones and z == "C":
                pg.draw.aacircle(s, "#356171", C, round(0.215 * R))
            if self.zones and z != "C":
                pg.draw.polygon(s, "#356171", self.cells[z])
            p = point(z) if z[0] != "K" else polar(int(z[1]) - 0.5, R)
            light(s, p, 42, "#84f6ff", 0.28)
        if hover and self.zones:
            pg.draw.aacircle(s, SOFT, point(hover), 10, 1)
        if not self.labels:
            age = env.time - env.results[-1]["ms"] if env.results else 1000
            label(s, "COMBO", X, Y - 22, 13, "#79838e", "s", "center")
            size = 43 + round(4 * clamp(1 - age / 130) ** 2)
            for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                label(s, env.combo, X + dx, Y + 7 + dy, size, "#0a0c1a", "a", "center")
            label(s, env.combo, X, Y + 7, size, "#bfb397" if age < 85 else "#989eaa", "a", "center")
        self.notes.draw(s, env, *times(self.flow, self.touch), self.size * 1.2, self.spin)
        s.set_clip(None)
        self.controls(s, env, mode, status, muted)
        if notice:
            pg.draw.rect(s, "#211e33", (X - 285, 664, 570, 46), border_radius=9)
            label(s, notice, X, 687, 15, PAPER, "b", "center", 542)
