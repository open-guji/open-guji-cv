"""字组总表与组卡登记表块（`groups/catalog.py`）：真源是 `config/near_groups/registry.json`（成员、类型）与
`v2.json` 的 handling；本测试守「真源改了总表和卡块就得重生成」，并用自造数据测渲染规则（不读活数据质量）。"""
from __future__ import annotations

import json

from open_guji_cv.groups import catalog as C
from open_guji_cv.groups import near_registry as NR


def _row(**kw):
    r = {"id": "xx", "name": "甲乙", "members": "乙甲", "kind": "不同义", "table": "GROUPS", "type": "near",
         "m3b": "—（不做字形区分）", "context": "开", "aspect": "关", "action": "evidence", "threshold": "—", "hnote": "",
         "flow": "ctx", "combine": "agree", "files": "", "bank": "", "overlaps": "", "note": "", "pairs": "", "card": False}
    r.update(kw)
    return r


def test_committed_table_and_cards_match_sources():
    """提交的总表和每张组卡的登记表块与真源一致（改了 registry.json／handling.json／v2.json 要重跑 catalog）。"""
    assert C.main(["--check"]) == 0


def test_rows_follow_registry_json_and_v2_handling():
    rs = C.rows()
    reg = json.loads(C.REGISTRY_JSON.read_text(encoding="utf-8"))["groups"]
    assert [r["id"] for r in rs] == [g["id"] for g in sorted(reg, key=lambda g: g["order"])]
    v2 = NR.load()
    for r in rs:
        h = v2.get(r["id"]).handling
        assert r["context"] == ("开" if h["context"] else "关")
        assert r["action"] == h["action"]
        assert (r["m3b"] == "—（不做字形区分）") == (not h["methods"])


def test_only_two_types_in_table():
    assert {r["kind"] for r in C.rows()} <= {"同义", "不同义"}
    # 日曰、己已巳：不同义，只做文意（不配 3b 看图方法）
    by = {r["id"]: r for r in C.rows()}
    for gid in ("ry", "jys"):
        assert by[gid]["kind"] == "不同义" and by[gid]["m3b"].startswith("—") and by[gid]["context"] == "开"


def test_table_first_columns_keep_audit_format():
    """`scripts/codepoints_audit.py` 按「| 组 | 名 | 类型 |」前三列解析总表。"""
    lines = [ln for ln in C.render([_row()]).splitlines() if ln.startswith("| xx ")]
    c = [x.strip() for x in lines[0].split("|")]
    assert c[1] == "xx" and c[2] == "甲乙" and c[3] == "不同义"


def test_card_block_insert_and_replace_is_idempotent():
    r = _row(hnote="备注一")
    text = "# xx 甲乙（不同义）\n\n## 字形差别\n正文\n"
    once = C.with_block(text, r)
    assert once.splitlines()[0] == "# xx 甲乙（不同义）" and C.BLOCK_BEGIN in once and "备注一" in once
    assert once.endswith("## 字形差别\n正文\n")
    assert C.with_block(once, r) == once
    again = C.with_block(once, _row(hnote="备注二"))
    assert "备注二" in again and "备注一" not in again and again.count(C.BLOCK_BEGIN) == 1
