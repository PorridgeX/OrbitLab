"""Check the renderer bridge, including an optional end-to-end Edge test."""

import json
import tempfile
import unittest
from pathlib import Path

from canvas_player import LocalPlayer
from orbit.chart import parse
from orbit.engine import Env
from orbit.player import ROOT, Session, payload
from orbit.replay import load


class PlayerTests(unittest.TestCase):
    def setUp(self):
        self.s = Session()

    def test_clock_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "maidata.txt"
            for value, expected in [(None, 4), (" 7 ", 7), ("0", 0), ("-1", 4), ("oops", 4)]:
                with self.subTest(value=value):
                    marker = "" if value is None else f"&clock_count={value}\n"
                    path.write_text(f"&title=Count\n{marker}&inote_5=(180)1,E", encoding="utf8")
                    self.s.choose(path)
                    self.assertEqual(self.s.data["clockCount"], expected)

    def test_catalog_refresh(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp, patch("orbit.player.ROOT", Path(tmp)):
            session = Session()
            folder = Path(tmp) / "charts" / "A song"
            folder.mkdir(parents=True)
            path = folder / "maidata.txt"
            path.write_text(
                "&title=Example\n&artist=Artist\n&des=Alice\n&des_5=Bob\n&version=GreeN PLUS\n"
                "&lv_4=10\n&lv_5=13+\n&inote_4=(120)1,E\n&inote_5=(120)2,E\n&inote_6=\n",
                encoding="utf8",
            )
            audio = folder / "Track.FLAC"
            audio.write_bytes(b"fLaC")
            entries = session.handle({"op": "catalog"})["entries"]
            self.assertEqual(entries[0]["format"], "FLAC")
            self.assertEqual(entries[0]["version"], "GreeN PLUS")
            self.assertEqual(entries[0]["ratings"], {"4": "10", "5": "13+"})
            self.assertEqual(entries[0]["designers"], {"4": "Alice", "5": "Bob"})
            self.assertEqual(session.library[session.data["song"]], session.path)
            chart = session.handle({"op": "song", "id": 0, "level": "4"})["chart"]
            self.assertEqual((chart["title"], chart["level"]), ("Example", "4"))
            self.assertEqual(session.audio, audio)
            audio.rename(folder / "different name.opus")
            path.write_text("&title=Edited\n&versionid=3\n&inote_5=(120)1,E", encoding="utf8")
            item = session.handle({"op": "catalog", "refresh": True})["entries"][0]
            self.assertEqual((item["title"], item["format"]), ("Edited", "OPUS"))
            self.assertEqual(item["version"], "")

    def test_index_is_persistent_until_manual_refresh(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp, patch("orbit.player.ROOT", Path(tmp)):
            root = Path(tmp)
            song = root / "charts" / "One" / "maidata.txt"
            song.parent.mkdir(parents=True)
            song.write_text("&title=First\n&lv_5=14\n&inote_5=(120)1,E", encoding="utf8")
            cover = song.with_name("bg.jpg")
            cover.touch()
            initial = Session().handle({"op": "catalog"})
            index = root / "library-index.json"
            self.assertTrue(index.is_file())
            self.assertNotIn(str(root), index.read_text(encoding="utf8"))
            new = root / "charts" / "Two" / "maidata.txt"
            new.parent.mkdir()
            new.write_text("&title=New\n&lv_5=13\n&inote_5=(160)2,E", encoding="utf8")
            song.unlink()
            with patch.object(Session, "scan", side_effect=AssertionError("unexpected rescan")):
                s = Session()
                self.assertEqual(s.handle({"op": "catalog"}), initial)
                self.assertEqual(s.covers["0"], cover)
            refreshed = s.handle({"op": "catalog", "refresh": True})
            self.assertEqual(refreshed["entries"][0]["title"], "New")
            self.assertEqual(len(refreshed["entries"]), 2)
            self.assertNotIn("0", s.covers)
            self.assertEqual(Session().handle({"op": "catalog"}), refreshed)
            index.write_text("{", encoding="utf8")
            self.assertEqual(Session().handle({"op": "catalog"}), refreshed)
            self.assertEqual(
                json.loads(index.read_text(encoding="utf8"))["songs"][0]["folder"], "Two"
            )

    def test_recent_difficulty_and_order(self):
        from unittest.mock import patch

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("orbit.player.ROOT", Path(tmp)),
            patch("canvas_player.ROOT", Path(tmp)),
        ):
            root = Path(tmp)
            path = root / "charts" / "Same" / "maidata.txt"
            path.parent.mkdir(parents=True)
            path.write_text(
                "&title=Song\n&lv_5=13\n&lv_6=14\n&inote_5=(120)1,E\n&inote_6=(120)2,E",
                encoding="utf8",
            )
            settings = root / "prefs.json"
            with LocalPlayer(Session(), settings) as srv:
                for level in ("5", "6", "5"):
                    srv.session.choose(path, level)
                    srv.remember_song()
                self.assertEqual([r["level"] for r in srv.recent_songs()], ["5", "6"])
            with LocalPlayer(Session(), settings) as srv:
                self.assertEqual([r["level"] for r in srv.landing_data()["recent"]], ["5", "6"])
                for i in range(13):
                    external = root / f"custom{i}.simai"
                    external.write_text("(120)1,E", encoding="utf8")
                    srv.session.choose(external)
                    srv.remember_song()
                cards = srv.landing_data()["recent"]
                self.assertEqual(len(cards), 12)
                self.assertEqual(srv.external_cards[cards[0]["external"]][0], external)

    def test_extra_charts(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            main = folder / "maidata.txt"
            extra = folder / "extra-charts"
            extra.mkdir()
            main.write_text("&title=New\n&des_5=New\n&lv_5=13.6\n&inote_5=(120)1,E", encoding="utf8")
            (extra / "maidata.txt").write_text(
                "&title=Old\n&des=Old\n&lv_4=10\n&inote_4=(120)2,E\n&inote_5=(120)3,E",
                encoding="utf8",
            )
            (folder / "track.ogg").touch()
            (extra / "track.mp3").touch()
            session = Session(main)
            self.assertEqual(session.data["levels"], {"4": "10", "5": "13.6"})
            self.assertEqual(session.data["des"], "New")
            session.choose(main, 4)
            self.assertEqual(session.audio, extra / "track.mp3")
            self.assertEqual(session.data["des"], "Old")
            session.choose(main, 5)
            self.assertEqual(session.audio, folder / "track.ogg")
            self.assertEqual(session.data["des"], "New")

    def test_sound_flags(self):
        notes = payload(Env(parse("(120){4}1b-5[2:1],2-6b[2:1],3x-7[2:1]b,Ch[4:1]f,Chf[4:1],B1f,E")))[
            "notes"
        ]
        self.assertEqual(
            [(n["kind"], n["br"], n["ex"]) for n in notes[:6]],
            [
                ("star", True, False),
                ("slide", False, False),
                ("star", False, False),
                ("slide", True, False),
                ("star", False, True),
                ("slide", True, False),
            ],
        )
        self.assertTrue(all(n["firework"] for n in notes[6:]))

    def test_star_motion_time(self):
        def spin(word):
            return parse("(120){4}" + word + ",E").notes[0].star_dps

        # 19 visible arrows + 1 unit, with MajdataPlay's velocity normalization.
        self.assertAlmostEqual(spin("1-5[0.25##1]"), 185.1395256002)
        self.assertEqual(spin("1-5[0.25##1]"), spin("1-5[1.5##1]"))
        self.assertEqual(spin("1-5[0.5]"), 2 * spin("1-5[1]"))
        self.assertEqual(spin("1w5[1]"), spin("1-5[1]"))
        self.assertEqual(spin("1-5[0.05]"), 1080)
        self.assertLess(spin("1-3[1]"), spin("1-5[1]"))
        self.assertEqual(spin("1>2[1]"), spin("5<6[1]"))
        self.assertEqual(spin("1p7[1]"), spin("1q3[1]"))

    def test_star_ownership(self):
        def spin(word):
            return parse("(120){4}" + word + ",E").notes[0].star_dps

        self.assertEqual(spin("1-3[1]*-5[0.1]"), spin("1-3[1]"))
        self.assertEqual(spin("1-3[0.25]-5[1.75]"), spin("1-3-5[2]"))
        self.assertAlmostEqual(spin("1-3-5[2]"), (14 + 13 + 1) * 9.25697628001 / 2)
        self.assertIsNone(spin("1@-5[1]"))
        self.assertIsNone(spin("1/1?-5[1]"))
        self.assertEqual(spin("1$"), 0)
        self.assertEqual(spin("1$$"), 440)

    def test_manual_hold(self):
        s = self.s
        r = s.handle({"op": "restart", "mode": "manual", "t": 2.8})
        self.assertTrue(all(e[1] == 7 for e in r["events"]))
        r = s.handle({"op": "tick", "t": 2.8, "held": ["K4"]})
        self.assertEqual(r["heads"], [[6, 0, 2.8]])
        s.advance(2830, [])
        r = s.advance(3800)
        self.assertEqual(r["events"][0][1], 6)
        self.assertEqual(r["events"][0][2:4], [2.8, 3.8])

    def test_manual_seek(self):
        s = self.s
        s.reset("manual")
        s.advance(800, ["K1"])
        s.advance(830, [])
        s.advance(1300, ["K8"])
        self.assertEqual(s.env.combo, 2)
        back = s.handle({"op": "seek", "t": 1.0})
        self.assertEqual(back["combo"], 1)
        self.assertFalse(s.env.down)
        self.assertEqual(s.env.log, [(800, ["K1"]), (830, [])])
        s.advance(1300, ["K8"])
        forward = s.handle({"op": "seek", "t": 1.5})
        self.assertEqual(forward["combo"], 2)
        self.assertFalse(s.env.down)

    def test_replay(self):
        s = self.s
        s.replay = load(s.env, ROOT / "replays/sample.json")
        demo = s.handle({"op": "restart", "mode": "auto", "t": s.data["duration"]})
        replay = s.handle({"op": "restart", "mode": "replay", "t": s.data["duration"]})
        self.assertEqual(demo["events"], replay["events"])
        self.assertEqual(replay["combo"], 67)

    def test_geometry(self):
        data = self.s.data
        self.assertEqual(data["approx"], [])
        self.assertEqual(len(data["paths"]["1w5"]), 3)
        for paths in data["paths"].values():
            for path in paths:
                self.assertGreater(len(path), 9)
        self.assertTrue(any(n["kind"] == "star" for n in data["notes"]))
        self.assertEqual(data["ceiling"], 101)
        self.assertEqual(payload(Env(parse("1,1")))["ceiling"], 100)

    def test_slide_sections(self):
        data = payload(Env(parse("(120){4}1-5[8],1w5[8],1pp5[8],E")))
        sections = data["railSections"]
        straight = sections["1-5"]
        self.assertEqual([count for _, count in straight], [3, 7, 12, 15, 19])
        self.assertEqual([t for t, _ in straight[:3]], [0.2, 0.38, 0.66])
        self.assertEqual([count for _, count in sections["1w5"]], [2, 5, 8, 11])
        # The middle Wi-Fi lane reaches B1 at .192, the outside lanes at .31.
        self.assertAlmostEqual(sections["1w5"][0][0], 0.31)
        for steps in sections.values():
            self.assertEqual(steps[-1][0], 1)
            for (t, a), (u, b) in zip(steps, steps[1:]):
                self.assertLess(t, u)
                self.assertLess(a, b)

    def test_canvas_pixels(self):
        from importlib.util import find_spec

        from orbit.canvas_pixels import CanvasPixels

        if not find_spec("playwright"):
            self.skipTest("Needs Playwright")
        env = self.s.env
        with CanvasPixels(160) as camera:
            env.advance(800)
            before = camera.capture(env)
            self.assertEqual(len(before), 160 * 160 * 3)
            env.advance(800, ["K1"])
            env.advance(840)
            after = camera.capture(env)
            self.assertNotEqual(before, after)
            self.assertEqual(env.combo, 1)
            self.assertEqual(env.time, 840)
            env.reset()
            env.advance(800)
            self.assertEqual(camera.capture(env), before)

    def test_legacy_speed_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prefs.json"
            path.write_text('{"flow":6,"touch":0,"volume":72}', encoding="utf8")
            with LocalPlayer(self.s, path) as server:
                self.assertEqual(server.read_settings(), {"flow": 8, "touch": 7.5, "volume": 72})
                path.write_text('{"flow":6,"touch":0,"settingsVersion":2}', encoding="utf8")
                self.assertEqual(server.read_settings(), {"flow": 6, "touch": 0})

    def test_centre_setting(self):
        values = {
            "flow": 8,
            "touch": 7.5,
            "size": 1,
            "brightness": 15,
            "volume": 80,
            "center": "down",
            "labels": False,
            "zones": False,
            "rotate": True,
            "keys": False,
            "sfx": True,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prefs.json"
            with LocalPlayer(self.s, path) as server:
                self.assertEqual(server.save_settings(values), {})
                self.assertEqual(server.read_settings()["center"], "down")
                self.assertTrue(server.read_settings()["countIn"])
                self.assertEqual(server.read_settings()["speed"], 1)
                server.save_settings({**values, "speed": 1.25})
                with self.assertRaises(ValueError):
                    server.save_settings({**values, "speed": 3})
                server.save_settings({**values, "countIn": False})
                server.save_settings(values)
                self.assertFalse(server.read_settings()["countIn"])
                self.assertEqual(server.read_settings()["speed"], 1.25)
                self.assertEqual(json.loads(path.read_text(encoding="utf8"))["settingsVersion"], 3)
                with self.assertRaises(ValueError):
                    server.save_settings({**values, "center": "sideways"})
                with self.assertRaises(ValueError):
                    server.save_settings({k: v for k, v in values.items() if k != "center"})
                self.assertEqual(json.loads(path.read_text(encoding="utf8"))["center"], "down")

    def test_settings_merge_keeps_unrelated_mixer_changes(self):
        from copy import deepcopy
        from canvas_player import CHANNELS

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prefs.json"
            with LocalPlayer(self.s, path) as server:
                server.save_settings(
                    dict(
                        flow=8,
                        touch=7.5,
                        size=1,
                        brightness=15,
                        volume=80,
                        center="combo",
                        labels=False,
                        zones=False,
                        rotate=True,
                        keys=False,
                        sfx=True,
                        channels={k: {"enabled": True, "volume": 100} for k in CHANNELS},
                    )
                )
                old = server.read_settings()
                first = deepcopy(old)
                first["channels"]["firework"]["volume"] = 58
                server.save_settings(first, previous=old)
                second = deepcopy(old)
                second["brightness"] = 30
                second["channels"]["firework"]["enabled"] = False
                server.save_settings(second, previous=old)
                saved = server.read_settings()
                self.assertEqual(saved["channels"]["firework"], {"volume": 58, "enabled": False})
                self.assertEqual(saved["brightness"], 30)

    def test_home_and_mixer_reload(self):
        from unittest.mock import patch

        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Needs Playwright and Edge")

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            root = Path(tmp)
            folder = root / "charts" / "Test song"
            folder.mkdir(parents=True)
            (folder / "maidata.txt").write_text(
                "&title=Test song\n&lv_5=14\n&inote_5=(120)1,E", encoding="utf8"
            )
            prefs = root / "prefs.json"
            with patch("orbit.player.ROOT", root):
                session = Session()
            with (
                LocalPlayer(session, prefs, landing=True) as server,
                patch("canvas_player.ROOT", root),
            ):
                browser = pw.chromium.launch(channel="msedge", headless=True)
                try:
                    page = browser.new_page()
                    page.set_default_timeout(8000)
                    page.goto(server.url)
                    page.wait_for_selector("#landing")
                    self.assertFalse(page.is_visible("#bar"))
                    self.assertFalse(page.evaluate("playing"))
                    page.click("#startSettings")
                    page.click("#noteMix summary")
                    page.fill("#gain-firework", "64")
                    page.click("#done")
                    page.locator("#prefs").wait_for(state="hidden")
                    self.assertEqual(server.read_settings()["channels"]["firework"]["volume"], 64)
                    page.reload()
                    page.wait_for_selector("#landing")
                    self.assertEqual(page.input_value("#gain-firework"), "64")
                    page.click("#startSettings")
                    page.click("#noteMix summary")
                    with page.expect_navigation():
                        page.evaluate("""()=>{
                            const slider=$('gain-firework');
                            slider.value=37;
                            slider.dispatchEvent(new Event('input'));
                            location.reload();
                        }""")
                    page.wait_for_selector("#landing")
                    self.assertEqual(page.input_value("#gain-firework"), "37")
                    page.click("#startLibrary")
                    page.wait_for_selector("#picker .songMain")
                    self.assertEqual(page.inner_text("#libraryStatus"), "")
                    page.fill("#songQuery", "no matches")
                    page.keyboard.press("Enter")
                    self.assertTrue(page.is_visible("#songQuery:focus"))
                    page.fill("#songQuery", "Test")
                    page.keyboard.down("Enter")
                    page.keyboard.down("Enter")
                    page.keyboard.up("Enter")
                    self.assertTrue(page.is_visible("#songList .songMain:focus"))
                    self.assertFalse(page.is_visible("#bar"))
                    page.keyboard.press("ArrowUp")
                    self.assertTrue(page.is_visible("#songQuery:focus"))
                    page.keyboard.press("ArrowDown")
                    self.assertTrue(page.is_visible("#songList .songMain:focus"))
                    page.keyboard.press("Escape")
                    page.locator("#picker").wait_for(state="hidden")
                    page.locator(".quickSong").first.click()
                    page.wait_for_selector("#bar")
                    self.assertEqual(page.inner_text("#title"), "Test song")
                    page.click("#toStart")
                    page.wait_for_selector(".recentTag")
                    self.assertEqual(server.recent_songs()[0], {"folder": "Test song", "level": "5"})
                finally:
                    browser.close()

    def check_dense_effects(self, page):
        # Each attack keeps one firework, both BREAK layers and one EX judgement.
        levels = page.evaluate("""async () => {
            const ctx = new OfflineAudioContext(1, 8000, 16000);
            const mixer = new OrbitHits.Mixer(ctx);
            await mixer.ready;
            const clip = ctx.createBuffer(1, 8000, 16000);
            clip.getChannelData(0).fill(.1);
            const layers = ['touch_hanabi','break_judge_classic','break_cheer_classic','judge_ex_classic'];
            for (const name of layers) mixer.bank[name] = clip;
            const notes = [.1, .13, .16].flatMap((t,i) => [
                {kind:'touch', t, end:t, firework:true}, {kind:'tap', t, end:t, br:true},
                {kind:['tap','star','hold'][i], t, end:i===2 ? .4 : t, ex:true}
            ]);
            mixer.start(OrbitHits.score(notes).filter(e => layers.includes(e.name)), 0, 0, true);
            const data = (await ctx.startRendering()).getChannelData(0);
            return [1800, 2300, 2800, 7000].map(i => data[i]);
        }""")
        self.assertAlmostEqual(levels[0], 0.1 * (0.7 + 0.48 + 0.53 + 0.4) * 0.85**1.3, places=5)
        self.assertEqual(levels, [levels[0]] * 4)
        bursts = page.evaluate("""async () => {
            const canvas = document.createElement('canvas');
            const note = {kind:'touch', t:1, end:1, hs:1, xy:[80,0], firework:true};
            const hold = {...note, kind:'touchhold', t:0, end:1.03, xy:[0,0]};
            const score = View.prepare({notes:[hold,note], start:0, duration:2});
            const options = {effects:'vector', viewport:{width:320,height:320}};
            await VisualEffects.ready;
            if (VisualEffects.loaded) {
                // Check sprite size and opacity on the very first frame of a 30 ms gap.
                const ctx = canvas.getContext('2d');
                const draw = ctx.drawImage;
                const sprites = [];
                ctx.drawImage = function(img,...args) {
                    if (img.src?.endsWith('/firework.png')) sprites.push([args[2],this.globalAlpha]);
                    draw.call(this,img,...args);
                };
                for (const t of [1,1.02,1.03])
                    View.render(canvas,score,t,8,1,7.5,{...options,effects:'visual'});
                if (sprites.length!==3 || sprites.some(([w,a])=>w<120 || a<.15)
                    || sprites[1][0]<=sprites[0][0]) throw Error('Invisible or frozen firework');
            }
            const impact = ClassicTouch.impact;
            function frame(t, hands) {
                const hits = [];
                ClassicTouch.impact = (c,n) => hits.push(n.firework ? n.kind : 'hit');
                View.render(canvas,score,t,8,1,7.5,{...options,hands});
                return hits;
            }
            try {
                const hands = {grades:[0,0], judged:[0,1.06], scoreTimes:[1.03,1.06],
                               tracks:[], times:[], combos:[]};
                const late = frame(1.08,hands);
                hands.grades[1] = 7;
                return [frame(1.08), frame(1.01), late, frame(1.08,hands)];
            } finally { ClassicTouch.impact = impact; }
        }""")
        self.assertEqual(bursts, [["touchhold", "hit"], ["touch"], ["hit", "touch"], ["touchhold"]])

    def check_slide_sections(self, page):
        score = payload(Env(parse("(120){4}1-5[8],E")))
        result = page.evaluate(
            """data => {
                const score=View.prepare(data), note=score.notes.find(n=>n.kind==="slide");
                const canvas=document.createElement("canvas");
                canvas.getContext("2d",{willReadFrequently:true});
                const opts={viewport:{width:400,height:400},center:'off',skin:'vector'};
                let arrows=0;
                // Count only the chevrons actually drawn by the vector renderer.
                for(const m of score.railMarkers['1-5']){
                    const point=m.point;
                    Object.defineProperty(m,'point',{get(){arrows++;return point;}});
                }
                function frame(p){
                    arrows=0;
                    View.render(canvas,score,note.shoot+8*p,8,1,7.5,opts);
                    return canvas.toDataURL();
                }
                // The first section covers 0–20%. The head keeps moving until
                // the end even after the last arrows clear at 91.85305%.
                const moving=frame(.02)!==frame(.09) && frame(.93)!==frame(.99);
                const counts=[.0999,.10,.20,.2899,.2901,.5199,.5201,.7485,.7486,
                              .9185,.9186,1,.05].map(p=>{
                    frame(p);
                    return arrows;
                });
                return {moving,counts};
            }""",
            json.loads(json.dumps(score)),
        )
        self.assertTrue(result["moving"])
        self.assertEqual(result["counts"], [19, 16, 16, 16, 12, 12, 7, 7, 4, 4, 0, 0, 19])

    def check_slide_finish(self, page):
        score = payload(Env(parse("(120){4}1-5[8],E")))
        for style in ("visual", "vector"):
            with self.subTest(style=style):
                result = page.evaluate(
                    """async ([data, style]) => {
                        await VisualEffects.ready;
                        const score = View.prepare(data);
                        const slide = score.notes.find(n => n.kind === "slide");
                        const star = score.notes.find(n => n.kind === "star");
                        const canvas = document.createElement("canvas");
                        canvas.getContext("2d", {willReadFrequently: true});
                        const at = score.notes.map(n => n === slide ? slide.end : n.t);
                        const hands = {
                            grades: score.notes.map(() => 0), judged: at, scoreTimes: at,
                            directions: score.notes.map(() => 0), tracks: [], times: [], combos: [],
                            progress: score.notes.map(n =>
                                n.kind === "slide" ? score.paths[n.shapes[0]].map(() => []) : null)
                        };
                        const kinds = [];
                        const impact = VisualEffects.impact;
                        VisualEffects.impact = function(c, n, ...rest) {
                            kinds.push(n.kind);
                            return impact.call(this, c, n, ...rest);
                        };
                        const options = {center: "off", effects: style, viewport: {width: 400, height: 400}};
                        try {
                            View.render(canvas, score, slide.end + .05, 8, 1, 7.5, {...options, hands});
                            const end = kinds.length;
                            View.render(canvas, score, star.t + .05, 8, 1, 7.5, {...options, hands});
                            return [kinds.slice(0, end), kinds.slice(end)];
                        } finally { VisualEffects.impact = impact; }
                    }""",
                    [json.loads(json.dumps(score)), style],
                )
                self.assertEqual(result, [[], ["star"]])

    def check_touch_layer(self, page):
        # Compare an overlap against the same scene with the touch drawn last.
        for skin in ("classic", "vector"):
            with self.subTest(skin=skin):
                result = page.evaluate(
                    """async skin=>{
                        await NoteSkin.ready;
                        const canvas=document.createElement("canvas"),ctx=canvas.getContext("2d",{willReadFrequently:true});
                        const options={center:"off",skin,viewport:{width:562,height:558}};
                        const hold={kind:"hold",key:1,t:1,end:3,hs:1};
                        const slide={kind:"slide",key:1,t:.5,shoot:1,end:2,hs:1,shapes:["1-5"],lengths:[1]};
                        const paths={"1-5":[[[92,-222],[-92,222]]]};
                        const t=1.12;
                        function check(kind){
                            const touch={kind,key:1,t:1.2,end:kind==="touch"?1.2:2,xy:[76,-183],hs:1};
                            const scene=notes=>View.render(canvas,View.prepare({notes,paths,start:0,duration:4}),t,8,1,7.5,options);
                            scene([slide,hold]);
                            const lead=ClassicMotion.touchLead(7.5);
                            if(skin==="classic"&&NoteSkin.loaded)NoteSkin.note(ctx,touch,t,lead,8,1);
                            else ClassicTouch.draw(ctx,touch,t,lead,1);
                            const reference=canvas.toDataURL();
                            scene([slide,hold,touch]);
                            return canvas.toDataURL()===reference;
                        }
                        return [check("touch"),check("touchhold")];
                    }""",
                    skin,
                )
                self.assertEqual(result, [True, True])

    def check_touch_feedback(self, page):
        for style in ("visual", "vector"):
            with self.subTest(style=style):
                result = page.evaluate(
                    """style => {
                    const notes=Array.from({length:16},(_,i)=>({
                        kind:'touch',pad:'C',key:0,xy:[0,0],hs:1,t:i+1,end:i+1
                    }));
                    const score=View.prepare({notes,start:0,duration:18});
                    const canvas=document.createElement('canvas');
                    const ctx=canvas.getContext('2d',{willReadFrequently:true});
                    function frame(t){
                        View.render(canvas,score,t,8,1,7.5,{effects:style,center:'off',
                            viewport:{width:320,height:320}});
                        return canvas.toDataURL();
                    }
                    const center=()=>ctx.getImageData(160,160,1,1).data[3];
                    const early=frame(1.02), lit=center()>0;
                    frame(1.13);
                    const faded=center()===0;
                    const turns=notes.map(n=>n.touchTurn);
                    const a=turns.indexOf(0),b=turns.indexOf(Math.PI/8);
                    const distinct=a>=0 && b>=0 && frame(a+1.1875)!==frame(b+1.1875);
                    View.prepare(score);
                    return {lit,faded,distinct,stable:frame(1.02)===early,
                        repeat:notes.every((n,i)=>n.touchTurn===turns[i])};
                }""",
                    style,
                )
                self.assertTrue(all(result.values()), result)

    def check_ex_glow(self, page):
        # EX halos used to be white sprites; they must carry the note colour.
        # Only EX faces lose the baked black shadow; plain notes keep it.
        result = page.evaluate(
            """async () => {
                await NoteSkin.ready;
                const kinds = {
                    tap: {kind:"tap", key:1, t:1, hs:1, ex:true},
                    each: {kind:"tap", key:1, t:1, hs:1, ex:true, each:true},
                    br: {kind:"tap", key:1, t:1, hs:1, ex:true, br:true},
                    plain: {kind:"tap", key:1, t:1, hs:1},
                };
                const out = {};
                for (const [label, n] of Object.entries(kinds)) {
                    const canvas = document.createElement("canvas");
                    canvas.width = canvas.height = 140;
                    const ctx = canvas.getContext("2d", {willReadFrequently: true});
                    ctx.translate(70, 70);
                    NoteSkin.note(ctx, n, 0, 50, 8, 1, false, {r:0, scale:1});
                    const data = ctx.getImageData(0, 0, 140, 140).data;
                    let r = 0, g = 0, b = 0, count = 0, dark = 0;
                    for (let y = 0; y < 140; y++) for (let x = 0; x < 140; x++) {
                        const d = Math.hypot(x - 70, y - 70);
                        const i = (y * 140 + x) * 4;
                        if (data[i + 3] < 30) continue;
                        if (d >= 18 && d < 32 && Math.max(data[i], data[i+1], data[i+2]) < 80) dark++;
                        if (d < 29 || d >= 30.5) continue;
                        r += data[i]; g += data[i + 1]; b += data[i + 2]; count++;
                    }
                    out[label] = {color: count ? [r / count, g / count, b / count] : null, dark};
                }
                return out;
            }"""
        )
        for label in ("tap", "each", "br"):
            self.assertIsNotNone(result[label]["color"], label)
            self.assertEqual(result[label]["dark"], 0, label)
        self.assertGreater(result["plain"]["dark"], 20)
        tap, each, br = (result[k]["color"] for k in ("tap", "each", "br"))
        self.assertGreater(tap[0], tap[1] + 40, tap)
        self.assertGreater(each[1], each[2] + 40, each)
        self.assertGreater(br[0], br[2] + 40, br)

    def check_hold_feedback(self, page):
        # Compare rendered frames at the same impact age, including manual releases.
        for style in ("visual", "vector"):
            with self.subTest(style=style):
                result = page.evaluate(
                    """style => {
                    const canvas = document.createElement('canvas');
                    canvas.getContext('2d',{willReadFrequently:true});
                    function frame(kind,br,t,down,grade=0,finish=2) {
                        const note={kind,br,hs:1,key:4,pad:'A4',t:kind==='hold'?1:2,end:2};
                        const score=View.prepare({notes:[note],start:0,duration:3});
                        const hands=down && {down,grades:[grade],judged:[1],scoreTimes:[finish],
                                             times:[],combos:[],tracks:[]};
                        View.render(canvas,score,t,8,1,7.5,{center:'off',hands,effects:style,
                            skin:style==='vector'?'vector':'classic',viewport:{width:400,height:400}});
                        return canvas.toDataURL();
                    }
                    const held=frame('hold',false,1.2);
                    const tap=frame('tap',false,2.1), star=frame('tap',true,2.1);
                    const empty=frame('hold',false,2.5);
                    return {
                        pressed:held===frame('hold',false,1.2,['K4'])
                            && held===frame('hold',false,1.2,['A4']),
                        lifted:held!==frame('hold',false,1.2,[]),
                        distinct:tap!==star && tap!==empty && star!==empty,
                        regular:tap===frame('star',false,2.1) && tap===frame('hold',false,2.1),
                        special:star===frame('star',true,2.1) && star===frame('hold',true,2.1,[]),
                        miss:empty===frame('hold',true,2.1,[],7),
                        pending:empty===frame('hold',false,2.1,[],0,Infinity)
                    };
                }""",
                    style,
                )
                self.assertTrue(all(result.values()), result)

    def test_edge(self):
        """Exercise the bundled chart without requiring a personal media library."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Needs Playwright and Edge")
        with (
            tempfile.TemporaryDirectory() as tmp,
            LocalPlayer(self.s, Path(tmp) / "prefs.json") as server,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                page = browser.new_page()
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(server.url)
                ready = page.locator("#stageState").filter(has_text="待播放")
                ready.wait_for(state="attached", timeout=10000)
                self.assertTrue(page.evaluate("time === chart.start && time < chart.beats[0]"))
                self.check_slide_sections(page)
                self.check_slide_finish(page)
                self.check_dense_effects(page)
                self.check_hold_feedback(page)
                self.check_ex_glow(page)
                self.check_touch_layer(page)
                self.check_touch_feedback(page)
                ev = page.evaluate
                self.assertEqual(ev("$('artist').textContent"), "Orbit Lab")
                self.assertEqual(
                    ev("['1','12','13','13.0','14','14.5','14+','15','15.0','?'].map(levelText)"),
                    ["1.0", "12.0", "13.0", "13.0", "14.0", "14.5", "14+", "15.0", "15.0", "?"],
                )
                self.assertIn("6.0", ev("$('wingLevel').textContent"))
                for speed in (0.5, 1.25, 2.0):
                    page.locator("#speed").fill(str(speed))
                    self.assertEqual(ev("playRate"), speed)
                    self.assertAlmostEqual(
                        ev("(chart.notes[0].t-View.firstAppearance(chart,8,7.5))/playRate"),
                        ev("ClassicMotion.outerLead(8)"),
                    )
                    self.assertAlmostEqual(
                        ev("ClassicMotion.touchLead(7.5,chart.notes[0].hs)/playRate"),
                        ev("ClassicMotion.touchLead(7.5)"),
                    )
                page.click("#normalSpeed")
                self.assertEqual(ev("playRate"), 1)
                page.click("#settings")
                self.assertEqual(
                    ev("[!!$('showRate'),!$('skin'),!$('effects'),!$('soundPack')]"),
                    [True, True, True, True],
                )
                page.uncheck("#showRate")
                self.assertTrue(ev("$('achievementValue').hidden && $('achievementLabel').hidden"))
                page.check("#showRate")
                self.assertFalse(page.is_visible("#noteVolume"))
                page.click("#noteMix summary")
                self.assertTrue(page.is_visible("#noteVolume"))
                page.uncheck("#countIn")
                page.click("#done")
                self.assertEqual(page.evaluate("chart.beats.length"), 0)
                page.click("#play")
                page.locator("#stageState").filter(has_text="播放中").wait_for(state="attached")
                page.click("#stop")
                ready.wait_for(state="attached")
                self.assertTrue(page.evaluate("time === chart.start && combo === 0"))
                ev("restart('auto', 8, false)")
                paused = page.locator("#stageState").filter(has_text="已暂停")
                for button, target in [("#backHalf", 7.5), ("#aheadHalf", 8)]:
                    page.click(button)
                    paused.wait_for(state="attached")
                    self.assertEqual(ev("time"), target)
                for key, target in [("ArrowRight", 13), ("ArrowLeft", 8)]:
                    page.keyboard.press(key)
                    paused.wait_for(state="attached")
                    self.assertEqual(ev("time"), target)
                page.keyboard.press("Space")
                page.locator("#stageState").filter(has_text="播放中").wait_for(state="attached")
                page.keyboard.press("Space")
                paused.wait_for(state="attached")
                page.locator("#speed").fill("0.75")
                page.locator("#speed").blur()
                for key, direction in [("ArrowRight", 1), ("ArrowLeft", -1)]:
                    start = ev("time")
                    page.keyboard.down(key)
                    page.locator("#scanHint").wait_for(state="visible")
                    self.assertEqual(ev("playRate"), direction * 3)
                    page.wait_for_timeout(230)
                    page.keyboard.up(key)
                    paused.wait_for(state="attached")
                    self.assertGreater((ev("time") - start) * direction, 0)
                    self.assertEqual(ev("playRate"), 0.75)
                page.evaluate("restart('auto', chart.duration, false)")
                self.assertEqual(page.evaluate("combo"), len(self.s.env.notes))
                self.assertEqual(errors, [])
            finally:
                browser.close()
