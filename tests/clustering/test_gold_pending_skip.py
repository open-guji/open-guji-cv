"""`evidence.gold_pending=true` 的刻例暂不参与匹配（seeding.load_matcher_from_db）；去掉标记即恢复。"""
import json
from pathlib import Path

from open_guji_cv.clustering import seeding
from open_guji_cv.clustering.font_glyphs import FontSpec, import_font
from open_guji_cv.clustering.glyph_db import GlyphDB


def _db(path: Path) -> GlyphDB:
    from open_guji_cv.clustering.font_candidates import _font_files
    db = GlyphDB(path)
    import_font(db, FontSpec(edition_tag="font:t", font_paths=[Path(f) for f in _font_files()[:1]]), ["一", "二", "口"])
    return db


def _set(db, iid, ev):
    db.conn.execute("DELETE FROM admissions WHERE instance_id=?", (iid,))
    db.conn.execute("INSERT INTO admissions(instance_id, char, provenance, evidence, admitted_at) VALUES (?,?,?,?,?)",
                    (iid, "x", "human", json.dumps(ev), "2026-12-23T00:00:00Z"))
    db.conn.commit()


def test_gold_pending_skipped_and_restorable(tmp_path, monkeypatch):
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "cache"))
    db = _db(tmp_path / "g.db")
    m0, chars0 = seeding.load_matcher_from_db(db)
    ids0 = [str(x) for x in m0._ids]
    assert len(ids0) >= 3
    victim = ids0[0]
    assert seeding.gold_pending_ids(db.conn) == set()
    _set(db, victim, {"gold_pending": True})
    assert seeding.gold_pending_ids(db.conn) == {victim}
    m1, _ = seeding.load_matcher_from_db(db)
    assert victim not in [str(x) for x in m1._ids] and len(m1._ids) == len(ids0) - 1
    _set(db, victim, {"gold_pending": "true"})                    # 字符串 true 也认
    assert seeding.gold_pending_ids(db.conn) == {victim}
    _set(db, victim, {"gold_pending": False})                     # 去掉即恢复
    m2, _ = seeding.load_matcher_from_db(db)
    assert [str(x) for x in m2._ids] == ids0


def test_feature_cache_unaffected_by_pending(tmp_path, monkeypatch):
    """特征缓存按图内容键：标记前后各建一次匹配器，留下的条目特征逐位相同。"""
    import numpy as np
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "cache"))
    db = _db(tmp_path / "g.db")
    m0, _ = seeding.load_matcher_from_db(db)
    ids0 = [str(x) for x in m0._ids]
    f0 = {i: np.asarray(m0._F)[k].copy() for k, i in enumerate(ids0)}
    _set(db, ids0[0], {"gold_pending": True})
    m1, _ = seeding.load_matcher_from_db(db)
    for k, i in enumerate([str(x) for x in m1._ids]):
        assert np.array_equal(np.asarray(m1._F)[k], f0[i])


def test_db_fingerprint_tracks_gold_pending(tmp_path, monkeypatch):
    """无标记逐位不变；打标记指纹变；去掉标记回到原值。"""
    from open_guji_cv.steps import glyph_match as gm
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "cache"))
    db = _db(tmp_path / "g.db")
    p = tmp_path / "g.db"
    victim = [str(x) for x in seeding.load_matcher_from_db(db)[0]._ids][0]
    _set(db, victim, {"note": "无标记"})
    fp0 = gm.db_fingerprint(p)
    assert fp0 == gm._db_stamp(p, gm._CONTENT_SQL)               # 无标记：与旧口径逐位相同
    _set(db, victim, {"gold_pending": True})
    fp1 = gm.db_fingerprint(p)
    assert fp1 != gm._db_stamp(p, gm._CONTENT_SQL)               # 打标记：并入戳
    _set(db, victim, {"gold_pending": False})
    assert gm.db_fingerprint(p) == gm._db_stamp(p, gm._CONTENT_SQL)   # 去标记：回到无标记值
    assert fp1 != fp0
