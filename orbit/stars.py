"""Clockwise approach-star cue, separate from the guide star travelling on the rail.

Reference: MajdataPlay 6d25b0b2, NoteLoader.UpdateStarRotateSpeed,
SlideTables and ExtendSlideDrop.InitArrowAndPath. Counts are for standard
Simai shapes. The Classic chain layout leaves arc junctions empty.
"""

from math import pi, sin

# Last arrow indices for the two families of loops, relative to a P at key 1.
_P = (33, 30, 27, 24, 21, 42, 40, 36)
_PP = (35, 28, 22, 49, 49, 48, 46, 41)


def arrow_count(shape, final=True):
    """Visible arrows, excluding endpoints. A following segment can expose a short tail."""
    i, op, j = int(shape[0]), shape[1:-1], int(shape[-1])
    delta = (j - i) % 8
    width = min(delta, 8 - delta)
    if op in ("<", ">", "^"):
        steps = width
        if op != "^":
            clockwise = (op == ">") == (i in (1, 2, 7, 8))
            steps = delta if clockwise else (-delta) % 8
        return (steps or 8) * 8 - 1
    if op in ("-", "v") or op.startswith("V"):
        # Main radius is 32/pi arrow intervals. A V bends two keys from its origin.
        def chord(n):
            return 64 * sin(n * pi / 8) / pi

        if op == "-":
            distance = chord(width)
        elif op == "v":
            distance = 64 / pi
        else:
            distance = chord(2) + chord((j - int(op[1])) % 8)
        # MajdataPlay omits an arrow within half a spacing of the final endpoint.
        return int(distance - (0.5 if final else 0))
    if op in ("s", "z"):
        return 30
    if op in ("p", "q", "pp", "qq"):
        offset = delta if op[0] == "p" else (-delta) % 8
        count = (_P if len(op) == 1 else _PP)[offset]
        # Approximate the short residual portions of loop joins in Classic layout.
        if not final and offset in ((0, 1, 2, 5, 7) if len(op) == 1 else (0, 3, 5, 7)):
            count += 1
        return count
    raise ValueError(f"Unsupported slide shape {shape}")


def head_speed(shapes, spans_ms):
    """MajdataPlay degrees/s. Only slide movement contributes to duration, never the wait."""
    if "w" in shapes[0]:
        units = 20
    else:
        units = 1 + sum(arrow_count(shape, k == len(shapes) - 1) for k, shape in enumerate(shapes))
    speed = units * 0.47 / sum(spans_ms)
    return min(1080.0, 68.54838709677419 * speed / 0.0034803742562305)
