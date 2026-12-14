"""Batch evaluation / replay, no GUI dependencies."""

import argparse
import json
import time
from pathlib import Path

from orbit.chart import read
from orbit.engine import Env
from orbit.replay import Stream, demo, load, save

DEFAULT = Path(__file__).parent / "charts" / "Pulse.txt"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("chart", nargs="?", default=DEFAULT)
    p.add_argument("--level", type=int)
    p.add_argument("--strict", action="store_true", help="disable slide skipping")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--replay")
    source.add_argument("--empty", action="store_true")
    source.add_argument("--actions", help='JSON list of [ms, ["K1","B2",...]]')
    p.add_argument("--out")
    a = p.parse_args()
    env = Env(read(a.chart, a.level), skip=not a.strict)
    if a.replay:
        events = load(env, a.replay)
    elif a.actions:
        events = json.loads(Path(a.actions).read_text(encoding="utf-8-sig"))
    else:
        events = [] if a.empty else demo(env.chart)
    start = time.perf_counter()
    Stream(events).play(env, env.stop)
    print(
        json.dumps(
            {
                "title": env.chart.title,
                "level": env.chart.difficulty,
                "achievement": round(env.achievement, 5),
                "best": env.best,
                "counts": env.counts,
                "notes": len(env.notes),
                "done": env.done,
                "sim_ms": round(1000 * (time.perf_counter() - start), 3),
            },
            ensure_ascii=False,
        )
    )
    if a.out:
        save(env, a.out)


if __name__ == "__main__":
    main()
