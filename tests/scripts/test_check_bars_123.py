"""scripts/check_bars_123.py：数横与条件 B（合成图，不读真书数据）。"""
import importlib.util
from pathlib import Path

import numpy as np

_p = Path(__file__).resolve().parents[2] / "scripts" / "check_bars_123.py"
_spec = importlib.util.spec_from_file_location("check_bars_123", _p)
cb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cb)


def _img(n_bars: int, speck: int = 0, bar_w: int = 120, bar_h: int = 14):
    g = np.full((256, 256), 255, np.uint8)
    for i in range(n_bars):
        y = 50 + i * 60
        g[y:y + bar_h, 60:60 + bar_w] = 0
    for k in range(speck):
        g[5 + 3 * k % 200:8 + 3 * k % 200, 5 + 10 * k:8 + 10 * k] = 0
    return g


def test_count_and_judge():
    bars, sp = cb.count_bars(_img(3))
    assert len(bars) == 3
    assert cb.judge("二", bars, sp) == "数横疑错"        # 书二、图三横
    assert cb.judge("三", bars, sp) == "横数同书文"
    assert cb.judge("三", *cb.count_bars(_img(2))) == "横少于书文"


def test_shape_filter_drops_noise_and_four_bars():
    assert not cb.shape_ok(*cb.count_bars(_img(4)))                      # 4 横不可能
    assert not cb.shape_ok(*cb.count_bars(_img(2, speck=12)))            # 碎屑多（污渍块）
    assert not cb.shape_ok(*cb.count_bars(_img(2, bar_w=25, bar_h=6)))  # 横太小
    assert cb.judge("一", *cb.count_bars(_img(2, speck=12))) == "横多但形状不过(B)"
