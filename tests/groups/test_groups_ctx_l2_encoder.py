"""文意 L2：编码器加载失败要报出来（2026-10-31）。后面的 CtxOnline 会覆盖 no_encoder 的理由，不报就看不见。"""
import logging


def test_missing_encoder_warns_once(monkeypatch, caplog):
    from open_guji_cv.groups import ctx_l2
    monkeypatch.setattr(ctx_l2, "_encoder", lambda name, rev: None)
    ctx_l2._ENC_WARNED.discard("test/no-such-encoder")
    head = {"encoder": {"name": "test/no-such-encoder"}}
    with caplog.at_level(logging.WARNING, logger="open_guji_cv.groups.ctx_l2"):
        v1 = ctx_l2.judge(head, "左", "右", "日")
        v2 = ctx_l2.judge(head, "左", "右", "日")
    assert v1.why == v2.why == "abstain:no_encoder"
    assert sum("编码器加载失败" in r.getMessage() for r in caplog.records) == 1


def test_missing_encoder_marks_extra_and_strict_raises(monkeypatch):
    import pytest
    from open_guji_cv.groups import ctx_l2
    monkeypatch.setattr(ctx_l2, "_encoder", lambda name, rev: None)
    head = {"encoder": {"name": "test/no-such-encoder"}}
    monkeypatch.delenv("GUJI_CV_L2_STRICT", raising=False)
    assert ctx_l2.judge(head, "左", "右", "日").extra == {"l2_unavailable": True}
    monkeypatch.setenv("GUJI_CV_L2_STRICT", "1")
    with pytest.raises(ctx_l2.EncoderUnavailable):
        ctx_l2.judge(head, "左", "右", "日")


def test_online_keeps_l2_unavailable_mark():
    """CtxOnline 覆盖 no_encoder 的理由后，l2_unavailable 仍在 extra（_ctx_out 保留）。"""
    from open_guji_cv.groups.protocol import GroupVerdict
    from open_guji_cv.groups.methods import _ctx_out
    v = _ctx_out(GroupVerdict(None, why="abstain:empty", via="ctx_llm", extra={"l2_unavailable": True}))
    assert v.extra["l2_unavailable"] is True


def test_l2_unavailable_from_products(tmp_path):
    import json
    from open_guji_cv.eval.decide_bench import d4_evidence as E
    d = tmp_path / "char_decide"
    d.mkdir()
    cell = lambda i, tr: {"id": i, "evidence": {"group": {"solvers": tr}}}      # noqa: E731
    cols = [{"chars": [cell("a", [{"solver": "ctx", "why": "abstain:empty", "via": "ctx:ctx_llm", "l2_unavailable": True}]),
                       cell("b", [{"solver": "ctx", "why": "agree", "via": "ctx:ctx_l2"}]),
                       cell("c", [{"solver": "shape", "why": "agree"}])]}]
    (d / "p001.json").write_text(json.dumps({"char_decide": {"columns": cols}}), encoding="utf-8")
    assert E.l2_metrics([tmp_path]) == {"l2_unavailable": 1, "l2_ran": 1}


def test_strict_off_values(monkeypatch):
    from open_guji_cv.groups import ctx_l2
    monkeypatch.setattr(ctx_l2, "_encoder", lambda name, rev: None)
    monkeypatch.setenv("GUJI_CV_L2_STRICT", "0")
    assert ctx_l2.judge({"encoder": {"name": "x"}}, "左", "右", "日").why == "abstain:no_encoder"
