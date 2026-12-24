"""eval/physical_cell：金标格 → 库里同一物理格的实例号（评测排除自己用）。两种版式各一册用例：脉经（册名 02／2 无 aliases）、殿本（vol01／01、v1 idx 坐标）。"""
from open_guji_cv.eval.physical_cell import PhysicalCellIndex, leaked, parse_cell_id, self_instances


def test_parse_forms():
    assert parse_cell_id("v2:02:28:8:14a") == (("2", 28, 8, 14), True)
    assert parse_cell_id("2:28:8:14a") == (("2", 28, 8, 14), True)
    assert parse_cell_id("v2:vol01:88:6:9b") == (("1", 88, 6, 9), True)
    assert parse_cell_id("v1:vol01:88:6:8") == (("1", 88, 6, 9), False)       # idx 从 0，换算格号 +1
    assert parse_cell_id("v2:2a:28:8:14") is None                              # 带字母的册名不按数值合并
    assert parse_cell_id("garbage") is None


def test_maijing_legacy_vol_name_is_excluded_without_aliases():
    """脉经 2 册：实例 v2:02:…，格号 2:…，产线 match.py 没 aliases 摘不掉，评测这里要摘掉。"""
    insts = ["v2:02:28:8:14a", "v2:02:28:8:15", "v2:02:28:9:14", "v2:03:28:8:14", "v2:2:29:1:1"]
    got = self_instances(["2:28:8:14a", "2:29:1:1", "2:99:1:1"], insts)
    assert got["2:28:8:14a"] == {"v2:02:28:8:14a"}
    assert got["2:29:1:1"] == {"v2:2:29:1:1"}
    assert got["2:99:1:1"] == set()                                           # 库里本来就没有自己
    assert leaked(["2:28:8:14a", "2:99:1:1"], insts) == ["2:28:8:14a"]


def test_dianben_vol_prefix_and_v1_slack():
    insts = ["v2:vol01:88:6:9b", "v1:vol01:88:6:8", "v1:vol01:88:6:20", "v2:vol02:88:6:9"]
    idx = PhysicalCellIndex(insts)
    got = idx.same("01:88:6:9b")
    assert "v2:vol01:88:6:9b" in got                                           # 精确坐标：格号差必须 0
    assert "v1:vol01:88:6:8" in got                                            # v1 未确认坐标：±2 容差
    assert "v1:vol01:88:6:20" not in got and "v2:vol02:88:6:9" not in got
    assert "v2:vol01:88:6:9b" not in idx.same("01:88:6:12")                    # 两边都精确，差 3 不摘；


def test_exact_neighbor_not_removed():
    """同列相邻两格恰是同一字是真证据，不能平白摘掉。"""
    idx = PhysicalCellIndex(["v2:02:5:3:7", "v2:02:5:3:8"])
    assert idx.same("2:5:3:7") == {"v2:02:5:3:7"}


def test_u_and_sha_catch_resegmented_cells():
    """重切换了格号，库里挂旧坐标的实例按 u／同图 sha 仍摘得掉；没给映射就只按坐标。"""
    insts = ["v2:2:10:1:5", "v2:2:10:1:9"]
    u = {"2:10:2:5": "U1", "v2:2:10:1:5": "U1"}
    sha = {"2:10:2:5": "S1", "v2:2:10:1:9": "S1"}
    assert self_instances(["2:10:2:5"], insts)["2:10:2:5"] == set()
    got = self_instances(["2:10:2:5"], insts, u_of=u.get, inst_u=u.get, sha_of=sha.get, inst_sha=sha.get)
    assert got["2:10:2:5"] == {"v2:2:10:1:5", "v2:2:10:1:9"}


def test_dianben_old_spellings_and_unparsed_reported():
    """殿本 g24 库里的旧写法：波浪线（带切分版本 rN）、撤库标签前缀、负格号；认不出的要计数，不能静默当不是自己。"""
    assert parse_cell_id("v1~r2~vol01~77~7~10") == (("1", 77, 7, 11), False)
    assert parse_cell_id("bare~r2~vol01~12~7~11") == (("1", 12, 7, 11), True)
    assert parse_cell_id("v2~r2~vol02~145~5~7a") == (("2", 145, 5, 7), True)
    assert parse_cell_id("qiefen-lp-evicted:v2:vol02:150:3:20") == (("2", 150, 3, 20), True)
    assert parse_cell_id("v2:vol01:24:6:-1") == (("1", 24, 6, -1), True)
    insts = ["bare~r2~vol01~12~7~11", "v2~r3~vol01~12~7~11", "qiefen-lp-evicted:v2:vol01:12:7:11", "oddball-id"]
    idx = PhysicalCellIndex(insts)
    st = idx.stats()
    assert st["total"] == 4 and st["unparsed"] == 1 and st["unparsed_head"] == ["oddball-id"]
    assert st["rev_tagged"] == 2 and st["evicted_tag"] == 1
    assert len(idx.same("01:12:7:11")) == 3                                      # 缺省不看版本：多摘不漏摘
    assert idx.same("01:12:7:11", revs={3, 4}) == {"v2~r3~vol01~12~7~11", "qiefen-lp-evicted:v2:vol01:12:7:11"}


def test_uid_ledger_resolves_old_coordinates_by_admission_time():
    """账只追加：重切换后旧坐标的实例按「入库时间前最新一条」查当时的 u，现行格查最新一条。"""
    from open_guji_cv.eval.physical_cell import UidLedger
    led = UidLedger([
        {"ts": "2026-12-01T00:00:00Z", "book": "2", "page": 6, "map": {"2:6:1:5": 100, "2:6:1:6": 101}},
        {"ts": "2026-12-05T00:00:00Z", "book": "2", "page": 6, "map": {"2:6:1:5": 101, "2:6:1:6": 200}},
    ])
    assert led.u_current("2:6:1:6") == "u200"
    assert led.u_at("v2:02:6:1:6", "2026-12-03T00:00:00Z") == "u101"           # 入库时是旧切分
    assert led.u_at("v2:02:6:1:6", "2026-12-06T00:00:00Z") == "u200"
    assert led.u_at("v2:02:6:1:6", "2026-11-20T00:00:00Z") == "u101" and led.stats()["early_fallback"] == 1
    assert led.u_at("v2:02:9:9:9", None) is None and led.stats()["missing"] == 1
    # 与 PhysicalCellIndex 合用：格 2:6:1:5 现行 u101，旧坐标 6 号格入库时 u101 → 同一物理格
    idx = PhysicalCellIndex(["v2:02:6:1:6"], inst_u=lambda i: led.u_at(i, "2026-12-03T00:00:00Z"))
    assert idx.same("2:6:1:5", u=led.u_current("2:6:1:5")) == {"v2:02:6:1:6"}


def test_is_self_match_old_volume_name_and_sub():
    from open_guji_cv.eval.physical_cell import is_self_match as f
    assert f("2:28:8:14a", "v2:02:28:8:14a")          # 脉经 2 册：旧册名 02 与 2 是同一格（产线 aliases 缺时排不掉）
    assert f("1:28:10:10", "v2:vol01:28:10:10")
    assert f("alt!2:28:8:14", "v2:02:28:8:14b")        # 夹注 a／b 去掉再比
    assert not f("2:28:8:14", "v2:02:28:8:15")
    assert not f("2:28:8:14", "v2:03:28:8:14")
    assert not f("2:28:8:14", None)


# ── widen_self_exclusion（评测留一摘自己改按物理格；2026-12-23）──────────────────────────────

class _FakeMatcher:
    def __init__(self, ids):
        self._ids = list(ids)

    def _same_cell_rows(self, cell_id):          # 产线口径的替身：只认字面相等
        return {j for j, i in enumerate(self._ids) if i == cell_id}


def test_widen_self_exclusion_coordinate_variants():
    from open_guji_cv.eval.physical_cell import widen_self_exclusion
    m = _FakeMatcher(["v2:02:5:3:7", "02:5:3:8", "v2:2:9:1:1"])
    widen_self_exclusion(m)
    assert m._same_cell_rows("2:5:3:7") == {0}           # 册 02＝2，产线字面比认不得
    assert m._same_cell_rows("02:5:3:8") == {1}


def test_widen_self_exclusion_frame_changed_same_u():
    """同一格框变了（坐标对不上）、u 没变：仍摘得掉自己。"""
    from open_guji_cv.eval.physical_cell import widen_self_exclusion
    m = _FakeMatcher(["v2:01:5:3:7", "v2:01:5:9:2"])
    inst_u = {"v2:01:5:3:7": "u100"}.get
    widen_self_exclusion(m, u_of={"01:5:4:7": "u100"}.get, inst_u=inst_u)   # 重切后同一格坐标成了 4:7
    assert m._same_cell_rows("01:5:4:7") == {0}
    widen_self_exclusion(_FakeMatcher(["v2:01:5:3:7"]))                       # 不给 u 时只按坐标：摘不到
    assert _FakeMatcher(["v2:01:5:3:7"])._same_cell_rows("01:5:4:7") == set()


def test_u_match_needs_same_volume():
    """u 每册各自发号：别册同号的 u 不能算同一格（字形库自检线程 12-23 提醒）。"""
    ids = ["v2:vol01:5:1:1", "v2:vol02:9:3:4"]
    idx = PhysicalCellIndex(ids, inst_u=lambda i: "u7")
    assert idx.same("v2:vol01:77:2:2", u="u7") == {"v2:vol01:5:1:1"}
    assert idx.same("v2:vol02:77:2:2", u="u7") == {"v2:vol02:9:3:4"}


def test_build_u_hooks_reads_ledger_and_admissions(tmp_path, monkeypatch):
    """按 u 摘自己的钩子：库在工作区、身份账与 admissions 在数据目录（GUJI_DATA_HOME/main/<工作区 id>）。"""
    import json
    from open_guji_cv.eval.physical_cell import build_u_hooks
    dh = tmp_path / "dh" / "main" / "wsX"
    (dh / "feedback" / "uid").mkdir(parents=True)
    (dh / "output" / "glyph_store").mkdir(parents=True)
    (dh / "feedback" / "uid" / "01.jsonl").write_text(json.dumps(
        {"ts": "2026-11-25T00:00:00Z", "book": "01", "page": 5, "map": {"v2:vol01:5:2:3": 77}}) + "\n", encoding="utf-8")
    (dh / "output" / "glyph_store" / "admissions.jsonl").write_text(json.dumps(
        {"instance_id": "v2:vol01:5:2:3", "admitted_at": "2026-12-01T00:00:00+00:00"}) + "\n", encoding="utf-8")
    ws = tmp_path / "ws" / "wsX" / "output"
    ws.mkdir(parents=True)
    monkeypatch.setenv("GUJI_DATA_HOME", str(tmp_path / "dh"))
    h = build_u_hooks(ws / "glyph-g1.db")
    assert h["u_of"]("v2:vol01:5:2:3") == "u77" and h["inst_u"]("v2:vol01:5:2:3") == "u77"
    monkeypatch.delenv("GUJI_DATA_HOME")
    assert build_u_hooks(ws / "glyph-g1.db") == {}
