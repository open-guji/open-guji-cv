"""group_decision 的 `seed` 路径不进指纹、旧口径（路径进指纹）认等价（CV0 2027-01-01，全上古文 001 #33254 迁 git 后整册判过期）。"""
from types import SimpleNamespace as NS

from open_guji_cv.core import engine as E
from open_guji_cv.steps.group_decision import (GroupDecisionParams, legacy_seed_params, seed_fields, seed_path_keys,
                                               strip_seed_paths)


def _seed(models=None, **kw):
    s = {k: "" for k in seed_fields()}
    s.update({"group_flow_models": models or {}, "group_flow_tables": {}, "group_flow_pair_shapes": {},
              "group_flow_book_knn": {}, "group_flow_fingerprint": "m1234"}, **kw)
    return s


def test_path_keys_are_seed_admit_path_params():
    keys = seed_path_keys()
    assert "group_flow_models" in keys and "group_flow_tables" in keys and "group_flow_freq" in keys
    assert "group_flow_fingerprint" not in keys and "group_flow" not in keys


def test_no_path_values_hash_unchanged():
    """没配这些文件的书：新旧口径逐位相同（不让没配文意模型的书过期）。"""
    p = GroupDecisionParams(seed=_seed())
    assert E.params_hash(p) == E.params_hash(p, seed_paths=True)
    assert legacy_seed_params(p, [("/a", "/b")]) == []


def test_path_only_change_keeps_hash():
    a = GroupDecisionParams(seed=_seed({"jys": "/root/.guji-data/main/ws/config/groups/l2model/jys.json"}))
    b = GroupDecisionParams(seed=_seed({"jys": "/root/ws-repo/config/groups/l2model/jys.json"}))
    assert E.params_hash(a) == E.params_hash(b)
    assert E.params_hash(a, seed_paths=True) != E.params_hash(b, seed_paths=True)
    c = GroupDecisionParams(seed=_seed({"jys": "/root/ws-repo/config/groups/l2model/jys.json"}, group_flow_fingerprint="m9999"))
    assert E.params_hash(b) != E.params_hash(c)      # 内容（指纹）变了照样过期
    assert "group_flow_models" not in strip_seed_paths(b.seed) and "group_flow_tables" in strip_seed_paths(b.seed)


def test_legacy_candidates_swap_root_back():
    b = GroupDecisionParams(seed=_seed({"jys": "/root/ws-repo/config/groups/l2model/jys.json"}))
    a = GroupDecisionParams(seed=_seed({"jys": "/root/.guji-data/main/ws/config/groups/l2model/jys.json"}))
    cands = legacy_seed_params(b, [("/root/ws-repo", "/root/.guji-data/main/ws")])
    hs = {E.params_hash(q, seed_paths=True) for q in cands}
    assert E.params_hash(a, seed_paths=True) in hs and E.params_hash(b, seed_paths=True) in hs


def test_engine_accepts_old_path_entry(monkeypatch):
    """旧条目（D1 数据目录路径进指纹）在 git 书仓下按旧口径相符 → 算新鲜（"legacy"）。"""
    from open_guji_cv.core.engine import Engine
    from open_guji_cv.core.step import STEPS
    step = STEPS["group_decision"]
    old = GroupDecisionParams(seed=_seed({"jys": "/root/.guji-data/main/ws/config/groups/l2model/jys.json"}))
    now = GroupDecisionParams(seed=_seed({"jys": "/root/ws-repo/config/groups/l2model/jys.json"}))
    book = NS(id="001", page_kinds={})
    eng = Engine.__new__(Engine)
    eng.book = book
    ups = {"x": "sha"}
    monkeypatch.setattr(eng, "_params", lambda s: now, raising=False)
    monkeypatch.setattr(eng, "upstream_shas", lambda s, pg: ups, raising=False)
    monkeypatch.setattr(E, "_data_root_swaps", lambda b=None: [("/root/ws-repo", "/root/.guji-data/main/ws")])
    monkeypatch.setattr(E, "_page_tokens", lambda *a, **k: {})
    monkeypatch.setattr(E, "has_legacy_form", lambda *a, **k: False)
    import hashlib, json
    ph_old = E.params_hash(old, step.spec.soft_params, step.spec.path_params, seed_paths=True)
    fp_old = hashlib.sha256(json.dumps({**E._self_payload(step, book, ph_old), "upstream": ups}, sort_keys=True).encode()).hexdigest()[:24]
    fp_new, _, _ = eng.fingerprint(step, 1)
    assert fp_new != fp_old
    assert eng.fp_match(step, 1, NS(fingerprint=fp_new), fp_new) == "new"
    assert eng.fp_match(step, 1, NS(fingerprint=fp_old), fp_new) == "legacy"
    assert eng.fp_match(step, 1, NS(fingerprint="zz"), fp_new) is None
