"""Per-file viewer state in ~/.hex8.json (or $HEX8_STATE).

    {"version": 1, "files": {"/abs/path/GAME.RK": {"mode": "Disasm", "cpu": "8080", ...}}}

Positions are stored as file offsets, so they survive a raw/payload switch.
Data regions and the position are dropped when the file size has changed.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

VERSION = 1
MAX_FILES = 200


def state_path() -> Path:
    return Path(os.environ.get("HEX8_STATE") or Path.home() / ".hex8.json")


def file_key(path: Path) -> str:
    return str(path.expanduser().resolve())


def _load_all() -> dict[str, Any]:
    try:
        data = json.loads(state_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"version": VERSION, "files": {}}
    except (OSError, ValueError) as e:
        print(f"hex8: ignoring {state_path()}: {e}", file=sys.stderr)
        return {"version": VERSION, "files": {}}
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        return {"version": VERSION, "files": {}}
    return data


def load(path: Path, size: int) -> dict[str, Any]:
    """Saved state for a file, without position and regions if its size changed."""
    entry = _load_all()["files"].get(file_key(path))
    if not isinstance(entry, dict):
        return {}
    if entry.get("size") != size:
        entry = {k: v for k, v in entry.items() if k not in ("offset", "regions")}
    return entry


def save(path: Path, size: int, entry: dict[str, Any]) -> None:
    data = _load_all()
    files = data["files"]
    files[file_key(path)] = {**entry, "size": size, "updated": int(time.time())}
    if len(files) > MAX_FILES:
        keep = sorted(files.items(), key=lambda kv: kv[1].get("updated", 0), reverse=True)[:MAX_FILES]
        data["files"] = dict(keep)
    data["version"] = VERSION
    target = state_path()
    tmp = target.with_name(target.name + ".tmp")
    try:
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(target)
    except OSError as e:
        print(f"hex8: cannot save {target}: {e}", file=sys.stderr)
