"""Event-driven chart environment. All external times are absolute milliseconds."""

from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from math import isfinite

from .zones import ACTIONS, neighbors

F = 1000 / 60
NAMES = ("CP", "P2", "P3", "G1", "G2", "G3", "GOOD", "MISS")
EPS = 1e-7
RANKS = ("CRITICAL", "PERFECT", "PERFECT", "GREAT", "GREAT", "GREAT", "GOOD", "MISS")


def grade(n, dt):
    if n.paths:
        w = 14 * F + min(22 * F, (n.end - n.target) / 4)
        limits = (w / 3, 2 * w / 3, w, 21 * F, 25 * F, 29 * F, float("inf"))
    elif n.kind.startswith("touch"):
        if dt < -150 - EPS:
            return 7
        limits = (150, 175, 200, 13 * F, 14 * F, 250, 300)
    else:
        limits = (F, 2 * F, 50, 4 * F, 5 * F, 100, 150)
    for rank, limit in enumerate(limits):
        if abs(dt) <= limit + EPS:
            return 0 if n.ex and n.kind in ("tap", "hold") else rank
    return 7


def sustain(head, p):
    if p < 0.05:
        return 7 if head == 7 else 6
    if p < 0.33 or head == 7:
        return 6
    if p < 0.67:
        return 4 if head == 0 else 3
    if head >= 3:
        return 3
    return 1 if head == 0 and p < 1 - EPS else head


@dataclass(slots=True)
class State:
    head: int | None = None
    dt: float | None = None
    result: int | None = None
    lost: float = 0
    gap: float = 0
    cursors: list = field(default_factory=list)
    on: list = field(default_factory=list)


def groups(notes):
    buckets = defaultdict(list)
    for i, n in enumerate(notes):
        if n.kind.startswith("touch"):
            buckets[n.t].append(i)
    result = {}
    for indices in buckets.values():
        pending = set(indices)
        while pending:
            group = [min(pending)]
            pending.remove(group[0])
            for i in group:
                adj = neighbors(notes[i].zone)
                more = sorted(j for j in pending if notes[j].zone in adj)
                group.extend(more)
                pending.difference_update(more)
            if len(group) > 1:
                for i in group:
                    result[i] = tuple(group)
    return result


class Env:
    """advance(t, held) sets a complete contact snapshot AT t, after integrating the previous one."""

    def __init__(self, chart, *, skip=True, pre_roll=1300, record=True):
        self.chart = chart
        self.notes = chart.notes
        self.skip, self.record = skip, record
        self.times = [n.t for n in self.notes]
        self.start = min(0, self.times[0]) - max(200, pre_roll)
        self.groups = groups(self.notes)
        self.maximum = sum(n.weight for n in self.notes)
        self.breaks = sum(n.br for n in self.notes)
        agenda = []
        for i, n in enumerate(self.notes):
            if n.paths:
                agenda.extend([(n.t - 50, "slide", i), (n.end + 600.000001, "timeout", i)])
            else:
                deadline = n.t + (300 if n.kind.startswith("touch") else 150) + 0.000001
                agenda.extend([(n.t - 150, "open", i), (deadline, "miss", i)])
                if "hold" in n.kind:
                    agenda.append((max(deadline, n.end), "tail", i))
        self.agenda = sorted(agenda)
        self.stop = max(self.agenda[-1][0], max(n.end for n in self.notes)) + 250
        self.reset()

    def reset(self):
        self.states = [
            State(cursors=[0] * len(n.paths), on=[False] * len(n.paths)) for n in self.notes
        ]
        self.active, self.slides, self.holds = {}, {}, {}
        self.index = self.score = self.bonus = self.combo = self.best = 0
        self.lost = self.lost_bonus = 0
        self.time, self.down = self.start, frozenset()
        self.results, self.log, self.counts = [], [], Counter()
        return self.observe()

    @property
    def done(self):
        return len(self.results) == len(self.notes)

    @property
    def achievement(self):
        return 100 * self.score / self.maximum + self.bonus / (100 * max(1, self.breaks))

    @property
    def remaining(self):
        """Achievement still reachable, the readout that falls from the 101% ceiling."""
        base = 100 * (self.maximum - self.lost) / self.maximum
        extra = (100 * self.breaks - self.lost_bonus) / (100 * max(1, self.breaks))
        return base + extra

    def _finish(self, i, r, coverage=None):
        s, n = self.states[i], self.notes[i]
        if s.result is not None:
            raise RuntimeError("duplicate judgment")
        self.slides.pop(i, None)
        self.holds.pop(i, None)
        s.result = r
        if n.br:
            base = (2500, 2500, 2500, 2000, 1500, 1250, 1000, 0)[r]
            extra = (100, 75, 50, 40, 40, 40, 30, 0)[r]
        else:
            base = n.weight * (10, 10, 10, 8, 8, 8, 5, 0)[r] // 10
            extra = 0
        self.score += base
        self.bonus += extra
        self.lost += n.weight - base
        self.lost_bonus += (100 if n.br else 0) - extra
        self.counts[RANKS[r]] += 1
        self.combo = self.combo + 1 if r < 7 else 0
        self.best = max(self.best, self.combo)
        self.results.append(
            {
                "id": i,
                "ms": self.time,
                "zone": n.zone,
                "kind": n.kind,
                "grade": NAMES[r],
                "rank": RANKS[r],
                "delta": s.dt,
                "coverage": coverage,
                "points": base,
                "bonus": extra,
            }
        )

    def _hit(self, i, r, dt):
        self.active.pop(i, None)
        s, n = self.states[i], self.notes[i]
        s.head, s.dt = r, dt
        if "hold" not in n.kind:
            self._finish(i, r)
        elif n.end <= self.time:
            self._tail(i)

    def _assist(self, i):
        group = self.groups.get(i, ())
        if group:
            hits = [self.states[j].head for j in group if self.states[j].head not in (None, 7)]
            if len(hits) * 2 > len(group):
                for j in group:
                    if j in self.active:
                        self._hit(j, self.states[i].head, self.states[i].dt)

    def _held(self, n):
        return n.zone in self.down or (n.kind == "hold" and "K" + n.zone[1:] in self.down)

    def _integrate(self, t):
        for i in self.holds:
            s, n = self.states[i], self.notes[i]
            left = n.t + (250 if n.kind == "touchhold" else 100)
            size = min(t, n.end - 200) - max(self.time, left)
            if size <= 0:
                continue
            on = self._held(n)
            if n.kind == "touchhold" and i in self.groups:
                group = [self.notes[j] for j in self.groups[i] if self.notes[j].kind == "touchhold"]
                on |= 2 * sum(self._held(g) for g in group) > len(group)
            if on:
                if s.gap > 2 * F + EPS:
                    s.lost += s.gap
                s.gap = 0
            else:
                s.gap += size
        self.time = t

    def _tail(self, i):
        s, n = self.states[i], self.notes[i]
        length = n.end - n.t - (450 if n.kind == "touchhold" else 300)
        if length <= 0:
            self._finish(i, s.head)
        else:
            loss = s.lost + (s.gap if s.gap > 2 * F + EPS else 0)
            p = round(max(0, 1 - loss / length), 9)
            self._finish(i, sustain(s.head, p), p)

    def _trace(self, i):
        s, n = self.states[i], self.notes[i]
        for lane, path in enumerate(n.paths):
            k = s.cursors[lane]
            on = s.on[lane]
            while k < len(path):
                here = any(z in self.down for z in path[k].split("|"))
                on |= here
                last = k == len(path) - 1
                if last and here:
                    k += 1
                    break
                can_skip = self.skip and "|" not in path[k]
                if (
                    not last
                    and (can_skip or on)
                    and any(z in self.down for z in path[k + 1].split("|"))
                ):
                    k += 1
                    on = True
                elif on and not here:
                    k += 1
                    on = False
                else:
                    break
            s.cursors[lane], s.on[lane] = k, on
        if all(k == len(p) for k, p in zip(s.cursors, n.paths)):
            s.dt = self.time - n.target
            self._finish(i, grade(n, s.dt))

    def _event(self, kind, i):
        n, s = self.notes[i], self.states[i]
        if kind == "open":
            self.active[i] = None
            if "hold" in n.kind:
                self.holds[i] = None
        elif kind == "slide":
            self.slides[i] = None
            self._trace(i)
        elif kind == "miss" and s.head is None:
            self._hit(i, 7, None)
        elif kind == "tail" and s.result is None:
            self._tail(i)
        elif kind == "timeout" and s.result is None:
            left = max(len(path) - k for k, path in zip(s.cursors, n.paths))
            self._finish(i, 6 if left == 1 else 7)

    def advance(self, t, held=None):
        if not isfinite(t) or t < self.time:
            raise ValueError("时间必须单调递增")
        new = self.down if held is None else frozenset(held)
        if new != self.down and not new.issubset(ACTIONS):
            raise ValueError(f"无效输入 {new.difference(ACTIONS)}")
        before = len(self.results)
        while self.index < len(self.agenda) and self.agenda[self.index][0] <= t:
            when, kind, i = self.agenda[self.index]
            self._integrate(when)
            self._event(kind, i)
            self.index += 1
        self._integrate(t)
        if new != self.down:
            edges = new - self.down
            self.down = new
            if self.record:
                self.log.append((t, sorted(new)))
            for z in sorted(edges, key=lambda z: (not z.startswith("K"), z)):
                key = z.startswith("K")
                target = "A" + z[1] if key else z
                candidates = [
                    i
                    for i in self.active
                    if self.notes[i].zone == target
                    and (not key or self.notes[i].kind in ("tap", "hold"))
                ]
                if candidates:
                    i = candidates[0]
                    dt = t - self.notes[i].t
                    r = grade(self.notes[i], dt)
                    if r < 7:
                        self._hit(i, r, dt)
                        self._assist(i)
            for i in list(self.slides):
                self._trace(i)
        return self.results[before:]

    def visible(self, horizon=1400):
        high = bisect_right(self.times, self.time + horizon)
        low = bisect_right(self.times, self.time - 350)
        return sorted(set(range(low, high)) | self.holds.keys() | self.slides.keys())

    def observe(self, horizon=1400):
        future = []
        for i in self.visible(horizon):
            s, n = self.states[i], self.notes[i]
            if s.result is not None or n.t > self.time + horizon:
                continue
            future.append(
                {
                    "id": i,
                    "kind": n.kind,
                    "zone": n.zone,
                    "dt": n.t - self.time,
                    "end": n.end - self.time,
                    "head": s.head,
                    "br": n.br,
                    "ex": n.ex,
                    "path": n.paths,
                    "cursor": s.cursors.copy(),
                    "target": n.target - self.time if n.paths else None,
                    "start": n.start - self.time if n.paths else None,
                    "marks": tuple(tuple(t - self.time for t in lane) for lane in n.marks),
                }
            )
        return {
            "ms": self.time,
            "held": sorted(self.down),
            "combo": self.combo,
            "achievement": self.achievement,
            "notes": future,
        }

    def step(self, action, dt=1000 / 120):
        """Apply now, hold until the next decision. Reward is gained achievement points."""
        if not isfinite(dt) or dt <= 0:
            raise ValueError("步长必须为正")
        old = self.achievement
        events = self.advance(self.time, action)
        events += self.advance(self.time + dt)
        return self.observe(), self.achievement - old, self.done, events
