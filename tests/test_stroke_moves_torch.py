# -*- coding: utf-8 -*-
"""缺 torch：笔画归属出表直接报错，不出空表；整链起跑前预检也点名。"""
import pytest

from open_guji_cv import preflight
from open_guji_cv.clustering import cnn_candidates as CNN
from open_guji_cv.ops import stroke_moves_gen as G


def test_reader_raises_without_torch(monkeypatch):
    monkeypatch.setattr(CNN, "require_checkpoint", lambda cnn: None)
    monkeypatch.setattr(CNN.CnnCandidates, "available", property(lambda self: False))
    with pytest.raises(RuntimeError, match="torch"):
        G.reader()


@pytest.mark.parametrize("on,steps,named", [
    (True, ["row_segment", "align_ref", "char_decide"], True),
    (False, ["row_segment", "align_ref", "char_decide"], False),
    (True, ["row_segment"], False),
])
def test_preflight_names_stroke_moves(monkeypatch, on, steps, named):
    monkeypatch.setattr(preflight, "_have", lambda m: m != "torch")
    monkeypatch.setattr(preflight, "_params", lambda eng, step, key: on if key == "stroke_moves" else None)
    monkeypatch.setattr(preflight, "_cv2_version_mismatch", lambda eng, steps: None)
    assert any("笔画归属" in m for m in preflight.check(None, steps)) is named
