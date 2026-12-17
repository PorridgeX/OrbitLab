"""Ephemeral loopback-only OrbitChart presentation for a single local user."""

import argparse
import json
import logging
import mimetypes
import os
import random
import secrets
import subprocess
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Response
from websockets.sync.server import serve

from orbit.library import AUDIO_TYPES, artwork, song_info
from orbit.player import DEFAULT, OC, ROOT, UI, Session, modules
from orbit.replay import load

SAMPLES = frozenset(
    """
answer_classic judge_classic judge_ex_classic touch_classic break_cheer_classic
break_judge_classic slide_classic break_slide_start_classic break_slide_cheer_classic
break_slide_judge_classic touch_Hold_riser touch_hanabi
answer tap_perfect tap_ex touch slide slide_break_start break_tap break break_slide
""".split()
)


CHANNELS = frozenset("tap judge ex hold touch touchhold slide breakslide break firework".split())


class LocalPlayer:
    address = ("127.0.0.1", 0)
    decode_message = staticmethod(json.loads)

    def __init__(self, session, settings_path=None, *, landing=False):
        self.landing = landing
        self.recents_path = settings_path.with_name("player-recent.json") if settings_path else None
        self.home_covers = {}
        self.external_cards = {}
        self.settings_path = settings_path
        self.session = session
        self.assets = {
            name: OC / name for name in modules_manifest() if name.endswith((".css", ".js"))
        }
        self.assets.update(
            {
                name: UI / name
                for name in (
                    "index.html",
                    "client.js",
                    "landing.css",
                    "landing.js",
                    "library.js",
                    "client.css",
                    "hits.js",
                    "hitsounds.js",
                    "skin.js",
                    "touch.js",
                    "effects.js",
                    "render.js",
                )
            }
        )
        for image in (ROOT / "skins" / "经典").glob("*.png"):
            if image.is_file() and not image.is_symlink():
                self.assets["skin/" + image.name] = image
        effects = ROOT / "skins" / "经典" / "effects"
        for asset in (
            "curves.json",
            "hit_ball.png",
            "hit_effect_star_0.png",
            "hit_effect_star_1.png",
            "hit_effect_star_2.png",
            "firework.png",
            "Knob.png",
        ):
            self.assets["effects/" + asset] = effects / asset
        # The count-in is shared by all packs, independent of the note mixer.
        rim = ROOT / "sfx" / "count-in-rim.wav"
        if rim.is_file() and not rim.is_symlink():
            self.assets["sfx/" + rim.name] = rim
        self.samples = []
        for name in sorted(SAMPLES):
            path = ROOT / "sfx" / (name + ".wav")
            if path.is_file() and not path.is_symlink():
                self.assets["sfx/" + path.name] = path
                self.samples.append(name)
        self.token = "/" + secrets.token_urlsafe(24) + "/"
        self.server = serve(
            self.connect,
            *self.address,
            process_request=self.request,
            max_size=65536,
            compression=None,
            open_timeout=60,
        )
        host, port = self.server.socket.getsockname()[:2]
        self.origin = f"http://{host}:{port}"
        self.url = self.origin + self.token
        self.active = threading.Lock()
        self.expires = time.monotonic() + 100
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def request(self, conn, req):
        if req.path == "/favicon.ico":
            return Response(204, "No Content", Headers(), b"")
        if req.headers.get("Host") != self.origin[7:] or not req.path.startswith(self.token):
            return conn.respond(404, "Not found")
        name = req.path[len(self.token) :].split("?", 1)[0] or "index.html"
        if name == "events":
            if req.headers.get("Origin") != self.origin:
                return conn.respond(403, "Forbidden")
            return None
        file = {"audio": self.session.audio, "cover": self.session.image}.get(
            name, self.assets.get(name)
        )
        if name.startswith("home-cover/"):
            file = self.home_covers.get(name[11:])
        if name.startswith("jacket/"):
            file = self.session.covers.get(name[7:])
        if not file or not file.is_file():
            return conn.respond(404, "Not found")
        mime = (
            {
                ".js": "application/javascript",
                ".css": "text/css",
                ".html": "text/html; charset=utf-8",
            }.get(file.suffix.lower())
            or AUDIO_TYPES.get(file.suffix[1:].lower())
            or mimetypes.guess_type(file.name)[0]
        )
        body = self.asset_bytes(name, file)
        headers = Headers(
            {
                "Content-Type": mime or "application/octet-stream",
                "Cache-Control": "no-store",
                "Content-Length": str(len(body)),
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; connect-src 'self' ws://"
                + self.origin[7:]
                + "; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'",
            }
        )
        return Response(200, "OK", headers, body)

    def asset_bytes(self, name, file):
        return file.read_bytes()

    def recent_songs(self):
        if self.recents_path:
            try:
                rows = json.loads(self.recents_path.read_text(encoding="utf8"))
                return [
                    r
                    for r in rows
                    if isinstance(r, dict)
                    and isinstance(r.get("folder"), str)
                    and isinstance(r.get("level"), str)
                ][:12]
            except (OSError, ValueError, TypeError):
                pass
        return []

    def remember_song(self):
        path = self.session.path
        if not self.recents_path:
            return
        row = {"folder": path.parent.name, "level": self.session.data["level"]}
        if path == DEFAULT:
            row["builtin"] = True
        elif path.parent.parent != ROOT / "charts" or path.name.lower() != "maidata.txt":
            # External files stay out of the library index. Store the display
            # info here and open the file only when its card is selected.
            if path.suffix.lower() not in (".txt", ".simai"):
                return
            data = self.session.data
            row.update(
                file=str(path),
                title=data["title"],
                artist=data["artist"],
                rating=data["levels"].get(data["level"], "?"),
            )

        def key(x):
            return (x.get("builtin", False), x.get("file") or x["folder"], x["level"])

        others = [s for s in self.recent_songs() if key(s) != key(row)]
        try:
            self.write_json(self.recents_path, [row, *others[:11]])
        except OSError:
            logging.warning("Could not update recent songs", exc_info=True)

    def landing_data(self):
        session = self.session
        paths = session.library
        local = {
            p.parent.name: i
            for i, p in enumerate(paths)
            if p.parent.parent == ROOT / "charts" and p.name.lower() == "maidata.txt"
        }
        self.home_covers.clear()
        self.external_cards = {}

        def card(i, level=None):
            path = paths[i]
            if session.entries is not None and i < len(session.entries):
                info = session.entries[i]
                cover = session.covers.get(str(i))
            else:
                try:
                    info, _ = song_info(path)
                    cover = artwork(path)
                except (OSError, ValueError):
                    return None
            ratings = info["ratings"]
            if not ratings or (level is not None and level not in ratings):
                return None
            if level is None:
                level = "5" if "5" in ratings else next(reversed(ratings))
            if cover:
                self.home_covers[str(i)] = cover
            return dict(
                id=i,
                title=info["title"],
                artist=info["artist"],
                level=level,
                rating=ratings[level],
                cover=bool(cover),
            )

        recent = []
        for history in self.recent_songs():
            if "file" in history:
                if not all(
                    isinstance(history.get(k), str) for k in ("file", "title", "artist", "rating")
                ):
                    continue
                path = Path(history["file"])
                if not path.is_absolute() or path.suffix.lower() not in (".txt", ".simai"):
                    continue
                key = str(len(recent))
                self.external_cards[key] = (path, history["level"])
                recent.append(
                    dict(
                        external=key,
                        cover=False,
                        **{k: history[k] for k in ("title", "artist", "level", "rating")},
                    )
                )
            elif history.get("builtin") or history["folder"] in local:
                i = paths.index(DEFAULT) if history.get("builtin") else local[history["folder"]]
                entry = card(i, history["level"])
                if entry:
                    recent.append(entry)
        cards = []
        for i in [*random.sample(list(local.values()), min(len(local), 12)), paths.index(DEFAULT)]:
            entry = card(i)
            if entry:
                cards.append(entry)
            if len(cards) >= 3:
                break
        return {"cards": cards, "recent": recent, "count": len(local)}

    @staticmethod
    def write_json(path, data):
        # Windows can briefly hold the destination open while a second player
        # reads it. Keep the old file intact until the replacement succeeds.
        with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf8", delete=False) as f:
            json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
        try:
            for attempt in range(5):
                try:
                    os.replace(f.name, path)
                    return
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.02 * (attempt + 1))
        finally:
            Path(f.name).unlink(missing_ok=True)

    def read_settings(self):
        if self.settings_path:
            try:
                data = json.loads(self.settings_path.read_text(encoding="utf8"))
                if isinstance(data, dict):
                    # An older open window can still write the previous defaults.
                    if data.pop("settingsVersion", 1) == 1:
                        if data.get("touch") == 0:
                            data["touch"] = 7.5
                        if data.get("flow") == 6:
                            data["flow"] = 8
                    return data
            except (OSError, ValueError):
                pass
        return {}

    def save_settings(self, values, previous=None):
        if not self.settings_path:
            return {}
        if isinstance(values, dict):
            values = values.copy()
            if isinstance(previous, dict):
                # Each window sends its own baseline. Preserve unrelated changes
                # made since it opened, down to individual mixer controls.
                latest = self.read_settings()

                def merge(now, old, disk):
                    if isinstance(now, dict) and isinstance(old, dict) and isinstance(disk, dict):
                        return {k: merge(v, old.get(k), disk.get(k)) for k, v in now.items()}
                    return disk if now == old and disk is not None else now

                values = merge(values, previous, latest)
            channels = values.pop("channels", None)
            if channels is None:
                # Older open players can save global settings without clearing the mixer.
                channels = self.read_settings().get("channels")
            if isinstance(channels, dict) and channels.keys() == CHANNELS - {"judge"}:
                # Preserve the separate judgment level when a pre-split window saves.
                previous = self.read_settings().get("channels") or {}
                channels = {**channels, "judge": previous.get("judge", channels["tap"])}
            if channels is not None and (
                not isinstance(channels, dict)
                or channels.keys() != CHANNELS
                or any(
                    not isinstance(v, dict)
                    or v.keys() != {"enabled", "volume"}
                    or type(v["enabled"]) is not bool
                    or type(v["volume"]) is not int
                    or not 0 <= v["volume"] <= 150
                    for v in channels.values()
                )
            ):
                raise ValueError("音效分项设置无效")
        switches = {
            "muted",
            "sfx",
            "countIn",
            "rotate",
            "keys",
            "zones",
            "labels",
            "judgeText",
            "showRate",
        }
        choices = {
            "skin": {"classic", "vector"},
            "effects": {"visual", "vector"},
            "center": {"combo", "up", "down", "off"},
            "soundPack": {"classic", "majdata"},
        }
        ranges = {
            "brightness": (0, 100),
            "size": (0.7, 1.4),
            "volume": (0, 100),
            "noteVolume": (0, 150),
            "audioOffset": (-300, 300),
            "judgeOffset": (-300, 300),
            "speed": (0.5, 2),
            "flow": (1, 10.25),
            "touch": (0, 10.25),
        }
        keys = switches | ranges.keys() | choices.keys()
        # Accept a complete pre-calibration configuration, preserving the extra fields.
        extra = {"muted": False, "noteVolume": 100, "audioOffset": 0, "judgeOffset": 0}
        if isinstance(values, dict) and "speed" not in values:
            values = {**values, "speed": self.read_settings().get("speed", 1)}
        if isinstance(values, dict) and "countIn" not in values:
            values = {**values, "countIn": self.read_settings().get("countIn", True)}
        if isinstance(values, dict) and "judgeText" not in values:
            values = {**values, "judgeText": self.read_settings().get("judgeText", False)}
        if isinstance(values, dict) and "showRate" not in values:
            values = {**values, "showRate": self.read_settings().get("showRate", True)}
        if isinstance(values, dict) and "effects" not in values:
            values = {**values, "effects": self.read_settings().get("effects", "visual")}
        if isinstance(values, dict) and "skin" not in values:
            values = {**values, "skin": self.read_settings().get("skin", "classic")}
        if isinstance(values, dict) and "soundPack" not in values:
            pack = self.read_settings().get("soundPack", "classic")
            values = {**values, "soundPack": pack}
        if isinstance(values, dict) and values.keys() == keys - extra.keys():
            existing = self.read_settings()
            values = {**values, **{k: existing.get(k, v) for k, v in extra.items()}}
        if not isinstance(values, dict) or values.keys() != keys:
            raise ValueError("设置项不完整")
        if (
            any(type(values[k]) is not bool for k in switches)
            or any(values[k] not in allowed for k, allowed in choices.items())
            or any(
                type(values[k]) not in (int, float) or not lo <= values[k] <= hi
                for k, (lo, hi) in ranges.items()
            )
        ):
            raise ValueError("设置值超出范围")
        if channels is not None:
            values["channels"] = channels
        self.write_json(self.settings_path, {**values, "settingsVersion": 3})
        return {}

    def connect(self, ws):
        if not self.active.acquire(timeout=1.5):
            ws.close(1008, "Already open")
            return
        try:
            self.session.reset(self.session.data.get("initial", "auto"))
            ws.send(
                json.dumps(
                    {
                        **self.session.info(),
                        "settings": self.read_settings(),
                        "samples": self.samples,
                        "landing": self.landing_data() if self.landing else None,
                    },
                    ensure_ascii=False,
                )
            )
            for request in ws:
                try:
                    msg = self.decode_message(request)
                    if msg["op"] == "settings":
                        result = self.save_settings(msg["values"], msg.get("previous"))
                    elif msg["op"] == "landing":
                        self.landing = True
                        result = self.landing_data()
                    elif msg["op"] == "recent":
                        path, level = self.external_cards[msg["key"]]
                        self.session.choose(path, level)
                        self.landing = False
                        self.remember_song()
                        result = self.session.info()
                    else:
                        reindex = self.session.entries is None or msg.get("refresh")
                        result = self.session.handle(msg)
                        if msg["op"] == "catalog" and self.landing and reindex:
                            result["home"] = self.landing_data()
                        if msg["op"] in ("open", "song") and "chart" in result:
                            self.landing = False
                            self.remember_song()
                    ws.send(json.dumps(result, ensure_ascii=False, allow_nan=False))
                except (ValueError, TypeError, IndexError, KeyError, OSError, RuntimeError) as err:
                    ws.send(json.dumps({"error": str(err)}, ensure_ascii=False))
        except ConnectionClosed:
            pass
        finally:
            self.expires = time.monotonic() + 6
            self.active.release()

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.thread.join(timeout=2)


def modules_manifest():
    modules()
    return json.loads((UI / "modules.json").read_text())


def player_flags(profile):
    # A separate browser process prevents reuse of a running browser's GPU process.
    return [
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--force-high-performance-gpu",
        "--use-angle=d3d11",
        "--enable-gpu-rasterization",
    ]


def open_player(url):
    for suffix in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
        for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            exe = Path(os.environ.get(key, "C:/Program Files")) / suffix
            if exe.is_file():
                profile = Path(os.environ.get("LOCALAPPDATA", ROOT)) / "OrbitLab" / exe.stem
                subprocess.Popen(
                    [str(exe), *player_flags(profile), "--app=" + url, "--window-size=1280,900"]
                )
                return
    webbrowser.open(url)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("chart", nargs="?")
    parser.add_argument("--library", action="store_true", help="Start on the library home screen")
    parser.add_argument("--level", type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--manual", action="store_true")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--replay")
    a = parser.parse_args()
    path = a.chart or DEFAULT
    landing = not (a.chart or a.replay or a.level or a.demo or a.manual or a.fullscreen)
    session = Session(path, a.level)
    if a.replay:
        session.replay = load(session.env, a.replay)
    session.data.update(
        initial="replay" if a.replay else "manual" if a.manual else "auto", wide=a.fullscreen
    )
    with LocalPlayer(session, ROOT / "player-settings.json", landing=landing) as server:
        if a.chart:
            server.remember_song()
        open_player(server.url)
        while server.active.locked() or time.monotonic() < server.expires:
            time.sleep(0.5)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logging.basicConfig(filename=ROOT / "player-error.log", encoding="utf8")
        logging.getLogger(__name__).exception("Player startup")
        import tkinter.messagebox

        tkinter.messagebox.showerror("Orbit Lab", str(e))
