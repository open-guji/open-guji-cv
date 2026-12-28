# -*- coding: utf-8 -*-
"""Unit tests for U10: config/dicts/twin_rules.json and scripts/twin_sweep.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import twin_sweep as TS  # noqa: E402


def _make_cells(text: str, *, page: int = 1, col: int = 1, start_u: int = 1) -> list[dict]:
    return [
        {"a": f"{page}:{col}:{i + 1}", "c": ch, "u": start_u + i}
        for i, ch in enumerate(text)
    ]


def _make_doc(text: str, *, vol: int = 1) -> dict:
    return {
        "$schema": "https://open-guji.org/schema/char/v0.6.json",
        "version": "0.1.0",
        "book_id": "testbook",
        "volume": vol,
        "pages": [
            {
                "page": 1,
                "columns": [
                    {
                        "col": 1,
                        "cells": _make_cells(text),
                    }
                ],
            }
        ],
    }


def _scan(text: str, *, tier_filter: str = "all") -> tuple[list[dict], list[dict]]:
    rs = TS.load_rules()
    return TS.scan_cells(_make_cells(text), rs, vol="001", tier_filter=tier_filter)


def test_rules_schema_and_protected_variants():
    rs = TS.load_rules()
    assert rs.version == "1.0.0"
    assert rs.schema == "twin_rules/v1"
    expected_protected = {"槖", "裦", "𢑴", "壼", "𨚫", "卌", "揜", "𠌤", "𠋫"}
    assert expected_protected <= rs.protected_variants
    for rule in rs.rules:
        assert rule.tier in ("auto_safe", "suggest_only")
        assert rule.old_char not in rs.protected_variants
        assert rule.offset >= 0


@pytest.mark.parametrize(
    "text, expected_pairs",
    [
        # 祗 -> 祇 (all required deity contexts)
        ("祭神祗於郊", [("祗", "祇", "auto_safe")]),
        ("地祗協應", [("祗", "祇", "auto_safe")]),
        ("百祗咸集", [("祗", "祇", "auto_safe")]),
        ("天祗降祐", [("祗", "祇", "auto_safe")]),
        ("祠祗肅然", [("祗", "祇", "auto_safe")]),
        ("祗神咸格", [("祗", "祇", "auto_safe")]),
        ("社祗享之", [("祗", "祇", "auto_safe")]),
        ("靈祗昭鑑", [("祗", "祇", "auto_safe")]),
        ("望山川祗", [("祗", "祇", "auto_safe")]),
        ("入祗園之室", [("祗", "祇", "auto_safe")]),
        ("僧祗劫海", [("祗", "祇", "auto_safe")]),
        # 剌 -> 刺
        ("恒州剌史", [("剌", "刺", "auto_safe")]),
        ("時人諷剌之", [("剌", "刺", "auto_safe")]),
        # 梁 -> 粱
        ("荷稻梁之惠", [("梁", "粱", "auto_safe")]),
        ("膏梁華胄", [("梁", "粱", "auto_safe")]),
        ("帳中厭梁肉", [("梁", "粱", "auto_safe")]),
        ("梁稻豐盈", [("梁", "粱", "auto_safe")]),
        ("黃梁一夢", [("梁", "粱", "auto_safe")]),
        ("芻梁足給", [("梁", "粱", "auto_safe")]),
        # 睢 <-> 雎
        ("范睢折脅於魏", [("睢", "雎", "auto_safe")]),
        ("靈昌雎陽郡", [("雎", "睢", "auto_safe")]),
        # 郍 -> 那
        ("都維郍守愼", [("郍", "那", "auto_safe")]),
        ("維郍守愼", [("郍", "那", "auto_safe")]),
        ("剎郍之間", [("郍", "那", "auto_safe")]),
        ("檀郍信施", [("郍", "那", "auto_safe")]),
        ("安郍般那", [("郍", "那", "auto_safe")]),
        ("盧舍郍佛", [("郍", "那", "auto_safe")]),
        ("朝郍人也", [("郍", "那", "suggest_only")]),
        # 葈 -> 葉
        ("黛葈緗枝", [("葈", "葉", "auto_safe")]),
        ("討襲碎葈", [("葈", "葉", "auto_safe")]),
        ("長苦葈空飄", [("葈", "葉", "auto_safe")]),
        ("六葈重光", [("葈", "葉", "auto_safe")]),
        ("奕葈於儒門", [("葈", "葉", "auto_safe")]),
        ("秋風落葈", [("葈", "葉", "suggest_only")]),
        # Fixed multi-char idioms & twins
        ("居苫由之中", [("由", "塊", "auto_safe")]),
        ("無西畢之霶霑", [("霑", "霈", "auto_safe")]),
        ("羅喉羅之密行", [("喉", "睺", "auto_safe")]),
        ("聖皇執羿垂化", [("羿", "契", "auto_safe")]),
        ("鳴呼哀哉", [("鳴", "嗚", "auto_safe")]),
        ("寶𮷶虛贈", [("𮷶", "釵", "auto_safe")]),
        ("戴金雀之𮷶", [("𮷶", "釵", "auto_safe")]),
        ("偶見𮷶影", [("𮷶", "釵", "suggest_only")]),
        ("虞衡增皦", [("增", "矰", "auto_safe"), ("皦", "繳", "auto_safe")]),
        ("為天覼作宮", [("覼", "醜", "auto_safe")]),
        ("天釃歌曰", [("釃", "醜", "auto_safe")]),
        ("罰賓桑門", [("罰", "罽", "auto_safe")]),
        ("菱草而禪", [("菱", "芟", "auto_safe")]),
        ("乃無天札", [("天", "夭", "auto_safe")]),
        ("天夭是絶", [("天", "夭", "auto_safe")]),
        ("仲已恪恭", [("已", "己", "auto_safe")]),
    ],
)
def test_positive_rules(text: str, expected_pairs: list[tuple[str, str, str]]):
    hits, _ = _scan(text)
    got = [(h["old_char"], h["new_char"], h["tier"]) for h in hits]
    assert got == expected_pairs


@pytest.mark.parametrize(
    "text",
    [
        # Protected 祗 respect verbs & QTW exclusions
        "敬祗宗廟",
        "祗畏天命",
        "祗命而行",
        "祗奉先志",
        "祗承大業",
        "祗候起居",
        "奉祠祗肅",
        "難辨明祗益仇怨",
        "韋公方祗率嘉命",
        "惟后祗率大典",
        "嚴配祗建合宮",
        "陟配祗感載深",
        "校人祗事",
        "勞人祗服",
        "恭人祗嚴",
        "疲人祗若",
        "伊人祗辟",
        # Protected 剌 words
        "剌謬不通",
        "乖剌之甚",
        "暴剌無道",
        "撥剌跳躍",
        "處剌達干",
        "奴剌部",
        "威剌剌",
        # Protected 梁 words
        "橋梁通達",
        "國家棟梁",
        "梁朝舊事",
        "蕭梁之季",
        "梁州刺史",
        "梁國封爵",
        "梁山泊",
        "嵩高梁父",
        "勲高梁益",
        # Protected 睢 / 雎 words
        "睢陽太守",
        "睢水之上",
        "睢州刺史",
        "關關雎鳩",
        "范雎入秦",
        # Protected 葈 words
        "苴葈之服",
        "葈服三年",
        # Protected weapon 𮷶
        "干戚𮷶殳",
        # Protected 天夭 clause-break contexts
        "上天夭折",
        "皇天夭之",
        "天天其椓",
        # Protected woodblock variants (never touch)
        "藏武槖籥",
        "嗣裦聖侯",
        "𢑴烈壼𨚫卌揜𠌤𠋫",
    ],
)
def test_negative_and_protected_never_fire(text: str):
    hits, _ = _scan(text)
    assert hits == [], f"Unexpected hit for {text!r}: {hits}"


def test_tier_filter_auto_safe_excludes_suggest_only():
    hits_all, _ = _scan("秋風落葈且朝郍有神祗")
    hits_safe, _ = _scan("秋風落葈且朝郍有神祗", tier_filter="auto_safe")
    assert len(hits_all) == 3
    assert [(h["old_char"], h["new_char"]) for h in hits_safe] == [("祗", "祇")]


def test_deduplication_keeps_specific_auto_safe_rule():
    hits, _ = _scan("都維郍守愼")
    assert len(hits) == 1
    assert hits[0]["rule_id"] == "na_duweina"
    assert hits[0]["tier"] == "auto_safe"


def test_protected_variant_blocks_even_custom_rule(tmp_path: Path):
    rules_path = tmp_path / "custom_rules.json"
    rules_path.write_text(
        json.dumps(
            {
                "schema": "twin_rules/v1",
                "version": "1.0.0",
                "protected_variants": ["裦", "槖"],
                "volume_majority_warnings": [],
                "rules": [
                    {
                        "id": "bad_rule_touching_protected",
                        "old_char": "裦",
                        "new_char": "褒",
                        "pattern": "裦聖",
                        "offset": 0,
                        "tier": "auto_safe",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    rs = TS.load_rules(rules_path)
    hits, _ = TS.scan_cells(_make_cells("嗣裦聖侯"), rs, vol="001")
    assert hits == []


def test_volume_majority_gong_warning():
    hits, warnings = _scan("大宮殿及新宫與東宮")
    assert hits == []
    assert len(warnings) == 1
    w = warnings[0]
    assert w["id"] == "gong_vol_majority"
    assert w["counts"] == {"宮": 2, "宫": 1}
    assert w["majority"] == "宮"
    assert w["minority_total"] == 1


def test_empty_and_multichar_cells_preserve_alignment():
    cells = [
        {"a": "1:1:1", "c": "", "u": 1},
        {"a": "1:1:2", "c": "AB", "u": 2},
        {"a": "1:1:3", "c": "剌", "u": 3},
        {"a": "1:1:4", "c": "史", "u": 4},
        {"a": "1:1:5", "c": "", "u": 5},
    ]
    rs = TS.load_rules()
    hits, _ = TS.scan_cells(cells, rs, vol="007")
    assert len(hits) == 1
    assert hits[0]["cell"] == "1:1:3"
    assert hits[0]["u"] == 3
    assert hits[0]["old_char"] == "剌"
    assert hits[0]["new_char"] == "刺"


def test_cli_json_char_json_tree_and_read_only(tmp_path: Path, capsys):
    vol_dir = tmp_path / "Book" / "v" / "k" / "0" / "testbook" / "default"
    vol_dir.mkdir(parents=True)
    target = vol_dir / "003.char.json"
    original = json.dumps(_make_doc("神祗與剌史且秋風落葈", vol=3), ensure_ascii=False, indent=2)
    target.write_text(original, encoding="utf-8")
    # Non-char sidecar files should be ignored
    (vol_dir / "003.punct.json").write_text("{}", encoding="utf-8")
    (vol_dir / "index.json").write_text("{}", encoding="utf-8")

    rc = TS.main([str(tmp_path), "--json", "--tier", "all"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["summary"]["files_scanned"] == 1
    assert out["summary"]["total"] == 3
    assert out["summary"]["by_tier"] == {"auto_safe": 2, "suggest_only": 1}
    assert {h["cell"] for h in out["hits"]} == {"1:1:2", "1:1:4", "1:1:10"}
    assert all("context_window" in h and "【" in h["context_window"] for h in out["hits"])
    # Ensure read-only: file content untouched
    assert target.read_text(encoding="utf-8") == original

    rc_safe = TS.main([str(target), "--json", "--tier", "auto_safe"])
    assert rc_safe == 0
    out_safe = json.loads(capsys.readouterr().out)
    assert out_safe["summary"]["total"] == 2
