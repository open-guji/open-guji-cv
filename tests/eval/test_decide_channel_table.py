"""放行通道金标覆盖表（eval/decide_bench/channel_table.py）：够格／证据不足／有错三档与合计。"""
from open_guji_cv.eval.decide_bench import channel_table as ct


def _rows(rule, outcome, n, s="small-甲"):
    return [{"rule": rule, "outcome": outcome, "_set": s} for _ in range(n)]


def test_three_verdicts_and_totals():
    rows = (_rows("admit:match_ref", "放对", 40) + _rows("admit:iron", "放对", 5)
            + _rows("admit:context", "放对", 30) + _rows("admit:context", "放错字", 1)
            + _rows("review:库 unsure(cov=0.95)", "拦住·首选对", 3) + _rows("review:护栏:x", "拦住·首选错", 2))
    out, by_book, sets = ct.build(rows, 30)
    v = {ch: verdict for ch, n, c, verdict in out}
    assert v["match_ref"] == "够格" and v["iron"] == "证据不足" and v["context"] == "有错"
    assert v["（拦住）"] == "—"
    txt = ct.render(rows, 30)
    assert "放行合计 76（放对 75、放成异体 0、放错字 1）" in txt
    assert "拦住：首选对 3、首选错 2" in txt


def test_variant_admit_is_not_error_but_counts_as_admitted():
    rows = _rows("admit:match_ref", "放对", 29) + _rows("admit:match_ref", "放成异体", 1)
    out, *_ = ct.build(rows, 30)
    assert out[0][3] == "够格"
