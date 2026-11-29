"""3b 方法的临时校准表改名 `.calib.tmp.json`（CV3 11-29，CV0 批）：旧 cv 只读 `.calib.json`、不认 temporary，
临时表换成它读不到的名字；新代码没有正式表时读临时表并标 temporary。数据手造。"""
import json

from open_guji_cv.groups.near_methods import _base as B

TAB = {"format": "near-calib/1", "knots": {"太": [[0.0, 1.0], [0.1, 0.9]]}}


def test_file_model_tmp_calib_loaded_as_temporary_and_fingerprinted(tmp_path):
    f = tmp_path / "pair_shape_dt.json"
    f.write_text("{}", encoding="utf-8")
    fp0 = B._dir_fingerprint(f)
    assert B._load_calib(f) is None
    (tmp_path / "pair_shape_dt.calib.tmp.json").write_text(json.dumps(TAB), encoding="utf-8")
    d = B._load_calib(f)
    assert d["temporary"] is True and d["knots"] == TAB["knots"]
    assert B._dir_fingerprint(f) != fp0                                  # 临时表进指纹
    (tmp_path / "pair_shape_dt.calib.json").write_text(json.dumps({**TAB, "version": "v1"}), encoding="utf-8")
    d = B._load_calib(f)
    assert d.get("version") == "v1" and not d.get("temporary")           # 正式表优先


def test_fingerprint_unchanged_without_tmp(tmp_path):
    """没有临时表时，文件模型的指纹与只算「模型＋.calib.json」时逐字相同（不让各书过期）。"""
    import hashlib
    f = tmp_path / "m.json"
    f.write_text("{}", encoding="utf-8")
    (tmp_path / "m.calib.json").write_text(json.dumps(TAB), encoding="utf-8")
    h = hashlib.sha256()
    for x in (f, tmp_path / "m.calib.json"):
        h.update(x.name.encode())
        h.update(hashlib.sha256(x.read_bytes()).digest())
    assert B._dir_fingerprint(f) == h.hexdigest()[:16]


def test_dir_model_tmp_calib(tmp_path):
    d = tmp_path / "glyph_near_x"
    d.mkdir()
    (d / "calib.tmp.json").write_text(json.dumps(TAB), encoding="utf-8")
    assert B._load_calib(d)["temporary"] is True
    assert B._sibling_calib_tmp(tmp_path / "a.json").name == "a.calib.tmp.json"
