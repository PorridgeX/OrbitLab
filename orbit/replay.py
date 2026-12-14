"""Replay streams always go through Env.advance, including the reference player."""

import json
import math
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from .zones import ACTIONS


def demo(chart):
    changes = defaultdict(Counter)

    def press(z, t, end):
        changes[t][z] += 1
        changes[end][z] -= 1

    for n in chart.notes:
        if not n.paths:
            z = "K" + n.zone[1:] if n.kind in ("tap", "hold") else n.zone
            press(z, n.t, max(n.t + 32, n.end))
        for path, marks in zip(n.paths, n.marks):
            for k, (area, t) in enumerate(zip(path, marks)):
                end = marks[k + 1] if k + 1 < len(path) else t + 36
                press(area.split("|")[0], t, end)
    active = Counter()
    for t in sorted(changes):
        active.update(changes[t])
        yield (t, sorted(z for z, c in active.items() if c > 0))


def digest(chart):
    return sha256(repr(chart).encode()).hexdigest()


def save(env, path):
    data = {
        "format": 1,
        "chart": digest(env.chart),
        "level": env.chart.difficulty,
        "skip": env.skip,
        "actions": env.log,
        "until": env.time,
        "results": env.results,
    }
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8")


def load(env, path):
    d = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if d.get("format") != 1 or d.get("chart") != digest(env.chart) or d.get("skip") != env.skip:
        raise ValueError("回放版本、谱面、难度或跳区设置不一致")
    prev = env.start
    for t, zones in d["actions"]:
        if not math.isfinite(t) or t < prev or not set(zones).issubset(ACTIONS):
            raise ValueError("回放动作无效")
        prev = t
    return d["actions"]


class Stream:
    def __init__(self, events):
        self.events = list(events)
        self.index = 0

    def play(self, env, t):
        before = len(env.results)
        while self.index < len(self.events) and self.events[self.index][0] <= t:
            env.advance(*self.events[self.index])
            self.index += 1
        env.advance(t)
        return env.results[before:]
