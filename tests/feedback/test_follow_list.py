import pytest

from open_guji_cv.feedback import follow_list as fl


def test_parse_and_lookup(tmp_path, monkeypatch):
    f = tmp_path / "f.tsv"
    f.write_text("# 注释\n995e\t004\t12\tb\t备注\n995e\t4x\tabc\tb\n\n", encoding="utf-8")
    monkeypatch.setenv("GUJI_FOLLOW_LIST", str(f))
    s = fl.load_follow_list()
    assert s == {("995e", "4", 12)} and fl.is_follow_cell(s, "995e", "vol04", 12) and not fl.is_follow_cell(s, "995e", "4", 13)


def test_missing_raises_or_warns(monkeypatch):
    monkeypatch.setenv("GUJI_FOLLOW_LIST", "/nonexistent")
    monkeypatch.setitem(__import__("sys").modules, "guji_manager", None)
    with pytest.raises(fl.FollowListUnavailable):
        fl.load_follow_list()
    with pytest.warns(UserWarning):
        assert fl.load_follow_list("warn") == set()
