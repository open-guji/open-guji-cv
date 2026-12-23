"""文意 L2：编码器加载失败要报出来（2026-10-31）。后面的 CtxOnline 会覆盖 no_encoder 的理由，不报就看不见。"""
import logging


def test_missing_encoder_warns_once(monkeypatch, caplog):
    from open_guji_cv.groups import ctx_l2
    monkeypatch.setattr(ctx_l2, "_encoder", lambda name, rev: None)
    ctx_l2._ENC_WARNED.discard("test/no-such-encoder")
    head = {"encoder": {"name": "test/no-such-encoder"}}
    monkeypatch.setenv("GUJI_CV_L2_STRICT", "0")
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
    monkeypatch.setenv("GUJI_CV_L2_STRICT", "0")
    assert ctx_l2.judge(head, "左", "右", "日").extra == {"l2_unavailable": True}
    monkeypatch.setenv("GUJI_CV_L2_STRICT", "1")
    with pytest.raises(ctx_l2.EncoderUnavailable):
        ctx_l2.judge(head, "左", "右", "日")


def test_missing_encoder_raises_by_default(monkeypatch):
    """12-22 起缺省就报错（本页失败、单子退单），不再悄悄弃权：cc-C-1／cc-C-19 torch 2.16 读不了官方旧 .bin。"""
    import pytest
    from open_guji_cv.groups import ctx_l2
    monkeypatch.setattr(ctx_l2, "_encoder", lambda name, rev: None)
    monkeypatch.delenv("GUJI_CV_L2_STRICT", raising=False)
    with pytest.raises(ctx_l2.EncoderUnavailable, match="GUJI_CV_L2_STRICT=0"):
        ctx_l2.judge({"encoder": {"name": "test/no-such-encoder"}}, "左", "右", "日")


def test_load_error_reason_is_reported(monkeypatch):
    """加载异常的原因（如 UnpicklingError）进报错文本，执行机日志一眼看出是 torch 读不了旧 .bin。"""
    import pytest
    from open_guji_cv.groups import ctx_l2

    class Boom(ctx_l2.Encoder):
        def __init__(self, *a, **k):
            raise RuntimeError("Cannot use weights_only=True with a checkpoint that is not in the zipfile format")
    monkeypatch.setattr(ctx_l2, "Encoder", Boom)
    ctx_l2._encoder.cache_clear()
    monkeypatch.delenv("GUJI_CV_L2_STRICT", raising=False)
    try:
        with pytest.raises(ctx_l2.EncoderUnavailable, match="zipfile"):
            ctx_l2.judge({"encoder": {"name": "test/boom", "revision": "r"}}, "左", "右", "日")
    finally:
        ctx_l2._encoder.cache_clear()


def test_siku_encoder_prefers_safetensors_shards(monkeypatch, tmp_path):
    """SikuRoBERTa@bb25260d 且本机有 R2 分片：编码器从分片目录读（不碰官方旧 .bin）；别的编码器、别的 revision 不改道。"""
    import sys
    import types
    from open_guji_cv.groups import ctx_l2
    from open_guji_cv.utils import siku_weights as W
    monkeypatch.setattr(W, "local_dir", lambda: tmp_path)
    monkeypatch.delenv("GUJI_CTX_ENCODER_DIR", raising=False)
    seen = []

    class Fake:
        @staticmethod
        def from_pretrained(src, **kw):
            seen.append((src, kw))
            return types.SimpleNamespace(eval=lambda: None)
    fake_tf = types.SimpleNamespace(AutoModelForMaskedLM=Fake, AutoTokenizer=Fake)
    monkeypatch.setitem(sys.modules, "transformers", fake_tf)
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace())
    ctx_l2.Encoder(W.NAME, W.REVISION)
    assert seen and all(src == str(tmp_path) and kw == {} for src, kw in seen)
    seen.clear()
    ctx_l2.Encoder(W.NAME, "63a5aed2")
    assert all(src == W.NAME and kw == {"revision": "63a5aed2"} for src, kw in seen)
    assert W.for_encoder("other/model", W.REVISION) is None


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
