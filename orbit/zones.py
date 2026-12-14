"""Normalized touch surface. Origin at center, y grows downward."""

from math import atan2, cos, hypot, pi, sin

from .sensors import zone_at


def ring(letter, index):
    return letter + str((index - 1) % 8 + 1)


ZONES = tuple(
    z for row in "ABCDE" for z in (["C"] if row == "C" else [ring(row, i) for i in range(1, 9)])
)
KEYS = tuple(ring("K", i) for i in range(1, 9))
ACTIONS = ZONES + KEYS


def center(z):
    if z == "C":
        return (0.0, 0.0)
    theta = (int(z[1]) - 1 + (0.5 if z[0] in "ABK" else 0)) * pi / 4
    radius = {"A": 0.824, "B": 0.411, "D": 0.891, "E": 0.637, "K": 1.12}[z[0]]
    return sin(theta) * radius, -cos(theta) * radius


def locate(x, y):
    r = hypot(x, y)
    if r > 1:
        return None
    area = zone_at(x, y)
    if area:
        return area
    if r <= 0.215:
        return "C"
    u = atan2(x, -y) * 4 / pi % 8
    edge = abs(u - round(u))
    if r > 0.47 and edge < min(0.24, (r - 0.47) * 1.35):
        return ring("D" if r >= 0.782 else "E", round(u) + 1)
    return ring("A" if r >= 0.606 else "B", int(u) + 1)


def fingers(points):
    """Union of (x,y) or (x,y,radius) contacts with disk sampling."""
    result = set()
    for x, y, *rest in points:
        result.add(locate(x, y))
        if rest and rest[0] > 0:
            for r in (rest[0] * 0.5, rest[0]):
                for i in range(16):
                    result.add(locate(x + r * sin(i * pi / 8), y + r * cos(i * pi / 8)))
    return result - {None}


def neighbors(z):
    if z == "C":
        return set(ZONES[8:16])
    a, b, d, e = (lambda j, k=k: ring(k, j) for k in "ABDE")
    i = int(z[1])
    return {
        "A": {d(i), d(i + 1), e(i), e(i + 1), b(i)},
        "B": {e(i), e(i + 1), b(i - 1), b(i + 1), a(i), "C"},
        "E": {d(i), a(i - 1), a(i), b(i - 1), b(i)},
        "D": {a(i), a(i - 1), e(i)},
    }[z[0]]


def route(i, op, j):
    """Return parallel checkpoint lists and the remaining fraction at target."""
    delta = (j - i) % 8
    width = min(delta, 8 - delta)
    sign = 1 if delta <= 4 else -1
    a = lambda n: ring("A", n)
    b = lambda n: ring("B", n)
    start, end = a(i), a(j)
    if op == "w":
        if width != 4:
            raise ValueError("w 需连接对面")
        return (
            (start, b(i - 1), b(i - 2), a(j + 1) + "|" + ring("D", j + 1)),
            (start, b(i), "C", end + "|" + b(j)),
            (start, b(i + 1), b(i + 2), a(j - 1) + "|" + ring("D", j)),
        ), 0.16287
    if op.startswith("V"):
        mid = int(op[1])
        left, _ = route(i, "-", mid)
        right, tail = route(mid, "-", j)
        return (left[0] + right[0][1:],), tail / 2
    if op == "-":
        if width < 2:
            raise ValueError("直线至少跨两格")
        if width == 2:
            return ((start, a(i + sign) + "|" + b(i + sign), end),), 0.182
        if width == 3:
            return ((start, b(i + sign), b(j - sign), end),), 0.19
        return ((start, b(i), "C", b(j), end),), 0.152
    if op == "v":
        return ((start, b(i), "C", b(j), end),), (
            0.185,
            0.15,
            0.158,
            0.158,
            0.152,
            0.158,
            0.158,
            0.154,
        )[delta]
    if op in "<>^":
        if op != "^":
            sign = 1 if (op == ">") == (i in (1, 2, 7, 8)) else -1
        steps = (delta * sign) % 8 or 8
        return (tuple(a(i + sign * k) for k in range(steps + 1)),), round(0.465 / steps, 3)
    if op in "sz":
        if width != 4:
            raise ValueError("s/z 需连接对面")
        k = -1 if op == "s" else 1
        return ((start, b(i + k), b(i + 2 * k), "C", b(j + 2 * k), b(j + k), end),), 0.13
    if op in ("p", "q"):
        k = -1 if op == "p" else 1
        steps = ((j - i) * k - 4) % 8 + 4
        path = [start] + [b(i + t * k) for t in range(1, steps)] + [end]
        return (tuple(path),), (0.095, 0.112, 0.125, 0.139, 0.16, 0.08, 0.084, 0.0895)[
            (-k * delta) % 8
        ]
    if op in ("pp", "qq"):
        k = -1 if op == "pp" else 1
        d = (-k * delta) % 8
        path = [start, b(i), "C", b(i - 3 * k), a(i - 2 * k)]
        if d != 2:
            path.append(a(i - k))
        if d >= 3:
            path.append(b(i) if d != 7 else b(i) + "|" + start)
            if d in (3, 4):
                path.extend(["C", b(j)])
            elif d == 5:
                path.extend(["C|" + b(i + k), b(i + 2 * k) + "|" + b(j)])
            elif d == 6:
                path.append(b(i + k))
        if path[-1] != end:
            path.append(end)
        return (tuple(path),), (0.065, 0.086, 0.157, 0.065, 0.065, 0.067, 0.079, 0.0626)[d]
    raise ValueError(f"未知轨迹 {op}")
