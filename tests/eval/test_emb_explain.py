"""eval/emb_explain：向量包规格对不上时说清缺哪个字体、怎么补（SGW 12-23；GM2 起草）。"""
import json

from open_guji_cv.clustering import emb_pack as E
from open_guji_cv.eval import emb_explain as X
from tests.clustering.test_emb_pack import SPEC


def test_explain_mismatch_names_missing_font_and_other_diffs(tmp_path, monkeypatch):
    """SGW 12-23：本机缺康熙体时报错只说 font_fp 不同；现在要点名缺哪个字体、怎么补。"""
    from open_guji_cv.clustering import font_candidates as FC
    (tmp_path / "emb-x.json").write_text(json.dumps({"version": "emb-x", **SPEC}), encoding="utf-8")
    cur = dict(SPEC, font_fp="dddddddddddd", ckpt_fp="eeeeeeeeeeee")
    monkeypatch.setattr(FC, "_font_files", lambda base: [f"{base}/{n}" for n in X.EXPECTED_FONT_FILES if "KhangXi" not in n])
    msg = X.explain_mismatch(cur, emb_dir=tmp_path)
    assert "font_fp" in msg and "ckpt_fp" in msg and "TypeLand-KhangXiDict.otf" in msg
    assert "fonts/kangxi" in msg and "guji model fetch" in msg
    monkeypatch.setattr(FC, "_font_files", lambda base: [f"{base}/{n}" for n in X.EXPECTED_FONT_FILES])
    assert "内容不同" in X.explain_mismatch(dict(SPEC, font_fp="dddddddddddd"), emb_dir=tmp_path)
    assert "不同项：无" in X.explain_mismatch(dict(SPEC), emb_dir=tmp_path)
    assert "没有任何已发布" in X.explain_mismatch(dict(SPEC), emb_dir=tmp_path / "none")
