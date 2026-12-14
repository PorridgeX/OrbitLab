"""Verify the bundled pinned OrbitChart sources, restoring any missing or damaged file.

The 12 modules in research/oc ship with the repo, so a fresh clone runs offline.
Run this script only to re-check them or to repair a file that went missing.
"""

import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

BASE = "https://raw.githubusercontent.com/yukari-zhou/OrbitChart/be39fdcce3e72888ae7a94fcf34ece2ca09b30b2/outputs/OrbitChart"
ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "research" / "oc"


def restore():
    for name, digest in json.loads((ROOT / "player/modules.json").read_text()).items():
        path = TARGET / name
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise RuntimeError(f"Local file differs, refusing to overwrite {path}")
            continue
        folder = "ui" if name.endswith((".js", ".css")) else "engine"
        with urlopen(f"{BASE}/{folder}/{name}", timeout=40) as response:
            body = response.read()
        if hashlib.sha256(body).hexdigest() != digest:
            raise RuntimeError(f"SHA-256 mismatch for {name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            output.write(body)
        print(f"Restored {name}")
    print("OrbitChart OK")


if __name__ == "__main__":
    restore()
