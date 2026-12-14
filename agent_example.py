"""120 Hz closed loop. Replace policy(obs) with a model. Python stdlib only."""

import argparse

from orbit.chart import read
from orbit.engine import Env
from orbit.replay import save
from simulate import DEFAULT


def policy(obs):
    down = set()
    for n in obs["notes"]:
        if n["kind"] == "slide":
            for path, times in zip(n["path"], n["marks"]):
                if times[0] <= 0 and times[-1] >= -20:
                    k = sum(t <= 0 for t in times) - 1
                    down.add(path[k].split("|")[0])
        elif n["dt"] <= 0 and (n["head"] is None or n["end"] > 0):
            z = n["zone"]
            down.add("K" + z[1] if n["kind"] in ("tap", "hold") else z)
    return down


def rollout(env, hz=120):
    obs = env.reset()
    total = 0
    while not env.done:
        action = policy(obs)
        obs, reward, _done, _info = env.step(action, 1000 / hz)
        total += reward
    return total


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("chart", nargs="?", default=DEFAULT)
    p.add_argument("--level", type=int)
    p.add_argument("--hz", type=float, default=120)
    p.add_argument("--out")
    args = p.parse_args()
    env = Env(read(args.chart, args.level))
    print(f"{rollout(env, args.hz):.4f}%  {env.counts}")
    if args.out:
        save(env, args.out)
