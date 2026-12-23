# -*- coding: utf-8 -*-
"""语料库钉子（`core/corpus_pin.py`）的分层清单、钉子账、指纹串与起跑前校验（清理 B4b，2026-12-04）。

全用自造的旧布局工作区（没有 `.central.json`：数据根＝工作区，清单在 `<ws>/corpus-pack/`），不碰真书。
底库（`b<M>`）要迁过中心库的工作区才有，这里用 `.central.json` ＋ `GUJI_DATA_HOME` 造一个最小的。
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from open_guji_cv.core import corpus_pin as CP


@pytest.fixture(autouse=True)
def _fresh_caches(monkeypatch):
    """模块里的进程级缓存按 (工作区, 版本, 册) 记：每条测试各用各的 tmp 工作区，仍清一遍免得串。"""
    for name in ("_SHA_CACHE", "_TOKEN_CACHE", "_CHECKED", "_CLEAN"):
        monkeypatch.setattr(CP, name, {})
    monkeypatch.setattr(CP, "_WARNED", set())
    monkeypatch.delenv(CP.DRIFT_ENV, raising=False)


def _w(p: Path, text: str) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def _ws(tmp_path) -> Path:
    ws = tmp_path / "ws"
    _w(ws / "corpus" / "001.txt", "天地玄黃\n")
    _w(ws / "config" / "groups" / "freq.json", '{"天": 3}')
    _w(ws / "config" / "variants" / "book" / "v.json", '{"爲": "為"}')
    _w(ws / "corpus" / "README.md", "说明文件不算语料")
    return ws


def _ws_items(ws: Path) -> list[dict]:
    return [i for i in CP.collect(ws) if i["root"] == "ws"]


def _write_manifest(ws: Path, version: int, items: list[dict], **extra) -> Path:
    return _w(CP.manifest_path(ws, version), json.dumps({"version": version, "items": items, **extra}))


# ── 扫语料 ─────────────────────────────────────────────────────────────────────

def test_collect_scans_ws_items_and_skips_readme(tmp_path):
    ws = _ws(tmp_path)
    items = _ws_items(ws)
    assert [(i["group"], i["path"]) for i in items] == [
        ("freq", "config/groups/freq.json"),
        ("variants", "config/variants/book/v.json"),
        ("reference", "corpus/001.txt"),
    ]
    assert all(len(i["sha256"]) == 64 and "store" not in i for i in items)
    # 缓存版哈希与直接算的一致，且第二次直接命中
    cached = [i for i in CP.collect(ws, cached=True) if i["root"] == "ws"]
    assert [i["sha256"] for i in cached] == [i["sha256"] for i in items]
    assert len(CP._SHA_CACHE) >= 3


def test_big_text_items_go_to_r2(tmp_path, monkeypatch):
    ws = _ws(tmp_path)
    monkeypatch.setattr(CP, "BLOB_MIN", 5)                     # 「大文件」门槛降到 5 字节
    it = {i["path"]: i for i in _ws_items(ws)}
    assert it["corpus/001.txt"]["store"] == "r2" and it["config/groups/freq.json"]["store"] == "r2"


def test_not_corpus_rules():
    assert CP._not_corpus("ws", "corpus/README.md")
    assert CP._not_corpus("repo", "config/groups/ry/prompt.md")
    assert CP._not_corpus("repo", "config/groups/ry/unet.npz")
    assert not CP._not_corpus("ws", "config/groups/ry/prompt.md")   # 只认引擎仓里的字组
    assert not CP._not_corpus("repo", "config/ids/prompt.md")


def test_pack_root_old_layout_and_versions(tmp_path):
    ws = _ws(tmp_path)
    assert CP.pack_root(ws) == ws / CP.PACK_DIR
    assert CP.versions(ws) == []
    _write_manifest(ws, 2, [])
    _write_manifest(ws, 1, [])
    (CP.pack_root(ws) / "v3").mkdir()                            # 没有清单的目录不算
    (CP.pack_root(ws) / "notes").mkdir()
    assert CP.versions(ws) == [1, 2]


# ── 版本清单、钉子账 ────────────────────────────────────────────────────────────

def test_load_manifest_missing_raises(tmp_path):
    ws = _ws(tmp_path)
    with pytest.raises(FileNotFoundError, match="v7"):
        CP.load_manifest(ws, 7)


def test_resolve_pin_without_ledger_uses_book_manifest(tmp_path):
    ws = _ws(tmp_path)
    _write_manifest(ws, 1, _ws_items(ws))
    assert CP.resolve_pin(ws, "vol01", 1) == {"n": 1, "global": None, "book": 1, "vol": None}
    with pytest.raises(FileNotFoundError, match="v2"):
        CP.resolve_pin(ws, "vol01", 2)


def _vol_layer(ws: Path, vol: str, version: int) -> list[dict]:
    _w(ws / CP.VOL_DIR / vol / "notes.json", '{"p1": "夹注"}')
    items = CP.collect_vol(ws, vol)
    _w(CP.vol_manifest_path(ws, vol, version), json.dumps({"items": items}))
    return items


def test_append_pin_first_row_migrates_then_adds_vol_layer(tmp_path):
    ws = _ws(tmp_path)
    _write_manifest(ws, 1, _ws_items(ws))
    with pytest.raises(ValueError, match="from_n"):
        CP.append_pin(ws, "vol01")                               # 没账又没给原号
    vitems = _vol_layer(ws, "vol01", 1)
    assert [i["path"] for i in vitems] == ["config/corpus-vol/vol01/notes.json"]
    assert CP.vol_versions(ws, "vol01") == [1] and CP.vol_versions(ws, "vol02") == []
    row = CP.append_pin(ws, "vol01", from_n=1, vol_ver=1, note="加册层")
    assert (row["n"], row["book"], row["vol"]) == (2, 1, 1)
    rows = CP.load_pins(ws, "vol01")
    assert rows[0]["legacy_token"] and rows[0]["note"].startswith("迁移")
    # 迁移行仍是旧写法指纹；新总号取内容哈希，册层条目并进清单
    assert CP.corpus_token(ws, 1, "vol01") == "corpus-v1"
    man = CP.load_manifest(ws, 2, "vol01")
    assert man["vol_manifest"] == {"vol": "vol01", "vol_version": 1}
    assert CP.corpus_token(ws, 2, "vol01") == CP.items_digest(man["items"]) != "corpus-v1"
    with pytest.raises(ValueError, match="不空升"):
        CP.append_pin(ws, "vol01", vol_ver=1)
    with pytest.raises(FileNotFoundError, match="册层 v5"):
        CP.append_pin(ws, "vol01", vol_ver=5)                    # 不是开发中的：层必须已出
    with pytest.raises(FileNotFoundError, match="整套书层没有 v9"):
        CP.append_pin(ws, "vol01", book_ver=9)


def test_dev_pin_then_release(tmp_path):
    ws = _ws(tmp_path)
    _write_manifest(ws, 1, _ws_items(ws))
    row = CP.append_pin(ws, "vol01", from_n=1, vol_ver=1, dev=True, note="开发中")
    assert row["dev"] and row["n"] == 2
    with pytest.raises(FileNotFoundError, match="册层 v1"):
        CP.release_pin(ws, "vol01", 2)                          # 册层清单还没出
    _vol_layer(ws, "vol01", 1)
    out = CP.release_pin(ws, "vol01", 2)
    assert "dev" not in out and "dev" not in CP.load_pins(ws, "vol01")[-1]
    with pytest.raises(ValueError, match="不是开发中的"):
        CP.release_pin(ws, "vol01", 2)
    with pytest.raises(FileNotFoundError, match="没有总号 9"):
        CP.release_pin(ws, "vol01", 9)


def test_dev_token_follows_working_copy(tmp_path):
    ws = _ws(tmp_path)
    a = CP.corpus_token(ws, 3, "vol01", dev=True)
    _w(ws / "corpus" / "001.txt", "天地玄黃宇宙\n")
    b = CP.corpus_token(ws, 3, "vol01", dev=True)
    assert a != b and a.startswith("corpus-")
    with pytest.raises(FileNotFoundError, match="不知道工作区"):
        CP.corpus_token(None, 3)


def test_same_output_registration_keeps_old_token(tmp_path):
    ws = _ws(tmp_path)
    _write_manifest(ws, 1, _ws_items(ws))
    CP.append_pin(ws, "vol01", from_n=1, vol_ver=1, dev=True)   # n=2 开发中
    _vol_layer(ws, "vol01", 1)
    CP.release_pin(ws, "vol01", 2)
    # 改一个整理本文件出书库 v2，登记与总号 2 产物等价
    _w(ws / "corpus" / "001.txt", "天地玄黃。\n")
    _write_manifest(ws, 2, _ws_items(ws))
    with pytest.raises(ValueError, match="证据"):
        CP.append_pin(ws, "vol01", book_ver=2, same_output_as=2)
    with pytest.raises(ValueError, match="没有已发的总号 9"):
        CP.append_pin(ws, "vol01", book_ver=2, same_output_as=9, note="x")
    with pytest.raises(ValueError, match="开发中"):
        CP.append_pin(ws, "vol01", book_ver=2, same_output_as=2, note="x", dev=True)
    row = CP.append_pin(ws, "vol01", book_ver=2, same_output_as=2, note="只改标点，glyph_match 全册逐字节同")
    assert row["same_output_paths"] == ["ws:corpus/001.txt"]
    assert CP.corpus_token(ws, 3, "vol01") == CP.corpus_token(ws, 2, "vol01")
    # 登记之后清单又被改：取指纹时核出来，报错而不是悄悄沿用
    man = json.loads(CP.manifest_path(ws, 2).read_text(encoding="utf-8"))
    man["items"] = [i for i in man["items"] if i["path"] != "config/groups/freq.json"]
    CP.manifest_path(ws, 2).write_text(json.dumps(man), encoding="utf-8")
    CP._TOKEN_CACHE.clear()
    with pytest.raises(ValueError, match="对不上"):
        CP.corpus_token(ws, 3, "vol01")


def test_same_output_rejects_identical_manifest(tmp_path):
    ws = _ws(tmp_path)
    _write_manifest(ws, 1, _ws_items(ws))
    _write_manifest(ws, 2, _ws_items(ws))
    CP.append_pin(ws, "vol01", from_n=1, book_ver=2, note="升书库号")
    rows = CP.load_pins(ws, "vol01")
    rows[0].pop("legacy_token")                                  # 让总号 1 成为普通已发行
    CP.pins_path(ws, "vol01").write_text(json.dumps({"rows": rows}), encoding="utf-8")
    _vol_layer(ws, "vol01", 1)
    _w(ws / CP.VOL_DIR / "vol01" / "notes.json", "{}")           # 不影响书库层
    with pytest.raises(ValueError, match="清单内容相同"):
        CP.append_pin(ws, "vol01", book_ver=1, same_output_as=2, note="同")


def test_vol_manifest_rejects_foreign_paths(tmp_path):
    ws = _ws(tmp_path)
    _w(CP.vol_manifest_path(ws, "vol01", 1), json.dumps(
        {"items": [{"root": "ws", "path": "corpus/001.txt", "sha256": "0"}]}))
    with pytest.raises(ValueError, match="册层清单"):
        CP._load_vol_manifest(ws, "vol01", 1)
    with pytest.raises(FileNotFoundError, match="册层语料库 vol01 v2"):
        CP._load_vol_manifest(ws, "vol01", 2)


def test_manifest_diff_counts_added_removed_changed():
    a = {"items": [{"root": "ws", "path": "a", "sha256": "1"}, {"root": "ws", "path": "b", "sha256": "2"}]}
    b = {"items": [{"root": "ws", "path": "a", "sha256": "1"}, {"root": "ws", "path": "b", "sha256": "3"},
                   {"root": "repo", "path": "c", "sha256": "4"}]}
    assert CP._manifest_diff(a, b) == ["repo:c", "ws:b"]
    assert CP._manifest_diff(b, b) == []


# ── 底库（两级清单）──────────────────────────────────────────────────────────

def test_base_layer_merges_repo_items(tmp_path, monkeypatch):
    ws = _ws(tmp_path)
    assert CP.base_root(ws) is None and CP.base_versions(ws) == []
    with pytest.raises(FileNotFoundError, match="没迁到中心库"):
        CP.base_manifest_path(ws, 1)
    monkeypatch.setenv("GUJI_DATA_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("GUJI_DATA_BRANCH", raising=False)
    _w(ws / ".central.json", json.dumps({"ws": "demo", "branch": "main"}))
    broot = CP.base_root(ws)
    assert broot == tmp_path / "home" / "main" / ".borrowed" / CP.BASE_WS / CP.BASE_DIR
    _w(broot / "b4" / "manifest.json", json.dumps({
        "base_version": 4, "items": [{"root": "repo", "path": "config/ids/x.tsv", "sha256": "ab"}],
        "code_tables": {"NEVER_MATCH_FAMILIES": "h"}}))
    assert CP.base_versions(ws) == [4]
    # 迁过的工作区：书库清单与册层都在数据目录里
    data = tmp_path / "home" / "main" / "demo"
    assert CP.pack_root(ws) == data / "config" / CP.PACK_DIR    # 新旧都还没有 → 新位置
    (ws / CP.PACK_DIR).mkdir()
    assert CP.pack_root(ws) == ws / CP.PACK_DIR                  # 旧目录还在：先退回旧目录
    (data / "config" / CP.PACK_DIR).mkdir(parents=True)
    assert CP.pack_root(ws) == data / "config" / CP.PACK_DIR
    _write_manifest(ws, 1, [{"root": "ws", "path": "corpus/001.txt", "sha256": "cd"}], base=4)
    man = CP.load_manifest(ws, 1)
    assert man["base"] == 4 and [i["root"] for i in man["items"]] == ["repo", "ws"]
    assert man["code_tables"] == {"NEVER_MATCH_FAMILIES": "h"} and man["base_manifest"]["base_version"] == 4
    assert CP.resolve_pin(ws, "vol01", 1)["global"] == 4
    # 底库缺清单、条目根放错都报
    _write_manifest(ws, 2, [], base=5)
    with pytest.raises(FileNotFoundError, match="底库 b5"):
        CP.load_manifest(ws, 2)
    _write_manifest(ws, 3, [{"root": "repo", "path": "config/ids/y", "sha256": "0"}], base=4)
    with pytest.raises(ValueError, match="条目根不对"):
        CP.load_manifest(ws, 3)
    # 钉子账写全局层不存在 → 追加时拒
    _write_manifest(ws, 2, [])
    CP.append_pin(ws, "vol01", from_n=1, book_ver=2)
    with pytest.raises(FileNotFoundError, match="全局层没有 b9"):
        CP.append_pin(ws, "vol01", global_ver=9)


def test_base_root_of_base_workspace_itself(tmp_path, monkeypatch):
    monkeypatch.setenv("GUJI_DATA_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("GUJI_DATA_BRANCH", raising=False)
    ws = tmp_path / "base-ws"
    _w(ws / ".central.json", json.dumps({"ws": CP.BASE_WS, "branch": "main"}))
    assert CP.base_root(ws) == tmp_path / "home" / "main" / CP.BASE_WS / CP.BASE_DIR


# ── 核对、推库保护、起跑前校验 ────────────────────────────────────────────────

def test_check_files_and_push_problems(tmp_path):
    ws = _ws(tmp_path)
    assert CP.push_problems(ws) == []                            # 没有清单：不拦
    _write_manifest(ws, 1, _ws_items(ws))
    assert CP.push_problems(ws) == []
    _w(ws / "corpus" / "001.txt", "改了\n")
    (ws / "config" / "groups" / "freq.json").unlink()
    _w(ws / "corpus" / "002.txt", "新卷\n")
    r = CP.check_files(ws, CP.load_manifest(ws, 1))
    assert r["changed"] == ["ws:corpus/001.txt"] and r["missing"] == ["ws:config/groups/freq.json"]
    assert "ws:corpus/002.txt" in r["extra"]
    out = CP.push_problems(ws)
    assert len(out) == 1 and "改了 1，缺 1，新增 1" in out[0] and "v2" in out[0]


def test_dev_pins_blocks_push(tmp_path):
    ws = _ws(tmp_path)
    _w(ws / "books" / "vol01.yaml", "id: vol01\ncorpus: 2\ncorpus_dev: true\n")
    _w(ws / "books" / "vol02.yaml", "id: vol02\n")
    out = CP.dev_pins(ws)
    assert len(out) == 1 and "vol01" in out[0]
    assert any("corpus_dev" in x for x in CP.push_problems(ws))


def test_require_pin_clean_rejects_drift_and_warn_env(tmp_path, monkeypatch, capsys):
    ws = _ws(tmp_path)
    with pytest.raises(CP.CorpusDrift, match="不知道工作区"):
        CP.require_pin_clean(None, 1)
    with pytest.raises(CP.CorpusDrift, match="v1"):
        CP.require_pin_clean(ws, 1)                             # 没有清单
    _write_manifest(ws, 1, CP.collect(ws))                       # 连引擎仓的表一起登记，「清单外」才只剩新文件
    CP.require_pin_clean(ws, 1)
    CP.require_pin_clean(ws, 1)                                  # 第二次按 stat 签名直接放行
    _w(ws / "corpus" / "009.txt", "清单外新文件\n")
    CP._CLEAN.clear()
    CP.require_pin_clean(ws, 1)
    assert "新出现 1 个" in capsys.readouterr().err
    _w(ws / "corpus" / "001.txt", "改了\n")
    with pytest.raises(CP.CorpusDrift, match="改了 1"):
        CP.require_pin_clean(ws, 1)
    monkeypatch.setenv(CP.DRIFT_ENV, "warn")
    CP.require_pin_clean(ws, 1)
    assert "改了 1" in capsys.readouterr().err


def test_check_pin_once_warns_once_per_signature(tmp_path, capsys):
    ws = _ws(tmp_path)
    with pytest.raises(FileNotFoundError, match="不知道工作区"):
        CP._check_pin_once(None, 1)
    with pytest.raises(FileNotFoundError, match="guji corpus build"):
        CP._check_pin_once(ws, 1)
    _write_manifest(ws, 1, _ws_items(ws))
    _w(ws / "corpus" / "001.txt", "改了\n")
    CP._check_pin_once(ws, 1, "vol01")
    CP._check_pin_once(ws, 1, "vol02")                           # 别的册、同一批不符：不重复警告
    CP._check_pin_once(ws, 1, "vol01")                           # 已查过
    assert capsys.readouterr().err.count("清单与当前文件不符") == 1


def test_corpus_token_missing_manifest_message(tmp_path):
    ws = _ws(tmp_path)
    _w(CP.pins_path(ws, "vol01"), json.dumps({"rows": [{"n": 4, "global": None, "book": 4, "vol": None}]}))
    with pytest.raises(FileNotFoundError, match="钉了 corpus: 4"):
        CP.corpus_token(ws, 4, "vol01")


def test_same_output_bad_target_raises(tmp_path):
    ws = _ws(tmp_path)
    _w(CP.pins_path(ws, "vol01"), json.dumps({"rows": [
        {"n": 1, "global": None, "book": 1, "vol": None},
        {"n": 2, "global": None, "book": 1, "vol": None, "same_output_as": 5}]}))
    with pytest.raises(ValueError, match="更早的总号 5"):
        CP.corpus_token(ws, 2, "vol01")


# ── 参数替换 ──────────────────────────────────────────────────────────────────

def test_parse_pin():
    assert CP.parse_pin(None) is None and CP.parse_pin("") is None
    assert CP.parse_pin(3) == 3 and CP.parse_pin("v12") == 12 and CP.parse_pin(" V2 ") == 2
    for bad in ("0", "x1", "-1", "v"):
        with pytest.raises(ValueError):
            CP.parse_pin(bad)


def test_items_digest_ignores_order_and_version():
    a = [{"root": "ws", "path": "a", "sha256": "1", "size": 1}, {"root": "repo", "path": "b", "sha256": "2"}]
    assert CP.items_digest(a) == CP.items_digest(list(reversed(a)))
    assert CP.items_digest(a) != CP.items_digest(a[:1])


def test_step_pin_token_only_for_corpus_steps(tmp_path, monkeypatch):
    ws = _ws(tmp_path)
    monkeypatch.setenv("GUJI_WORKSPACE", str(ws))
    book = SimpleNamespace(id="vol01", corpus=None)
    assert CP.step_pin_token("row_segment", book) is None                       # 不读语料的步：没钉也不带
    assert CP.step_pin_token("glyph_match", book).startswith("unpinned-")       # 没钉的册读语料的步：带活表哈希（CV0 12-23）
    assert CP.step_pin_token("context_decide", book) is None                    # 不读 pairkind／近字组表的步不带，不白白过期
    book = SimpleNamespace(id="vol01", corpus=7, corpus_dev=False)
    assert CP.step_pin_token("row_segment", book) is None
    assert CP.step_pin_token("glyph_match", book) == "corpus-v7"   # 没有钉子账：旧写法


def test_with_corpus_pin_replaces_only_filled_fields(tmp_path, monkeypatch):
    from pydantic import BaseModel

    class P(BaseModel):
        corpus_fingerprint: str = ""
        variants_fingerprint: str = ""
        other: int = 0

    ws = _ws(tmp_path)
    monkeypatch.setenv("GUJI_WORKSPACE", str(ws))
    p = P(corpus_fingerprint="abc", other=3)
    assert CP.with_corpus_pin(p, SimpleNamespace(corpus=None)) is p
    assert CP.with_corpus_pin(P(other=1), SimpleNamespace(corpus=1, id="vol01")).other == 1
    _write_manifest(ws, 1, _ws_items(ws))
    q = CP.with_corpus_pin(p, SimpleNamespace(corpus=1, id="vol01", corpus_dev=False))
    assert q.corpus_fingerprint == "corpus-v1" and q.variants_fingerprint == "" and q.other == 3
    d = CP.with_corpus_pin(p, SimpleNamespace(corpus=1, id="vol01", corpus_dev=True))
    assert d.corpus_fingerprint == CP.items_digest(CP.collect(ws, cached=True) + CP.collect_vol(ws, "vol01"))


def test_unpinned_token_follows_pairkind_and_near_groups(tmp_path, monkeypatch):
    """没钉语料的册：pairkind、形近字组登记表一改，读语料的步指纹就变；表不动则不变；钉了的册（含 corpus_dev）一字不变（CV0 12-23）。"""
    repo = tmp_path / "repo"
    (repo / "config/dicts").mkdir(parents=True)
    (repo / "config/near_groups").mkdir(parents=True)
    (repo / "config/dicts/variants.pairkind.tsv").write_text("a\tb\tC\n", encoding="utf-8")
    (repo / "config/near_groups/registry.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(CP, "REPO_ROOT", repo)
    CP._SHA_CACHE.clear()
    t0 = CP.unpinned_live_token("char_decide")
    assert t0 == CP.unpinned_live_token("char_decide") and t0.startswith("unpinned-")
    (repo / "config/dicts/variants.pairkind.tsv").write_text("a\tb\tV\n", encoding="utf-8")
    t1 = CP.unpinned_live_token("char_decide")
    assert CP.unpinned_live_token("glyph_match") == CP.unpinned_live_token("glyph_match")
    assert t1 != t0
    (repo / "config/near_groups/registry.json").write_text('{"x": 1}', encoding="utf-8")
    assert CP.unpinned_live_token("char_decide") not in (t0, t1)
    # 钉了的册（含 corpus_dev）不带活表：不走 unpinned_live_token，指纹串与表内容无关
    monkeypatch.setattr(CP, "unpinned_live_token", lambda step_id: (_ for _ in ()).throw(AssertionError("钉了的册不该取活表哈希")))
    ws = _ws(tmp_path)
    monkeypatch.setenv("GUJI_WORKSPACE", str(ws))
    for dev in (False, True):
        book = SimpleNamespace(id="vol01", corpus=7, corpus_dev=dev)
        assert CP.step_pin_token("glyph_match", book) == CP.step_pin_token("glyph_match", book)
        assert not (CP.step_pin_token("glyph_match", book) or "").startswith("unpinned-")
    assert CP.step_pin_token("row_segment", SimpleNamespace(id="vol01", corpus=None)) is None
