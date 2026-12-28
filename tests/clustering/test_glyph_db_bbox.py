"""入库带页图框：`admit_instance(bbox=…)` 写进 instances.bbox；没带的计数（n_no_bbox）报出来；
GM2 12-28 查出中心库 bbox 几乎全空。"""
import json

import cv2
import numpy as np

from open_guji_cv.clustering.glyph_db import GlyphDB


def _png():
    img = np.zeros((64, 64), np.uint8)
    img[10:50, 28:36] = 255
    return cv2.imencode(".png", img)[1].tobytes()


def test_bbox_written_counted_and_filled_not_overwritten(tmp_path):
    db = GlyphDB(tmp_path / "g.db")
    try:
        db.admit_instance("b:1:1:1", "字", _png(), provenance="align", edition_tag="e", page="1", col=1, idx=1)
        assert getattr(db, "n_no_bbox", 0) == 1
        db.admit_instance("b:1:1:2", "字", _png(), provenance="align", edition_tag="e", page="1", col=1, idx=2,
                          bbox=[1.0, 2.0, 3.0, 4.0])
        assert getattr(db, "n_no_bbox", 0) == 1
        get = lambda i: db.conn.execute("SELECT bbox FROM instances WHERE instance_id=?", (i,)).fetchone()[0]
        assert json.loads(get("b:1:1:2")) == [1.0, 2.0, 3.0, 4.0]
        assert get("b:1:1:1") is None
    finally:
        db.conn.close()
