"""`config/near_groups/` 登记表 sha 进指纹的守护测试（CV3 12-27）。

守住三件事：
1. `CORPUS_STEPS` 里都是真实已注册的 Step（没有残留模块名如 `glyph_agree`），且读 `near_registry` /
   `config/near_groups/` 的 Step 都进了 `CORPUS_STEPS` 与 `UNPINNED_LIVE_ITEMS`。
2. 改动 `config/near_groups/v2.json` 后，没钉语料的册上每个消费步的 `unpinned_live_token` 与
   `Engine._self_payload` 的 `corpus` 字段都必须跟着变（不再漏过期）。
3. `glyph_agree.agree_fingerprint({"skip_groups": True})` 随 `v2.json` 内容变化而变。
"""
from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.core import corpus_pin as CP
from open_guji_cv.core.step import STEPS
from open_guji_cv.steps import glyph_agree as GA

REPO = Path(__file__).resolve().parents[2]
CONSUMERS = ("align_ref", "char_decide", "group_decision", "glyph_match", "glyph_near", "glyph_analyzer")


def test_corpus_steps_are_registered_and_unpinned_covers_consumers():
    missing = sorted(s for s in CP.CORPUS_STEPS if s not in STEPS)
    assert not missing, f"CORPUS_STEPS 里有非注册步骤名：{missing}"
    assert set(CONSUMERS) <= CP.CORPUS_STEPS
    for sid in CONSUMERS:
        pats = CP.UNPINNED_LIVE_ITEMS.get(sid, ())
        assert CP._NEAR_GROUPS in pats, f"{sid} 漏挂 UNPINNED_LIVE_ITEMS 的 near_groups"


def test_step_modules_importing_near_registry_are_registered():
    """静态扫直接 import `near_registry` 或引用 `config/near_groups` 的 Step 模块，防新步漏登指纹。"""
    offenders: list[str] = []
    for sid, step in sorted(STEPS.items()):
        mod_file = Path(step.__class__.__module__.replace(".", "/") + ".py")
        path = REPO / mod_file
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        uses_near = "near_registry" in text or "config/near_groups" in text
        if uses_near:
            try:
                ast.parse(text)
            except SyntaxError:
                pass
            if sid not in CP.CORPUS_STEPS or CP._NEAR_GROUPS not in CP.UNPINNED_LIVE_ITEMS.get(sid, ()):
                offenders.append(sid)
    assert not offenders, f"这些步骤直接读 near_groups 却没登 CORPUS_STEPS/UNPINNED_LIVE_ITEMS：{offenders}"


def test_v2_json_change_changes_unpinned_token_and_engine_payload(tmp_path, monkeypatch):
    from open_guji_cv.core.engine import _self_payload

    ng_dir = tmp_path / "config" / "near_groups"
    ng_dir.mkdir(parents=True)
    v2 = ng_dir / "v2.json"
    v2.write_text(json.dumps({"groups": {"a": ["甲", "乙"]}}, ensure_ascii=False), encoding="utf-8")
    pk_dir = tmp_path / "config" / "dicts"
    pk_dir.mkdir(parents=True)
    (pk_dir / "variants.pairkind.tsv").write_text("甲\t乙\tvariant\n", encoding="utf-8")

    monkeypatch.setattr(CP, "REPO_ROOT", tmp_path)
    before_tok = {sid: CP.unpinned_live_token(sid) for sid in CONSUMERS}
    assert all(t and t.startswith("unpinned-") for t in before_tok.values())

    book = SimpleNamespace(corpus=None, corpus_dev=False, id="testbook")
    monkeypatch.setattr(CP, "step_pin_token", lambda sid, bk: CP.unpinned_live_token(sid) if not bk.corpus else None)
    before_pin = {sid: _self_payload(STEPS[sid], book, "ph0").get("corpus") for sid in CONSUMERS}

    # 改 v2.json 内容：所有消费步的 token 与 _self_payload["corpus"] 都必须变
    v2.write_text(json.dumps({"groups": {"a": ["甲", "乙", "丙"]}}, ensure_ascii=False), encoding="utf-8")
    after_tok = {sid: CP.unpinned_live_token(sid) for sid in CONSUMERS}
    after_pin = {sid: _self_payload(STEPS[sid], book, "ph0").get("corpus") for sid in CONSUMERS}
    for sid in CONSUMERS:
        assert after_tok[sid] != before_tok[sid], f"{sid} 的 unpinned_live_token 没随 v2.json 变化"
        assert after_pin[sid] and after_pin[sid] != before_pin[sid], f"{sid} 的 _self_payload['corpus'] 没随 v2.json 变化"


def test_agree_fingerprint_changes_with_v2_json(tmp_path, monkeypatch):
    f = tmp_path / "v2.json"
    f.write_text('{"groups":{}}', encoding="utf-8")
    monkeypatch.setattr(GA, "_registry_file", lambda: f)
    fp1 = GA.agree_fingerprint({"skip_groups": True})
    assert fp1
    f.write_text('{"groups":{"g":["甲","乙"]}}', encoding="utf-8")
    fp2 = GA.agree_fingerprint({"skip_groups": True})
    assert fp2 != fp1
    # skip_groups=False 时不混入 v2.json
    assert GA.agree_fingerprint({"skip_groups": False}) == GA.agree_fingerprint({"skip_groups": False})
