"""文意判字缓存 `feedback/wenyi.py`（2026-11-30，CV3）：键、每次采样都存、提示版本名要登记、不算钉。全部自造数据。"""
from __future__ import annotations

import pytest

from open_guji_cv.core.event_files import RevGate
from open_guji_cv.feedback import wenyi as W
from open_guji_cv.feedback.events import counts_as_pin, event_level

PS = W.prompt_sha("按文意判目标格是什么字……")
REG = frozenset({"wenyi-o1", "wenyi-s1"})


def _samples(*pairs, ver="wenyi-o1"):
    return [W.sample(char=c, conf=f, model="claude-opus", wenyi_ver=ver, prompt_sha=PS, mode=m) for m, c, f in pairs]


def _put(st, **kw):
    a = dict(vol="046", u=31371, left="雖", right="籍没", group="jys", cands="己已巳",
             samples=_samples(("text", "已", 0.95), ("vis", "已", 0.93)), state="settled", char="已", conf=0.93,
             model="claude-opus", wenyi_ver="wenyi-o1", prompt_sha=PS, notes=W.ai_notes("雖已籍没，已然义"), registered=REG)
    a.update(kw)
    return st.put(**a)


def test_roundtrip_and_key(tmp_path):
    st = W.WenyiStore(tmp_path)
    p = _put(st)
    assert p["schema"] == W.SCHEMA and p["source"] == "llm" and p["low_conf"] is False
    st2 = W.WenyiStore(tmp_path)
    sha = W.ctx_sha("雖", "籍没")
    hit = st2.lookup("046", 31371, sha, "claude-opus", PS)
    assert hit["char"] == "已" and len(hit["samples"]) == 2 and hit["ai_notes"]["line"] == "雖已籍没，已然义"
    # 五样有一样不同就不命中，不回退
    assert st2.lookup("046", 31371, W.ctx_sha("雖", "籍"), "claude-opus", PS) is None
    assert st2.lookup("046", 31371, sha, "claude-sonnet", PS) is None
    assert st2.lookup("046", 31371, sha, "claude-opus", W.prompt_sha("别的提示")) is None
    assert st2.lookup("031", 31371, sha, "claude-opus", PS) is None
    assert (tmp_path / W.SUBDIR).is_dir() and not (tmp_path / "rulings").exists() and not (tmp_path / "events").exists()


def test_every_sample_kept_and_votes(tmp_path):
    st = W.WenyiStore(tmp_path)
    ss = _samples(("text", "已", 0.8), ("vis", "己", 0.75), ("comb", "己", 0.85), ("text", None, None))
    p = _put(st, samples=ss, state="llm_lowconf", char="己", conf=None)
    assert p["low_conf"] is True and len(p["samples"]) == 4
    assert W.votes(p) == {"已": 1, "己": 2}


def test_later_record_wins_and_lookup_cell(tmp_path):
    st = W.WenyiStore(tmp_path)
    _put(st, ts="2026-11-30T01:00:00Z", batch="a")
    _put(st, state="pending", char=None, conf=None, ts="2026-11-30T02:00:00Z", batch="b")
    st2 = W.WenyiStore(tmp_path)
    assert st2.lookup("046", 31371, W.ctx_sha("雖", "籍没"), "claude-opus", PS)["state"] == "pending"
    assert [p["state"] for p in st2.lookup_cell("046", 31371)] == ["pending", "settled"]
    assert st2.cache_pin() and W.WenyiStore(tmp_path / "empty").cache_pin() == ""


def test_wenyi_ver_must_be_registered(tmp_path):
    st = W.WenyiStore(tmp_path)
    with pytest.raises(ValueError, match="没登记"):
        _put(st, wenyi_ver="wenyi-x9")
    with pytest.raises(ValueError, match="没登记"):
        _put(st, samples=_samples(("text", "已", 0.9), ver="野版本"))
    with pytest.raises(ValueError, match="没登记"):           # 缺省读 ver_equiv.yaml；文件不在＝一个都没登记
        _put(st, registered="check")
    (tmp_path / "rulings").mkdir()
    (tmp_path / "rulings" / "ver_equiv.yaml").write_text(
        "equiv:\n  - {from: old-1, to: wenyi-s1}\nvoid:\n  - ctx-wenyi-1\nwenyi_prompts:\n  - wenyi-o1\n", encoding="utf-8")
    assert W.registered_vers(tmp_path) == {"old-1", "wenyi-s1", "ctx-wenyi-1", "wenyi-o1"}
    _put(st, registered="check")
    _put(st, wenyi_ver="随便", samples=_samples(("text", "已", 0.9), ver="随便"), registered=None)   # 显式不核


def test_bad_records_rejected(tmp_path):
    st = W.WenyiStore(tmp_path, persist=False)
    with pytest.raises(ValueError):
        _put(st, state="ok")
    with pytest.raises(ValueError):
        _put(st, samples=[])
    with pytest.raises(ValueError):
        _put(st, char=None)
    with pytest.raises(ValueError):
        W.ai_notes("字" * 41)
    with pytest.raises(ValueError):
        _put(st, notes={"detail": "没有一句话"})
    assert not (tmp_path / W.SUBDIR).exists()


def test_not_a_pin_and_gate_exempt(tmp_path):
    st = W.WenyiStore(tmp_path)
    _put(st)
    ev = next(iter(st.log.iter_all(raw=True)))
    assert ev.kind == W.KIND and ev.actor == "model" and ev.target.unit == W.TARGET_UNIT and ev.target.key == "046:u31371"
    assert ev.target.page is None and ev.target.book is None       # 键不被当成页:列:格号解析
    assert event_level(ev) is None and not counts_as_pin(ev)
    # 键里没有页号：换图源 rev 闸不拦（不用进 GATE_EXEMPT_KINDS，event_files.py 在 decide_gate 的 code_deps 里，不动它）
    assert RevGate().admits(ev.kind, ev.target.model_dump()) is True


def test_other_schema_not_read(tmp_path):
    st = W.WenyiStore(tmp_path)
    _put(st)
    f = next((tmp_path / W.SUBDIR).glob("*.jsonl"))
    f.write_text(f.read_text(encoding="utf-8").replace(W.SCHEMA, "wenyi-cache/0"), encoding="utf-8")
    assert W.WenyiStore(tmp_path).lookup_cell("046", 31371) == []


def test_open_store_reuses_until_files_change(tmp_path):
    _put(W.WenyiStore(tmp_path))
    a = W.open_store(tmp_path)
    assert W.open_store(tmp_path) is a and len(a.lookup_cell("046", 31371)) == 1
    _put(W.WenyiStore(tmp_path), u=5, batch="b2")
    b = W.open_store(tmp_path)
    assert b is not a and len(b.lookup_cell("046", 5)) == 1


def _col(col, cells):
    return {"col": col, "chars": [{"id": f"v:1:{col}:{s}{sub}", "slot": s, "sub": sub or None, "char": ch} for s, sub, ch in cells]}


def test_reading_order_and_context():
    # 第 1 列：正文 甲，双行小注 a 行「乙丙」b 行「丁戊」，再正文 己；第 2 列：庚、没字、辛
    p1 = [_col(2, [(1, "", "庚"), (2, "", None), (3, "", "辛")]),
          _col(1, [(1, "", "甲"), (2, "a", "乙"), (2, "b", "丁"), (3, "a", "丙"), (3, "b", "戊"), (4, "", "己")])]
    assert "".join(c for _, c in W.reading_order(p1)) == "甲乙丙丁戊己庚□辛"
    p0 = [_col(1, [(1, "", "前")])]
    p0[0]["chars"][0]["id"] = "v:0:1:1"
    assert W.context([p0, p1], "v:1:1:4") == ("前甲乙丙丁戊", "庚□辛")
    assert W.context([p0, p1], "1:1:4", n=2) == ("丁戊", "庚□")          # 去掉册的后半也认
    assert W.context([p1], "9:9:9") is None
    assert W.CTX_N == 70


def test_reading_order_accepts_objects():
    from types import SimpleNamespace as NS
    cols = [NS(col=1, chars=[NS(id="v:1:1:1", slot=1, sub=None, char="天"), NS(id="v:1:1:2", slot=2, sub=None, char=None)])]
    assert W.reading_order(cols) == [("v:1:1:1", "天"), ("v:1:1:2", "□")]


def test_ctx_seen_kept_but_not_in_key(tmp_path):
    st = W.WenyiStore(tmp_path)
    p = _put(st, ctx_seen={"left": "前页的字雖", "right": "籍没後页的字", "n": 70})
    assert p["ctx_seen"]["left"] == "前页的字雖" and p["ctx"]["sha"] == W.ctx_sha("雖", "籍没")
    hit = W.WenyiStore(tmp_path).lookup("046", 31371, W.ctx_sha("雖", "籍没"), "claude-opus", PS)
    assert hit["ctx_seen"]["n"] == 70
    assert "ctx_seen" not in _put(W.WenyiStore(tmp_path / "b"))
    assert "migrated_from" not in p and _put(W.WenyiStore(tmp_path / "c"), migrated_from="wenyi-cache/1")["migrated_from"] == "wenyi-cache/1"


def test_stable_maps_anchored_and_ok():
    """对位字只在页锚定时用；3a 首位只收 ok 的列（与 seed_admit 读口同条件）。"""
    al = {"anchored": True, "chars": [{"id": "1:1:1:1", "align_char": "雖"}, {"id": "1:1:1:2", "align_char": ""}, {"id": "1:1:1:3", "align_char": None}]}
    mt = {"columns": [{"ok": True, "chars": [{"id": "1:1:1:1", "candidates": [["睢", 0.9]]}, {"id": "1:1:1:2", "candidates": [["已", 0.9], ["己", 0.8]]},
                                              {"id": "1:1:1:3", "candidates": []}]},
                      {"ok": False, "chars": [{"id": "1:1:2:1", "candidates": [["籍", 0.9]]}]}]}
    ref, top = W.stable_maps(al, mt)
    assert ref == {"1:1:1:1": "雖"} and top == {"1:1:1:1": "睢", "1:1:1:2": "已"}
    cof = W.stable_char_of(ref, top)
    assert [cof(f"1:1:1:{i}") for i in (1, 2, 3)] == ["雖", "已", None] and cof("1:1:2:1") is None
    assert W.stable_maps({**al, "anchored": False}, mt)[0] == {} and W.stable_maps(None, None) == ({}, {})

    class O:                                             # 产物对象也行
        def __init__(self, **k):
            self.__dict__.update(k)
    ref, top = W.stable_maps(O(anchored=True, chars=[O(id="a", align_char="雖")]), O(columns=[O(ok=True, chars=[O(id="a", candidates=[("睢", 0.9)])])]))
    assert ref == {"a": "雖"} and top == {"a": "睢"}
