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
