"""Read the same interaction boundaries used by OrbitChart's sensor overlay."""

import json
import re
from ast import literal_eval
from functools import lru_cache
from hashlib import sha256
from math import cos, pi, sin
from pathlib import Path


@lru_cache(maxsize=1)
def boundaries():
    root = Path(__file__).resolve().parents[1]
    sensors = root / "research/oc/sensors.js"
    if not sensors.is_file():
        return ()
    source = sensors.read_bytes()
    digest = json.loads((root / "player/modules.json").read_text())["sensors.js"]
    if sha256(source).hexdigest() != digest:
        return ()
    code = source.decode("utf8")
    scale = float(re.search(r"const units = ([\d.]+);", code)[1]) / 240
    result = []
    for family, coords in re.findall(r"([ABCDE]): (\[.*?\n    \]),", code, re.DOTALL):
        vertices = literal_eval(coords)
        for i in range(2 if family == "C" else 8):
            theta = i * pi if family == "C" else i * pi / 4 - pi / 2
            c, s = cos(theta) * scale, sin(theta) * scale
            outline = tuple((x * c - y * s, x * s + y * c) for x, y in vertices)
            zone = "C" if family == "C" else family + str(i + 1)
            result.append((zone, outline))
    return tuple(result)


@lru_cache(maxsize=1)
def boxes():
    result = []
    for label, points in boundaries():
        x, y = zip(*points)
        result.append((label, min(x), max(x), min(y), max(y), points))
    return tuple(result)


def zone_at(x, y):
    for label, left, right, top, bottom, points in boxes():
        if left <= x <= right and top <= y <= bottom:
            inside = False
            x0, y0 = points[-1]
            for x1, y1 in points:
                if (y1 > y) != (y0 > y) and x < (x0 - x1) * (y - y1) / (y0 - y1) + x1:
                    inside = not inside
                x0, y0 = x1, y1
            if inside:
                return label
    return None
