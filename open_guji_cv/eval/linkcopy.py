"""bench 里拷大目录用的「硬链接优先」拷贝（GM2 12-20：脉经 bench 在执行机 ENOSPC）。

bench 跑切字／读字前要把冻结工作区整份拷到 work/<run>/pred/ws，再拷借库 datahome/main/.borrowed；
这两份里体积大头是原图（data_full）和借库（字形库 .db），都是**只读**的：管线只往 products/、cache/ 等
写。所以原图类文件、借库文件用硬链接代替实拷（同盘不占空间），跨盘／文件系统不支持／目标已存在时退回 copy2。
products 等会被管线重写的文件一律实拷，不走这里（写进硬链接会改到源文件）。
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

#: 只读、体积大的原图类后缀（ws 拷贝里按后缀链接）
IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".jp2", ".gif", ".bmp"})


def _link_or_copy(src: str, dst: str) -> str:
    try:
        if os.path.lexists(dst):
            os.unlink(dst)
        os.link(src, dst)
    except OSError:                      # 跨盘、不支持硬链接、权限……
        shutil.copy2(src, dst)
    return dst


#: 切字类 bench（cut-2d／cut-gate／cut-rulers／cut-alt-cover 等）只读的字形库后缀：row_segment 的 roster_glyph 只 SELECT，
#: 不写库（脉经 bench 每份 pred 整拷 glyph*.db 三份 ~2GB 撑爆执行机，GM2 12-20）。会改库的读字类 bench（read_page 等）不传。
CUT_READONLY_SUFFIXES = IMAGE_SUFFIXES | frozenset({".db"})


def _linker(suffixes):
    def _fn(src: str, dst: str) -> str:
        if Path(src).suffix.lower() in suffixes:
            return _link_or_copy(src, dst)
        return shutil.copy2(src, dst)
    return _fn


def copy_shared(src, dst) -> None:
    """单个只读文件（原图）：硬链接优先，退回实拷。"""
    _link_or_copy(str(src), str(dst))


def copytree_ws(src, dst, *, ignore=None, dirs_exist_ok: bool = False, link_suffixes=IMAGE_SUFFIXES):
    """拷冻结工作区：`link_suffixes` 里的后缀（缺省原图）硬链接，其余（products、config、corpus……）实拷。
    切字类 bench 传 `CUT_READONLY_SUFFIXES`（再加只读的字形库 .db）。"""
    return shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=dirs_exist_ok, copy_function=_linker(frozenset(link_suffixes)))


def copytree_readonly(src, dst, *, ignore=None, dirs_exist_ok: bool = False):
    """拷只读库（借库 datahome/main/.borrowed）：全部文件硬链接，退回实拷。"""
    return shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=dirs_exist_ok, copy_function=_link_or_copy)
