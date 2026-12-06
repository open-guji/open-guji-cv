# -*- coding: utf-8 -*-
"""open_set 整册影子报告（scripts/openset_shadow_report.py）：误降／救回／缺笔形类的分法。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import openset_shadow_report as osr  # noqa: E402


def _row(claim, oos, lead, ref):
    return {"id": "x", "claim": claim, "oos": oos, "lead": lead, "ref": ref, "demoted": False}


def test_classify_and_summary():
    strict = lambda a, b: (a, b) in {("刋", "刊"), ("刊", "刋")}      # noqa: E731
    loose = lambda a, b: (a, b) in {("𤣥", "玄")}                      # noqa: E731
    rows = [
        _row("𤣥", "玄", 0.10, "𤣥"),      # 误降且缺笔形类（claim=ref，oos 与 claim 在宽松边里）
        _row("𤣥", "玄", 0.10, "𤣥"),
        _row("已", "巴", 0.08, "巳"),      # 救回
        _row("刋", "刊", 0.05, "刊"),      # ref≠claim 但异体 → 救回(异体)
        _row("之", "乏", 0.20, None),      # 无参照
        _row("而", "面", 0.01, "而"),      # 低于阈不算
    ]
    s = osr.summarize(rows, [0.03], strict, loose)["by_lead"]["0.03"]
    assert (s["would_demote"], s["误降"], s["救回"], s["救回(异体)"], s["无参照"]) == (5, 2, 1, 1, 1)
    assert s["净收益"] == -1
    assert s["缺笔形类明细"] == [["𤣥", "玄", 2]]
    assert "𤣥↔玄：2" in osr.render("b", osr.summarize(rows, [0.03], strict, loose))
