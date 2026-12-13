"""seed_admit 页头 n_auto／n_review 按各格最终 admit 重算（CV0 12-13，汉书 28 p56、29 p36／p43 多算 1）。"""
from types import SimpleNamespace

from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
from open_guji_cv.steps.seed_admit import _recount


def _ctx():
    logs = []
    return SimpleNamespace(log=logs.append), logs


def _page(n_auto, n_review, n_excluded=1):
    def r(i, admit, doubts=()):
        return AdmitRec(id=f"b:56:{i // 2}:{i % 2}", slot=i % 2, admit=admit, doubts=list(doubts))
    recs = [r(0, True), r(1, True), r(2, False), r(3, False, ["excluded"])]
    return PageAdmit(page=56, n_auto=n_auto, n_review=n_review, n_excluded=n_excluded,
                     columns=[ColumnAdmit(col=0, chars=recs[:2]), ColumnAdmit(col=1, chars=recs[2:])])


def test_drifted_header_recounted():
    ctx, logs = _ctx()
    res = _page(n_auto=3, n_review=0)          # 某一遍多报放行 1：总数不变、页头错位
    _recount(ctx, 56, res)
    assert (res.n_auto, res.n_review, res.n_excluded) == (2, 1, 1)
    assert len(logs) == 1 and "p56" in logs[0]


def test_consistent_header_untouched_and_silent():
    ctx, logs = _ctx()
    res = _page(n_auto=2, n_review=1)
    _recount(ctx, 56, res)
    assert (res.n_auto, res.n_review) == (2, 1) and logs == []
