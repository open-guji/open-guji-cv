# -*- coding: utf-8 -*-
"""pair_clf_admit：异体字对分类器按「字对×书」放行待审格（缺省关）。数据自造，不读真书。"""
from types import SimpleNamespace

import pytest

from open_guji_cv.groups import pair_clf_admit as pca
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.seed_admit_lanes import _pair_clf_admit_pass

B = "tbook:1"


BODY = [("髙高", "wsA")]          # 过关清单里的 (字对, 书)


def _row_pass(pair, book, clf="abc123", **kw):
    r = {"clf": clf, "pair": pair, "book": book, "n_exam": 300, "n_wrong": 0, "upper": 0.0099, "exam_path": "exam/x.tsv",
         "exam_sha256": "a" * 64, "basis": "用户点选", **kw}
    return r


def _write(f, rows):
    cols = pca.COLUMNS
    f.write_text("\t".join(cols) + "\n" + "".join("\t".join(str(r.get(c, "")) for c in cols) + "\n" for r in rows), encoding="utf-8")


def _table(tmp_path, body=BODY, clf="abc123"):
    f = tmp_path / "pair_clf_passlist.tsv"
    _write(f, [_row_pass(a, b, clf) for a, b in body])
    return str(f)


def _row(pair="髙高", char="髙", tier=3, p=0.99):
    return {"pair": pair, "tier": tier, "p": p, "lean": char, "char": char}


def _run(tmp_path, cells, body=BODY, amap=None, coord=None, book="wsA"):
    recs = [AdmitRec(id=f"{B}:1:{s}", slot=int(s.rstrip("ab")), admit=c.get("admit", False), char=c.get("char"), doubts=c.get("doubts", []),
                     channel=c.get("channel", ""), provenance=c.get("provenance", ""), evidence={}) for s, c in cells.items()]
    mmap = {f"{B}:1:{s}": SimpleNamespace(stage={"pair": c["rows"]} if c.get("rows") is not None else None,
                                          candidates=c.get("cands", [])) for s, c in cells.items()}
    p = SimpleNamespace(pair_clf_admit=_table(tmp_path, body))
    n = _pair_clf_admit_pass(p, [ColumnAdmit(col=1, chars=recs)], amap or {}, mmap, coord or {}, book=book)
    return n, {r.id.split(":")[-1]: r for r in recs}


def test_releases_pending_cell_with_record(tmp_path):
    n, r = _run(tmp_path, {"1": {"char": "高", "rows": [_row()], "cands": [("髙", 0.9)]}})
    assert n == 1 and r["1"].char == "髙" and (r["1"].admit, r["1"].channel, r["1"].provenance) == (True, "pair_clf", "match")
    assert r["1"].evidence["pair_clf_admit"] == {"clf": "abc123", "pair": "髙高", "tier": 3, "p": 0.99, "char": "髙"}
    assert r["1"].evidence["pair_form"] == {"from": "高", "to": "髙", "pair": "髙高", "tier": 3, "p": 0.99, "rank": None, "via": "pair_clf_admit"}   # 回库侧靠它挡


def test_ref_missing_cell_is_released_too(tmp_path):
    n, r = _run(tmp_path, {"1": {"char": None, "rows": [_row()]}}, amap={}, coord={f"{B}:1:1": ""})
    assert n == 1 and r["1"].char == "髙"


def test_leaves_alone(tmp_path):
    row = _row()
    assert _run(tmp_path, {"1": {"rows": [row], "admit": True, "channel": "match_ref"}})[0] == 0               # 已放行
    assert _run(tmp_path, {"1": {"rows": [row], "channel": "human", "provenance": "human"}})[0] == 0             # 人裁
    assert _run(tmp_path, {"1a": {"rows": [row]}})[0] == 0                                                         # 夹注半格
    assert _run(tmp_path, {"1": {"rows": [row], "doubts": ["occluded"]}})[0] == 0                                # 遮挡
    assert _run(tmp_path, {"1": {"rows": [row], "doubts": ["专名"]}})[0] == 0                                    # 专名
    assert _run(tmp_path, {"1": {"rows": [_row(char=None)]}})[0] == 0                                           # 没过 p_min：无 char
    assert _run(tmp_path, {"1": {"rows": [_row(tier=2)]}})[0] == 0                                              # 档不够
    assert _run(tmp_path, {"1": {"rows": [_row(pair="吕呂", char="吕")]}})[0] == 0                                # 对不在名单里
    assert _run(tmp_path, {"1": {"rows": []}})[0] == 0 and _run(tmp_path, {"1": {"rows": None}})[0] == 0
    two = [_row(), _row(pair="髙高", char="高")]                                                                  # 给了不同的字
    assert _run(tmp_path, {"1": {"rows": two}})[0] == 0


def test_conflict_third_char_ref_or_lib_top_other_stays_pending(tmp_path):
    cell = {"1": {"char": "高", "rows": [_row()]}}
    assert _run(tmp_path, cell, amap={f"{B}:1:1": ("高",)})[0] == 1                                            # 整理本是这对里的另一字：不算冲突（只看刻形）
    n, r = _run(tmp_path, cell, amap={f"{B}:1:1": ("商",)})                                                   # 整理本是第三个字：冲突
    assert n == 0 and not r["1"].admit and r["1"].evidence["pair_clf_admit_conflict"]["kinds"] == ["ref_third"]
    assert _run(tmp_path, cell, coord={f"{B}:1:1": "商"})[0] == 0                                              # 坐标对位是第三个字
    n, r = _run(tmp_path, {"1": {"rows": [_row()], "cands": [("高", 0.5)]}})                                  # 库首位是另一字：先保留的冲突
    assert n == 0 and r["1"].evidence["pair_clf_admit_conflict"]["kinds"] == ["lib_top_other"]
    assert _run(tmp_path, {"1": {"rows": [_row()], "cands": [("商", 0.5)]}})[0] == 1                          # 库首位是第三个字：不算
    assert _run(tmp_path, cell, amap={f"{B}:1:1": ("髙",)})[0] == 1                                            # 整理本与模型同字


def test_unlisted_book_never_released(tmp_path):
    assert _run(tmp_path, {"1": {"rows": [_row()]}}, book="wsB")[0] == 0 and _run(tmp_path, {"1": {"rows": [_row()]}}, book="")[0] == 0


def test_table_format_and_model_binding(tmp_path):
    f = tmp_path / "pass.tsv"
    f.write_text("nope\n", encoding="utf-8")
    with pytest.raises(ValueError):
        pca.load(f)
    full = _row_pass("髙高", "wsA", "x")
    def tab(rows):
        _write(f, rows)
        return pca.load(f)["pairs"]
    one = {pca.pair_key("髙", "高"): {"wsA": {"tier": 3, "min_p": None}}}
    assert tab([full]) == one
    assert tab([{**full, "n_exam": 298}]) == {} and tab([{**full, "n_exam": 299}]) == one      # 合并 N≥299 才放
    assert tab([{**full, "n_wrong": 1}]) == {}                                                 # 错 1 格：不放
    assert tab([{**full, "n_exam": 29}]) == {}
    assert tab([{**full, "exam_sha256": ""}]) == {} and tab([{**full, "exam_sha256": "abc"}]) == {}   # 缺项／sha 不是 64 位
    with pytest.raises(ValueError, match="可放行范围"):
        tab([{**full, "pair": "髙髙"}])                                                         # 同字写错的对也拒收
    with pytest.raises(ValueError, match="可放行范围"):
        tab([full, _row_pass("徳德", "wsB", "x")])                                              # 七对以外（徳德先不接）：拒收
    with pytest.raises(ValueError, match="可放行范围"):
        tab([_row_pass("爲為", "wsB", "x")])
    assert tab([{**full, "n_exam": 150}, {**full, "book": "wsB", "n_exam": 150}]) != {}         # 合并 N 跨行累计
    assert tab([{**full, "pair": "高髙"}]) == one                                                # 字对不分先后
    with pytest.raises(ValueError):
        tab([full, {**full, "book": "wsB", "clf": "y"}])                                        # 整份一个指纹
    clf = tmp_path / "pair_clf.json"
    clf.write_text("{}", encoding="utf-8")
    from open_guji_cv.groups import pair_clf
    pca.check({"clf": pair_clf.fingerprint(clf), "pairs": {}}, clf)
    with pytest.raises(ValueError):
        pca.check({"clf": "stale", "pairs": {}}, clf)


def test_missing_list_refuses_to_run(tmp_path):
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    with pytest.raises(ValueError, match="读不到过关清单"):
        SeedAdmitParams(pair_clf_admit=str(tmp_path / "nope.tsv"))
