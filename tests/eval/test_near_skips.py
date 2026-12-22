"""3b 方法因缺模型／缺书级文件被跳过时必须记下来（CV3 12-22，殿本缺 siku-zongmu 目录别名事故）。"""
from open_guji_cv.eval.benches.read import _near_skips


def test_missing_model_counts_rows_lost_in_test_vols_only():
    rep = {"models": {"cnn_small:gong": {"file": "m"}, "book_knn:men": {"error": "missing_model"}},
           "per_vol": {"vol04": {"role": "test", "groups": {"gong": {"triggered": 85}, "men": {"triggered": 628}}},
                       "vol06": {"role": "fit", "groups": {"men": {"triggered": 415}}}},
           "skipped_methods": ["x:y（登记表 z）"]}
    sk = _near_skips(rep)
    assert sk["missing_models"] == 1
    assert sk["rows_lost_upper"] == 628                     # 只算 test 册，fit 册不进 E 行
    assert sk["methods"][0].startswith("book_knn:men") and "x:y" in sk["methods"][1]


def test_nothing_skipped():
    sk = _near_skips({"models": {"a:b": {"file": "m"}}, "per_vol": {}})
    assert sk == {"methods": [], "missing_models": 0, "rows_lost_upper": 0}
