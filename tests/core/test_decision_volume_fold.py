# -*- coding: utf-8 -*-
"""决定表里册名位数不同（003/03、001/1）按数值认到本册规范名（2026-12-22，康熙 03/04 网站读者票）。

只在读 text_decision 的路上认；旧拼写一册一行告警并计数；同书数值相等的册不止一个就拒认；没有册 yaml 目录时不动；
同 id 去重在认名之前（迁移改名后同一条票不会读两遍）。
"""
from __future__ import annotations

import json
import logging

import pytest

from open_guji_cv.core import decision_rows as D
from open_guji_cv.core.volume_alias import fold_volume, volume_names


def _row(i, book, key, *, level="reader", confirmed=1, kind="confirm", value="内", ts="2026-12-18T07:04:45Z", u=1):
    return {"id": i, "ws": "w", "book": book, "u": u, "cell_key": key, "kind": kind, "value": value, "level": level,
            "confirmed": confirmed, "submitted_by": "member:X", "batch": "web-ballot", "ts": ts, "extra": {}}


def _setup(tmp_path, monkeypatch, vols, rows_by_file):
    books = tmp_path / "books"
    books.mkdir(parents=True)
    for v in vols:
        (books / f"{v}.yaml").write_text("id: x\n", encoding="utf-8")
    monkeypatch.setattr("open_guji_cv.core.book._workspace_books_dir", lambda: books)
    fb = tmp_path / "fb"
    d = fb / "decisions"
    d.mkdir(parents=True)
    for name, rows in rows_by_file.items():
        (d / name).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    D._FOLD_STATS.clear()
    D._FOLD_LOGGED.clear()
    return fb


def _evs(fb):
    return [e for v in D.decision_events_by_batch(fb).values() for _f, e in v]


def test_fold_volume_states():
    assert fold_volume("003", ["03", "04"]) == ("03", "folded")
    assert fold_volume("03", ["03", "04"]) == ("03", "exact")
    assert fold_volume("001", ["1", "2"]) == ("1", "folded")
    assert fold_volume("002", ["2", "02"]) == ("002", "ambiguous")          # 同书两册数值相等：拒认
    assert fold_volume("vol03", ["03"]) == ("vol03", "unknown")             # 带字母不按数值合并
    assert fold_volume("102", ["02"]) == ("102", "unknown")
    assert fold_volume("003", []) == ("003", "exact")                       # 没册表：不动


def test_text_decision_book_and_key_folded_and_counted(tmp_path, monkeypatch, caplog):
    fb = _setup(tmp_path, monkeypatch, ["03", "04"],
                {"003.jsonl": [_row("cr:1", "003", "003:23:8:24a"), _row("cr:2", "003", "003:23:8:25", level="reader", confirmed=0),
                               _row("cr:3", "03", "03:5:1:1")]})
    with caplog.at_level(logging.WARNING):
        evs = {e["id"]: e for e in _evs(fb)}
    assert evs["cr:1"]["target"]["book"] == "03" and evs["cr:1"]["target"]["key"] == "03:23:8:24a"
    assert evs["cr:3"]["target"]["key"] == "03:5:1:1"                       # 本来就对的不动
    assert evs["cr:2"]["target"]["key"] == "003:23:8:25"                    # 未确认的读者票不是人裁：不认名
    rep = D.volume_fold_report(fb)
    assert rep["folded"][("003", "03")][:2] == [1, 1]                       # 认名的 1 条（reader+confirmed 记 human）
    assert rep["nonhuman_unfolded"][("003", "03")][:2] == [1, 0]            # 未确认读者票只计数
    assert sum("[册名按数值认] 决定表里册名 003" in r.message for r in caplog.records) == 1     # 一册一行，不重复


def test_ambiguous_refused_and_unknown_counted(tmp_path, monkeypatch, caplog):
    fb = _setup(tmp_path, monkeypatch, ["2", "02"], {"a.jsonl": [_row("cr:1", "002", "002:1:1:1"), _row("cr:2", "009", "009:1:1:1", level="human")]})
    with caplog.at_level(logging.WARNING):
        evs = {e["id"]: e for e in _evs(fb)}
    assert evs["cr:1"]["target"]["key"] == "002:1:1:1"                      # 拒认，原样
    rep = D.volume_fold_report(fb)
    assert rep["ambiguous"]["002"][:2] == [1, 1] and rep["unknown"]["009"][:2] == [1, 1]
    assert any(r.levelno == logging.ERROR and "拒认" in r.message for r in caplog.records)


def test_no_books_dir_is_noop(tmp_path, monkeypatch):
    fb = _setup(tmp_path, monkeypatch, [], {"a.jsonl": [_row("cr:1", "003", "003:1:1:1")]})
    monkeypatch.setattr("open_guji_cv.core.book._workspace_books_dir", lambda: None)
    assert _evs(fb)[0]["target"]["key"] == "003:1:1:1"


def test_same_id_read_once_after_rename(tmp_path, monkeypatch):
    """迁移前后同一条票（同 id）分在两个文件里：只读一遍，不重复。"""
    fb = _setup(tmp_path, monkeypatch, ["03"],
                {"003.jsonl": [_row("cr:1", "003", "003:23:8:24a")], "03.jsonl": [_row("cr:1", "03", "03:23:8:24a")]})
    assert [e["id"] for e in _evs(fb)] == ["cr:1"]


def test_cached_rows_not_mutated(tmp_path, monkeypatch):
    """target 先复制再改：表行缓存里的信封不能被改（二次读仍能正确认名）。"""
    r = _row("cr:1", "003", "003:23:8:24a")
    r["extra"] = {"_ev": {"actor": "user", "seq": 1, "target": {"step": "seed_admit", "unit": "cell", "key": "003:23:8:24a", "book": "003", "anchor": {"u": 5}},
                          "p": {"v": "confirm", "shape": "内", "level": "human"}}}
    fb = _setup(tmp_path, monkeypatch, ["03"], {"003.jsonl": [r]})
    a = _evs(fb)[0]
    b = _evs(fb)[0]
    assert a["target"]["key"] == b["target"]["key"] == "03:23:8:24a" and a["target"]["book"] == "03"


def test_human_chars_sees_folded_volume(tmp_path, monkeypatch):
    """端到端：读者票写在 003，册 yaml 是 03，human_chars 读 03 册时拿得到这条人裁。"""
    from open_guji_cv.feedback.events import EventLog
    from open_guji_cv.feedback.lookup import human_chars
    fb = _setup(tmp_path, monkeypatch, ["03"], {"003.jsonl": [_row("cr:1", "003", "003:23:8:24")]})
    got = human_chars("03", EventLog(fb), stale={})
    assert got.get("03:23:8:24") == "内"


def test_engine_tail_reports_fold_and_unmatched(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from open_guji_cv.core.engine import Engine
    fb = _setup(tmp_path, monkeypatch, ["03"], {"a.jsonl": [_row("cr:1", "003", "003:1:1:1"), _row("cr:2", "009", "009:1:1:1", level="human")]})
    _evs(fb)
    lines: list[str] = []
    Engine._log_volume_fold(NS(log=lines.append))
    assert any("[册名按数值认] 003→03 共 1 条（人裁/AI 裁 1）" in x for x in lines)
    assert any("[册名对不上]" in x and "009 共 1 条" in x for x in lines)


def test_only_human_level_is_folded_ai_and_machine_only_counted(tmp_path, monkeypatch):
    """兜底只对人裁（level=human，或 reader＋confirmed）：AI 级、machine 级（脉经约 990 条）不认名，只计数（CV4 12-22）。"""
    m = _row("m:1", "02", "02:1:1:1", level="machine", confirmed=1)
    a = _row("a:1", "002", "002:1:1:3", level="ai")
    h = _row("h:1", "002", "002:1:1:2", level="human")
    fb = _setup(tmp_path, monkeypatch, ["2", "3"], {"a.jsonl": [m, h, a]})
    evs = {e["id"]: e for e in _evs(fb)}
    assert evs["m:1"]["target"]["key"] == "02:1:1:1" and evs["a:1"]["target"]["key"] == "002:1:1:3"
    assert evs["h:1"]["target"]["key"] == "2:1:1:2"
    rep = D.volume_fold_report(fb)
    assert rep["nonhuman_unfolded"][("02", "2")][0] == 1 and rep["nonhuman_unfolded"][("002", "2")][0] == 1
    assert rep["folded"][("002", "2")][:2] == [1, 1]


def _ledger(fb, book, mp):
    (fb / "uid").mkdir(exist_ok=True)
    (fb / "uid" / f"{book}.jsonl").write_text(json.dumps({"v": 1, "book": book, "page": 37, "cells_sha": "s", "map": mp}) + "\n", encoding="utf-8")


def _anch(r, u):
    r["extra"] = {"_ev": {"actor": "user", "seq": 1, "target": {"step": "seed_admit", "unit": "cell", "key": r["cell_key"], "book": r["book"], "anchor": {"u": u}},
                          "p": {"v": "confirm", "shape": r["value"], "level": "human"}}}
    return r


def test_u_and_cell_key_must_name_same_cell(tmp_path, monkeypatch):
    """靠折叠才读进来的旧册名人裁：u 与 cell_key 不是同一格（汉书 01:37:8:2 例）不认名、计数并列出格号；一致的照常认。"""
    bad = _anch(_row("cr:bad", "001", "001:37:8:2", level="human", value="敘", u=900), 900)
    ok = _anch(_row("cr:ok", "001", "001:37:8:3", level="human", value="漢", u=901), 901)
    nou = _anch(_row("cr:nou", "001", "001:37:8:4", level="human", value="前", u=902), 902)           # 账里没有这个 u：现行版查不到＝不在这个格号上，不认名
    fb = _setup(tmp_path, monkeypatch, ["01"], {"a.jsonl": [bad, ok, nou]})
    _ledger(fb, "01", {"01:37:8:3": 901, "01:37:9:1": 900})
    evs = {e["id"]: e for e in _evs(fb)}
    assert evs["cr:bad"]["target"]["key"] == "001:37:8:2" and evs["cr:nou"]["target"]["key"] == "001:37:8:4"
    assert evs["cr:ok"]["target"]["key"] == "01:37:8:3"
    rep = D.volume_fold_report(fb)
    assert rep["u_key_mismatch"][("001", "01")][0] == 2 and rep["u_key_mismatch"][("001", "01")][2] == ["01:37:8:2", "01:37:8:4"]


def test_fold_needs_u_on_current_cell_not_history(tmp_path, monkeypatch):
    """CV0 12-22（脉经 2–6 册 11-18 冷启动 H-cold 旧格号人裁 22 格指着别的字）：身份账**现行版**才算，历史上落过这格不算；没带 u 也不认名；
    没有身份账的册无从核对、带 u 的照常认名。"""
    moved = _anch(_row("cr:moved", "002", "002:5:1:1", level="human", value="養", u=10), 10)    # u 曾在 2:5:1:1、现在挪到 2:5:1:2
    nou = _row("cr:nou", "002", "002:5:1:3", level="human", value="孤")                       # 没带 u：row 无 _ev，payload 里补 u 才有；这里删掉
    nou["u"] = None
    here = _anch(_row("cr:here", "002", "002:5:1:4", level="human", value="好", u=12), 12)
    fb = _setup(tmp_path, monkeypatch, ["2"], {"a.jsonl": [moved, nou, here]})
    (fb / "uid").mkdir(exist_ok=True)
    lines = [{"v": 1, "book": "2", "page": 5, "cells_sha": "a", "map": {"2:5:1:1": 10, "2:5:1:4": 12}},      # 旧版：u10 在 2:5:1:1
             {"v": 1, "book": "2", "page": 5, "cells_sha": "b", "map": {"2:5:1:2": 10, "2:5:1:4": 12}}]     # 现行版：u10 挪到 2:5:1:2
    (fb / "uid" / "2.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    evs = {e["id"]: e for e in _evs(fb)}
    assert evs["cr:moved"]["target"]["key"] == "002:5:1:1"      # 历史并集认、现行版不认 → 不认名
    assert evs["cr:nou"]["target"]["key"] == "002:5:1:3"
    assert evs["cr:here"]["target"]["key"] == "2:5:1:4"
    rep = D.volume_fold_report(fb)
    assert rep["u_key_mismatch"][("002", "2")][2] == ["2:5:1:1"] and rep["no_u"][("002", "2")][2] == ["2:5:1:3"]


def test_hold_list_cells_not_swapped(tmp_path, monkeypatch):
    """殿本异体对（人裁通行字、书文刻形，如 隱/隠）：名单点名的格兜底不认名，不自动换字；名单外的照常认。"""
    held = _row("cr:h", "013", "013:97:7:14a", level="human", value="隱", u=1)
    other = _row("cr:o", "013", "013:97:7:15", level="human", value="隱", u=2)
    fb = _setup(tmp_path, monkeypatch, ["13"], {"a.jsonl": [held, other]})
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / D.FOLD_HOLD_FILE).write_text(json.dumps({"cell_key": "13:97:7:14a", "reason": "隱/隠 异体对，ZM 定保留刻形"}) + "\n", encoding="utf-8")
    monkeypatch.setattr("open_guji_cv.core.workspace.ws_config_dir", lambda *a, **k: cfg)
    evs = {e["id"]: e for e in _evs(fb)}
    assert evs["cr:h"]["target"]["key"] == "013:97:7:14a" and evs["cr:o"]["target"]["key"] == "13:97:7:15"
    assert D.volume_fold_report(fb)["held"][("013", "13")][2] == ["13:97:7:14a"]


def test_same_cell_two_rulings_after_rename_latest_wins(tmp_path, monkeypatch):
    """改名后同一格有两条相同／不同裁定：human_chars 取最晚一条；同一条改名前后同 id 只读一遍。"""
    from open_guji_cv.feedback.events import EventLog
    from open_guji_cv.feedback.lookup import human_chars
    old = _row("cr:1", "003", "003:23:8:24", level="human", value="肉", ts="2026-12-18T00:00:00Z")
    new = _row("cr:2", "03", "03:23:8:24", level="human", value="内", ts="2026-12-19T00:00:00Z")
    dup = _row("cr:1", "03", "03:23:8:24", level="human", value="肉", ts="2026-12-18T00:00:00Z")      # 迁移后同 id 的副本
    fb = _setup(tmp_path, monkeypatch, ["03"], {"003.jsonl": [old], "03.jsonl": [new, dup]})
    assert human_chars("03", EventLog(fb), stale={}).get("03:23:8:24") == "内"
    assert sorted(e["id"] for e in _evs(fb)) == ["cr:1", "cr:2"]


def test_engine_tail_reports_fold_and_unmatched(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from open_guji_cv.core.engine import Engine
    fb = _setup(tmp_path, monkeypatch, ["03"], {"a.jsonl": [_row("cr:1", "003", "003:1:1:1", level="human"), _row("cr:2", "009", "009:1:1:1", level="human")]})
    _evs(fb)
    lines: list[str] = []
    Engine._log_volume_fold(NS(log=lines.append))
    assert any("[册名按数值认] 003→03 共 1 条（人裁/AI 裁 1）" in x for x in lines)
    assert any("[册名对不上]" in x and "009 共 1 条" in x for x in lines)


def _seg_row(i, *, level="reader", confirmed=1, value="", char="避", choice="cut", key="2:17:6:20b", u=3551, **vote):
    r = _row(i, "2", key, level=level, confirmed=confirmed, kind="seg_defect", value=value, u=u)
    r["extra"] = {"_vote": {"v": 1, "choice": choice, "char": char, **vote}}
    return r


def test_seg_vote_char_shared_cases():
    """切分档票算不算字：与 manager land-web `vote_char` 共用 `VOTE_CHAR_CASES`（两边各跑一遍，免得口径走岔）。"""
    from open_guji_cv.core.voters import VOTE_CHAR_CASES, seg_vote_char
    for vote, want in VOTE_CHAR_CASES:
        assert seg_vote_char(vote) == want, vote


def test_seg_vote_char_differs_from_shown_held_and_listed(tmp_path, monkeypatch):
    """已确认的切分票带的字与页面现字不同（脉经 1:48:8:13 疾→㗋）、或是机器字：不当 shape，格留待审，收尾报告按册列出格号；
    字与现字相同的照旧当 shape。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.core.engine import Engine
    rows = [_seg_row("cr:diff", char="㗋", shown="疾", pick_src="cand", key="2:48:8:13", u=8113),
            _seg_row("cr:mach", char="疾", shown="疾", pick_src="machine", key="2:48:8:14", u=8114),
            _seg_row("cr:same", char="疾", shown="疾", pick_src="cand", key="2:48:8:15", u=8115)]
    fb = _setup(tmp_path, monkeypatch, ["2"], {"a.jsonl": rows})
    evs = {e["id"]: e for e in _evs(fb)}
    assert "shape" not in evs["cr:diff"]["payload"] and evs["cr:diff"]["payload"]["v"] == "seg_defect"
    assert "shape" not in evs["cr:mach"]["payload"]
    assert evs["cr:same"]["payload"]["shape"] == "疾"
    rep = D.volume_fold_report(fb)
    assert rep["seg_char_held"]["2"][0] == 2 and sorted(rep["seg_char_held"]["2"][2]) == ["2:48:8:13", "2:48:8:14"]
    assert "no_shape" not in rep
    lines: list[str] = []
    Engine._log_volume_fold(NS(log=lines.append))
    assert any("[切分票带字不算]" in x and "2:48:8:13" in x for x in lines)


def test_seg_vote_char_owner_pick_lands(tmp_path, monkeypatch):
    """用户本人点选的字（role=admin，或本人匿名号）与页面现字不同也落；同样的票别人投的不落。"""
    from open_guji_cv.core import voters
    rows = [_seg_row("cr:own", char="㕘", shown="昇", pick_src="custom", role="admin", key="2:48:8:13", u=8113),
            _seg_row("cr:other", char="㕘", shown="昇", pick_src="custom", role="reader", key="2:48:8:14", u=8114)]
    fb = _setup(tmp_path, monkeypatch, ["2"], {"a.jsonl": rows})
    evs = {e["id"]: e for e in _evs(fb)}
    assert evs["cr:own"]["payload"]["shape"] == "㕘" and evs["cr:own"]["payload"]["v"] == "seg_defect"
    assert "shape" not in evs["cr:other"]["payload"]
    vote = {"choice": "cut", "char": "㕘", "shown": "昇", "pick_src": "cand"}
    monkeypatch.setattr(voters, "is_owner_anon", lambda by: by == "anon:me")
    assert voters.seg_vote_char(vote, "anon:me") == "㕘" and voters.seg_vote_char(vote, "anon:x") == ""


def test_owner_list_missing_stops_instead_of_dropping(tmp_path, monkeypatch):
    """名单读不到：要判本人的票时报错停下，不当成别人的票；不需要判的照常。"""
    import pytest
    from open_guji_cv.core import voters as V
    monkeypatch.delenv("GUJI_OWNER_IDS")
    assert V.seg_vote_char({"choice": "cut", "char": "疾", "shown": "疾"}, "anon:aaaaaaaaaaaaaaaa") == "疾"
    assert V.anon_allowed("anon:sheldon") and not V.is_owner_anon("member:x")
    rows = [_seg_row("cr:diff", char="㕘", shown="昇", pick_src="cand", key="2:48:8:13", u=8113)]
    rows[0]["submitted_by"] = "anon:aaaaaaaaaaaaaaaa"
    fb = _setup(tmp_path, monkeypatch, ["2"], {"a.jsonl": rows})
    with pytest.raises(V.OwnerIdsMissing):
        _evs(fb)
    for bad in ("{", "{}"):
        monkeypatch.setenv("GUJI_OWNER_IDS", bad)
        with pytest.raises(V.OwnerIdsMissing):
            V.owner_anon_ids()
    f = tmp_path / "ids.json"
    f.write_text('{"anon": ["AAAAAAAAAAAAAAAA"]}', encoding="utf-8")
    monkeypatch.delenv("GUJI_OWNER_IDS")
    monkeypatch.setenv("GUJI_OWNER_IDS_FILE", str(f))
    assert V.is_owner_anon("anon:aaaaaaaaaaaaaaaa") and not V.is_owner_anon("anon:bbbbbbbbbbbbbbbb")


def test_seg_defect_vote_char_becomes_shape_but_stays_seg_defect(tmp_path, monkeypatch):
    """脉经 002 册：已确认的「切坏」读者票字在 extra._vote.char、value 空：当 shape 用，v 仍是 seg_defect（重切标记不丢）；未确认的不算。"""
    from open_guji_cv.feedback.events import EventLog
    from open_guji_cv.feedback.lookup import human_chars
    ok = _seg_row("cr:ok")
    unconfirmed = _seg_row("cr:no", confirmed=0, key="2:17:6:21", u=3552, char="必")
    fb = _setup(tmp_path, monkeypatch, ["2"], {"a.jsonl": [ok, unconfirmed]})
    evs = {e["id"]: e for e in _evs(fb)}
    assert evs["cr:ok"]["payload"]["shape"] == "避" and evs["cr:ok"]["payload"]["v"] == "seg_defect"
    assert "shape" not in evs["cr:no"]["payload"]
    got = human_chars("2", EventLog(fb), stale={})
    assert got.get("2:17:6:20b") == "避" and "2:17:6:21" not in got


def test_seg_defect_without_char_counted_not_silent(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from open_guji_cv.core.engine import Engine
    fb = _setup(tmp_path, monkeypatch, ["2"], {"a.jsonl": [_seg_row("cr:x", char="", key="2:17:6:22", u=3553)]})
    _evs(fb)
    assert D.volume_fold_report(fb)["no_shape"]["2"][:2] == [1, 1]
    lines: list[str] = []
    Engine._log_volume_fold(NS(log=lines.append))
    assert any("[人裁读到没能用]" in x and "2 1 条" in x for x in lines)


def _cfg_with_hold(tmp_path, monkeypatch, keys):
    cfg = tmp_path / "config"
    cfg.mkdir(exist_ok=True)
    if keys is not None:
        (cfg / D.FOLD_HOLD_FILE).write_text("".join(json.dumps({"cell_key": k, "reason": "ZM 定保留刻形"}, ensure_ascii=False) + "\n" for k in keys), encoding="utf-8")
    monkeypatch.setattr("open_guji_cv.core.workspace.ws_config_dir", lambda *a, **k: cfg)


def test_dianben_hold_list_content_decides_held_vs_folded(tmp_path, monkeypatch):
    """殿本：名单点名的格兜底不认名（保刻形／待审），名单外的格按人裁认名；名单怎么改都按名单内容判，不写死几格几格。"""
    held_keys = ["22:26:4:14", "29:147:9:11", "09:145:3:13", "13:97:7:14a"]
    free_keys = ["66:25:4:7", "31:181:9:13"]
    rows = [_row(f"cr:{i}", "0" + k.split(":")[0], "0" + k, level="human", value="隱", u=i + 1) for i, k in enumerate(held_keys + free_keys)]
    fb = _setup(tmp_path, monkeypatch, [k.split(":")[0] for k in held_keys + free_keys], {"a.jsonl": rows})
    _cfg_with_hold(tmp_path, monkeypatch, held_keys)
    keys = {e["id"]: e["target"]["key"] for e in _evs(fb)}
    for i, k in enumerate(held_keys):
        assert keys[f"cr:{i}"] == "0" + k
    for j, k in enumerate(free_keys):
        assert keys[f"cr:{len(held_keys) + j}"] == k


def test_hold_required_ws_without_list_stops_with_error(tmp_path, monkeypatch):
    """殿本：确有错位名人裁要认、名单文件却不在 → 报错停下，不悄悄放行；没有错位名人裁就不报错；别的书没名单照常认。"""
    fb = _setup(tmp_path, monkeypatch, ["13"], {"a.jsonl": [_row("cr:v", "013", "013:97:7:14a", level="human", value="隱", u=1)]})
    _cfg_with_hold(tmp_path, monkeypatch, None)
    monkeypatch.setattr(D, "_hold_required", lambda: True)
    with pytest.raises(D.FoldHoldMissing):
        _evs(fb)
    monkeypatch.setattr(D, "_hold_required", lambda: False)
    assert _evs(fb)[0]["target"]["key"] == "13:97:7:14a"
    # 殿本、名单在（哪怕是空文件）：照常读；没有错位名的行：名单不在也不报错
    monkeypatch.setattr(D, "_hold_required", lambda: True)
    fb2 = _setup(tmp_path / "b", monkeypatch, ["13"], {"a.jsonl": [_row("cr:x", "13", "13:97:7:14a", level="human", value="隱", u=1)]})
    assert _evs(fb2)[0]["target"]["key"] == "13:97:7:14a"
    # 非人裁（AI）错位名：不认名也不报错
    fb3 = _setup(tmp_path / "c", monkeypatch, ["13"], {"a.jsonl": [_row("cr:y", "013", "013:97:7:14a", level="ai", confirmed=0, value="隱", u=1)]})
    assert _evs(fb3)[0]["target"]["key"] == "013:97:7:14a"


def _mig_row(i, old_id, book, key, value, u, ts="2026-12-16T00:00:00Z"):
    r = _row(i, book, key, level="human", value=value, ts=ts, u=u)
    r["extra"] = {"migrated_from": {"id": old_id, "book": "03", "cellKey": "03:x", "by": "MJ 12-16 按u迁现册名"}}
    return r


def test_migrated_old_name_rows_not_folded(tmp_path, monkeypatch):
    """脉经 12-16 按 u 迁名：新行（~mv，extra.migrated_from.id＝旧行 id）已在迁后格号上；旧名行（002 册名 02）格号是迁前的，
    认名会盖到别的字上（实测 3:33:12:14 器被盖成抵）。被指的旧行不认名、按 migrated_twin 计数；没被迁的错位名人裁照常认。"""
    from open_guji_cv.feedback.events import EventLog
    from open_guji_cv.feedback.lookup import human_chars
    old = _row("evt_H-cold:1", "003", "003:33:12:14", level="human", value="抵", u=7, ts="2026-11-18T00:00:00Z")   # 迁前格号 14 其实是别的字
    new = _mig_row("evt_H-cold:1~mv", "evt_H-cold:1", "3", "3:33:12:13", "抵", 7)
    other = _row("cr:2", "003", "003:40:1:2", level="human", value="器", u=9)                                       # 没迁过的错位名人裁
    # 同格迁后行里写的是「器」：旧行 抵 不应盖过它
    new2 = _mig_row("evt_H-cold:2~mv", "evt_H-cold:2", "3", "3:33:12:14", "器", 8, ts="2026-11-18T00:00:01Z")
    old2 = _row("evt_H-cold:2", "003", "003:33:12:14", level="human", value="抵", u=8, ts="2026-11-18T00:00:02Z")
    fb = _setup(tmp_path, monkeypatch, ["3"], {"a.jsonl": [old, new, other, new2, old2]})
    keys = {e["id"]: e["target"]["key"] for e in _evs(fb)}
    assert "evt_H-cold:1" not in keys and "evt_H-cold:2" not in keys                              # 旧行不读
    assert keys["cr:2"] == "3:40:1:2"
    assert human_chars("3", EventLog(fb), stale={}).get("3:33:12:14") == "器"
    rep = D.volume_fold_report(fb)
    assert rep["migrated_twin"][("003", "3")][0] == 2


def test_after_history_rename_twins_and_hold_still_enforced(tmp_path, monkeypatch):
    """Web 把历史错位行改成规范册名之后：①被 migrated_from 指到的旧行（格号是迁前的）仍不读，不会变成「正常人裁」盖错格；
    ②名单点名的格上的网站读者票（册名已规范）仍不读、保刻形。"""
    from open_guji_cv.feedback.events import EventLog
    from open_guji_cv.feedback.lookup import human_chars
    old = _row("evt_H-cold:2", "3", "3:33:12:14", level="human", value="抵", u=8, ts="2026-11-18T00:00:02Z")     # 已被改成规范册名的旧行
    new = _mig_row("evt_H-cold:2~mv", "evt_H-cold:2", "3", "3:33:12:14", "器", 8, ts="2026-11-18T00:00:01Z")
    ballot = _row("cr:9", "13", "13:97:7:14a", level="reader", value="隱", u=5)
    ballot["extra"] = {"_vote": {"v": "confirm", "vol": "013"}}
    fb = _setup(tmp_path, monkeypatch, ["3", "13"], {"a.jsonl": [old, new, ballot]})
    _cfg_with_hold(tmp_path, monkeypatch, ["13:97:7:14a"])
    assert human_chars("3", EventLog(fb), stale={}).get("3:33:12:14") == "器"
    assert "cr:9" not in {e["id"] for e in _evs(fb)}
    assert D.volume_fold_report(fb)["held"][("13", "13")][2] == ["13:97:7:14a"]


def test_book_written_as_book_id_read_by_key_not_reported_unknown(tmp_path, monkeypatch):
    """康熙 03 的 36 行用户人裁 book 写成书 ID、格号首段是 03：按格号读，不当「册名对不上」。"""
    r = _row("evt_H-u:1", "988mhdsvsz", "03:23:8:24", level="human", value="内", u=3)
    fb = _setup(tmp_path, monkeypatch, ["03"], {"a.jsonl": [r]})
    ev = _evs(fb)[0]
    assert ev["target"]["key"] == "03:23:8:24"
    assert "unknown" not in D.volume_fold_report(fb)


def test_hold_only_blocks_old_votes_new_votes_pass(tmp_path, monkeypatch):
    """名单只挡点名时已有的旧票（`before` 及以前）：之后的新票照常生效（殿本 98:67:9:21 挂待审、用户点完按结果走）。没写 before 一律挡。"""
    old = _row("cr:old", "098", "098:67:9:21", level="human", value="𭔃", u=1, ts="2026-12-05T00:00:00Z")
    new = _row("cr:new", "098", "098:67:9:21", level="human", value="寄", u=1, ts="2026-12-23T00:00:00Z")
    old_exact = _row("cr:oldx", "98", "98:67:9:21", level="human", value="𭔃", u=1, ts="2026-12-05T00:00:01Z")
    old_exact["extra"] = {"_vote": {"v": "confirm"}}
    new_exact = _row("cr:newx", "98", "98:67:9:21", level="human", value="寄", u=1, ts="2026-12-23T00:00:01Z")
    new_exact["extra"] = {"_vote": {"v": "confirm"}}
    other = _row("cr:o", "098", "098:67:9:22", level="human", value="寄", u=2, ts="2026-12-05T00:00:00Z")
    fb = _setup(tmp_path, monkeypatch, ["98"], {"a.jsonl": [old, new, old_exact, new_exact, other]})
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / D.FOLD_HOLD_FILE).write_text(
        json.dumps({"cell_key": "98:67:9:21", "before": "2026-12-22T12:30:00Z", "reason": "待审"}) + "\n"
        + json.dumps({"cell_key": "98:67:9:22", "reason": "没写 before：一律挡"}) + "\n", encoding="utf-8")
    monkeypatch.setattr("open_guji_cv.core.workspace.ws_config_dir", lambda *a, **k: cfg)
    keys = {e["id"]: e["target"]["key"] for e in _evs(fb)}
    assert keys["cr:old"] == "098:67:9:21"          # 旧票：不认名
    assert keys["cr:new"] == "98:67:9:21"           # 新票：认名生效
    assert "cr:oldx" not in keys                    # 已改成规范册名的旧读者票：不读
    assert keys["cr:newx"] == "98:67:9:21"          # 新票：读
    assert keys["cr:o"] == "098:67:9:22"            # 没写 before：一律挡


# ── 网站读者票补页表 rev（册 yaml 有 source_rev，票的锚只有 u）──────────────────────────────

def _rev_setup(tmp_path, monkeypatch, rows, ledger_rows, *, rev=4):
    fb = _setup(tmp_path, monkeypatch, ["66"], {"a.jsonl": rows})
    (tmp_path / "books" / "66.yaml").write_text(f"id: x\nsource_rev: {rev}\n" if rev else "id: x\n", encoding="utf-8")
    if ledger_rows is not None:
        (fb / "uid").mkdir(exist_ok=True)
        (fb / "uid" / "66.jsonl").write_text("".join(json.dumps({"v": 1, "book": "66", "page": 25, "map": m}) + "\n" for m in ledger_rows), encoding="utf-8")
    return fb


def _vote_row(i, key, u, *, value="宫", level="reader", confirmed=1, book="066"):
    r = _row(i, book, book + ":" + key.split(":", 1)[1], level=level, confirmed=confirmed, value=value, u=u)
    r["extra"] = {"_vote": {"v": 1, "ver": 4, "choice": "char"}}
    return r


def _ev_by_id(fb):
    return {e["id"]: e for e in _evs(fb)}


def test_web_vote_gets_source_rev_when_ledger_confirms_u_at_cell(tmp_path, monkeypatch):
    """册 yaml 写了 source_rev、票的锚只有 u：身份账里这个 u 现行版就在这个格 → 补该册 source_rev，RevGate 放行；原来被丢。"""
    from open_guji_cv.core.event_files import RevGate
    fb = _rev_setup(tmp_path, monkeypatch, [_vote_row("cr:1", "66:25:4:7", 3963)], [{"66:25:4:7": 3963}])
    e = _ev_by_id(fb)["cr:1"]
    assert e["target"]["anchor"]["source_rev"] == 4 and e["target"]["key"] == "66:25:4:7"
    assert RevGate(tmp_path / "books").admits_dict(e)
    assert D.volume_fold_report(fb)["rev_stamped"][("66", "66")][0] == 1


def test_web_vote_follows_u_to_new_cell(tmp_path, monkeypatch):
    """u 后来移到别的格：票跟着 u 走到现行版那格再放行，不绑回旧格号。"""
    fb = _rev_setup(tmp_path, monkeypatch, [_vote_row("cr:1", "66:25:4:7", 3963)],
                    [{"66:25:4:7": 3963, "66:25:4:8": 4000}, {"66:25:4:7": 4001, "66:25:4:8": 3963}])
    e = _ev_by_id(fb)["cr:1"]
    assert e["target"]["key"] == "66:25:4:8" and e["target"]["slot"] == 8 and e["target"]["anchor"]["source_rev"] == 4
    assert D.volume_fold_report(fb)["rev_moved"][("66", "66")][2] == ["66:25:4:7→66:25:4:8"]


def test_web_vote_not_stamped_when_u_gone_multi_or_no_ledger(tmp_path, monkeypatch):
    """u 现行版里查不到（作废）／落在多格／没有账：不补 rev，RevGate 照旧不采信；各按原因按册计数。每页取最后一条非空 map。"""
    from open_guji_cv.core.event_files import RevGate
    rows = [_vote_row("cr:gone", "66:25:4:9", 2, book="66"), _vote_row("cr:multi", "66:25:4:7", 1, book="66")]
    fb = _rev_setup(tmp_path, monkeypatch, rows, [{"66:25:4:7": 1, "66:25:4:9": 2}, {"66:25:4:7": 1, "66:25:4:8": 1}, {}])   # 末条空 map 不算；现行版：u1 在 7、8 两格，u2 不在
    evs = _ev_by_id(fb)
    assert all("source_rev" not in (e["target"].get("anchor") or {}) for e in evs.values())
    assert not RevGate(tmp_path / "books").admits_dict(evs["cr:multi"])
    rep = D.volume_fold_report(fb)
    assert rep["rev_u_multi"][("66", "66")][0] == 1 and rep["rev_u_gone"][("66", "66")][0] == 1
    fb2 = _rev_setup(tmp_path / "n", monkeypatch, [_vote_row("cr:n", "66:25:4:7", 1)], None)
    assert "source_rev" not in (_ev_by_id(fb2)["cr:n"]["target"].get("anchor") or {})
    assert D.volume_fold_report(fb2)["rev_no_ledger"][("66", "66")][0] == 1


def test_web_vote_dianben_01_confirmed_moves(tmp_path, monkeypatch):
    """殿本 01 册 CV4 对图确认的四条：u 已移格，票跟着 u 走（124:3:8→124:3:21、105:1:4→105:1:6、88:4:12→88:4:13、91:3:5→91:3:8）。"""
    moves = {"01:124:3:8": "01:124:3:21", "01:105:1:4": "01:105:1:6", "01:88:4:12": "01:88:4:13", "01:91:3:5": "01:91:3:8"}
    rows = [_vote_row(f"cr:{i}", k, 100 + i, book="01") for i, k in enumerate(moves)]
    fb = _setup(tmp_path, monkeypatch, ["01"], {"a.jsonl": rows})
    (tmp_path / "books" / "01.yaml").write_text("id: x\nsource_rev: 5\n", encoding="utf-8")
    (fb / "uid").mkdir()
    (fb / "uid" / "01.jsonl").write_text("".join(json.dumps({"v": 1, "page": int(k.split(":")[1]), "map": {"01:%s:%s:%s" % (k.split(":")[1], "1", "1"): 1, v: 100 + i}}) + "\n"
                                                for i, (k, v) in enumerate(moves.items())), encoding="utf-8")
    evs = _ev_by_id(fb)
    for i, (k, v) in enumerate(moves.items()):
        e = evs[f"cr:{i}"]
        assert e["target"]["key"] == v and e["target"]["anchor"]["source_rev"] == 5


def test_web_vote_rev_stamp_only_for_human_votes_in_rev_books(tmp_path, monkeypatch):
    """不补：未确认读者票（reader 级）、锚里已有 source_rev、册 yaml 没写 source_rev；非读者票的人裁（审页票等）照补。"""
    unconf = _vote_row("cr:u", "66:25:4:7", 3963, confirmed=0)
    plain = _row("evt_x", "66", "66:25:4:7", level="human", value="宫", u=3963)
    withrev = _vote_row("cr:w", "66:25:4:7", 3963)
    withrev["extra"]["_ev"] = {"target": {"book": "66", "key": "66:25:4:7", "anchor": {"u": 3963, "source_rev": 3}}, "p": {"shape": "宫", "v": "confirm", "level": "human"}}
    fb = _rev_setup(tmp_path, monkeypatch, [unconf, plain, withrev], [{"66:25:4:7": 3963}])
    evs = _ev_by_id(fb)
    assert "source_rev" not in (evs["cr:u"]["target"].get("anchor") or {})
    assert evs["evt_x"]["target"]["anchor"]["source_rev"] == 4
    assert evs["cr:w"]["target"]["anchor"]["source_rev"] == 3
    fb2 = _rev_setup(tmp_path / "n", monkeypatch, [_vote_row("cr:1", "66:25:4:7", 3963)], [{"66:25:4:7": 3963}], rev=None)
    assert "source_rev" not in (_ev_by_id(fb2)["cr:1"]["target"].get("anchor") or {})


def test_review_page_vote_without_vote_key_stamped_too(tmp_path, monkeypatch):
    """审页票（evt_H-web-…，无 _vote、有 u、同格）与读者票同等对待：补锚后 RevGate 放行；AI 级不补。"""
    from open_guji_cv.core.event_files import RevGate
    r = _row("evt_H-web-vol66-1_000001", "66", "66:25:4:7", level="human", value="宫", u=3963)
    ai = _row("evt_ai_1", "66", "66:25:4:9", level="ai", confirmed=1, value="宫", u=2)
    fb = _rev_setup(tmp_path, monkeypatch, [r, ai], [{"66:25:4:7": 3963, "66:25:4:9": 2}])
    evs = _ev_by_id(fb)
    assert evs["evt_H-web-vol66-1_000001"]["target"]["anchor"]["source_rev"] == 4
    assert RevGate(tmp_path / "books").admits_dict(evs["evt_H-web-vol66-1_000001"])
    assert "source_rev" not in (evs["evt_ai_1"]["target"].get("anchor") or {})


def test_excluded_pages_stamped_only_when_u_verified(tmp_path, monkeypatch):
    """殿本 01 册排除页 87–129（source_rev_compat_exclude_pages）：u 经身份账现行版核过仍在票写的这一格才补锚放行（ZM 12-22，01:88:6:6b 例）；
    u 已移走的不补不读、按册列出；排除页外照常补；网站票没带 u 的被闸丢但要报出来。"""
    from open_guji_cv.core.event_files import RevGate
    same = _row("evt_H-web-same", "01", "01:112:9:18", level="human", value="臣", u=7)
    moved = _row("evt_H-web-moved", "01", "01:113:9:18", level="human", value="國", u=9)
    outside = _row("evt_H-web-out", "01", "01:50:6:2", level="human", value="人", u=8)
    nou = _row("evt_H-web-nou", "01", "01:60:1:1", level="human", value="天", u=None)
    fb = _setup(tmp_path, monkeypatch, ["01"], {"a.jsonl": [same, moved, outside, nou]})
    (tmp_path / "books" / "01.yaml").write_text('id: x\nsource_rev: 5\nsource_rev_compat: [3, 4]\nsource_rev_compat_exclude_pages: ["87-129"]\n', encoding="utf-8")
    (fb / "uid").mkdir()
    (fb / "uid" / "01.jsonl").write_text("".join(json.dumps(x) + "\n" for x in (
        {"v": 1, "page": 112, "map": {"01:112:9:18": 7}}, {"v": 1, "page": 111, "map": {"01:111:9:18": 9}},
        {"v": 1, "page": 50, "map": {"01:50:6:2": 8}})), encoding="utf-8")
    evs = _ev_by_id(fb)
    gate = RevGate(tmp_path / "books")
    assert evs["evt_H-web-same"]["target"]["anchor"]["source_rev"] == 5 and gate.admits_dict(evs["evt_H-web-same"])
    assert "source_rev" not in (evs["evt_H-web-moved"]["target"].get("anchor") or {}) and not gate.admits_dict(evs["evt_H-web-moved"])
    assert evs["evt_H-web-out"]["target"]["anchor"]["source_rev"] == 5
    assert not gate.admits_dict(evs["evt_H-web-nou"])
    rep = D.volume_fold_report(fb)
    assert rep["rev_stamped_excluded"][("01", "01")][0] == 1
    assert rep["rev_excluded_moved"][("01", "01")][2] == ["01:113:9:18→01:111:9:18"]
    assert rep["rev_no_u"][("01", "01")][2] == ["01:60:1:1"]
