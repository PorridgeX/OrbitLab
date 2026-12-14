"""Song metadata and media lookup shared by the local players."""

import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path

from .chart import fields, level_keys

AUDIO_TYPES = {
    "flac": "audio/flac",
    "ogg": "audio/ogg",
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "opus": "audio/ogg; codecs=opus",
    "oga": "audio/ogg",
    "m4a": "audio/mp4",
    "aac": "audio/aac",
    "webm": "audio/webm",
}


def music(path, extensions=AUDIO_TYPES):
    """Prefer named tracks. Accept a lone audio file in a song's own folder."""
    files = {
        p.name.casefold(): p
        for p in path.parent.iterdir()
        if p.suffix[1:].lower() in extensions and p.is_file()
    }
    for stem in ("track", path.stem, path.parent.name):
        for ext in extensions:
            match = files.get(f"{stem}.{ext}".casefold())
            if match:
                return match
    if path.name.lower() == "maidata.txt" and len(files) == 1:
        return next(iter(files.values()))
    return None


def artwork(path):
    names = [f"{stem}.{ext}" for stem in ("bg", path.stem) for ext in ("png", "jpg", "jpeg", "webp")]
    names.extend(["cover.jpg", "jacket.png", "cover.png", "jacket.jpg"])
    return next((path.with_name(n) for n in names if path.with_name(n).is_file()), None)


def song_name(path):
    return path.parent.name if path.name.lower() == "maidata.txt" else path.stem


@lru_cache(2048)
def metadata(path: Path, modified, size):
    # File timestamp and size invalidate stale metadata after edits.
    meta = fields(path.read_text(encoding="utf-8-sig"))
    keys = level_keys(meta)
    return {
        "title": meta.get("title") or song_name(path),
        "artist": meta.get("artist", ""),
        "version": meta.get("version", ""),
        "ratings": {k: meta.get("lv_" + k) or "?" for k in keys},
        "designers": {k: meta.get("des_" + k) or meta.get("des", "") for k in keys},
    }


def extra_path(path):
    if path.name.lower() == "maidata.txt":
        extra = path.parent / "extra-charts" / "maidata.txt"
        if extra.is_file():
            return extra
    return None


def song_info(path):
    stat = path.stat()
    info = metadata(path, stat.st_mtime_ns, stat.st_size)
    extra = extra_path(path)
    if extra:
        old = extra.stat()
        additional = metadata(extra, old.st_mtime_ns, old.st_size)
        # Keep the imported version authoritative for every shared difficulty.
        info = {**info, **{key: additional[key] | info[key] for key in ("ratings", "designers")}}
    return info, stat.st_ctime_ns // 1000000


@lru_cache(4096)
def catalog_media(path, directory_mtime):
    # Adding or renaming a track or cover changes the directory timestamp.
    return music(path), artwork(path)


def catalog(paths):
    entries, covers = [], {}
    for i, path in enumerate(paths):
        try:
            info, added = song_info(path)
            audio, cover = catalog_media(path, path.parent.stat().st_mtime_ns)
            if cover:
                covers[str(i)] = cover
            entries.append(
                dict(
                    info,
                    id=i,
                    folder=song_name(path),
                    cover=bool(cover),
                    format=audio.suffix[1:].upper() if audio else "",
                    added=added,
                )
            )
        except (UnicodeError, OSError):
            entries.append(
                {
                    "id": i,
                    "title": song_name(path),
                    "folder": song_name(path),
                    "artist": "",
                    "version": "",
                    "ratings": {},
                    "designers": {},
                    "format": "",
                    "added": 0,
                }
            )
    return entries, covers


# Version the metadata and media lookup together. Store only relative folder
# and jacket names so a library can be moved without saving local paths.
INDEX_VERSION = 1


def read_index(root):
    try:
        data = json.loads((root / "library-index.json").read_text(encoding="utf8"))
        if data["version"] != INDEX_VERSION or not isinstance(data["songs"], list):
            return None
        entries = data["songs"]
        paths, covers = [], {}
        for i, entry in enumerate(entries):
            name = entry["folder"]
            if not name or name in (".", "..") or Path(name).name != name or ":" in name:
                return None
            if entry["id"] != i or not all(
                isinstance(entry[k], str) for k in ("folder", "title", "artist", "version", "format")
            ):
                return None
            if not isinstance(entry["added"], int):
                return None
            for key in ("ratings", "designers"):
                if not isinstance(entry[key], dict) or not all(
                    isinstance(v, str) for v in entry[key].values()
                ):
                    return None
            path = root / "charts" / name / "maidata.txt"
            jacket = entry.pop("jacket", None)
            if entry["cover"]:
                if (
                    not jacket
                    or Path(jacket).name != jacket
                    or ":" in jacket
                    or Path(jacket).suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp")
                ):
                    return None
                covers[str(i)] = path.with_name(jacket)
            paths.append(path)
        return paths, entries, covers
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def write_index(root, entries, covers):
    rows = [
        dict(entry, jacket=covers[str(i)].name if entry["cover"] else None)
        for i, entry in enumerate(entries)
    ]
    content = json.dumps(
        {"version": INDEX_VERSION, "songs": rows}, ensure_ascii=False, separators=(",", ":")
    )
    with tempfile.NamedTemporaryFile("w", encoding="utf8", dir=root, delete=False) as out:
        out.write(content)
    try:
        os.replace(out.name, root / "library-index.json")
    finally:
        Path(out.name).unlink(missing_ok=True)
