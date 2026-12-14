"""Orbit Lab desktop client. No network services or global keyboard hooks."""

import os

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import argparse
import math
from array import array
from datetime import datetime
from pathlib import Path
from time import perf_counter

import pygame as pg

from orbit.chart import fields, levels, read
from orbit.engine import Env
from orbit.library import music
from orbit.replay import Stream, demo, load, save
from orbit.view import BARS, BUTTONS, FIELD, INNER, ROW, SLIDER, STAGE, H, View, W, hit
from simulate import DEFAULT

ROOT = Path(__file__).parent.resolve()
MODES = ("手动", "演示", "回放")


def choose(replay):
    import tkinter as tk
    from tkinter.filedialog import askopenfilename

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return askopenfilename(
            parent=root,
            title="打开回放" if replay else "打开 Simai 谱面",
            initialdir=ROOT / ("replays" if replay else "charts"),
            filetypes=[("Orbit", "*.json")]
            if replay
            else [("Simai", "*.txt *.simai"), ("All", "*.*")],
        )
    finally:
        root.destroy()


class Audio:
    def __init__(self):
        self.ok = bool(pg.mixer.get_init())
        self.muted = False
        self.track = self.beat = None
        if self.ok:

            def tone(freq, length):
                values = array("h")
                for i in range(int(length * 44100)):
                    t = i / 44100
                    v = int(6500 * math.sin(math.tau * freq * t) * math.exp(-5 * t / length))
                    values.extend((v, v))
                return pg.mixer.Sound(buffer=values)

            self.click, self.bass, self.high = tone(1100, 0.046), tone(94, 0.15), tone(174, 0.09)

    def set_chart(self, path):
        self.track = None
        if self.ok:
            pg.mixer.music.unload()
            p = music(path, ("flac", "ogg", "mp3", "wav", "opus", "oga"))
            if p:
                pg.mixer.music.load(str(p))
                self.track = p
        self.playing = False
        self.beat = None

    def stop(self):
        if self.ok:
            pg.mixer.music.stop()
        self.playing = False

    def tick(self, env, events):
        if not self.ok or self.muted:
            return
        if self.track:
            if not self.playing and env.time >= 0:
                try:
                    pg.mixer.music.play(start=env.time / 1000)
                except pg.error:
                    self.track = None
                    raise
                self.playing = True
        elif env.time >= env.times[0]:
            start, bpm = next(
                ((a, b) for a, b in reversed(env.chart.tempos) if a <= env.time), (env.times[0], 120)
            )
            beat = int((env.time - start) * bpm / 60000)
            if (start, beat) != self.beat:
                (self.bass if beat % 4 == 0 else self.high).play()
                self.beat = (start, beat)
        if any(e["rank"] != "MISS" for e in events):
            self.click.play()


class App:
    def __init__(self, path, level=None):
        self.audio = Audio()
        self.view = View()
        self.full = False
        self.dragging = None
        self.message = ""
        self.until = 0
        self.keys = {}
        self.mouse = None
        self.hover = None
        self.load_chart(path, level)

    def alert(self, msg):
        self.message = str(msg)
        self.until = perf_counter() + 3.8

    def load_chart(self, path, level=None):
        path = Path(path).resolve()
        if path.is_dir():
            path = path / "maidata.txt"
        chart = read(path, level)
        self.path = path
        self.env = Env(chart)
        self.view.bind(chart, path, fields(path.read_text(encoding="utf-8-sig")))
        self.mode = 0
        self.replay = []
        self.restart(False)
        try:
            self.audio.set_chart(path)
        except pg.error as e:
            self.alert(e)
        pg.display.set_caption(
            "Orbit Lab  ·  圆盘预览  ·  " + chart.title + "  /  " + chart.difficulty
        )

    def restart(self, run=True):
        self.env.reset()
        self.audio.stop()
        self.keys.clear()
        self.mouse = None
        self.stream = Stream(
            demo(self.env.chart) if self.mode == 1 else self.replay if self.mode == 2 else []
        )
        self.running = run
        self.ready = not run
        self.last = perf_counter()
        if self.ready:
            self.env.advance(self.env.times[0] - 155)

    def toggle(self):
        if self.ready or self.env.time >= self.env.stop:
            self.restart()
        else:
            self.running = not self.running
            self.last = perf_counter()
            if not self.running:
                self.audio.stop()

    def advance(self, t):
        t = min(t, self.env.stop)
        events = self.stream.play(self.env, t)
        if self.running:
            self.audio.tick(self.env, events)
        if t >= self.env.stop:
            self.running = False
            self.audio.stop()

    def update(self):
        now = perf_counter()
        if self.running:
            self.advance(self.env.time + (now - self.last) * 1000)
        self.last = now

    def seek(self, t):
        if self.mode == 0:
            self.alert("演示或回放时可点击时间轴跳转")
            return
        running = self.running
        self.restart()
        self.running = False
        self.advance(t)
        self.running = running and self.env.time < self.env.stop
        self.last = perf_counter()

    def inputs(self):
        if self.mode == 0 and not self.ready and not self.env.done:
            held = set(self.keys.values())
            if self.mouse:
                held.add(self.mouse)
            events = self.env.advance(self.env.time, held)
            if self.running:
                self.audio.tick(self.env, events)

    def open(self, path=None, replay=False):
        if self.running:
            self.toggle()
        path = path or choose(replay)
        if not path:
            return
        if str(path).lower().endswith(".json"):
            self.replay = load(self.env, path)
            self.mode = 2
            self.restart()
        else:
            self.load_chart(path)

    def mode_change(self):
        self.mode = 0 if self.mode else 1
        self.restart()

    def keydown(self, e):
        k = e.key
        if k in self.keys or getattr(e, "repeat", False):
            return
        if k == pg.K_RETURN:
            self.toggle()
        elif k == pg.K_HOME:
            self.restart()
        elif k == pg.K_TAB:
            self.mode_change()
        elif k == pg.K_F2:
            self.open()
        elif k == pg.K_F3:
            self.open(replay=True)
        elif k == pg.K_F4:
            (ROOT / "replays").mkdir(exist_ok=True)
            path = ROOT / "replays" / datetime.now().strftime("%Y%m%d-%H%M%S-%f.json")
            save(self.env, path)
            self.alert("已保存  " + path.name)
        elif k == pg.K_F11:
            self.full = not self.full
        elif k == pg.K_F1:
            self.view.change("help")
        elif k in (pg.K_MINUS, pg.K_EQUALS, pg.K_KP_MINUS, pg.K_KP_PLUS):
            step = -0.25 if k in (pg.K_MINUS, pg.K_KP_MINUS) else 0.25
            self.view.flow = min(10.25, max(1, self.view.flow + step))
            self.alert(f"音符流速  {self.view.flow:.2f}")
        elif k == pg.K_m:
            self.audio.muted = not self.audio.muted
            self.audio.stop()
        elif k == pg.K_PERIOD:
            if self.ready:
                self.restart()
            self.running = False
            self.audio.stop()
            self.advance(self.env.time + 1000 / 60)
        elif k in (pg.K_LEFT, pg.K_RIGHT):
            lv = levels(self.path.read_text(encoding="utf-8-sig"))
            idx = lv.index(self.env.chart.difficulty)
            self.load_chart(self.path, lv[(idx + (1 if k == pg.K_RIGHT else -1)) % len(lv)])
        elif self.mode == 0:
            c = pg.key.name(k).upper()
            shift = e.mod & pg.KMOD_SHIFT
            if k == pg.K_SPACE:
                self.keys[k] = "C"
            elif len(c) == 1 and c in ROW:
                self.keys[k] = ("D" if shift else "A") + str(ROW.index(c) + 1)
            elif len(c) == 1 and c in INNER:
                self.keys[k] = ("E" if shift else "B") + str(INNER.index(c) + 1)
            elif len(c) == 1 and c in "12345678":
                self.keys[k] = "K" + c
            self.inputs()

    def event(self, e):
        if e.type == pg.KEYDOWN:
            self.keydown(e)
        elif e.type == pg.KEYUP:
            self.keys.pop(e.key, None)
            self.inputs()
        elif e.type == pg.DROPFILE:
            self.open(e.file)
        elif e.type == pg.WINDOWFOCUSLOST:
            self.keys.clear()
            self.mouse = None
            self.inputs()
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
            x, y = e.pos
            target = next(
                (k for k, rect in BUTTONS.items() if pg.Rect(rect).collidepoint(e.pos)), None
            )
            commands = {
                "start": pg.K_RETURN,
                "open": pg.K_F2,
                "auto": pg.K_TAB,
                "save": pg.K_F4,
                "full": pg.K_F11,
                "mute": pg.K_m,
                "prev": pg.K_LEFT,
                "next": pg.K_RIGHT,
            }
            if target in commands:
                self.keydown(pg.event.Event(pg.KEYDOWN, key=commands[target], mod=0))
            elif target:
                self.view.change(target)
            elif SLIDER.collidepoint(e.pos):
                self.seek(self.env.stop * x / W)
            elif FIELD.collidepoint(e.pos):
                self.dragging = "pad"
                self.mouse = hit(x, y)
                self.inputs()
            else:
                for key, (bx, by, length) in BARS.items():
                    if abs(y - by) < 14 and bx - 8 <= x <= bx + length + 8:
                        self.dragging = key
                        self.view.drag(key, x)
        elif e.type == pg.MOUSEMOTION:
            self.hover = hit(*e.pos) if FIELD.collidepoint(e.pos) else None
            if e.buttons[0] and self.dragging == "pad":
                self.mouse = self.hover
                self.inputs()
            elif e.buttons[0] and self.dragging in BARS:
                self.view.drag(self.dragging, e.pos[0])
        elif e.type == pg.MOUSEBUTTONUP and e.button == 1:
            self.dragging = None
            self.mouse = None
            self.inputs()

    def render(self, s):
        status = (
            "开始"
            if self.ready
            else "重玩"
            if self.env.time >= self.env.stop
            else "暂停"
            if self.running
            else "继续"
        )
        msg = self.message if perf_counter() < self.until else ""
        if not msg and self.env.time >= self.env.stop:
            msg = f"已结束    最高连击 {self.env.best}    ·    Enter 重玩    F4 保存回放"
        self.view.draw(s, self.env, MODES[self.mode], status, msg, self.audio.muted, self.hover)


def logical_position(pos, source, dest):
    if not dest.collidepoint(pos):
        return (-1, -1)
    return (
        source.x + round((pos[0] - dest.x) * source.w / dest.w),
        source.y + round((pos[1] - dest.y) * source.h / dest.h),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("chart", nargs="?", default=DEFAULT)
    p.add_argument("--level", type=int)
    p.add_argument("--demo", action="store_true")
    p.add_argument("--fullscreen", action="store_true")
    p.add_argument("--replay")
    p.add_argument("--snapshot", type=float, help="write preview.png at chart time in ms")
    a = p.parse_args()
    if a.snapshot is not None:
        os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    pg.mixer.pre_init(44100, -16, 2, 512)
    pg.init()
    w, h = pg.display.get_desktop_sizes()[0]
    scale = min(1, (w - 60) / W, (h - 100) / H) if a.snapshot is None else 1
    windowed = (int(W * scale), int(H * scale))
    screen = pg.display.set_mode(windowed)
    surface = pg.Surface((W, H))
    full = False
    source = surface.get_rect()
    dest = screen.get_rect()
    try:
        app = App(a.chart, a.level)
    except (ValueError, OSError) as err:
        app = App(DEFAULT)
        app.alert(err)
    if a.replay:
        app.open(a.replay)
    elif a.demo or a.snapshot is not None:
        app.mode_change()
    if a.snapshot is not None:
        app.advance(a.snapshot)
        app.render(surface)
        pg.image.save(surface, "preview.png")
        pg.quit()
        return
    app.full = a.fullscreen
    clock = pg.time.Clock()
    while True:
        try:
            app.update()
            for e in pg.event.get():
                if e.type == pg.KEYDOWN and e.key == pg.K_ESCAPE and app.full:
                    app.full = False
                    continue
                if e.type == pg.QUIT or e.type == pg.KEYDOWN and e.key == pg.K_ESCAPE:
                    pg.quit()
                    return
                if hasattr(e, "pos"):
                    e.pos = logical_position(e.pos, source, dest)
                app.event(e)
        except (ValueError, OSError, pg.error, TypeError, KeyError, AttributeError) as err:
            app.alert(err)
        if app.full != full:
            full = app.full
            screen = (
                pg.display.set_mode((0, 0), pg.FULLSCREEN) if full else pg.display.set_mode(windowed)
            )
            source = STAGE if full else surface.get_rect()
            dest = source.fit(screen.get_rect()) if full else screen.get_rect()
            screen.fill("#0b1119")
        app.render(surface)
        if source.size == dest.size:
            screen.blit(surface, dest, source)
        else:
            pg.transform.smoothscale(surface.subsurface(source), dest.size, screen.subsurface(dest))
        pg.display.flip()
        clock.tick(144 if app.running else 40)


if __name__ == "__main__":
    import sys

    if "--legacy" in sys.argv or any(arg.startswith("--snapshot") for arg in sys.argv):
        if "--legacy" in sys.argv:
            sys.argv.remove("--legacy")
        main()
    else:
        from canvas_player import main as canvas_main

        canvas_main()
