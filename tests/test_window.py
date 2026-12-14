"""Offscreen integration tests for the optional pygame client."""

import importlib.util
import os
import unittest

os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")


@unittest.skipUnless(importlib.util.find_spec("pygame"), "Install pygame-ce for GUI checks")
class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import play

        cls.ui = play
        cls.pg = play.pg
        play.pg.init()
        cls.surface = play.pg.display.set_mode((play.W, play.H))

    @classmethod
    def tearDownClass(cls):
        cls.pg.quit()

    def setUp(self):
        self.app = self.ui.App(self.ui.DEFAULT)

    def key(self, k, mod=0, down=True):
        pg = self.pg
        self.app.event(pg.event.Event(pg.KEYDOWN if down else pg.KEYUP, key=k, mod=mod))

    def test_full_render(self):
        a = self.app
        a.render(self.surface)
        self.key(self.pg.K_TAB)
        for t in range(-1200, int(a.env.stop) + 100, 40):
            a.advance(t)
            a.render(self.surface)
        self.assertEqual(a.env.best, 67)
        self.assertFalse(a.running)
        a.seek(9500)
        self.assertEqual(a.env.time, 9500)
        a.render(self.surface)
        self.key(self.pg.K_PERIOD)
        self.assertAlmostEqual(a.env.time, 9500 + 1000 / 60)
        self.key(self.pg.K_LEFT)
        self.assertEqual(a.env.chart.difficulty, "1")

    def test_desktop_edges(self):
        pg = self.pg
        a = self.app
        self.key(pg.K_RETURN)
        a.advance(800)
        self.key(pg.K_j)
        self.assertEqual(a.env.best, 1)
        self.key(pg.K_j, down=False)
        self.key(pg.K_k, pg.KMOD_SHIFT)
        self.assertEqual(a.env.down, {"D2"})
        self.key(pg.K_k, down=False)
        a.advance(1300)
        from orbit.view import point

        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=point("A8")))
        self.assertEqual(a.env.best, 2)
        a.event(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=point("A8")))
        self.assertFalse(a.env.down)
        a.render(self.surface)

    def test_audio_and_pixels(self):
        import tempfile
        import wave
        from pathlib import Path

        from orbit.pixels import Pixels

        a = self.app
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "maidata.txt"
            p.write_text("(120){4}1,2,3,4,E", encoding="utf8")
            with wave.open(str(p.with_name("track.wav")), "wb") as wav:
                wav.setparams((1, 2, 44100, 0, "NONE", ""))
                wav.writeframes(bytes(44100 * 4))
            a.load_chart(p)
            a.restart()
            a.advance(90)
            self.assertTrue(a.audio.playing)
            a.toggle()
            a.toggle()
            a.advance(350)
            self.assertTrue(a.audio.playing)
            self.assertEqual(len(Pixels().capture(a.env)), 256 * 256 * 3)
            a.load_chart(self.ui.DEFAULT)

    def test_misses(self):
        a = self.app
        a.restart()
        a.advance(960)
        a.render(self.surface)
        self.assertEqual(a.env.counts["MISS"], 1)
        a.advance(a.env.stop)
        a.render(self.surface)
        self.assertEqual(a.env.best, 0)

    def test_centered_player(self):
        from orbit.view import STAGE, X, Y, hit, point

        self.assertEqual(STAGE.center, (X, Y))
        for w, h in [(1920, 1080), (1707, 1067), (1280, 720), (2560, 1080)]:
            dest = STAGE.fit(self.pg.Rect(0, 0, w, h))
            for z in ("A1", "B4", "C", "D6", "E8", "K3"):
                x, y = point(z)
                pos = (
                    round(dest.x + (x - STAGE.x) * dest.w / STAGE.w),
                    round(dest.y + (y - STAGE.y) * dest.h / STAGE.h),
                )
                self.assertEqual(hit(*self.ui.logical_position(pos, STAGE, dest)), z)

    def test_player_settings(self):
        a = self.app
        pg = self.pg

        def click(x, y):
            a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(x, y)))
            a.event(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=(x, y)))

        self.key(pg.K_F11)
        self.assertTrue(a.full)
        self.key(pg.K_F11)
        click(355, 760)
        self.assertTrue(a.view.zones and a.view.labels)
        click(997, 802)
        self.assertEqual(a.view.brightness, 0)
        click(315, 802)
        click(530, 802)
        click(762, 802)
        self.assertEqual(a.view.size, 1.1)
        a.render(self.surface)
        self.assertFalse(a.env.results)
        self.assertEqual(a.env.down, frozenset())
        click(760, 28)
        a.advance(9450)
        a.render(self.surface)
        self.assertEqual(a.mode, 1)
