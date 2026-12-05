# -*- coding: utf-8 -*-
"""`rebuild_from_store` 不装悬空范本（真源 exemplars.jsonl 里有行、同 id 的实例没装进来）。

殿本 vol04 有 63 行这样的范本：中心库删了，本机重建库又装进去、导出再推回，行就复活。
"""
from __future__ import annotations

import json

import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from open_guji_cv.clustering.glyph_db import GlyphDB, _safe, export_store, rebuild_from_store  # noqa: E402


def _png(k: int) -> bytes:
    img = np.full((80, 80), 255, np.uint8)
    cv2.rectangle(img, (6 + k % 20, 10), (70, 70 - k % 15), 0, 4)
    cv2.line(img, (10, 10 + k % 30), (70, 40), 0, 3)
    return cv2.imencode(".png", img)[1].tobytes()


def _store(tmp_path):
    g = GlyphDB(tmp_path / "a.db")
    for slot, ch in ((1, "之"), (2, "以")):
        assert g.admit_instance(f"v2:v004:1:1:{slot}", ch, _png(slot), provenance="human",
                                page="1", col=1, idx=slot)
    g.conn.commit()
    export_store(g, tmp_path / "st")
    g.close()
    return tmp_path / "st"


def _exemplar_rows(st):
    return [json.loads(l) for l in (st / "exemplars.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def test_clean_store_unchanged(tmp_path):
    st = _store(tmp_path)
    rows = _exemplar_rows(st)
    assert rows, "样本库要有范本行，否则本测试不成立"
    out = rebuild_from_store(st, tmp_path / "b.db")
    assert "dangling_exemplars" not in out and out["exemplars"] == len(rows)


def test_dangling_exemplar_not_loaded_nor_reexported(tmp_path):
    st = _store(tmp_path)
    rows = _exemplar_rows(st)
    clean = (st / "exemplars.jsonl").read_text(encoding="utf-8")
    ghost = {**rows[0], "instance_id": "v2:v004:79:7:11"}
    with open(st / "exemplars.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(ghost, ensure_ascii=False) + "\n")
    out = rebuild_from_store(st, tmp_path / "b.db")
    assert out["dangling_exemplars"] == 1 and out["exemplars"] == len(rows)
    g = GlyphDB(tmp_path / "b.db")
    assert not g.conn.execute("SELECT 1 FROM exemplars WHERE instance_id=?", (ghost["instance_id"],)).fetchone()
    export_store(g, tmp_path / "st2")
    g.close()
    assert (tmp_path / "st2" / "exemplars.jsonl").read_text(encoding="utf-8") == clean


def test_instance_without_patch_makes_its_exemplar_dangling(tmp_path):
    """实例行还在、字块图没了：实例装不进来，它的范本同样不装。"""
    st = _store(tmp_path)
    rows = _exemplar_rows(st)
    victim = rows[0]["instance_id"]
    (st / "patches" / f"{_safe(victim)}.png").unlink()
    out = rebuild_from_store(st, tmp_path / "b.db")
    assert out["dangling_exemplars"] == sum(r["instance_id"] == victim for r in rows)
    assert out["instances"] == 1
