"""整理本简体→繁体统一处理（utils/ref_script，CV4 2026-12-21）。

钉四件事：①映射表只含真简体字，繁体里本来就是正字的（于后丑咸占叶…）不在表里；②转换 1:1、长度不变（行／偏移／页钉位靠它）；
③简体占比按阈值自动判——繁体本原路径原样返回（这类书指纹不动），简体本换成转繁副本；④逃生口（环境变量、条目 script）。
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from open_guji_cv.utils import ref_script as rs

SIMP = "国进穷优门问间书东车马鸟鱼见说话读"          # 真简体字
TRAD = "國進窮優門問間書東車馬鳥魚見說話讀"
KEEP = "于后丑咸占叶尸朴干余征里台采凶辟冲郁范斗表卷只谷松云复向别系据折志须准几术吁获涂历价制发面况强决种"


@pytest.fixture(autouse=True)
def _tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))   # 转繁副本落在各测试自己的临时目录
    (tmp_path / "tmp").mkdir()
    monkeypatch.delenv("GUJI_REF_SCRIPT", raising=False)
    rs._resolve.cache_clear()


def test_table_has_true_simplified_only():
    t = rs.s2t_table()
    assert len(t) > 2000
    for s, tr in zip(SIMP, TRAD):
        assert t.get(s) == tr, s
    for ch in "丑咸占叶尸朴内宫迹于后":          # 繁体正文里本来就用的字，不能转
        assert ch not in t, ch
    assert not (set(t) & set(t.values())), "键与别的键的繁体目标重叠：转两遍会连环转"


def test_to_trad_keeps_length_and_non_table_chars():
    text = "國学" + SIMP + "，丑咸占叶。\nabc" + KEEP
    out = rs.to_trad(text)
    assert len(out) == len(text)
    assert out.endswith("abc" + KEEP[:0] + KEEP) and "丑咸占叶" in out
    assert rs.to_trad(SIMP) == TRAD


def test_simp_share():
    assert rs.simp_share(TRAD * 10) == 0.0
    assert rs.simp_share(SIMP) == 1.0
    assert rs.simp_share("") == 0.0
    s = rs.simp_share("甲" * 99 + "国")
    assert abs(s - 0.01) < 1e-9


def _write(p: Path, text: str) -> Path:
    p.write_text(text, encoding="utf-8")
    return p


def test_traditional_ref_keeps_original_path(tmp_path):
    f = _write(tmp_path / "a.txt", "天地玄黃" * 200 + SIMP[:3])     # 简体占比远低于阈值
    assert rs.resolve_ref_file(f, {"script": "auto"}) == f
    assert rs.resolve_ref_file(f) == f


def test_default_is_off(tmp_path):
    f = _write(tmp_path / "z.txt", "国进穷优" * 50)           # 缺省关：全简体本也不转
    assert rs.resolve_ref_file(f) == f
    assert rs.resolve_ref_file(f, {"file": "z.txt"}) == f


def test_simplified_ref_converted_to_copy(tmp_path):
    src = "天地玄黄，国进穷优" * 100
    f = _write(tmp_path / "b.txt", src)
    g = rs.resolve_ref_file(f, {"script": "auto"})
    assert g != f and g.name.endswith("b.txt")
    out = g.read_text(encoding="utf-8")
    assert len(out) == len(src) and "國進窮優" in out
    assert f.read_text(encoding="utf-8") == src, "不许改原文件（语料库目录里的文件会被推上中心库）"
    assert Path(tempfile.gettempdir()) in g.parents
    assert rs.resolve_ref_file(f, {"script": "auto"}) == g              # 同内容同表→同一份副本


def test_switches(tmp_path, monkeypatch):
    src = "国进穷优" * 50
    f = _write(tmp_path / "c.txt", src)
    assert rs.resolve_ref_file(f, {"file": "c.txt", "script": "off"}) == f
    assert rs.resolve_ref_file(f, {"file": "c.txt", "script": "auto"}) != f
    assert rs.resolve_ref_file(f) == f              # 缺省关
    monkeypatch.setenv("GUJI_REF_SCRIPT", "auto")   # 环境变量全局开
    assert rs.resolve_ref_file(f) != f
    monkeypatch.setenv("GUJI_REF_SCRIPT", "off")
    assert rs.resolve_ref_file(f, {"file": "c.txt", "script": "auto"}) == f
    monkeypatch.delenv("GUJI_REF_SCRIPT")
    t = _write(tmp_path / "d.txt", "天地玄黃" * 100 + "国")      # 占比不够，但条目写 trad 强制转
    assert rs.resolve_ref_file(t, {"file": "d.txt", "script": "auto"}) == t
    assert rs.resolve_ref_file(t, {"file": "d.txt", "script": "trad"}) != t


def test_missing_file_returns_path(tmp_path):
    p = tmp_path / "nope.txt"
    assert rs.resolve_ref_file(p) == p


def test_reference_path_uses_corpus_path(tmp_path, monkeypatch):
    import open_guji_cv.core.workspace as ws
    f = _write(tmp_path / "e.txt", "国进穷优" * 50)
    monkeypatch.setattr(ws, "corpus_path", lambda name: tmp_path / name)
    g = rs.reference_path({"file": "e.txt", "script": "auto"})
    assert g != f and g.read_text(encoding="utf-8").startswith("國進窮優")
    assert rs.reference_path({"file": "e.txt"}) == f and rs.reference_path("e.txt") == f   # 缺省关


def test_source_of_and_conv_flag_in_label_page(tmp_path):
    """转繁副本记着来源；`label_page` 把转过的位标 conv，没转过的位不标。"""
    from open_guji_cv.clustering.align_label import build_ngram_index, label_page
    from open_guji_cv.steps.align_ref import _conv_mask, _corpus_text
    base = "天地玄黄宇宙洪荒日月盈昃辰宿列张寒来暑往秋收冬藏闰余成岁律吕调阳云腾致雨露结为霜"
    src = base[:10] + "国进" + base[12:] * 3                    # 简体本（国进穷优…）：原文里 10、11 位是简体
    src = src + "国进穷优门问间书东车马鸟鱼见说话读" * 3
    f = _write(tmp_path / "s.txt", src)
    g = rs.resolve_ref_file(f, {"file": "s.txt", "script": "auto"})
    assert g != f and rs.source_of(g) == f and rs.source_of(f) is None
    mask = _conv_mask(str(g))
    text = _corpus_text(str(g))
    assert len(mask) == len(text) and mask[10] == mask[11] == "1" and mask[9] == "0"
    slots = [(1, i, text[i]) for i in range(2, 30)]
    labs, ok = label_page("1", slots, "bk", text, build_ngram_index(text), conv_mask=mask)
    assert ok
    flags = {lab.instance_id.split(":")[-1]: lab.conv for lab in labs}
    assert flags["10"] and flags["11"] and not flags["9"] and not flags["12"]
    labs2, _ = label_page("1", slots, "bk", text, build_ngram_index(text))        # 不给 mask → 全不标
    assert not any(lab.conv for lab in labs2)
