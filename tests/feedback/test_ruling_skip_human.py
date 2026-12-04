"""评测口径 `vis_ruling_skip_human`：裁定库里人判的裁定（actor=user／level=human）一律不读，AI 判的照读；缺省关、不进参数 dump。"""
import json

from open_guji_cv.feedback.rulings import RulingStore, is_human_ruling, ruling_level, skip_in_eval, payload_level
from open_guji_cv.steps.seed_admit import SeedAdmitParams


def _put(root, left, char, human_by=None, u=None):
    return RulingStore(root).put("O", "ctx-m1", left, "學而", char=char, conf="high", why="", model="m",
                                 cell="vol01:1:1:1", u=u, human_by=human_by)


def test_default_reads_human(tmp_path):
    _put(tmp_path, "子", "曰", human_by="Sheldon")
    assert RulingStore(tmp_path).get("O", "ctx-m1", "子", "學而")["char"] == "曰"


def test_skip_human_ignores_human_keeps_ai(tmp_path):
    _put(tmp_path, "子", "曰", human_by="Sheldon", u=5)
    _put(tmp_path, "父", "日")
    st = RulingStore(tmp_path, skip_human=True)
    assert st.get("O", "ctx-m1", "子", "學而") is None
    assert st.get_by_u("O", "ctx-m1", "vol01", 5, "子", "學而") is None if st.has_u() else True
    assert st.get("O", "ctx-m1", "父", "學而")["char"] == "日"


def test_skip_human_same_key_human_overrides_ai_is_hidden(tmp_path):
    _put(tmp_path, "子", "日")
    _put(tmp_path, "子", "曰", human_by="Sheldon")       # 后到的人判覆盖 AI：评测口径要读回 AI 那条
    assert RulingStore(tmp_path).get("O", "ctx-m1", "子", "學而")["char"] == "曰"
    assert RulingStore(tmp_path, skip_human=True).get("O", "ctx-m1", "子", "學而")["char"] == "日"


def test_put_in_skip_mode_does_not_index_human_but_persists(tmp_path):
    st = RulingStore(tmp_path, skip_human=True)
    st.put("O", "ctx-m1", "子", "學而", char="曰", conf="high", why="", model="m", cell="vol01:1:1:1", human_by="S")
    assert st.get("O", "ctx-m1", "子", "學而") is None
    assert RulingStore(tmp_path).get("O", "ctx-m1", "子", "學而")["char"] == "曰"


def test_is_human_ruling(tmp_path):
    _put(tmp_path, "子", "曰", human_by="S")
    _put(tmp_path, "父", "日")
    h, a = list(RulingStore(tmp_path).log.iter_all(raw=True))
    assert is_human_ruling(h) and not is_human_ruling(a)


def test_param_default_off_not_in_dump():
    assert "vis_ruling_skip_human" not in SeedAdmitParams(db_path="x").model_dump(mode="json")
    assert SeedAdmitParams(db_path="x", vis_ruling_skip_human=True).model_dump(mode="json")["vis_ruling_skip_human"] is True


def test_eval_block_forces_human_off():
    from open_guji_cv.eval.decide_bench.eval_block import eval_block
    b = eval_block({"use_human_verdicts": True, "params": {"seed_admit": {"x": 1, "vis_ruling_skip_human": False}}})
    assert b["use_human_verdicts"] is False and b["params"]["seed_admit"] == {"x": 1, "vis_ruling_skip_human": True}
    assert eval_block(None)["params"]["seed_admit"]["vis_ruling_skip_human"] is True


def test_param_on_changes_dump_and_fingerprint_off_does_not():
    from open_guji_cv.core.engine import params_hash
    base = SeedAdmitParams(db_path="x")
    assert params_hash(base) == params_hash(SeedAdmitParams(db_path="x", vis_ruling_skip_human=False, vis_ruling_mark_human=False))
    assert params_hash(base) != params_hash(SeedAdmitParams(db_path="x", vis_ruling_skip_human=True))
    assert params_hash(base) != params_hash(SeedAdmitParams(db_path="x", vis_ruling_mark_human=True))


def _strip_level(root, level=None):
    """把裁定库里每条事件的 payload.level 去掉（或改成 level），模拟 12-01 之前的老裁定。"""
    for f in (root).rglob("*.jsonl"):
        out = []
        for ln in f.read_text(encoding="utf-8").splitlines():
            d = json.loads(ln)
            pl = d.get("payload") or {}
            pl.pop("level", None)
            pl.pop("by", None)
            if level:
                pl["level"] = level
            out.append(json.dumps(d, ensure_ascii=False))
        f.write_text("\n".join(out) + "\n", encoding="utf-8")


def test_unknown_level_skipped_in_eval_not_in_production(tmp_path):
    _put(tmp_path, "子", "曰")
    _strip_level(tmp_path)                                    # 老裁定：无 level
    assert RulingStore(tmp_path).get("O", "ctx-m1", "子", "學而")["char"] == "曰"                  # 生产口径照读
    assert RulingStore(tmp_path, skip_human=True).get("O", "ctx-m1", "子", "學而") is None         # 评测口径跳


def test_level_unknown_literal_skipped(tmp_path):
    _put(tmp_path, "子", "曰")
    _strip_level(tmp_path, "unknown")
    assert RulingStore(tmp_path).get("O", "ctx-m1", "子", "學而")["char"] == "曰"
    assert RulingStore(tmp_path, skip_human=True).get("O", "ctx-m1", "子", "學而") is None


def test_ai_level_kept_in_eval(tmp_path):
    _put(tmp_path, "子", "曰")                                # 模型判现在明写 level=ai
    assert RulingStore(tmp_path, skip_human=True).get("O", "ctx-m1", "子", "學而")["char"] == "曰"


def test_ruling_level_classification(tmp_path):
    _put(tmp_path, "子", "曰", human_by="S")
    _put(tmp_path, "父", "日")
    h, a = list(RulingStore(tmp_path).log.iter_all(raw=True))
    assert (ruling_level(h), ruling_level(a)) == ("human", "ai")
    assert skip_in_eval(h) and not skip_in_eval(a)
    assert [payload_level({}), payload_level({"level": "unknown"}), payload_level({"level": "machine"})] == ["unknown", "unknown", "ai"]
    assert not is_human_ruling(type("E", (), {"actor": "model", "payload": {}})())    # unknown 不算确认人判
    assert skip_in_eval(type("E", (), {"actor": "model", "payload": {}})())

