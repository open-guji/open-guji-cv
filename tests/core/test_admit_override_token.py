# -*- coding: utf-8 -*-
"""书仓放行钩子 `admit_override.py` 进指纹（`core/admit_override_token.py`）：有脚本的册才加键，旧条目按名单认等价。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest
from helpers import make_book

from open_guji_cv.core import admit_override_token as T
from open_guji_cv.core import engine as E
from open_guji_cv.core import workspace as W
from open_guji_cv.core.step import STEPS


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "workspace_root", lambda *a, **k: tmp_path)
    return tmp_path


def _payload(sid):
    st = STEPS[sid]
    return E._self_payload(st, make_book(), E.params_hash(st.spec.params(), st.spec.soft_params, st.spec.path_params))


def test_no_script_no_key(ws):
    assert T.PAYLOAD_KEY not in _payload("char_decide")


def test_key_only_on_char_decide_and_follows_content(ws):
    f = ws / T.OVERRIDE_FILENAME
    f.write_text("A", encoding="utf-8")
    a = _payload("char_decide")[T.PAYLOAD_KEY]
    assert a == f"{T.override_fingerprint(ws)}.r{T.HOOK_REV}"
    assert T.PAYLOAD_KEY not in _payload("align_ref")
    f.write_text("B", encoding="utf-8")
    assert _payload("char_decide")[T.PAYLOAD_KEY] != a


def _engine(monkeypatch):
    st = STEPS["char_decide"]
    eng = E.Engine.__new__(E.Engine)
    eng.book = make_book()
    p = st.spec.params()
    monkeypatch.setattr(eng, "_params", lambda s: p, raising=False)
    monkeypatch.setattr(eng, "upstream_shas", lambda s, pg: {"x": "sha"}, raising=False)
    monkeypatch.setattr(E, "_page_tokens", lambda *a, **k: {})
    return eng, st


def test_old_entry_fresh_only_for_listed_script(ws, monkeypatch):
    eng, st = _engine(monkeypatch)
    old, _, _ = eng.fingerprint(st, 1)                       # 没有键的旧口径
    f = ws / T.OVERRIDE_FILENAME
    f.write_text("A", encoding="utf-8")
    now, _, _ = eng.fingerprint(st, 1)
    assert now != old
    assert eng.fp_match(st, 1, NS(fingerprint=old), now) is None          # 不在名单：过期
    monkeypatch.setattr(T, "LEGACY_SHAS", frozenset({T.override_fingerprint(ws)}))
    assert eng.fp_match(st, 1, NS(fingerprint=old), now) == "legacy"
    assert eng.fp_match(st, 1, NS(fingerprint="zz"), now) is None
    f.write_text("B", encoding="utf-8")                                    # 名单里的脚本一改：过期
    now2, _, _ = eng.fingerprint(st, 1)
    assert eng.fp_match(st, 1, NS(fingerprint=old), now2) is None
    assert eng.fp_match(st, 1, NS(fingerprint=now), now2) is None
