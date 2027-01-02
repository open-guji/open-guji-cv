"""去印章底色（`seg/seal_clean`）：只删墨、只动大印的框；没有大印的页逐位不变。"""
import types

import numpy as np
import pytest

from open_guji_cv.seg import seal_clean as SC
from open_guji_cv.products.kinds.columns import PageWindows
from open_guji_cv.steps.column_warp import ColumnWarpStep


class _Dots:
    """假模型：左半张判成印泥，右半张判成字。"""

    def __call__(self, x):
        out = x * 0 + 9.0
        out[..., : x.shape[-1] // 2] = -9.0
        return out


def _page():
    rng = np.random.default_rng(0)
    return np.where(rng.random((900, 1100)) < 0.2, 0, 255).astype(np.uint8)


def test_only_removes_ink_inside_the_box():
    pytest.importorskip("torch")
    g = _page()
    box = (300, 200, 700, 600)
    out = SC.clean_page(g, [box], _Dots())
    assert ((out == g) | ((g == 0) & (out == 255))).all()          # 只删墨，不添墨
    changed = np.argwhere(out != g)
    assert len(changed)
    (y0, x0), (y1, x1) = changed.min(0), changed.max(0)
    assert y0 >= 200 - SC.PAD and x0 >= 300 - SC.PAD and y1 < 600 + SC.PAD and x1 < 700 + SC.PAD
    assert (g == _page()).all()                                     # 不改传进来的图


def test_no_box_no_change():
    g = _page()
    assert (SC.clean_page(g, [], None) == g).all()
    assert (SC.clean_page(g, [(5000, 5000, 5100, 5100)], None) == g).all()


def test_net_shape():
    torch = pytest.importorskip("torch")
    p = SC.keep_prob(SC.build_net().eval(), np.ones((130, 600), np.uint8))
    assert p.shape == (130, 600) and torch.is_tensor(torch.zeros(1)) and ((p >= 0) & (p <= 1)).all()


class _Ctx:
    """只够 `_ink_page` 用的上下文：一页、给定的印。"""

    def __init__(self, seals):
        self._seals, self.book = seals, types.SimpleNamespace(id="b")

    def has_product(self, kind, page):
        return self._seals is not None

    def product(self, kind, page):
        return types.SimpleNamespace(seals=[types.SimpleNamespace(kind=k, bbox=(300, 200, 700, 600)) for k in self._seals])


@pytest.mark.parametrize("seals", [None, [], ["crisp"]])
def test_page_without_big_seal_is_untouched_and_needs_no_model(seals, monkeypatch):
    monkeypatch.setattr(SC, "load", lambda name: pytest.fail("没有压字的大印，不该加载模型"))
    g = _page()
    out, model = ColumnWarpStep()._ink_page(_Ctx(seals), 1, g)
    assert out is g and model == ""


def test_big_seal_is_cleaned_and_recorded(monkeypatch):
    pytest.importorskip("torch")
    monkeypatch.setattr(SC, "load", lambda name: _Dots())
    g, step = _page(), ColumnWarpStep()
    out, model = step._ink_page(_Ctx(["stain"]), 1, g)
    assert model == SC.MODEL and (out != g).any()
    assert step._ink_page(_Ctx(["stain"]), 1, g, "")[0] is g        # 老产物没记模型名，再生列图时也不去
    gray = np.where(g == 0, 40, 200).astype(np.uint8)
    gray[0, :3] = (1, 99, 150)
    assert step._ink_page(_Ctx(["stain"]), 1, gray)[1] == ""        # 灰度页不做


def test_record_only_written_when_cleaned():
    w = PageWindows(page=1, page_size=(10, 10))
    assert "seal_cleaned" not in w.model_dump()
    assert PageWindows(page=1, page_size=(10, 10), seal_cleaned="m").model_dump()["seal_cleaned"] == "m"


def test_kept_columns_are_recorded_and_page_scoped():
    """人点名退回原图的列：记进产物，只让那一页过期。"""
    from open_guji_cv.core import page_params as pp
    from open_guji_cv.steps.column_warp import ColumnWarpParams
    w = PageWindows(page=1, page_size=(10, 10), seal_cleaned="m", seal_kept=[2])
    assert w.cleaned(1) and not w.cleaned(2)
    assert "seal_kept" not in PageWindows(page=1, page_size=(10, 10), seal_cleaned="m").model_dump()
    assert "seal_keep" not in ColumnWarpParams().model_dump()
    p = ColumnWarpParams(seal_keep={2: [], 36: [1, 3]})
    assert pp.page_token("column_warp", p, 2) and pp.page_token("column_warp", p, 36)
    assert pp.page_token("column_warp", p, 5) is None
