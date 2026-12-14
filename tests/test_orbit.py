import tempfile
import unittest
from pathlib import Path

from agent_example import DEFAULT, rollout
from orbit.chart import levels, parse, read
from orbit.engine import Env, F, grade
from orbit.replay import Stream, demo, load, save
from orbit.zones import ZONES, center, fingers, locate, neighbors


def runchart(text, actions, skip=True):
    e = Env(parse(text), skip=skip)
    Stream(actions).play(e, e.stop)
    return e


class Check(unittest.TestCase):
    def test_zones(self):
        self.assertEqual(len(set(ZONES)), 33)
        for z in ZONES:
            self.assertEqual(locate(*center(z)), z)
            for adj in neighbors(z):
                self.assertIn(z, neighbors(adj))
        self.assertEqual(fingers([(0, 0, 0.01), center("E2"), (2, 2)]), {"C", "E2"})
        self.assertGreater(len(fingers([(0, 0, 0.3)])), 1)

    def test_parser(self):
        text = "&title=Kit\n&first=0.1\n&inote_1=1,E\n&inote_4=(120){8}12,,(60){4}B2,1h[4:1],E"
        self.assertEqual(levels(text), ["1", "4"])
        chart = parse(text)
        self.assertEqual([n.t for n in chart.notes], [100, 100, 600, 1600])
        self.assertEqual(chart.notes[-1].end, 2600)
        self.assertEqual(len(parse(text, 1).notes), 1)

    def test_zero_length_hold(self):
        e = runchart("4hx[1:0],5hx[1:0],E", [(80, ["K4"]), (100, [])])
        self.assertEqual(e.notes[0].kind, "hold")
        self.assertEqual(e.notes[0].t, e.notes[0].end)
        self.assertEqual([s.result for s in e.states], [0, 7])
        for invalid in ("4hx[0:0]", "4hx[1:-1]", "4-8[1:0]"):
            with self.assertRaises(ValueError):
                parse(invalid)

    def test_bad_chart(self):
        for s in ("(0)1", "{0}1", "9,", "1w3[1:1]", "B9", "1-5", "E", "2h[0:1]", "1h[bad]"):
            with self.assertRaises(ValueError, msg=s):
                parse(s)

    def test_tap(self):
        for dt, r in [
            (0, 0),
            (F, 0),
            (F + 0.001, 1),
            (2 * F, 1),
            (50, 2),
            (4 * F, 3),
            (5 * F, 4),
            (100, 5),
            (150, 6),
            (150.001, 7),
        ]:
            for sign in (-1, 1):
                e = runchart("1", [(sign * dt, ["A1"])])
                self.assertEqual(e.states[0].result, r, (dt, sign))

    def test_touch(self):
        for t, r in [
            (-151, 7),
            (-150, 0),
            (150, 0),
            (175, 1),
            (200, 2),
            (216, 3),
            (230, 4),
            (250, 5),
            (300, 6),
            (301, 7),
        ]:
            self.assertEqual(runchart("C", [(t, ["C"])]).states[0].result, r)

    def test_group(self):
        self.assertEqual(runchart("B1/B2/B3", [(0, ["B1", "B2"])]).best, 3)
        self.assertEqual(runchart("B1/B2", [(0, ["B1"])]).best, 1)
        self.assertEqual(runchart("A1/A2/A3", [(0, ["A1", "A2"])]).best, 2)

    def test_hold(self):
        for gap, r in [(0, 0), (32, 0), (35, 1), (340, 4), (700, 6), (980, 6)]:
            a = [(0, ["K1"]), (100, []), (100 + gap, ["A1"])]
            self.assertEqual(runchart("1h[1.3]", a).states[0].result, r)
        self.assertEqual(runchart("1h[1.3]", [(250, ["A1"])]).states[0].result, 6)
        self.assertEqual(runchart("Ch[1.45]", [(0, ["C"]), (1250, [])]).states[0].result, 0)
        self.assertEqual(runchart("1h[.05]", [(80, ["A1"])]).states[0].result, 4)
        self.assertEqual(runchart("1h[.05]", []).states[0].result, 7)

    def test_slide(self):
        chart = "1-5[4:2]"
        n = parse(chart).notes[-1]
        self.assertEqual(n.paths, (("A1", "B1", "C", "B5", "A5"),))
        self.assertEqual(n.target, 1348)
        self.assertEqual(grade(n, 14 * F + 38), 2)
        e = runchart(chart, [(0, ["K1"]), (1348, ["A5"])])
        self.assertEqual(e.states[-1].result, 7)
        a = [(0, ["A1"]), (500, ["B1"]), (800, ["C"]), (900, ["B5"]), (1000, [])]
        self.assertEqual(runchart(chart, a).states[-1].result, 6)
        self.assertEqual(runchart(chart, a + [(1348, ["A5"])]).states[-1].result, 0)
        a = [(600, ["B1"]), (800, ["C"]), (900, ["B5"]), (1348, ["A5"])]
        self.assertEqual(runchart(chart, a, False).states[-1].result, 7)
        self.assertEqual(runchart(chart, a, True).states[-1].result, 0)

    def test_paths(self):
        for code in (
            "1-3",
            "8>1",
            "3<6",
            "1^7",
            "2v5",
            "1w5",
            "1s5",
            "4z8",
            "1V74",
            "1-5-1",
            "3q5",
            "7p1",
            "4pp5",
            "5qq7",
            "1-5[4:1]-1",
            "1-5[2:1]*-4",
        ):
            ch = parse(code + "[2:1]")
            e = Env(ch, skip=False)
            Stream(demo(ch)).play(e, e.stop)
            self.assertEqual(e.counts["CRITICAL"], len(ch.notes), code)

    def test_edges(self):
        e = runchart("{16}1,1", [(0, ["K1"]), (125, ["K1"])])
        self.assertEqual(e.best, 1)
        self.assertEqual(runchart("{16}1,1", [(0, ["K1"]), (5, []), (125, ["A1"])]).best, 2)
        self.assertEqual(runchart("1", [(0, ["A2"])]).best, 0)
        self.assertEqual(runchart("1", [(-151, ["A1"]), (0, ["A1"])]).best, 0)

    def test_scoring(self):
        self.assertEqual(runchart("1b", [(20, ["A1"])]).achievement, 100.75)
        self.assertEqual(runchart("1x", [(149, ["A1"])]).achievement, 100)
        self.assertEqual(runchart("1b", [(130, ["A1"])]).achievement, 40.3)
        self.assertEqual(runchart("1", [(99, ["K1"])]).achievement, 80)

    def test_remaining(self):
        # The ceiling is 101% only for charts that carry BREAK notes.
        self.assertEqual(Env(parse("1,1")).remaining, 100)
        self.assertEqual(runchart("1,1", [(0, ["K1"]), (160, [])]).remaining, 50)
        self.assertEqual(runchart("1b", [(20, ["A1"])]).remaining, 100.75)
        # Fully judged charts settle on the achievement rate they ended with.
        for actions in ([], [(0, ["K1"])], [(0, ["K2"]), (500, []), (1000, ["K3"])]):
            e = runchart("{16}1b,2x,3,4", actions)
            self.assertAlmostEqual(e.remaining, e.achievement)
        e = Env(read(DEFAULT))
        e.advance(e.stop)
        self.assertEqual((e.remaining, e.achievement), (0, 0))
        e = Env(read(DEFAULT))
        stream = Stream(demo(e.chart))
        last = e.remaining
        while not e.done:
            stream.play(e, e.time + 1000 / 60)
            self.assertLessEqual(e.remaining, last)
            last = e.remaining
        self.assertEqual(e.remaining, 101)

    def test_guards(self):
        e = Env(parse("C"))
        with self.assertRaises(ValueError):
            e.advance(1, ["A9"])
        with self.assertRaises(ValueError):
            e.step([], 0)
        e.advance(0)
        with self.assertRaises(ValueError):
            e.advance(-10)

    def test_replay(self):
        ch = read(DEFAULT)
        e = Env(ch)
        Stream(demo(ch)).play(e, e.stop)
        self.assertEqual(e.achievement, 101)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tmp.json"
            save(e, p)
            with self.assertRaises(ValueError):
                load(Env(parse("1")), p)
            for hz in (30, 60, 144):
                b = Env(ch)
                stream = Stream(load(b, p))
                while not b.done:
                    stream.play(b, b.time + 1000 / hz)
                self.assertEqual(e.results, b.results)

    def test_rollout(self):
        e = Env(read(DEFAULT))
        self.assertAlmostEqual(rollout(e), 101)
        self.assertLessEqual(max(abs(r["delta"]) for r in e.results), 8.34)
        e.reset()
        e.advance(e.stop)
        self.assertEqual(e.counts["MISS"], len(e.notes))


if __name__ == "__main__":
    unittest.main()
