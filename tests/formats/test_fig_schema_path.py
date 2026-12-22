"""guji-fig v0.1 schema 的 file 路径：册号两位起（殿本两位册号，2026-12-22 放宽）。"""
import json
import re
from pathlib import Path

SCHEMA = Path(__file__).resolve().parents[2] / "formats" / "guji_fig_v0.1.schema.json"


def _file_pattern() -> re.Pattern:
    s = json.loads(SCHEMA.read_text(encoding="utf-8"))
    found = []

    def walk(o):
        if isinstance(o, dict):
            f = o.get("file")
            if isinstance(f, dict) and "pattern" in f:
                found.append(f["pattern"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(s)
    main = [p for p in found if p.startswith("^fig/")]
    assert len(main) == 1
    return re.compile(main[0])


def test_two_digit_volume_ok():
    pat = _file_pattern()
    assert pat.match("fig/01/p0003-a.png")
    assert pat.match("fig/001/p0003-a.webp")


def test_bad_paths_still_rejected():
    pat = _file_pattern()
    assert not pat.match("fig/1/p0003-a.png")
    assert not pat.match("fig/01/P3.png")
    assert not pat.match("img/01/p3.png")
