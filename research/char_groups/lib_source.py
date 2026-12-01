"""书级刻例库（book_knn、near_knn）的来源记录与按册留出（CV3，2026-12-01；CV0 定「按册留出建刻例库」立项）。

刻例库是拿本书已放行格建的。库里要是有 test 册的格，评测就是「库里有答案」的评测。这里给两个建库脚本共用三件事：

- `load_testset(path)`／`is_test(ts, 书id, 册, 页)`：读 open-guji-dataset `splits/testset.yaml`（训练评测隔离清单，Q9 线程管口径），
  口径同 dataset `scripts/testset.py`：条目是整册或「册＋pages」；册号按数值比（"042"＝"42"＝"vol42"）。
- `keep_mask(ids, ts, book)`：格 id（`册:页:列:格`）→ 哪些格可以进库（不在 test 里）。
- `source_block(...)`：写进库文件的 `source` 段（可选键，`groups.near_knn.load`／`groups.book_knn.load` 不读它，老库没有也照用）：

      "source": {"schema": "knn-lib-source/1",
                 "ids": ["册:页:列:格", …],          # 与 bank、labels 一一对应
                 "vols": {"册": 格数, …},
                 "excluded": {"book": 书id, "testset": {"path", "sha256", "version"}, "test": [清单里这本书的 test 条目],
                              "n_dropped": 因 test 扣掉的格数, "human": 是否扣了人裁放行格, "channels": [扣掉的放行通道]},
                 "built": {"script", "at", "argv"}}

  评测（`scripts/eval_near.py`）读它按册、按 id 数 `test_in_lib`；没有这一段的库一律 `guard_only`。
"""
from __future__ import annotations

import datetime
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

SCHEMA = "knn-lib-source/1"


def vol_key(v) -> str:
    """册名 → 比对用的键：末尾的数字按数值（"042"、"42"、"vol42" 都是 "42"）；没有数字的原样。"""
    m = re.search(r"(\d+)$", str(v))
    return str(int(m.group(1))) if m else str(v)


def id_vol_page(cell_id: str) -> tuple[str, int | None]:
    """`册:页:列:格[…]` → (册, 页)；页不是数字 → None。"""
    parts = str(cell_id).split(":")
    try:
        return parts[0], int(parts[1])
    except (IndexError, ValueError):
        return parts[0], None


def load_testset(path: str | Path) -> dict:
    import yaml
    p = Path(path)
    raw = p.read_bytes()
    d = yaml.safe_load(raw.decode("utf-8")) or {}
    d["_file"] = {"path": p.name, "sha256": hashlib.sha256(raw).hexdigest(), "version": d.get("version")}
    return d


def test_entries(ts: dict, book: str) -> list[dict]:
    return list(((ts.get("books") or {}).get(book) or {}).get("test") or [])


def is_test(ts: dict, book: str, vol, page=None) -> bool:
    """这一册（整册条目）或这一页（pages 条目）在不在 test 里。问整册（page=None）时按页的条目不算。"""
    for e in test_entries(ts, book):
        if vol_key(e["vol"]) != vol_key(vol):
            continue
        pages = e.get("pages")
        if pages is None:
            return True
        if page is not None and int(page) in {int(x) for x in pages}:
            return True
    return False


def keep_mask(ids: list[str], ts: dict | None, book: str | None) -> list[bool]:
    """各格可不可以进库：不给清单 → 全可以。"""
    if not ts or not book:
        return [True] * len(ids)
    return [not is_test(ts, book, *id_vol_page(i)) for i in ids]


def source_block(ids: list[str], *, book: str | None, ts: dict | None, n_dropped: int, human: bool,
                 channels: list[str] | None = None, script: str = "") -> dict:
    vols = Counter(id_vol_page(i)[0] for i in ids)
    return {"schema": SCHEMA, "ids": list(ids), "vols": dict(sorted(vols.items())),
            "excluded": {"book": book, "testset": (ts or {}).get("_file"),
                         "test": test_entries(ts, book) if ts and book else [],
                         "n_dropped": int(n_dropped), "human": bool(human), "channels": sorted(channels or [])},
            "built": {"script": script, "at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "argv": sys.argv[1:]}}
