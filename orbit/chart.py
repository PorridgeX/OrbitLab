"""Strict, independent reader for a subset of Simai."""

import math
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from .stars import head_speed
from .zones import route


@dataclass(frozen=True, slots=True)
class Note:
    kind: str
    zone: str
    t: float
    end: float
    br: bool = False
    ex: bool = False
    paths: tuple = ()
    start: float = 0
    target: float = 0
    marks: tuple = ()
    # Presentation metadata must not invalidate previously recorded replay digests.
    star_dps: float | None = field(default=None, repr=False, compare=False)
    shapes: tuple = field(default=(), repr=False, compare=False)
    spans: tuple = field(default=(), repr=False, compare=False)
    modifiers: str = field(default="", repr=False, compare=False)

    @property
    def weight(self):
        return 2500 if self.br else (1500 if self.paths else 1000 if "hold" in self.kind else 500)


@dataclass(frozen=True)
class Chart:
    title: str
    difficulty: str
    notes: tuple
    tempos: tuple


def number(s):
    n = float(s)
    if not 0 < n <= 1e6:
        raise ValueError(f"需要正数 {s}")
    return n


def duration(expr, bpm, *, allow_zero=False):
    wait = 60000 / bpm
    if "##" in expr:
        w, expr = expr.split("##")
        if w:
            wait = 1000 * float(w)
            if not 0 <= wait < 1e8:
                raise ValueError("等待时间无效")
    elif "#" in expr:
        tempo, expr = expr.split("#")
        if tempo:
            bpm = number(tempo)
    if ":" in expr:
        den, num = expr.split(":")
        divisor = number(den)
        if allow_zero and float(num) == 0:
            return wait, 0.0
        length = 240000 / bpm * number(num) / divisor
    else:
        length = 1000 * number(expr)
    if not 0.001 <= length <= 1e8:
        raise ValueError("时长无效")
    return wait, length


LEG = re.compile(r"(pp|qq|V[1-8]|[-<>^vpqszw])([1-8])(b?)(?:\[([^\]]+)\])?(b?)")


def slide(i, s, t, bpm):
    origin, parts, is_break = i, [], False
    shapes = []
    while s:
        m = LEG.match(s)
        if not m:
            raise ValueError(f"不支持的轨迹 {s}")
        op, j, b, span, b2 = m.groups()
        is_break |= bool(b or b2)
        shapes.append(f"{i}{op}{j}")
        paths, tail = route(i, op, int(j))
        parts.append((paths, tail, duration(span, bpm) if span else None))
        i, s = int(j), s[m.end() :]
    if not parts or not parts[-1][2]:
        raise ValueError("滑条缺少时长")
    if len(parts) > 1 and any(len(p[0]) != 1 for p in parts):
        raise ValueError("暂不支持串联 w")
    wait, total = parts[-1][2]
    if all(p[2] for p in parts):
        wait = parts[0][2][0]
        spans = [p[2][1] for p in parts]
    elif any(p[2] for p in parts[:-1]):
        raise ValueError("混合时长的连滑")
    else:
        weights = [len(p[0][0]) - 1 for p in parts]
        spans = [total * w / sum(weights) for w in weights]
    start = t + wait
    paths = [[] for _ in parts[0][0]]
    marks = [[] for _ in paths]
    cursor = start
    for n, ((lanes, tail, _), length) in enumerate(zip(parts, spans)):
        target = cursor + length * (1 - tail if n == len(parts) - 1 else 1)
        for lane, path, times in zip(lanes, paths, marks):
            for k in range(int(n > 0), len(lane)):
                path.append(lane[k])
                times.append(cursor + (target - cursor) * k / (len(lane) - 1))
        cursor += length
    return Note(
        "slide",
        "A" + str(origin),
        t,
        cursor,
        is_break,
        False,
        tuple(map(tuple, paths)),
        start,
        target,
        tuple(map(tuple, marks)),
        shapes=tuple(shapes),
        spans=tuple(spans),
    )


def token(s, t, bpm):
    if re.fullmatch("[1-8]{2,}", s):
        for c in s:
            yield Note("tap", "A" + c, t, t)
        return
    m = re.fullmatch(r"(C[12]?|[ABDE][1-8]|[1-8])([xbfh@$!?]*)(.*)", s)
    if not m:
        raise ValueError("无法识别音符")
    key, mods, rest = m.groups()
    touch = key[0].isalpha()
    z = "C" if key.startswith("C") else key if touch else "A" + key
    br, ex = "b" in mods, "x" in mods
    if "h" in mods:
        hold = re.fullmatch(r"\[(.+?)\]([bf]*)", rest)
        if rest and not hold:
            raise ValueError("长按时长无效")
        length = duration(hold[1], bpm, allow_zero=True)[1] if hold else 0
        yield Note(
            "touchhold" if touch else "hold",
            z,
            t,
            t + length,
            br or bool(hold and "b" in hold[2]),
            ex,
            modifiers=mods + (hold[2] if hold else ""),
        )
        return
    if rest and touch:
        raise ValueError("TOUCH 后缀无效")
    branches = (
        [replace(slide(int(key), branch, t, bpm), modifiers=mods) for branch in rest.split("*")]
        if rest
        else []
    )
    if "?" in mods or "!" in mods:
        if not branches:
            raise ValueError("缺少轨迹")
    else:
        # The first related slide owns this head. Later '*' branches share it.
        dps = None
        if branches and "@" not in mods:
            first = branches[0]
            dps = head_speed(first.shapes, first.spans)
        elif "$" in mods and not touch and "@" not in mods:
            dps = 440.0 if "$$" in mods else 0.0
        yield Note("touch" if touch else "tap", z, t, t, br, ex, modifiers=mods, star_dps=dps)
    yield from branches


def fields(text):
    text = re.sub(r"\|\|[^\n]*", "", text.lstrip("\ufeff"))
    items = re.findall(r"(?ms)^\s*&([\w]+)\s*=(.*?)(?=^\s*&[\w]+\s*=|\Z)", text)
    return {k.lower(): v.strip() for k, v in items} if items else {"inote_1": text}


def levels(text):
    return level_keys(fields(text))


def level_keys(meta):
    return sorted([k[6:] for k, v in meta.items() if re.fullmatch(r"inote_\d+", k) and v], key=int)


def parse(text, level=None):
    f = fields(text)
    lv = level_keys(f)
    if not lv:
        raise ValueError("找不到非空的 &inote_N")
    key = str(level) if level is not None else lv[-1]
    if key not in lv:
        raise ValueError("可用难度编号 " + ", ".join(lv))
    t = 1000 * float(f.get("first") or 0)
    if not math.isfinite(t) or abs(t) > 1e8:
        raise ValueError("first 无效")
    bpm, grid, fixed = 120, 4, None
    notes, tempos = [], []
    body = re.sub(r"\s+", "", f["inote_" + key])
    for idx, cell in enumerate(body.split(","), 1):
        raw = cell
        try:
            while cell.startswith(("(", "{")):
                stop = ")" if cell[0] == "(" else "}"
                end = cell.index(stop)
                value = cell[1:end]
                if stop == ")":
                    bpm = number(value)
                    tempos.append((t, bpm))
                elif value.startswith("#"):
                    fixed = number(value[1:]) * 1000
                else:
                    grid, fixed = number(value), None
                cell = cell[end + 1 :]
            if cell == "E":
                break
            for offset, chord in enumerate(cell.split(chr(96))):
                for s in chord.split("/"):
                    if s:
                        notes.extend(token(s, round(t + offset * 1000 / 128, 6), bpm))
            t += fixed or 240000 / bpm / grid
        except (ValueError, ZeroDivisionError, OverflowError) as e:
            raise ValueError(f"难度 {key} 第 {idx} 格 {raw[:75]} · {e}") from e
    if not notes:
        raise ValueError("没有可游玩的音符")
    return Chart(
        f.get("title") or "Untitled", key, tuple(sorted(notes, key=lambda n: n.t)), tuple(tempos)
    )


def read(path, level=None):
    return parse(Path(path).read_text(encoding="utf-8-sig"), level)
