"""bench 拷贝硬链接优先（linkcopy）：原图/借库不占双份，products 一类仍实拷。"""
import os
import shutil

from open_guji_cv.eval.linkcopy import copy_shared, copytree_readonly, copytree_ws


def _mk(root):
    (root / "raw_imgs" / "01").mkdir(parents=True)
    (root / "products" / "01").mkdir(parents=True)
    (root / "raw_imgs" / "01" / "1.png").write_bytes(b"png")
    (root / "products" / "01" / "p1.json").write_text("{}")
    (root / "gold").mkdir()
    (root / "gold" / "g.jsonl").write_text("x")


def test_ws_images_linked_products_copied(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    _mk(src)
    copytree_ws(src, dst, ignore=shutil.ignore_patterns("gold"))
    assert (dst / "raw_imgs/01/1.png").read_bytes() == b"png"
    assert os.path.samefile(src / "raw_imgs/01/1.png", dst / "raw_imgs/01/1.png")
    assert not os.path.samefile(src / "products/01/p1.json", dst / "products/01/p1.json")
    (dst / "products/01/p1.json").write_text("changed")          # 重写 products 不动源
    assert (src / "products/01/p1.json").read_text() == "{}"
    assert not (dst / "gold").exists()


def test_readonly_all_linked_and_fallback(tmp_path, monkeypatch):
    src, dst = tmp_path / "b", tmp_path / "d"
    src.mkdir()
    (src / "glyph.db").write_bytes(b"db")
    copytree_readonly(src, dst)
    assert os.path.samefile(src / "glyph.db", dst / "glyph.db")
    monkeypatch.setattr(os, "link", lambda *a, **k: (_ for _ in ()).throw(OSError("xdev")))   # 跨盘退回实拷
    dst2 = tmp_path / "d2"
    copytree_readonly(src, dst2)
    assert (dst2 / "glyph.db").read_bytes() == b"db" and not os.path.samefile(src / "glyph.db", dst2 / "glyph.db")


def test_copy_shared_overwrites_existing(tmp_path):
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    a.write_bytes(b"1")
    b.write_bytes(b"old")
    copy_shared(a, b)
    assert b.read_bytes() == b"1"


def test_cut_suffixes_link_db(tmp_path):
    from open_guji_cv.eval.linkcopy import CUT_READONLY_SUFFIXES
    src, dst = tmp_path / "s", tmp_path / "d"
    (src / "output").mkdir(parents=True)
    (src / "output" / "glyph.db").write_bytes(b"db")
    (src / "output" / "note.json").write_text("{}")
    copytree_ws(src, dst)                                          # 缺省只链原图：库实拷
    assert not os.path.samefile(src / "output/glyph.db", dst / "output/glyph.db")
    dst2 = tmp_path / "d2"
    copytree_ws(src, dst2, link_suffixes=CUT_READONLY_SUFFIXES)    # 切字类 bench：库也硬链
    assert os.path.samefile(src / "output/glyph.db", dst2 / "output/glyph.db")
    assert not os.path.samefile(src / "output/note.json", dst2 / "output/note.json")
