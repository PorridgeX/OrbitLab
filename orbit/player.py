"""Map Orbit Lab's authoritative note IDs and replay state to OrbitChart Canvas."""

import hashlib
import json
import math
import sys
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .chart import fields, level_keys, parse
from .engine import NAMES, Env
from .library import (
    artwork,
    catalog,
    catalog_media,
    extra_path,
    metadata,
    music,
    read_index,
    song_info,
    song_name,
    write_index,
)
from .replay import Stream, demo, load, save
from .sensors import boundaries
from .zones import center

ROOT = Path(__file__).resolve().parents[1]
OC = ROOT / "research" / "oc"
UI = ROOT / "player"
DEFAULT = ROOT / "charts" / "Pulse.txt"


@lru_cache(1)
def modules():
    for name, digest in json.loads((UI / "modules.json").read_text()).items():
        path = OC / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"OrbitChart 模块未找到或版本不匹配 · {name}")
    sys.path.insert(0, str(OC))
    try:
        import slides

        slides.init()
    finally:
        sys.path.pop(0)
    return slides


@lru_cache(1024)
def geometry(shape):
    lib = modules()
    if "w" in shape:
        curves = lib.WifiInfo.get(shape).tri_path
    else:
        curves = [lib.SlideInfo.get(shape).path]
    paths = []
    for curve in curves:
        steps = max(10, min(130, round(curve.length() / 13)))
        points = [curve.point(i / steps) for i in range(steps + 1)]
        paths.append([[round(p.real, 2), round(p.imag, 2)] for p in points])
    return paths


@lru_cache(1024)
def rail_sections(shape):
    """Pair each checkpoint exit with the cumulative arrow count for that section."""
    lib = modules()
    if "w" in shape:
        info = lib.WifiInfo.get(shape)
        lanes = info.tri_judge_sequence
    else:
        info = lib.SlideInfo.get(shape)
        lanes = [info.judge_sequence]

    # Entering the next required sensor completes the current section. Ignore
    # incidental contacts and advance in order even when a loop revisits a pad.
    exits = []
    for lane in lanes:
        previous = 0
        times = []
        for pads in lane[1:]:
            previous = next(t for pad, t in info.pad_enter_time if t > previous and pad in pads)
            times.append(previous)
        exits.append([*times, 1.0])
    # A Wi-Fi rib spans all three lanes, so wait for the last one to pass.
    times = [max(group) for group in zip(*exits, strict=True)]
    return tuple(zip(times, info.arrow_segments[1:], strict=True))


def payload(env):
    lib = modules()
    chart = env.chart
    simultaneous = Counter(
        (bool(n.paths), round(n.start if n.paths else n.t, 2)) for n in chart.notes
    )
    paths = {}
    sections = {}
    rows = []
    fallback = []
    for n in chart.notes:
        key = 0 if n.zone == "C" else int(n.zone[1])
        each = simultaneous[bool(n.paths), round(n.start if n.paths else n.t, 2)] > 1
        kind = n.kind
        if n.star_dps is not None:
            kind = "star"
        r = {
            "t": n.t / 1000,
            "end": n.end / 1000,
            "kind": kind,
            "key": key,
            "hs": 1,
            "each": each,
            "br": n.br,
            "ex": n.ex,
            "pad": n.zone,
        }
        if n.star_dps is not None:
            r["headSpin"] = math.radians(n.star_dps)
        if n.paths:
            try:
                for shape in n.shapes:
                    if shape not in paths:
                        paths[shape] = geometry(shape)
                        sections[shape] = rail_sections(shape)
                r.update(shapes=n.shapes, lengths=[ms / 1000 for ms in n.spans])
            except (KeyError, ValueError, AttributeError, AssertionError):
                tag = f"approx-{len(rows)}"
                fallback.append(n.shapes)
                paths[tag] = [
                    [[v * 240 for v in center(z.split("|")[0])] for z in lane] for lane in n.paths
                ]
                r.update(shapes=[tag], lengths=[(n.end - n.start) / 1000], originalLegs=len(n.shapes))
            r.update(shoot=n.start / 1000, hide="!" in n.modifiers)
        else:
            p = lib.Pad[n.zone].vec
            r.update(xy=[round(p.real, 2), round(p.imag, 2)], firework="f" in n.modifiers)
        rows.append(r)
    return {
        "notes": rows,
        "paths": paths,
        "railSections": sections,
        "boundaries": boundaries(),
        "start": env.start / 1000,
        "duration": env.stop / 1000,
        "title": chart.title,
        "level": chart.difficulty,
        "bpm": chart.tempos,
        "approx": fallback,
        # The ceiling of the falling readout, before a tick reports the live value.
        "ceiling": 101 if env.breaks else 100,
    }


class JudgeFeed:
    """Send new judgments, heads and slide checkpoints without advancing the environment."""

    def __init__(self):
        self.sent = {}
        self.heads = set()

    def packet(self, e, events):
        results = []
        for item in events:
            i = item["id"]
            s = e.states[i]
            n = e.notes[i]
            head = n.t + s.dt if "hold" in n.kind and s.dt is not None else item["ms"]
            results.append(
                [i, NAMES.index(item["grade"]), head / 1000, item["ms"] / 1000, item["delta"]]
            )
        starts = []
        for i in e.holds:
            st = e.states[i]
            if i not in self.heads and st.head is not None:
                self.heads.add(i)
                starts.append([i, st.head, (e.notes[i].t + (st.dt or 0)) / 1000])
        tracks = []
        for i in e.slides:
            st, n = e.states[i], e.notes[i]
            cursors = tuple(st.cursors)
            if cursors != self.sent.get(i):
                self.sent[i] = cursors
                tracks.append(
                    [
                        i,
                        [
                            k * len(n.shapes) / max(1, len(lane) - 1)
                            for lane, k in zip(n.paths, cursors)
                        ],
                    ]
                )
        return {
            "t": e.time / 1000,
            "events": results,
            "heads": starts,
            "tracks": tracks,
            "percent": e.achievement,
            "remaining": e.remaining,
            "best": e.best,
            "combo": e.combo,
            "down": sorted(e.down),
        }


class Session:
    def __init__(self, path=DEFAULT, level=None):
        self.extras = []
        self.covers = {}
        self.index_root = ROOT
        self.entries = None
        cached = read_index(self.index_root)
        if cached is None:
            self.library = self.scan()
        else:
            self.library, self.entries, self.covers = cached
            self.library.append(DEFAULT)
        self.choose(path, level)

    def scan(self):
        paths = sorted((self.index_root / "charts").glob("*/maidata.txt")) + [DEFAULT]
        return list(dict.fromkeys(paths + [p for p in self.extras if p.is_file()]))

    def refresh_library(self, refresh=True):
        if refresh or self.entries is None:
            paths = self.scan()
            if refresh:
                metadata.cache_clear()
                catalog_media.cache_clear()
            entries, covers = catalog(paths)
            # The bundled practice chart and temporary F2 files stay out of the index.
            write_index(self.index_root, entries[: paths.index(DEFAULT)], covers)
            self.library, self.entries, self.covers = paths, entries, covers
        elif len(self.entries) < len(self.library):
            # Add the practice chart and newly opened files without walking the library.
            start = len(self.entries)
            extra, covers = catalog(self.library[start:])
            for i, entry in enumerate(extra, start):
                entry["id"] = i
                self.entries.append(entry)
            self.covers.update({str(start + int(i)): p for i, p in covers.items()})
        song = self.library.index(self.path) if self.path in self.library else -1
        self.data.update(library=[song_name(p) for p in self.library], song=song)
        return {"entries": self.entries, "song": song}

    def choose(self, path, level=None):
        path = Path(path).resolve()
        if path.is_dir():
            path = path / "maidata.txt"
        source = path.read_text(encoding="utf-8-sig")
        info, _ = song_info(path)
        selected = path
        if level is not None and str(level) not in level_keys(fields(source)):
            selected = extra_path(path) or path
            source = selected.read_text(encoding="utf-8-sig")
        chart = parse(source, level)
        env = Env(chart)
        data = payload(env)
        meta = fields(source)
        # One Web Audio source per beat. Reject malformed or unbounded counts.
        try:
            count = int(meta.get("clock_count", "4"))
        except ValueError:
            count = 4
        audio = music(selected)
        image = artwork(path)
        if path not in self.library:
            self.library.append(path)
            self.extras.append(path)
        self.audio, self.image = audio, image
        data.update(
            title=info["title"],
            clockCount=count if 0 <= count <= 1024 else 4,
            artist=info["artist"] or meta.get("artist", ""),
            des=meta.get("des_" + chart.difficulty) or meta.get("des", ""),
            levels=info["ratings"],
            library=[song_name(p) for p in self.library],
            song=self.library.index(path),
            audio=bool(self.audio),
            audioFormat=audio.suffix[1:].upper() if audio else "",
            cover=bool(self.image),
        )
        self.data, self.env, self.path = data, env, path
        self.replay = None
        self.reset("manual")

    def reset(self, mode):
        if mode == "replay" and self.replay is None:
            raise ValueError("请先打开回放文件")
        self.mode = mode
        self.env.reset()
        self.stream = Stream(
            demo(self.env.chart) if mode == "auto" else self.replay if mode == "replay" else []
        )
        self.feed = JudgeFeed()

    def advance(self, ms, held=None):
        e = self.env
        ms = min(e.stop, max(e.time, ms))
        if self.mode == "manual":
            events = e.advance(ms, held)
        else:
            events = self.stream.play(e, ms)
        return self.feed.packet(e, events)

    def info(self):
        return {"chart": self.data, "mode": self.mode}

    def handle(self, msg):
        cmd = msg["op"]
        if cmd == "tick":
            return self.advance(float(msg["t"]) * 1000, msg.get("held"))
        if cmd == "seek" and self.mode == "manual":
            # Preserve inputs up to the target. Drop future inputs when rewinding,
            # and release held keys before skipping forward.
            env = self.env
            target = min(env.stop, max(env.start, float(msg["t"]) * 1000))
            history = [action for action in env.log if action[0] <= target]
            history.append((min(env.time, target), []))
            self.reset("manual")
            events = Stream(history).play(env, target)
            return dict(reset=True, mode=self.mode, **self.feed.packet(env, events))
        if cmd == "restart":
            self.reset(msg["mode"])
            return dict(reset=True, mode=self.mode, **self.advance(float(msg["t"]) * 1000))
        if cmd == "catalog":
            return self.refresh_library(refresh=bool(msg.get("refresh")))
        if cmd == "song":
            index = int(msg["id"])
            if not 0 <= index < len(self.library):
                raise ValueError("该谱面已不在曲库中")
            self.choose(self.library[index], msg.get("level"))
            return self.info()
        if cmd in ("open", "replay"):
            from tkinter import Tk, filedialog

            root = Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            try:
                path = filedialog.askopenfilename(
                    parent=root,
                    initialdir=ROOT / ("charts" if cmd == "open" else "replays"),
                    filetypes=[("Simai", "*.txt *.simai")]
                    if cmd == "open"
                    else [("Replay", "*.json")],
                )
            finally:
                root.destroy()
            if not path:
                return {"cancel": True}
            if cmd == "open":
                self.choose(path)
                return self.info()
            self.replay = load(self.env, path)
            self.reset("replay")
            return dict(reset=True, mode=self.mode, **self.advance(self.env.start))
        if cmd == "save":
            root = ROOT / "replays"
            root.mkdir(exist_ok=True)
            path = root / datetime.now().strftime("%Y%m%d-%H%M%S-%f.json")
            save(self.env, path)
            return {"saved": path.name}
        raise ValueError("未知动作")
