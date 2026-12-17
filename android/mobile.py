"""Run the same chart parser, judge and auto-player as the desktop build."""
import json
from pathlib import Path

from orbit.library import metadata
from orbit.player import Session

session = Session()
current = Path("/app/selected/maidata.txt")
extra = current.parent / "extra-charts/maidata.txt"
extra.parent.mkdir(parents=True, exist_ok=True)


def dispatch(raw):
    request = json.loads(raw)
    if request["op"] == "init":
        session.reset("auto")
        result = session.info()
    elif request["op"] == "song":
        if "source" in request:
            # Never turn a provider's filenames or IDs into local paths.
            metadata.cache_clear()
            current.write_text(request["source"], encoding="utf-8")
            if request.get("extra"):
                extra.write_text(request["extra"], encoding="utf-8")
            else:
                extra.unlink(missing_ok=True)
            session.choose(current, request.get("level"))
        else:
            session.choose(session.library[0], request.get("level"))
        result = session.info()
    elif request["op"] in ("tick", "restart", "seek"):
        result = session.handle(request)
    else:
        raise ValueError("不支持此操作")
    return json.dumps(result, ensure_ascii=False, allow_nan=False)
