"""`scripts/eval_match_bench.py` 读的 3a 参数都还在（CV3 2027-01-01）：0.12.50 把 `max_candidates` 收成常量时漏改这里，
开了库外字判法的书跑 read-3a-e2e 一直崩，没有测试看得见。"""
import re
from pathlib import Path

from open_guji_cv.steps.glyph_match import GlyphMatchParams

SRC = Path(__file__).resolve().parents[2] / "scripts" / "eval_match_bench.py"


def test_params_read_by_match_bench_exist():
    src = SRC.read_text(encoding="utf-8")
    used = set(re.findall(r"(?<![\w.])p\.([a-z_]+)", src))
    missing = sorted(a for a in used if a not in GlyphMatchParams.model_fields and not hasattr(GlyphMatchParams, a))
    assert used and not missing, f"GlyphMatchParams 已没有：{missing}"
