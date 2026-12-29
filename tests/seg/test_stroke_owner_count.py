"""该是「一二三」的格直接数横（`stroke_owner.reassign` 的 `bar_count`，2026-12-29）。认字用假的，故意让它偏错。"""
import numpy as np

from open_guji_cv.ops import stroke_moves_gen as gen
from open_guji_cv.seg import stroke_owner as SO

P = 100.0


def _own(h, *parts):
    """parts：(格, y0, y1, x0, x1)"""
    own = np.full((h, 120), -1, np.int16)
    for i, y0, y1, x0, x1 in parts:
        own[y0:y1, x0:x1] = i
    return own


def _read(glyphs):
    return [("三", .9)] * len(glyphs)


def _like(p_up_old, p_up_new):
    """上格（该是「士」一类的字）：高的那种分法像 p_up_old，矮的像 p_up_new；「三」不管怎么分都说不像。"""
    def like(glyphs, chars):
        return [{"十": p_up_old if g.shape[0] > 75 else p_up_new, "三": .02} for g in glyphs]
    return like


def test_count_beats_a_model_that_cannot_read_three():
    """「十｜三」的顶横划在「十」里：认字模型认不出「三」，数横数得出。"""
    own = _own(300, (0, 10, 70, 30, 90), (0, 84, 92, 45, 75), (1, 108, 116, 45, 75), (1, 134, 144, 20, 100))
    mv = SO.reassign(own, 2, P, _read, [{"十"}, {"三"}], _like(.05, .9))
    assert mv and mv.moved == [0] and mv.fits[1] == (SO.COUNT_P[1], SO.COUNT_P[0])
    assert SO.by_ref(mv, {0: "十", 1: "三"})


def test_right_count_stays():
    own = _own(300, (0, 10, 92, 30, 90), (1, 110, 118, 45, 75), (1, 124, 132, 45, 75), (1, 150, 160, 20, 100))
    assert SO.reassign(own, 2, P, _read, [{"十"}, {"三"}], _like(.5, .9)) is None


def test_frame_line_at_the_tail_is_not_counted():
    """末格「三」连着没抹净的版框线：两道横加一道框线不算三。"""
    own = _own(330, (0, 10, 70, 30, 90), (0, 84, 92, 45, 75), (1, 108, 116, 45, 75), (1, 134, 146, 20, 100), (1, 190, 197, 2, 118))
    mv = SO.reassign(own, 2, P, _read, [{"十"}, {"三"}], _like(.05, .9))
    assert mv and mv.moved == [0] and mv.fits[1] == (SO.COUNT_P[1], SO.COUNT_P[0])


def test_bar_between_the_legs_is_its_own_piece():
    """「人｜三」：顶横伸进「人」两脚之间，行上叠着也单独算一截。"""
    own = np.full((300, 120), -1, np.int16)
    for y in range(10, 90):
        d = int((y - 10) * .6)
        own[y, max(0, 60 - d - 4):60 - d + 4] = 0
        own[y, 60 + d - 4:60 + d + 4] = 0
    own[78:86, 45:75] = 0
    own[108:116, 45:75] = 1
    own[134:144, 20:100] = 1
    assert len([s for s in SO.strokes(own, 2, P) if s.cell == 0]) == 1
    assert len([s for s in SO.strokes(own, 2, P, {0}) if s.cell == 0]) == 2


def test_unreachable_count_falls_back_to_the_model():
    """怎么分都凑不出三道横：数横不作数，仍看认字模型。"""
    own = _own(300, (0, 10, 70, 30, 90), (1, 108, 116, 45, 75), (1, 134, 144, 20, 100), (1, 150, 220, 40, 80))
    mv = SO.reassign(own, 2, P, _read, [{"十"}, {"三"}], _like(.5, .5))
    assert mv is None or 1 not in mv.fits or mv.fits[1] != (SO.COUNT_P[1], SO.COUNT_P[0])


def test_frame_guard_uses_ink_direction():
    """折线改了、直线只动一行时，看墨往哪边划，不看直线往哪边挪。"""
    from types import SimpleNamespace as NS
    cells = [NS(slot=1, sub=None, y0=0, y1=100), NS(slot=2, sub=None, y0=100, y1=200)]
    lines = [{"slot": 1, "y": 101.0, "was": 100.0}]
    assert gen.frame_as_bar(cells, cells, lines, ["平", "二"])
    assert not gen.frame_as_bar(cells, cells, lines, ["平", "二"], {1: False})


def test_note_frame_line_is_measured_by_the_half_column():
    """夹注行窄：框线只有半行宽，按行宽认；史記 02:120:7「居三」。"""
    own = _own(330, (0, 10, 70, 15, 75), (0, 84, 92, 30, 60), (1, 108, 116, 30, 60), (1, 134, 146, 12, 80), (1, 190, 197, 6, 84))
    kw = dict(want=[{"十"}, {"三"}], like=_like(.05, .9))
    assert SO.reassign(own, 2, 115.0, _read, width=90, **kw).fits[1] == (SO.COUNT_P[1], SO.COUNT_P[0])


def test_yue_and_ri_are_one_shape():
    assert "日" in gen.same_words("曰") and "曰" in gen.same_words("日")


def test_ruling_follows_the_cell_whose_bar_comes_back():
    """后漢書 17:5:8:18：这格裁过「三」，主切法缺顶横。补回顶横后框高了，备选那遍按框认不到裁定——裁的正是整理本字就照抄；裁成别的字的不抄。"""
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
    from open_guji_cv.steps.seed_admit_altcut import _stroke_ruling_kept, keep_unmoved

    def page(**kw):
        return PageAdmit(page=5, n_auto=0, n_review=0, columns=[ColumnAdmit(col=8, chars=[AdmitRec(id="17:5:8:18", slot=18, **kw)])])
    main = page(admit=True, char="三", channel="human", provenance="human")
    alt = page(admit=False, char=None, channel=None)
    assert keep_unmoved(alt, main, {8: {"17", "18"}}, {8: {"17": "民", "18": "三"}}) == 1
    assert alt.columns[0].chars[0].char == "三" and alt.columns[0].chars[0].admit
    wrong = page(admit=True, char="二", channel="human", provenance="human")
    alt = page(admit=False, char=None, channel=None)
    assert keep_unmoved(alt, wrong, {8: {"17", "18"}}, {8: {"18": "三"}}) == 0 and alt.columns[0].chars[0].char is None
    r = wrong.columns[0].chars[0]
    assert not _stroke_ruling_kept(r, {"18"}, {"18": "三"}) and _stroke_ruling_kept(r, {"17"}, None)
