"""`solo_circle_rival`：match_solo 系放行字不是圈、库第二名是圈且分差<0.02 → 不放行（汉书放行「宋」、图是空心圆圈 17 格，CV4 12-25）。"""
import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_match, write_product
from open_guji_cv.core.step import STEPS
from open_guji_cv.steps.seed_admit import SeedAdmitParams, _LANE_HARD, _solo_circle_rival
from open_guji_cv.steps.seed_admit_params import _DUMP_DROP_HASH


class _R:
    def __init__(self, cands, char=None, verdict="unsure"):
        self.candidates, self.char, self.verdict = cands, char, verdict


def test_helper_blocks_nonCircle_with_close_circle_second():
    assert _solo_circle_rival(_R([("宋", 0.9910), ("○", 0.9800)], char="宋", verdict="same"))
    assert _solo_circle_rival(_R([("宋", 0.9910), ("○", 0.9800)]))                      # 非 same：取 top1
    assert _solo_circle_rival(_R([("宋", 0.9905), ("〇", 0.9901)]))
    assert _solo_circle_rival(_R([("宋", 0.9905), ("○", 0.9903), ("木", 0.9)]))


def test_helper_not_blocked():
    assert not _solo_circle_rival(_R([("○", 0.9910), ("宋", 0.9800)]))                  # 放行字是圈：对的，不拦
    assert not _solo_circle_rival(_R([("宋", 0.9990), ("○", 0.9700)]))                  # 分差够大
    assert not _solo_circle_rival(_R([("宋", 0.9990), ("木", 0.9980), ("○", 0.9700)]))  # 第二名不是圈
    assert not _solo_circle_rival(_R([("宋", 0.9990)]))                                 # 没有第二名
    assert not _solo_circle_rival(_R([]))
    assert not _solo_circle_rival(_R([("宋", 0.9990), ("○", 0.9800)]), gap=0.01)       # 线可调：差 0.019 ≥ 0.01


def test_default_on_and_hard_and_not_in_hash():
    assert SeedAdmitParams().solo_circle_rival is True
    assert "solo_circle_rival" in _LANE_HARD
    drop = {k for cond, keys in _DUMP_DROP_HASH if cond(SeedAdmitParams()) for k in keys}
    assert "solo_circle_rival" in drop
    drop = {k for cond, keys in _DUMP_DROP_HASH if cond(SeedAdmitParams(solo_circle_rival=False)) for k in keys}
    assert "solo_circle_rival" not in drop
    assert SeedAdmitParams(solo_circle_rival=False).model_dump()["solo_circle_rival"] is False


def _run(tmp_path, monkeypatch, cands, params=None, page=20, col=3, slot=5):
    ctx = make_ctx(tmp_path, make_book("tbook"), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", page, glyph_match=page_match(
        page, "tbook", col=col, recs=[dict(slot=slot, verdict="same", cov=cands[0][1], wmax=1.4, char=cands[0][0], candidates=cands)]))
    ctx.params["char_decide"] = SeedAdmitParams(**{"shadow_veto": False, "patch_missing": "skip",
                                                   "solo_coord_dissent": False, **(params or {})})
    (c,) = STEPS["char_decide"].run_page(ctx, page)["char_decide"].columns
    (r,) = c.chars
    return r


def test_e2e_blocks_then_off_restores(tmp_path, monkeypatch):
    """分差 0.018（<0.02）、第二名○分 0.975（<0.98，不触现有的异义对手闸）：旧行为放行，新闸拦。"""
    c = [("宋", 0.9930), ("○", 0.9750)]
    r = _run(tmp_path, monkeypatch, c)
    assert not r.admit and "solo_circle_rival" in r.doubts, (r.channel, r.doubts)
    r = _run(tmp_path, monkeypatch, c, {"solo_circle_rival": False})
    assert r.admit and r.channel == "match_solo" and r.char == "宋"
    # 分差够大：照放
    r = _run(tmp_path, monkeypatch, [("宋", 0.9990), ("○", 0.9600)])
    assert r.admit and r.channel == "match_solo"
