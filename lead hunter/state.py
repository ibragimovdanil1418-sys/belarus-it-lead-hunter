from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_STATE = {
    "schema_version": 2,
    "osm_md5": "",
    "osm_offset": 0,
    "seen_fingerprints": [],
    "last_scan_date": "",
    "last_run_successful": False,
    "stats": {},
}


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return dict(DEFAULT_STATE)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("корень состояния должен быть JSON-объектом")
        # Migration from the previous scanner's state format. Old cursor belongs
        # to an obsolete API and is deliberately not reused as an OSM offset.
        state = dict(DEFAULT_STATE)
        state.update(data)
        state["schema_version"] = 2
        if not isinstance(state.get("seen_fingerprints"), list):
            raise ValueError("seen_fingerprints должен быть списком")
        state["osm_offset"] = max(0, int(state.get("osm_offset", 0)))
        return state
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise RuntimeError(f"Не удалось прочитать состояние {path}: {exc}") from exc


def save_state(path: Path, state: dict[str, Any]) -> None:
    state["seen_fingerprints"] = list(dict.fromkeys(state.get("seen_fingerprints", [])))[-50000:]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
