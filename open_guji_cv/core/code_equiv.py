"""代码等价登记（2026-10-20，sheldon 定）：「产物逐字节不变」的提速改动不让各册产物过期。

## 为什么

Step 模块与它的 `code_deps` 进产物指纹（`core/engine.py::code_hash`），改一个字符各册这一步
以下全线判过期、整册重算。这是对的——改算法就该重算。但纯提速的改动（加索引、按需算、
缓存）产物逐字节不变，重算一遍白花几个小时，久而久之没人敢动热点代码。

## 怎么用

改完代码，用 `scripts/code_equiv.py check` 拿旧版本（`--base`）与工作区现版本在同一批页上
各跑一遍受影响的步，**产物逐页 sha256 全部相同**才打印登记行（一行 JSON）；把登记行追加到同目录的
`code_equiv_entries.jsonl` 末尾，同一个 PR 里提交（2026-12-04 清理 S1 起登记在数据文件里，本模块不再写
`Equiv(...)` 字面量，`tests/guards/test_code_equiv.py` 守着）。登记的意思是「这个模块新代码的指纹 ≡ 旧代码的指纹」：`_module_source_hash`
算出新哈希后查这张表，换回旧哈希，于是指纹、`self_hash`、`guji status` 都看不出代码变过。

## 纪律

- **只登记逐字节相同的改动。** 结果哪怕只差浮点末位，也不许登记——那是算法改动，该重算。
- 证据写进 `evidence`：哪个基线 commit、哪册哪些页、多少页逐字节相同。页要够杂（正文、
  夹注、难页），一册几十页起步；能多册更好。
- 本模块不在任何 Step 的 `code_deps` 里（`tests/guards/test_code_equiv.py` 守着），改它不动指纹。
- 登记行**只增不删**：删一行，曾经靠它保持新鲜的产物就会全部判过期。
- 链式：A→B、B→C 都登记了，A 也映到 C（多次提速叠加）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Equiv:
    module: str
    new: str
    """改后的「只认代码」哈希（`engine.code_only_text` 的 sha256 全长）。"""
    old: str
    """改前的哈希；指纹里继续用它。"""
    evidence: str

#: 登记行在包内数据文件 `code_equiv_entries.jsonl`（一行一条 {module, new, old, evidence}，按登记先后；清理 S1，2026-12-04
#: 从本模块的 Python 字面量原样搬出，894 条）。新登记往文件末尾追加一行，**只增不删**。文件缺了直接报错——
#: 悄悄当空表会让所有登记过的改动重新判过期。
ENTRIES_FILE = Path(__file__).with_name("code_equiv_entries.jsonl")


def _load_entries() -> tuple[Equiv, ...]:
    if not ENTRIES_FILE.is_file():
        raise FileNotFoundError(f"代码等价登记文件不见了：{ENTRIES_FILE}（cv 包装坏了？各册指纹会全变）")
    out = []
    for ln, line in enumerate(ENTRIES_FILE.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            d = json.loads(line)
            if set(d) != {"module", "new", "old", "evidence"}:
                raise ValueError(f"{ENTRIES_FILE.name} 第 {ln} 行字段不对：{sorted(d)}")
            out.append(Equiv(**d))
    return tuple(out)


ENTRIES: tuple[Equiv, ...] = _load_entries()


#: 搬过家的模块：新模块名 → (搬家前的模块名, 搬家前的代码哈希)。指纹里模块名也进哈希，所以搬家要换回旧名字。
#: 只在「现在的代码（经 ENTRIES 换算后）仍等于搬家前那一版」时生效（见 engine._fingerprint_name）；之后真改了就按新名字，
#: 照常判过期。搬家时只有 import 路径变的模块，在 ENTRIES 里另登 new→old 哈希。登记纪律同 ENTRIES：只增不删。
#: 切分模块化（2026-10-30，Sheldon 定）：代码搬进 books/<套书>/。
MOVED: dict[str, tuple[str, str]] = {
    "open_guji_cv.books.siku_zongmu.column_triage": ("open_guji_cv.utils.column_triage", "9b98ee76d1a45032e014e3d385297dac192f3a07e2b0e0de7b96f226e716580b"),
    "open_guji_cv.books.siku_zongmu.column_pair_merge": ("open_guji_cv.utils.column_pair_merge", "1b943e53a2d01db37949866b3b8f43c25f64e787096c6b0ce14a456441a7ecfd"),
    "open_guji_cv.books.siku_zongmu.column_types": ("open_guji_cv.utils.column_types", "85b6a36a684c2236c43f60a3826357e4785f17abbe2dcb4ad97dc4f7bfa6a41a"),
    "open_guji_cv.books.siku_zongmu.pitch_rescue": ("open_guji_cv.utils.pitch_rescue", "e28dc2b23ab157ae34104369194741aad2d87e8a8966267f8fcb558247818b72"),
    "open_guji_cv.seg.cut_select": ("open_guji_cv.utils.cut_select", "fad2da0e7322c7d0da354c2d1b246346060609fc616f53a33d4f46dfe5c4b13b"),
    "open_guji_cv.seg.seam": ("open_guji_cv.utils.seam", "2d3f4c680d5a1aabb68c5773ce6a2b67afe20ccbd9fe561b64c29131e1e0b671"),
    "open_guji_cv.books.siku_zongmu.jiazhu_split": ("open_guji_cv.utils.jiazhu_split", "e7c605b8247e14f4aae7c90c1e05be0a8b01cb32dbdbf2a9e6cb5e7086fcc82b"),
    "open_guji_cv.books.siku_zongmu.roster_glyph": ("open_guji_cv.utils.roster_glyph", "84f0636a76c93b4c74dbe25919b99100ae8dce8db18e7e41561db839d5f3ab68"),
    "open_guji_cv.books.siku_zongmu.roster_segment": ("open_guji_cv.utils.roster_segment", "894c946b329304625f8db915124b62a2308affe244fbb9b301506d43d008496f"),
    "open_guji_cv.books.siku_zongmu.row_boundaries": ("open_guji_cv.utils.row_boundaries", "7ca231b5277f35b458362ba6ede3e992585607d06c4e9cd01d78cea71e4633be"),
    "open_guji_cv.books.siku_zongmu.row_grid": ("open_guji_cv.utils.row_grid", "283f1e2564615d55bf27c6f5638ee10d949c05d3953c74eb5398d6c2a38d2a0e"),
    "open_guji_cv.books.siku_zongmu.yolo_tool_infer": ("open_guji_cv.utils.yolo_tool_infer", "33de2955e1c3eb8871f723c7929a8f62bd8baf37074777f20362918fdc33ba95"),
    "open_guji_cv.books.beixing.line_layout": ("open_guji_cv.utils.line_layout", "33f17f6be1f6f2f54345bc970f61c2772b41dc670bb602d006e478c1b6259d24"),
    "open_guji_cv.books.beixing.run_segment": ("open_guji_cv.utils.run_segment", "e770b30c24de8dfa927e615547d66e109b8f6a97ae6e6a0726bbdf66473a6a17"),
    "open_guji_cv.books.zengguang_youxue.free_blocks": ("open_guji_cv.utils.free_blocks", "eef4c4c127d5f5acb5f5b143a276d613f76fc2d78239be2cb298b5a5050e8d5f"),
    "open_guji_cv.books.zengguang_youxue.free_columns": ("open_guji_cv.utils.free_columns", "277550471a0881db4e62e7192e6c6fb25f785fe545f9eb9912f447ab35a06a6f"),
    "open_guji_cv.books.zengguang_youxue.free_cells": ("open_guji_cv.utils.free_cells", "761eaa8e09be2cb1c1736bf1aaf528a2c62e6e63aee8ffb001f32e0ca47559c6"),
    "open_guji_cv.books.zengguang_youxue.free_rectify": ("open_guji_cv.utils.free_rectify", "9f39c373de06349d1d040ff488b152f36820f11c2b20e9b2a43a8563c7093ab0"),
    "open_guji_cv.books.zengguang_youxue.free_ocr": ("open_guji_cv.utils.free_ocr", "d913668cfa50b267394c24ae0193d1d9ae859d5510179f74e40499dd477ebf41"),
    # 书级代码第 2 步：缺省实现改名（_MV_IMPL）
    "open_guji_cv.impl.free.free_blocks": ("open_guji_cv.books.zengguang_youxue.free_blocks", "eef4c4c127d5f5acb5f5b143a276d613f76fc2d78239be2cb298b5a5050e8d5f"),
    "open_guji_cv.impl.free.free_cells": ("open_guji_cv.books.zengguang_youxue.free_cells", "761eaa8e09be2cb1c1736bf1aaf528a2c62e6e63aee8ffb001f32e0ca47559c6"),
    "open_guji_cv.impl.free.free_columns": ("open_guji_cv.books.zengguang_youxue.free_columns", "277550471a0881db4e62e7192e6c6fb25f785fe545f9eb9912f447ab35a06a6f"),
    "open_guji_cv.impl.free.free_ocr": ("open_guji_cv.books.zengguang_youxue.free_ocr", "d913668cfa50b267394c24ae0193d1d9ae859d5510179f74e40499dd477ebf41"),
    "open_guji_cv.impl.free.free_rectify": ("open_guji_cv.books.zengguang_youxue.free_rectify", "9f39c373de06349d1d040ff488b152f36820f11c2b20e9b2a43a8563c7093ab0"),
    "open_guji_cv.impl.keben.border": ("open_guji_cv.books.siku_zongmu.border", "fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e"),
    "open_guji_cv.impl.keben.column": ("open_guji_cv.books.siku_zongmu.column", "57eac44b46c0ce8126d45774bcf309f6a628aec75259f3692568ff7456a8e54b"),
    "open_guji_cv.impl.keben.column_pair_merge": ("open_guji_cv.books.siku_zongmu.column_pair_merge", "1b943e53a2d01db37949866b3b8f43c25f64e787096c6b0ce14a456441a7ecfd"),
    "open_guji_cv.impl.keben.column_triage": ("open_guji_cv.books.siku_zongmu.column_triage", "9b98ee76d1a45032e014e3d385297dac192f3a07e2b0e0de7b96f226e716580b"),
    "open_guji_cv.impl.keben.column_types": ("open_guji_cv.books.siku_zongmu.column_types", "85b6a36a684c2236c43f60a3826357e4785f17abbe2dcb4ad97dc4f7bfa6a41a"),
    "open_guji_cv.impl.keben.jiazhu_split": ("open_guji_cv.books.siku_zongmu.jiazhu_split", "e7c605b8247e14f4aae7c90c1e05be0a8b01cb32dbdbf2a9e6cb5e7086fcc82b"),
    "open_guji_cv.impl.keben.jiazhu_step": ("open_guji_cv.books.siku_zongmu.jiazhu_step", "095bb58deee8dcb0f81c030c1f8037b39dd193000f95baa14205588939810c67"),
    "open_guji_cv.impl.keben.pitch_rescue": ("open_guji_cv.books.siku_zongmu.pitch_rescue", "c007e49e89d7adc65bac5b96e4305f23e0c759b7d640b66122a92a1d84040fdc"),
    "open_guji_cv.impl.keben.roster_glyph": ("open_guji_cv.books.siku_zongmu.roster_glyph", "84f0636a76c93b4c74dbe25919b99100ae8dce8db18e7e41561db839d5f3ab68"),
    "open_guji_cv.impl.keben.roster_segment": ("open_guji_cv.books.siku_zongmu.roster_segment", "30963e0ad1fea0ae9ce4714a7d1aa397979da6d665b3e5fe383e0bd55fee95dc"),
    "open_guji_cv.impl.keben.row_boundaries": ("open_guji_cv.books.siku_zongmu.row_boundaries", "4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c"),
    "open_guji_cv.impl.keben.row_grid": ("open_guji_cv.books.siku_zongmu.row_grid", "283f1e2564615d55bf27c6f5638ee10d949c05d3953c74eb5398d6c2a38d2a0e"),
    "open_guji_cv.impl.keben.yolo_tool_infer": ("open_guji_cv.books.siku_zongmu.yolo_tool_infer", "33de2955e1c3eb8871f723c7929a8f62bd8baf37074777f20362918fdc33ba95"),
    "open_guji_cv.impl.modern.line_layout": ("open_guji_cv.books.beixing.line_layout", "33f17f6be1f6f2f54345bc970f61c2772b41dc670bb602d006e478c1b6259d24"),
    "open_guji_cv.impl.modern.run_segment": ("open_guji_cv.books.beixing.run_segment", "e770b30c24de8dfa927e615547d66e109b8f6a97ae6e6a0726bbdf66473a6a17"),
    # 写本共用实现（CV2 2026-11-29，用户定「写本共用切分代码放回 cv」）：史記书仓 code/ k28 的六个模块搬进 impl/wenben，
    # 书配置 seg_impl: wenben 打开。目标名＝史記（seg_set: shiji_wyg＋code: 28）各步指纹里这几个模块进指纹的名字、哈希＝k28 那一版
    # （roster_segment 经上面 ENTRIES 换回 k28 的哈希）；SPLITS 里以书仓名登记的合项（seal_ink＋row_hooks＋seg_overrides）
    # 由 engine._split_alias 按目标名去配。史記换用后 42 册各步 code_hash 逐位不变（tests/test_wenben_impl.py 守）。
    "open_guji_cv.impl.wenben.roster_segment": ("guji_book.shiji_wyg.roster_segment", "7e31f48f4541b14df3cd3fe5123f1204b69e70a13765b493c54f48f4852c83a5"),
    "open_guji_cv.impl.wenben.roster_glyph": ("open_guji_cv.books.shiji_wyg.roster_glyph", "84f0636a76c93b4c74dbe25919b99100ae8dce8db18e7e41561db839d5f3ab68"),
    "open_guji_cv.impl.wenben.jiazhu_step": ("guji_book.shiji_wyg.jiazhu_step", "d9d49c9e5734a6f06eae91260a093ecf27e5fcfe92ee78e98cbf5425b4aa0787"),
    "open_guji_cv.impl.wenben.seal_ink": ("guji_book.shiji_wyg.seal_ink", "ddfdec934a1f07f81a14ab0a0083a6aefc272d8055aff9942b30c23d9f826a25"),
    "open_guji_cv.impl.wenben.patch_clean": ("guji_book.shiji_wyg.patch_clean", "9552af62dfaa3d20cf433a6da6fdf9d855f5caf796f6f60a86fb7b15fe3c77a6"),
    "open_guji_cv.impl.wenben.follow_ref_hooks": ("guji_book.shiji_wyg.follow_ref_rival", "f32f1ab4592261511f169bf4e0436e081200ba227456748fcde31bb3b3644a8f"),
}


#: 套书分叉的复制：复制出来的模块 → (原模块名, 分叉时的代码哈希，经 ENTRIES 换算后)。与 MOVED 的区别是原模块还在
#: （别的套书照用）。复制还是分叉时那一版，这套书的指纹就记原模块名，产物不过期；之后这套书改了自己那份，照常过期。
#: 纪律同 ENTRIES：只增不删（2026-11-04，全唐文分叉 Step3 行切分）。
FORKED: dict[str, tuple[str, str]] = {
    # column_span／seam_rows 从 free_cells 原样拆到 free_span（free_cells 仍再导出；line_ocr 只用这两个函数，code_deps 由 free_cells 换成 free_span；
    # cv dev afc806a7，CV2 2026-12-21）。原模块还在，按「复制」登：ENTRIES 把 free_span 的代码换算成 v0.12.4 的 free_cells 哈希，
    # 这里按原名记，line_ocr 指纹不变；之后 free_span 真改了就按新名字、照常过期。
    # 证据：字貫册10 10 页 line_ocr（真跑 PaddleOCR）对 v0.12.4 逐字节同
    "open_guji_cv.impl.free.free_span": ("open_guji_cv.impl.free.free_cells", "41c317228adfb062a3bb6cca51fc138f69b8d1d2c15bfbac94e387199f350e4a"),
    "open_guji_cv.books.quantangwen.row_boundaries": ("open_guji_cv.books.siku_zongmu.row_boundaries", "4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c"),
    "open_guji_cv.books.quantangwen.jiazhu_split": ("open_guji_cv.books.siku_zongmu.jiazhu_split", "e7c605b8247e14f4aae7c90c1e05be0a8b01cb32dbdbf2a9e6cb5e7086fcc82b"),
}

#: 拆过的模块：旧模块名 → (拆分前的代码哈希, [(拆出来的新模块, 拆分时的代码哈希), …])。
#: 一个模块拆成几块，Step 的模块表从一项变几项，指纹公式就变了；这里登记了，算指纹时几块都在、代码都还是
#: 拆分时那一版，就合回一项（旧名＋旧哈希，见 engine._collapse_splits），产物不过期。之后任何一块真改了就不合并，
#: 照常过期。用到旧模块的 Step 要在 code_deps 里列齐全部几块。纪律同 ENTRIES：只增不删；拆出来的块又拆或又搬时，
#: 把那一项的块表换成最新的几块（旧哈希不动，块表里的旧块已不存在，留着也合不上）。
#: 也用来登 Step 新加的 code_dep（不是拆分）：旧模块名就是 Step 模块自己，块表＝它自己＋新加的那个模块；
#: 两块都还是登记时那一版就合回原来一项，指纹不变（row_segment＋jiazhu_step 空实现，cv#1011）。这种项不是错登，别删。
SPLITS: dict[str, tuple[str, tuple[tuple[str, str], ...]]] = {
    # 不是拆分、是 cell_cut 新加 code_dep impl.free.free_pin（free 版式按列钉字界，cell_cut.col_pins 缺省关、不调；CV2 2026-12-22）：
    # 两块都还是这一版时合回 cell_cut 一项（规范哈希，上面 ENTRIES 已把加开关后的 cell_cut 换回 dad6cff8…），指纹不变；之后哪块真改了照常过期
    # （证据：字貫册10 10 页 cell_cut（含 line_ocr 行）对 origin/dev 逐字节同，scripts/code_equiv.py check，CV2 2026-12-22）
    "open_guji_cv.steps.cell_cut": ("dad6cff8a49bf0bfb04f0210cd7ae7fe87aff5916ed5a8f19d689fc3ac66f310", (
        ("open_guji_cv.steps.cell_cut", "dad6cff8a49bf0bfb04f0210cd7ae7fe87aff5916ed5a8f19d689fc3ac66f310"),
        ("open_guji_cv.impl.free.free_pin", "6622e464068bcf9748d00138222fef212cc50e87086489cb0e894c5c091f01aa"))),
    # 不是拆分、是 cell_cut／free_to_cells 新加 code_dep impl.free.free_span（free_cells 把 column_span／seam_rows 再导出，依赖链上多了它；
    # cv dev afc806a7，CV2 2026-12-21）：两块都还是这一版（free_cells 经 ENTRIES、free_span 经 ENTRIES＋MOVED 都换算回 v0.12.4 的
    # free_cells 哈希）时合回 free_cells 一项，两步指纹与 v0.12.4 相同；之后哪块真改了照常过期
    # （证据：字貫册10 10 页 cell_cut（含 line_ocr 行）、free_to_cells 对 v0.12.4 逐字节同）
    "open_guji_cv.impl.free.free_cells": ("41c317228adfb062a3bb6cca51fc138f69b8d1d2c15bfbac94e387199f350e4a", (
        ("open_guji_cv.impl.free.free_cells", "41c317228adfb062a3bb6cca51fc138f69b8d1d2c15bfbac94e387199f350e4a"),
        ("open_guji_cv.impl.free.free_span", "41c317228adfb062a3bb6cca51fc138f69b8d1d2c15bfbac94e387199f350e4a"))),
    # （原 2026-12-08 一条 cell_shrink＋frame_strip＋frame_detect 合回 cd306dde… 的登记早已因 cell_shrink 后续真改动失效，键同名、dict 只留一条，这里替换。）
    # 2026-12-28 Stage 2-B 模块化拆分（纯搬家、零行为变化、params_hash 逐位不变）：把参数/校验/序列化去键常量搬进 cell_shrink_params、
    # 框线/界行/内框/骑线/列端重裁与整列找框辅助函数搬进 cell_shrink_frame；cell_shrink.py 保持全部 151 个顶层符号 re-export。
    # 证据：汉书 01/02/26（wenben）＋脉经 01（keben）16 个真页（3,537 张 char_patch）run_page 对 origin/dev JSON 与 patch SHA-256 逐字节相同（0 diff）；
    # 6 种代表册 × 45 步 code_hash 0 diff。三块都还是这一版时合回拆分前 origin/dev 规范哈希 282d62bf…，各书不过期；之后哪块真改了照常过期。
    "open_guji_cv.steps.cell_shrink": ("282d62bf20e3a81f94ec91a9d565ece5f7ef9c9db840bb5d9d5bb778f0156b23", (
        ("open_guji_cv.steps.cell_shrink", "b4c2ea59799b32b8960f0f3b62a4ef4385ce337b7fd041145628687d2bb4dc02"),
        ("open_guji_cv.steps.cell_shrink_params", "a149d0c195081b9eb781f018ec111c0fe0b80fcf58b4fa5a01c4a76a78ed6d3e"),
        ("open_guji_cv.steps.cell_shrink_frame", "a9fc5545d86982309ad8e705746938ad75aa2320c9f67ef06742c04c3d8235c4"))),
    # 不是拆分、是 cell_shrink 新加 code_dep seg.patch_line（字块上下缘版框线残渣擦除，cell_shrink.patch_line_erase 缺省关、不调；CV2 12-17，T3 带框线）：
    # 以 seg.frame_detect 为锚合回（cell_shrink 那项 SPLITS 的块表早随 cell_shrink 哈希换算而对不上，各块在指纹里是分开的）；两块都还是这一版时
    # 合回 frame_detect 一项（同位置、同名同哈希），cell_shrink 指纹与 v0.11.23 相同；之后哪块真改了照常过期
    # （证据：后汉书18 12 页 cell_shrink 对 v0.11.23（e52c630d）逐字节同，scripts/code_equiv.py check，CV2 2026-12-17）
    "open_guji_cv.seg.frame_detect": ("7921ec1b6489b908f95a699ed6ad112880f177c152642fe2d4123bc273b393ee", (
        ("open_guji_cv.seg.frame_detect", "7921ec1b6489b908f95a699ed6ad112880f177c152642fe2d4123bc273b393ee"),
        ("open_guji_cv.seg.patch_line", "deb4cb30cdee2b9217a7981883e5c11ebc34f248d210b43308e4ea82e0e615bf"),
        # 再加 code_dep seg.ring_read（字头圈里读字，cell_shrink.frame_detect.ring_read 缺省关、不调；KX 12-18，PR #2828）：
        # 证据：殿本康熙字典第 3 册 8 页 cell_shrink 对 origin/dev 逐字节同（scripts/code_equiv.py check，KX 2026-12-18）
        ("open_guji_cv.seg.ring_read", "3e285aa63c5c6c63d6c50f4a15ecac919ea7f33ed41baa55be407f7636821de9"))),
    # 不是拆分、是 decide_gate 新加 code_dep utils.cellkey（12-16 起 ref_shift 子列口径走 cellkey.split_slot；cv 362e99ab3）
    # 与 clustering.seeding（缺省关的不变量检测读强简体清单；cv f0f7613f4，CV4 12-17）：两块都还是这一版时合回 decide_gate 一项
    # （规范哈希，上面 ENTRIES 已把 decide_gate／cellkey 的新代码换回 v0.11.23 的哈希），指纹与 v0.11.23 相同（c2089c9a）；之后哪块真改了照常过期
    # （证据：汉书册 35 的 27 页 decide_gate 对 v0.11.23 逐字节同，scripts/code_equiv.py check --gate decide_gate，CV4 2026-12-17）
    "open_guji_cv.gates.decide_gate": ("826b94bc6ae8c7069bfbd9e19d641f36f31f9f97f00c79789cd3cc4736f5fcbb", (
        ("open_guji_cv.gates.decide_gate", "826b94bc6ae8c7069bfbd9e19d641f36f31f9f97f00c79789cd3cc4736f5fcbb"),
        ("open_guji_cv.utils.cellkey", "8db0ec5d0a6ca1f9123d1d610a9caebf038f7ac0b7c73ac986cb3cef97639c99"),
        ("open_guji_cv.clustering.seeding", "6d489493356c2a5b36e2e8f3ba115702a6751d2ede70b31c0a8b210a742e94bc"))),
    # 不是拆分、是 3c glyph_candidate 新加 code_dep clustering.uni_ocr（3f 外部单字 OCR 融合，glyph_candidate.ocr_fuse 缺省 0、不调；CV3 2026-12-04）：
    # 两块都还是这一版时合回 glyph_candidate 一项（规范哈希，上面 ENTRIES 已把加参数后的换算回来），指纹与 dev b5c87ef9 相同；之后哪块真改了照常过期
    "open_guji_cv.steps.glyph_candidate": ("69f2fc1b87ab34802cdf4fb2429235580eec436734d3bceffaf598ee404f4712", (
        ("open_guji_cv.steps.glyph_candidate", "69f2fc1b87ab34802cdf4fb2429235580eec436734d3bceffaf598ee404f4712"),
        ("open_guji_cv.clustering.uni_ocr", "5d3ad1f60c60f06b08b18cd37ef8fb77764ae643ab594c2cef0c97beb68ade7e"))),
    # 不是拆分、是 column_warp 新加 code_dep seg.edge_expand（列窗外扩，column_warp.edge_expand 缺省关、不调；CV2 2026-12-03）：
    # 两块都还是这一版时合回 column_warp 一项（规范哈希，上面 ENTRIES 已把加开关后的换算回来），指纹与 dev 相同；之后哪块真改了照常过期
    "open_guji_cv.steps.column_warp": ("18cef7d2ba3a258aae2057ab103133a381f82ddd08da46674207019e8d9e4f29", (
        ("open_guji_cv.steps.column_warp", "18cef7d2ba3a258aae2057ab103133a381f82ddd08da46674207019e8d9e4f29"),
        ("open_guji_cv.seg.edge_expand", "3983395ae8857fea667f49ac1557e9a776676f2004ee997162d75fa874b1d6e3"))),
    # 不是拆分、是 border_detect 新加 code_dep impl.keben.crop_fix（页图裁偏的列线修正，border_detect.crop_fix 缺省关、不调；CV1 Q12 2026-12-01，cv#2384）：
    # 两块都还是这一版时合回 border_detect 一项（规范哈希，上面 ENTRIES 已把加开关后的换算回来），指纹与 dev 相同；之后哪块真改了照常过期
    "open_guji_cv.steps.border_detect": ("3ae398ba0cfb5484d4e08e9be95bba628765633346bc784eaeb92bce984d3b78", (
        ("open_guji_cv.steps.border_detect", "3ae398ba0cfb5484d4e08e9be95bba628765633346bc784eaeb92bce984d3b78"),
        ("open_guji_cv.impl.keben.crop_fix", "122b64e544102a3338779550b93ded07e6569652a5338abdab125ef4a790e553"))),
    # 不是拆分、是收尾 char_decide 新加 code_dep feedback.wenyi（文意缓存读口算键用 stable_maps／context；seed_admit.wenyi_read 缺省关、关着不调；
    # CV0 定加进 code_deps，CV4 2026-12-01）：两块都还是这一版时合回 seed_admit_groups 一项（规范哈希），指纹与 dev fc5af98 相同；之后哪块真改了照常过期
    "open_guji_cv.steps.seed_admit_groups": ("57718e6ae8363bfbb6c5f7142c960ca1b874b21284fa26acd83a57f4121ef351", (
        ("open_guji_cv.steps.seed_admit_groups", "57718e6ae8363bfbb6c5f7142c960ca1b874b21284fa26acd83a57f4121ef351"),
        ("open_guji_cv.feedback.wenyi", "fcf3df209968c61b1d49f983cf3e95f3461dd4d4453385e9d524d4043f11387f"))),
    # 不是拆分、是 column_geometry 新加 code_dep seg.col_kind（列类型兜底，col_kind_guess 缺省关、不调；CV2 Q12 2026-12-01）：
    # 两块都还是这一版时合回 column_geometry 一项（规范哈希，上面 ENTRIES 已把加开关后的换算回来），指纹与 dev 8e7a102 相同；之后哪块真改了照常过期
    "open_guji_cv.steps.column_geometry": ("de718735a257853f416228480a6cc7174d2d1f6b39a977ea6d48233a6a3f5fad", (
        ("open_guji_cv.steps.column_geometry", "de718735a257853f416228480a6cc7174d2d1f6b39a977ea6d48233a6a3f5fad"),
        ("open_guji_cv.seg.col_kind", "b721c3257a5ecfc9bf3738d330e9a33d80d3cb63f3e1c3c4d4691216ad1068c5"))),
    # 不是拆分、是收尾 glyph_analyzer 新加 code_dep clustering.fuse_score（统一概率打分器，glyph_analyzer.fuse 缺省 None、不调；CV3 Q8 2026-12-01）：
    # 两块都还是这一版时合回 glyph_analyzer 一项（规范哈希，上面 ENTRIES 已把加参数后的换算回来），指纹与 dev d31a8a3 相同；之后哪块真改了照常过期
    # #2703（2026-12-06，CV3 补候选，CV4 登）：glyph_analyzer 又新加 code_dep groups.release_gate（carve_pairs 读刻形对表，cand_src／carve 缺省关、不调）。
    # 上面 fuse_score 那一项的 534f 版 glyph_analyzer 早被 dev 上 3f OCR 那次改动换掉（现行规范哈希是 afc3…，dev 上这一项已合不上），
    # 所以块表换成「现行 glyph_analyzer＋release_gate」两块，合回 afc3… 一项，指纹与 dev ddd20ac6 相同（code_hash 与 dev 逐位同，已核）；之后哪块真改了照常过期
    "open_guji_cv.steps.glyph_analyzer": ("afc3c45be1ca3ac3ef858a30fde2b35b1077956a9c5ab138f9dc1731e63b5315", (
        ("open_guji_cv.steps.glyph_analyzer", "afc3c45be1ca3ac3ef858a30fde2b35b1077956a9c5ab138f9dc1731e63b5315"),
        ("open_guji_cv.groups.release_gate", "e09877f95ef69e987d1bb5bf9a519dad74c1b13189e8fca47813a326ab1ca215"))),
    # 不是拆分、是 4d 读 3b 新加了一个 code_dep（groups/flow_solver：flow_solver 解法的指纹函数，char_decide 与 group_decision 都加；
    # 缺省读 3b、3b 没有就本地现算，产物逐字节不变，见上 ENTRIES 里 flow／seed_admit／group_decision 各行与 scripts/code_equiv.py check 证据；CV4 2026-11-29）：
    # 两块都还是这一版时合回 flow 一项，指纹与 dev 6b82e8d 逐步相同；之后哪块真改了照常过期
    "open_guji_cv.groups.flow": ("729efea8115af2e1c2a509fb8fcca614fe39665bcf6074ae00dbd2f15d9bdccb", (
        ("open_guji_cv.groups.flow", "729efea8115af2e1c2a509fb8fcca614fe39665bcf6074ae00dbd2f15d9bdccb"),
        ("open_guji_cv.groups.flow_solver", "81a4373699ae18d98835bf2acac38c659317dcb9e1642634a1e8c930e0bfd46d"))),
    # 不是拆分、是 cut_gate 新加 code_dep。历史：2026-11-29 加 impl.keben.boundary_net（判官分旗 judge_net，缺省空、不调；当时登的
    # 是 cut_gate f91957b7…＋boundary_net fe93efc6… 合回 f91957b7…）；之后 cut_gate 真改过（外来墨旗 #2283 等，指纹照常变），那一项已合不上。
    # 2026-11-30（CV2）再加 gates.cell_quality（字框质量模型，cut_gate.cell_quality 缺省空、不调）：字典一个旧名只能有一项，换成现行这一版——
    # cut_gate（规范哈希，上面 ENTRIES 已把加开关后的换算回来）＋cell_quality 都还是这一版时合回 cut_gate 一项，指纹与 dev 72e0ddd 相同；
    # boundary_net 照旧单列一项。之后哪块真改了照常过期
    "open_guji_cv.gates.cut_gate": ("167dfef2f5065701e8986287c20f5458ac92639e9e3580b7097a70528d3da0b6", (
        ("open_guji_cv.gates.cut_gate", "167dfef2f5065701e8986287c20f5458ac92639e9e3580b7097a70528d3da0b6"),
        ("open_guji_cv.seg.end_ink", "db887f221ece6657105f704d307b6b30fe51a7cad0040de4778d7ba72bce645a"))),
    # 结构拆分 C5（CV3 2026-11-28）：groups/near_methods.py（3b 方法登记表）拆成包——一方法一模块（cnn_small … pair_clf）、公用的 _base、
    # 包根留 METHODS／parse_spec／load_method／method_fingerprint 并转出口全部旧名。纯搬家：顶层定义搬前搬后 ast.dump 逐个相同（相对 import 多一层点），
    # 唯一改动 REPO＝parents[2]→parents[3]（文件深一层，值相同）。用到它的四步（glyph_near、glyph_analyzer、glyph_vis、group_decision）
    # code_deps 在 near_methods 后列齐 12 块；都还是这一版时合回 near_methods 一项，指纹与 origin/dev 02a98489 逐步相同。
    "open_guji_cv.groups.near_methods": ("9a3255c676bcb1bfa3175469d0b26c251cdaa55211c8d8a04f02baab3c06cf5e", (
        ("open_guji_cv.groups.near_methods", "3bea586c86d2cfc3cf771d4540078d97d37f3444781f4fa07722d477051ff311"),
        ("open_guji_cv.groups.near_methods._base", "165d858f8ac039d8c8c0fd28bbfdbfb312998f782d3360086febaa0623fe769d"),
        ("open_guji_cv.groups.near_methods.cnn_small", "869ca46317dbf8f75d81a94736471c5643496cf7a4ad56a332e04698c100c22c"),
        ("open_guji_cv.groups.near_methods.rr_shape", "d65f3506ae4315ba0197a8b9af1bc44749c31ec1c8b0f68e8905140b1301ac60"),
        ("open_guji_cv.groups.near_methods.wu_shape", "ed5b87b70c113c07dd52723dbb1c6f4c62a86676dcb5eef3f4222e0a518e8e1e"),
        ("open_guji_cv.groups.near_methods.hou_shape", "d2f8485dca499cd43efa96d2ab61a5103dc8bc1dc47d083e6da7cf90aaa32c37"),
        ("open_guji_cv.groups.near_methods.part_shape", "50616482cd05eb4c37a5a41f431df852deab0968ddae43877a8471b8ffa2b31b"),
        ("open_guji_cv.groups.near_methods.pair_shape", "355dc8658403d4023c52cc70bf3d5bb2d0abc9ebb445de76d2299207e1f46b86"),
        ("open_guji_cv.groups.near_methods.book_knn", "d49feb40ee4b8c568c447fa2b637e01109e1ba473accc1611e3291a1864ec66c"),
        ("open_guji_cv.groups.near_methods.near_knn", "6ee37e47c9375d1e9b25b0a820d2b9f950f434cb758e8699b52368c984c61708"),
        ("open_guji_cv.groups.near_methods.stroke_veto", "f86ddb4452ba68b5a5f38116ddb398c24b1620575272617433ec63d61ce8eeab"),
        ("open_guji_cv.groups.near_methods.flow_shape", "ad7e2fa8747a6baf3d345f3e18a5f10fec7ab27fc3f3e3c804200fa0b7dfa8bb"),
        ("open_guji_cv.groups.near_methods.pair_clf", "b0f0fe6719e48640ecaf3381df99d5156275205b3bf38ca8237056783bfd3045"),
        # 4d 清理（CV3 2026-11-28）：新加的 flow_solver 一块（flow_solver.<解法> 五个方法），没书配它时不影响产物，见 _FLOW_SOLVER_1128
        ("open_guji_cv.groups.near_methods.flow_solver", "1333d6a2b845a4b8a784ef6311367966cfd1901748d0ab80f7134f481345b4cb"),
        # Q4（CV3 2026-12-01）：新加的 group_disc 一块（通用组内分类器），没书配它时不影响产物，见 _GROUP_DISC_1201
        ("open_guji_cv.groups.near_methods.group_disc", "ca03b4c97a6097a6056b828355afd1268f987db508e6e58783cdb7d3bdb57b7f"),
        # CV3 12-03：新加的 family_clf 一块（字族 K 类分类器），没书配它时不影响产物，见 _FAMILY_CLF_1203
        ("open_guji_cv.groups.near_methods.family_clf", "7eb9c192efebb69e94376c3a07606c549f5e58fd6064ba40c04196553c70cfb2"),)),
    # 2026-11-28 vis3 影子（CV4，cv #2042）：seed_admit 新加 code_dep seed_admit_vis3（缺省关的影子读口，只写 evidence.vis3_shadow），
    # 同时 seed_admit_params 加缺省 false 的 vis3_shadow（不进参数 dump）。两块都还是这一版时合回 seed_admit_params 一项，指纹不变；
    # 证据同上面 seed_admit 那条 Equiv（char_decide 殿本 vol01 3 页与 origin/dev 逐字节相同）。
    # 2026-12-15 CV4 整理第一步：参数表（_RETIRED／_MOVED_TO_BOOK／_ALWAYS_ON／_CONSTANTS／_DUMP_DROP(_HASH) 等 340 行数据，另有
    # _RARE_REF_COORD_MIN_COV／_SAME_WRITING_KEEP／NEAR_FROM_3B_DEFAULT／SOLVER_FROM_3B_DEFAULT 四个小常量）从 seed_admit_params 原样搬到
    # seed_admit_params_tables（纯搬家）。两块都还是这一版时合回 seed_admit_params 一项（旧哈希＝拆分前 dev 941a6afef 的规范哈希），指纹不变。
    # 同键只留一条：11-28 vis3 那条（params＋seed_admit_vis3 合回 d67115b…）早已因 params 后续真改动失效，这里替换掉。
    "open_guji_cv.steps.seed_admit_params": ("6dac4a2b96c25f67403a85516dd221c5c4d082a96aec50a8ab2c986749fa39f7", (
        ("open_guji_cv.steps.seed_admit_params", "00ee441d38e8b02aad81d15a009753a8703a1a2bd24499ad8341b994f69a214d"),
        ("open_guji_cv.steps.seed_admit_params_tables", "cb7000ce7ad1915928922d4ad5bc7f26af3e0a521480f6ce1ab5827e4bcc5a56"),)),
    # 全唐文书仓 k13 覆盖了 impl.keben.admit_lanes（四条无参照补放通道，只在册配置写了 seed_admit.book_lanes 时调）。
    # 没写 book_lanes 的册（004 起）钩子根本不 import，产物同 k11；写了的（001–003）参数指纹本就跟着 book_lanes 变。
    # 所以书仓这一版 admit_lanes 按 cv 缺省模块记（单块「拆分」＝改名），下面 seed_admit 那条照样合回，k11→k13 不过期。
    # 书仓之后改了 admit_lanes 就不再合，seed_admit 照常过期（CV4 2026-11-26，QTW 004–030 改钉 k13）。必须排在 seed_admit 条目之前。
    "open_guji_cv.impl.keben.admit_lanes": ("26976aeeb23db0ece76f341f7cefbc0c2a4e25fbed3faa4671bcace3f4672cac", (
        ("guji_book.quantangwen.admit_lanes", "110539c6e051bd89a943b9ed5d57b045fecaed7a5e401d9f69383265317de8ac"),)),
    # seed_admit 的参数类与参数表搬到 steps.seed_admit_params（CV4 整理 2026-11-23，纯搬家，殿本 vol28 16 页、全唐文 020 16 页、
    # 史記 02 18 页 seed_admit 产物与 dev b189b2e 逐字节相同）：两块都还是这一版时合回 seed_admit 一项，各书不过期。
    # 历史（已失效，键与新条目同名，dict 只留一条）：seed_admit 旧哈希 1f1f1fb43270，块表 seed_admit／common／lanes／shapes／params＋impl.keben.admit_lanes（2026-11-23／26，CV4 PR3c）
    # seed_admit 11-28 重登（CV4 P1a）：11-23／11-26 那条（拆出 params／common／lanes／shapes）在 dev 上早已失效（之后几个 PR 真改过这些模块，
    # 块哈希对不上、没再合回），各册当前指纹是各块分列。这次再拆（纯搬家，seed_admit.py＋seed_admit_lanes.py 里的格况／字组／定字／否决／
    # 备选切法／疑问码／按页参数各遍搬进新模块，不改一行逻辑，只改了 groups 里一处 `_coord_refs(ctx, page, {})` →
    # `coord_refs(_opt(ctx, "align_ref", page))`，两者等价）：旧哈希取拆分前 dev d226f31 的 seed_admit／seed_admit_lanes 规范哈希，
    # 下面几块都还是这一版时合回原来的一项，指纹与 dev d226f31 逐步相同（check_fp_change 0 步变）；之后哪块真改了照常过期。
    # 证据：①AST 逐定义比对（顶层函数／类／常量搬前搬后 ast.dump 相同，仅 groups 里那一行等价替换、_align／_coord_refs 改调 decide 的解析、StepSpec.code_deps 加项）；
    # ②全量测试与 dev 同一批失败（环境缺件），其余全过；未另跑真书页产物比对（纯搬家，需要时用 scripts/code_equiv.py check）。
    # 2026-11-28 P3b（CV4）：seed_admit.py 与 seed_admit_cell_state.py 把六个不读放行状态的探测器抽成函数、各 pass 多收一个可选参数
    # （给了 4c cell_state 产物里的探测原值就用，不给照旧现算），块表这两块换成新哈希，旧哈希不动。证据：①decide-bench small 史記 03
    # （231 页）基线 dev 与本分支（cell_state 产物在、收尾读它）seed_admit 逐页 JSON 全相同、翻转 0 格；②tests/test_cell_state.py 收尾读产物与现算逐格相同；
    # ③全量测试与 dev 同一批环境缺件失败。未跑殿本／全唐文（无工作区），开 cell_state 的书另有验证。
    # 2026-12-15 CV4 整理第一步（定字收尾拆分，纯搬家、逻辑未改）：`SeedAdmitStep._run_page`（1000 多行）拆成页准备（steps.seed_admit_prep：
    # prepare_verdicts／prepare_tables／_align）、逐格准入（seed_admit_cell：CellEnv／admit_cell）、后处理四阶段（seed_admit_post：
    # group_flow_phase／lanes_phase／checks_phase／holds_phase／_coord_refs），函数体逐字搬出（提取方法由 AST 自由变量分析生成，缩进少几级；
    # 循环体里的 `continue` 改成返回四个页头计数）。四块都还是这一版时合回 seed_admit 一项（旧哈希＝拆分前 dev 941a6afef 的规范哈希），
    # 各书 char_decide 不过期；之后哪块真改了照常过期。**同键只留一条**：11-28 P1a 那条（块表含 cell_state／groups／pick／veto／altcut／reasons／
    # page_params／decide）早已因后续真改动失效（各册当前指纹是各块分列），这里替换成上面四块。
    "open_guji_cv.steps.seed_admit": ("2179db43592ab40e2066cbbe32fa6ee388e408997fb83353b04a56428b9a4ec5", (
        ("open_guji_cv.steps.seed_admit", "65438773bd7e0a7766c36c0e17dec555ea70c3455bfdad2663332f9e73f717d2"),
        ("open_guji_cv.steps.seed_admit_prep", "7c4c7177851d7d3b4b88e7a18b0299a5b31d856f2a7fad4f9bcd8079f7751155"),
        ("open_guji_cv.steps.seed_admit_cell", "951ba8b9c3b7a49d5895b328bfb7982aefe1758f7234ca4201f236934eb12d54"),
        ("open_guji_cv.steps.seed_admit_post", "ab4bc26c751ee307fd42b827cf266ae560afc0f5fde0d4557eead2400ea8198d"),)),
    "open_guji_cv.steps.seed_admit_lanes": ("98fdf5949dc19daa7d1e913c39e02a2d6a9f5fc3683d8d9586957b882317aac0", (
        ("open_guji_cv.steps.seed_admit_lanes", "c3744c75872b13cf3fbbc21c150125afdbc4b1857a2bdd35c5126863813d9e77"),)),
    # 不是拆分、是 seed_admit 新加了一个 code_dep（书级钩子 follow_ref_hooks，缺省 rival_skip=None；2026-11-13 A22）：
    # pua_v2_codes 与 follow_ref_hooks 都还是这一版时合回 pua_v2_codes 一项，指纹不变。书仓覆盖了钩子的书（史記）照常过期
    # 不是拆分、是 seed_admit 补列 code_dep groups.hou_shape（#1729 起 seed_admit 就 import 它，当时没列进 code_deps，
    # manager 守卫 test_code_deps_coverage 报红；A31 2026-11-20）：rr_shape 与 hou_shape 都还是这一版时合回 rr_shape 一项，
    # seed_admit 指纹不变（现有产物不过期）；之后哪块真改了照常过期。
    "open_guji_cv.groups.rr_shape": ("b2aa48311b2c4854f09f4af3c7eb4b3efc4e4d11b2d6bc5ab21b4e5bfacea273", (
        ("open_guji_cv.groups.rr_shape", "b2aa48311b2c4854f09f4af3c7eb4b3efc4e4d11b2d6bc5ab21b4e5bfacea273"),
        ("open_guji_cv.groups.hou_shape", "b8c36f23d4a5861bdce91d9dafdd19cb3264b0be2f026f56dfafa61d03e2deb1"))),
    "open_guji_cv.utils.pua_v2_codes": ("909be2f3c3054883a2666af3e775e9baaa5a6e0f9ba73f3f04f99137dffde528", (
        ("open_guji_cv.utils.pua_v2_codes", "909be2f3c3054883a2666af3e775e9baaa5a6e0f9ba73f3f04f99137dffde528"),
        ("open_guji_cv.impl.keben.follow_ref_hooks", "67ffed25de9e2f114bfd57a4f490d1fa5a7e162d02b1a0174d92bc45543b4895"))),
    "open_guji_cv.utils.border_geometry": ("20c5f6fde41a30ad2e22200be0a97a793ceef3492e283b0fff92cb657bb896fb", (
        ("open_guji_cv.impl.keben.border", "f4989571d81cbb4d988c77cf5e4622dd57634df0ad8dbe31ee9ec432c563d0c1"),
        ("open_guji_cv.seg.polyline", "bf94b777e8bd227b12a64916ee3a2bf7bc457163047bdc9126a3f164e52825d4"),
        ("open_guji_cv.seg.frame_types", "910317f58be2061fbe06468ba3abf2de685e6250440b1008b8308fd37561fa4b"))),
    "open_guji_cv.utils.peak_line_search": ("90afd63cf2eec6ace053c4d470d1568c3c39582a532c99d2a929cec5bf016890", (
        ("open_guji_cv.seg.grid", "93f436b06ca22e975e211d5e194b5bc657cc6cdba0b6b3438bb6ba9c4e49780a"),
        ("open_guji_cv.seg.lines", "322ed871071601159e4123bfdb1b4b8ffb10c07cb0616c7783c003f0e88d8e61"))),
    "open_guji_cv.utils.column_projection": ("614cc9b0f4ffcb6f151c15c8bd56824df81d5e01edb4fb3bd8df3176e3c645ef", (
        ("open_guji_cv.seg.warp", "5e750f4a8781a7ca6ea8a6916d330d7a27719a91fafb4814aa2e62a8bc5af353"),
        ("open_guji_cv.seg.profile", "508270c9484b07c734e3c671f123093ecdd2405c0851340e5d0deb3437cd6609"),
        ("open_guji_cv.impl.keben.column", "4465ac6dfe85c0eaba56e06d75c260285f7fd5a02cef69cc5787ba8e0caae3dd"))),
    # （原 2026-12-25 一条 row_segment＋seg.guanxian_cut 合回 f2c6fba8… 的登记已因 row_segment 后续真改动失效，键同名、dict 只留一条，这里替换。）
    # 2026-12-28 Stage 2-A 模块化拆分（纯搬家、零行为变化、params_hash 逐位不变）：把参数/校验与路径工具搬进 row_segment_params、
    # 印章/去印点/框线残渣/书名列拟合搬进 row_segment_seal、人钉整列格换算/细条挪缝/列端墨吸收/配页小工具搬进 row_segment_manual；
    # row_segment.py 保持全部 190 个顶层符号 re-export。证据：QTW/SJ/SKZM/ZM 16 个真页（含 keben/wenben）run_page 对 origin/dev JSON SHA-256 逐字节相同（0 diff）；
    # 6 种代表册 × 45 步 code_hash 0 diff。四块都还是这一版时合回拆分前 origin/dev 规范哈希 146474cb…，各书不过期；之后哪块真改了照常过期。
    "open_guji_cv.steps.row_segment": ("146474cb2fc9b3918af58e029ea3d67d7f66d6e3235b09fd36b72efe85d9dda2", (
        ("open_guji_cv.steps.row_segment", "38c8495e363cb76e64168c6a6e1c50763f87e9cd673528704913b16114a3fc9c"),
        ("open_guji_cv.steps.row_segment_params", "f6be2d9ebfced1780b985a43b5243fd223254e5b4607071628b7759e5914dc84"),
        ("open_guji_cv.steps.row_segment_seal", "f07f3cad5db6551e493743a3e399d78cba4312b09decb2308bfe54aad97c2a39"),
        ("open_guji_cv.steps.row_segment_manual", "cf7bb0a8b3ced16a02d16c4b76dfd8f1eb80f4aac4c78debbafc90d861c48ab1"))),
    # 2027-01-01 纯搬家（CV3）：库指纹搬进 glyph_lib_fp、匹配器外包的几层搬进 glyph_matchers，同时删掉只剩测试在用的 `_with_same_gate`；
    # glyph_match 照旧再导出老名字。证据：拆前拆后逐个函数比语法树全同（只差 code_deps 多列两个新模块）、46 步 code_hash 逐一相同。三块都还是这一版时合回拆前的
    # 16b0838b…，各书不过期；之后哪块真改了照常过期。（原 2026-11-06 补 code_dep glyph_rules 的一条键同名、glyph_match 早已改过不再生效，换掉。）
    "open_guji_cv.steps.glyph_match": ("16b0838b641572a66f4296924627a5c4f2c4caf5a1991e8dbded7cc784bc3e35", (
        ("open_guji_cv.steps.glyph_match", "1c7b23fc1c47cb81df36f80e323ae255cb51ac7d4380ea84bdf2a4eaa4379518"),
        ("open_guji_cv.steps.glyph_lib_fp", "8067d98015cf1af9b4475c088541f96654019a70871906b19a5dcfe21a30ad0c"),
        ("open_guji_cv.steps.glyph_matchers", "64a227dfba0594a01d0b7c7428bd32c792fa2f34c8ffdfaae5db1f109bb2d731"))),
    # （原有一条 align_ref＋utils.han_ranges 合回 0daed9… 的登记（2026-11-06，补登记 han_ranges）：align_ref 之后早已改过、不再生效，
    #  键与下面 2026-12-01 那条同名，dict 只能留一条，2026-12-01 GM2 换掉；han_ranges 现照常单列一项。）
    # 不是拆分、是补 code_dep（cv #2345，2026-12-01）：align_ref、context_decide 起 import steps.decide（agree_unsure），
    # 补进 code_deps。Step 模块与 steps.decide 都还是这一版（经 ENTRIES 换算后）时合回 Step 模块一项，指纹与 740f5105 相同；之后哪块真改了照常过期
    # 2026-12-04 再补 code_dep groups.registry（cv #2652，align_ref.lib_gate_near 判同字组；开关缺省关）：三块都还是这一版时
    # 合回 Step 模块一项，指纹与 dev c15d0c58 相同；之后哪块真改了照常过期
    "open_guji_cv.steps.align_ref": ("1c4789b64ad098e05dafbe3e44573e5e0599b8aa240dbb24f9932a26f7614110", (
        ("open_guji_cv.steps.align_ref", "1c4789b64ad098e05dafbe3e44573e5e0599b8aa240dbb24f9932a26f7614110"),
        ("open_guji_cv.steps.decide", "dfb56b89cdb723d82a3fb17def6ab15fcd938a461575139297f4f860337f0858"),
        ("open_guji_cv.groups.registry", "f878d64c10d110fef8316ea390c3388a4f673e795a310991a4a999f8a85622f2"))),
    "open_guji_cv.steps.context_decide": ("442732ff599c28b52a7dca9064ce776441c2f9b4dadf867d9863d380e6a43a1a", (
        ("open_guji_cv.steps.context_decide", "442732ff599c28b52a7dca9064ce776441c2f9b4dadf867d9863d380e6a43a1a"),
        ("open_guji_cv.steps.decide", "dfb56b89cdb723d82a3fb17def6ab15fcd938a461575139297f4f860337f0858"))),
    # （seed_admit 原有一条 seed_admit＋utils.pua_v2_codes 合回 af7627… 的登记：seed_admit 之后早已改过、不再生效，
    #  键与上面 2026-11-23 那条同名，dict 只能留一条，2026-11-23 CV4 删去。）
    # 不是拆分、是 row_segment 新加了一个 code_dep（小注格类型分类器 impl.keben.jiazhu_net，`jiazhu_net` 参数缺省空、不调；
    # CV2 2026-12-01，cv #2308）：boundary_net 与 jiazhu_net 都还是这一版时合回 boundary_net 一项，再由下面 seg_overrides 那项合回。
    # 必须排在 seg_overrides 那项之前；cut_gate 的模块表里没有 jiazhu_net，这条对它不生效；之后哪块真改了照常过期
    "open_guji_cv.impl.keben.boundary_net": ("fe93efc675386ed4fb74ecc92dd19be6f9d2949c07c342ad741b4bf1ddde5765", (
        ("open_guji_cv.impl.keben.boundary_net", "fe93efc675386ed4fb74ecc92dd19be6f9d2949c07c342ad741b4bf1ddde5765"),
        ("open_guji_cv.impl.keben.jiazhu_net", "781ec2c88aaef7391043493b2ef18ab047f58773bfd290eda3e250d2c1f952bf"))),
    # 不是拆分、是 row_segment 新加了一个 code_dep（字间界线判官 impl.keben.boundary_net，`boundary_net` 参数缺省空、不调；
    # CV2 2026-11-26）：seg_overrides 与 boundary_net 都还是这一版时合回 seg_overrides 一项，再由下面 seal_ink 那项合回。
    # 必须排在 seal_ink 那项之前；之后哪块真改了照常过期
    "open_guji_cv.feedback.seg_overrides": ("81f5eb066e4d8fca8df69f95ef375ffb3196ccd30e850a35c099ee9648733fd0", (
        ("open_guji_cv.feedback.seg_overrides", "81f5eb066e4d8fca8df69f95ef375ffb3196ccd30e850a35c099ee9648733fd0"),
        ("open_guji_cv.impl.keben.boundary_net", "fe93efc675386ed4fb74ecc92dd19be6f9d2949c07c342ad741b4bf1ddde5765"))),
    # 不是拆分、是 row_segment 新加了两个 code_dep（书级钩子 row_hooks，缺省三个钩子都是 None；人定切分读取入口
    # seg_overrides，「哪些人定屏蔽格位表」的规则在它里头；2026-11-12 A22《切分三方向》第 4、5 步）：
    # 三块都还是这一版时合回 seal_ink 一项，再由下一项合回 jiazhu_step。
    # 必须排在下一项之前（_collapse_splits 按登记顺序合）
    "open_guji_cv.impl.keben.seal_ink": ("eb14ac23baa75eb2a4b7304f152687cdb0b3ecef596da6cacfaca988645fa418", (
        ("open_guji_cv.impl.keben.seal_ink", "eb14ac23baa75eb2a4b7304f152687cdb0b3ecef596da6cacfaca988645fa418"),
        ("open_guji_cv.impl.keben.row_hooks", "52ffeffbf71bc6b94a9789068b94fa5d25d5076700c2bfba730a9e1d2c6cf459"),
        ("open_guji_cv.feedback.seg_overrides", "81f5eb066e4d8fca8df69f95ef375ffb3196ccd30e850a35c099ee9648733fd0"))),
    # 同上，史記书仓覆盖了 seal_ink：书仓 seal_ink 与缺省 row_hooks 都还是这一版时合回书仓 seal_ink 一项
    "guji_book.shiji_wyg.seal_ink": ("ddfdec934a1f07f81a14ab0a0083a6aefc272d8055aff9942b30c23d9f826a25", (
        ("guji_book.shiji_wyg.seal_ink", "ddfdec934a1f07f81a14ab0a0083a6aefc272d8055aff9942b30c23d9f826a25"),
        ("open_guji_cv.impl.keben.row_hooks", "52ffeffbf71bc6b94a9789068b94fa5d25d5076700c2bfba730a9e1d2c6cf459"),
        ("open_guji_cv.feedback.seg_overrides", "81f5eb066e4d8fca8df69f95ef375ffb3196ccd30e850a35c099ee9648733fd0"))),
    # 不是拆分、是 row_segment 新加了一个 code_dep（书级钩子 seal_ink，缺省什么都不做；cv #1375 书级代码第 4 步）：
    # jiazhu_step 与 seal_ink 都还是这一版时合回 jiazhu_step 一项（键＝v0.6.39 时 jiazhu_step 进指纹的名字，搬家前的旧名）
    "open_guji_cv.books.siku_zongmu.jiazhu_step": ("095bb58deee8dcb0f81c030c1f8037b39dd193000f95baa14205588939810c67", (
        ("open_guji_cv.impl.keben.jiazhu_step", "095bb58deee8dcb0f81c030c1f8037b39dd193000f95baa14205588939810c67"),
        ("open_guji_cv.impl.keben.seal_ink", "eb14ac23baa75eb2a4b7304f152687cdb0b3ecef596da6cacfaca988645fa418"))),
    # 同上，史記书仓 k2（书级模块；书仓 code/equiv.yaml 只支持 moved／forked／entries，合项登在这里）：
    # 书仓 jiazhu_step（经书仓 entries 换回 k1 的 941e…）与新钩子 seal_ink 都还是 k2 这一版时，合回 k1 时进指纹的那一项
    "open_guji_cv.books.shiji_wyg.jiazhu_step": ("941e17d3b4de9157f37c8515f28ba8f3ae681c076bc97fb121d9c690bf5af0a0", (
        ("guji_book.shiji_wyg.jiazhu_step", "941e17d3b4de9157f37c8515f28ba8f3ae681c076bc97fb121d9c690bf5af0a0"),
        ("guji_book.shiji_wyg.seal_ink", "ddfdec934a1f07f81a14ab0a0083a6aefc272d8055aff9942b30c23d9f826a25"))),
    # 不是拆分、是 cell_shrink 新加了一个 code_dep（书级钩子 patch_clean「发前清格」，缺省不清；2026-11-10 SJ）：
    # 两块都还是这一版时合回 cell_shrink 一项。史記书仓覆盖了 patch_clean（k3 起）就照常过期，那是要的
    # （原登记 "open_guji_cv.steps.cell_shrink": ("94585c12…", ((cell_shrink, 94585c12…), (impl.keben.patch_clean, 44241a22…)))
    #  2026-12-08 KX 让位：同一个键只能有一条；cell_shrink 之后真改过算法、规范哈希已是 cd306dde，94585c12 再也算不出来，
    #  这一条早已合不上，删掉不让任何产物过期。现在 cell_shrink 一项由文件前面 frame_strip 那条接管。）
    # 全唐文 k8（2026-11-13 切分线）：书仓 row_boundaries、jiazhu_split 两份整文件 fork（k6 那一版）撤掉，差异挂成书级钩子
    # guji_book.quantangwen.row_hooks。几块都还是登记时那一版时：cv row_boundaries＋书仓 row_hooks 合回 k6 书仓 row_boundaries
    # 一项，cv jiazhu_split＋seg_overrides 合回 k6 书仓 jiazhu_split 一项，全唐文各册 row_segment 指纹不变（054、115 全册逐字节相同）。
    # 书仓 row_hooks 只有全唐文有，第一项只在全唐文合；别的书 seg_overrides 已被上面 seal_ink 两项收走，第二项合不上。
    # 两项必须排在 seal_ink 两项之后。column_gate 的模块表只有 row_boundaries、没有书级模块，认不出是全唐文，
    # 全唐文 column_gate 指纹会变一次（产物不变，下游按上游产物 sha 不过期；115 全册 208 页 column_gate 逐字节相同）。
    "guji_book.quantangwen.row_boundaries": ("99682ac7af551c7f03ffc321bcfb5c8e94be249909d10f358d14527f067f43c3", (
        ("open_guji_cv.impl.keben.row_boundaries", "4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c"),
        ("guji_book.quantangwen.row_hooks", "d903be4d92599f4e37c60203c4d30253b72c291f004fc094e30afc2aadcfe139"))),
    "guji_book.quantangwen.jiazhu_split": ("a0bdb376848116f288d3f912c64b98d6c834ded95b28d297e5fae5ca588f26a0", (
        ("open_guji_cv.impl.keben.jiazhu_split", "e7c605b8247e14f4aae7c90c1e05be0a8b01cb32dbdbf2a9e6cb5e7086fcc82b"),
        ("open_guji_cv.feedback.seg_overrides", "81f5eb066e4d8fca8df69f95ef375ffb3196ccd30e850a35c099ee9648733fd0"))),
    # 不是拆分、是 seed_admit／cell_state／group_decision 三步新加 code_dep clustering.col_order（第四步读序排列：表格页列号 ≥1000000 的 `sort_cols`／`last_col`，
    # 半文半表页读 char_index 的 col_x／strip_x；正文页走旧排序、逐位不变；CV4 2026-12-22，cv dev 本提交）：
    # 两块都还是这一版时合回 seed_admit_prep 一项（规范哈希），三步指纹不变；之后哪块真改了照常过期。
    # 证据：后汉书06 char_decide 6 页、cell_state 12 页、group_decision 12 页对 0aed1b354 逐字节同（scripts/code_equiv.py check，ENTRIES 里 seed_admit／cell_state／group_decision 三行）。
    "open_guji_cv.steps.seed_admit_prep": ("7b79f304366428fe523615b8d2160adf5e88b82a360fde3773cf0ac2e868a8e0", (
        ("open_guji_cv.steps.seed_admit_prep", "7b79f304366428fe523615b8d2160adf5e88b82a360fde3773cf0ac2e868a8e0"),
        ("open_guji_cv.clustering.col_order", "3e68844badeb9bb5b0b89b2e902c8e192ad2c97bdaeff9c6b6e66b5438544f7b"))),
}

# 只用了 SPLITS 某条拆分里一块、本来就不该列全的 Step：(步骤 id, SPLITS 的旧模块名) → 理由。
# tests/test_seg_move.py 的「几块要列全」守卫对这里登记的组合放行。只在这一步生来就没有旧模块、
# 用不着合回旧哈希时登记（多列一块会白让各书过期）；要合回的照常把几块都列进 code_deps。
SPLIT_PARTIAL_OK: dict[tuple[str, str], str] = {
    ("line_ocr", "open_guji_cv.impl.free.free_cells"):
        "free_span 是 free_cells 拆出的 column_span／seam_rows（cv dev afc806a7，2026-12-21）；line_ocr 只用这两个函数，code_deps 只列 free_span，"
        "不列 free_cells，免得 free_cells 里改切字逻辑时 OCR 白过期（CV0 12-21）。line_ocr 指纹靠 FORKED 把 free_span 记回 free_cells 旧名旧哈希，不靠合回。",
    ("char_decide", "open_guji_cv.gates.decide_gate"):
        "clustering.seeding 是 decide_gate 为 4 项不变量扫描（check_invariants，缺省关）新加的 code_dep（cv fa5b55520，2026-12-17）；"
        "收尾 char_decide 自己早就 import clustering.seeding，不用 decide_gate 与 utils.cellkey 那两块，本就只用 seeding 一块，"
        "列全会白让各册收尾过期（CV4 12-17 补登，CV2 报 test_seg_move 红）。",
    ("char_decide", "open_guji_cv.steps.glyph_analyzer"):
        "groups.release_gate 是收尾 glyph_analyzer 为 carve 刻形伙伴（cand_src／carve，缺省关）新加的 code_dep（cv #2703，2026-12-06）；"
        "char_decide 自己早就用 release_gate（放行闸），不读收尾 glyph_analyzer 的候选与证据（CV4 12-06 回放核过），本就只用 release_gate 一块。",
    ("glyph_ocr", "open_guji_cv.steps.glyph_candidate"):
        "clustering.uni_ocr 是 3c glyph_candidate 为 ocr_fuse 新加的 code_dep（cv #2614，2026-12-04）；3f glyph_ocr 自己的模块就是跑 uni_ocr 的模型，"
        "不用 glyph_candidate，本就只用 uni_ocr 这一块（CV0 12-04 报 test_seg_move 红，CV3 补登）。",
    ("cut_gate", "open_guji_cv.impl.keben.boundary_net"):
        "impl.keben.jiazhu_net 只为 row_segment 的 jiazhu_net 加的 code_dep（cv #2308，2026-12-01）；出口闸判官分旗只调 boundary_net，"
        "本就只用这一块（该 SPLITS 项注释已写明对 cut_gate 不生效），列全会白让各书出口闸判过期（CV0 12-02 补登）。",
    ("cut_gate", "open_guji_cv.steps.row_segment"):
        "seg.end_ink 只为出口闸 end_ink_rows 判据加的 code_dep（cv #2456，2026-12-01）；出口闸不用 row_segment 那条拆分的其余块，列全会白让各书出口闸判过期。",
    ("cell_state", "open_guji_cv.steps.seed_admit_groups"):
        "feedback.wenyi 是收尾 char_decide 读文意缓存算键才用的 code_dep（cv #2366，2026-12-01）；本步只调 seed_admit_groups 里的探测／字组函数、不读文意缓存，本就只用 seed_admit_groups 一块",
    ("group_decision", "open_guji_cv.steps.seed_admit_groups"):
        "feedback.wenyi 是收尾 char_decide 读文意缓存算键才用的 code_dep（cv #2366，2026-12-01）；本步只调 seed_admit_groups 里的探测／字组函数、不读文意缓存，本就只用 seed_admit_groups 一块",
    ("align_ref", "open_guji_cv.steps.seed_admit"):
        "只为第四步公共读口 agree_unsure import steps.decide（cv #2345，2026-12-01）；本步不用 seed_admit 那组拆分的其余块，steps.decide 由本步自己的 SPLITS 项（Step 模块＋steps.decide）合回，无可合回 seed_admit（GM2）",
    ("context_decide", "open_guji_cv.steps.seed_admit"):
        "只为第四步公共读口 agree_unsure import steps.decide（cv #2345，2026-12-01）；本步不用 seed_admit 那组拆分的其余块，steps.decide 由本步自己的 SPLITS 项（Step 模块＋steps.decide）合回，无可合回 seed_admit（GM2）",
    ("context_decide", "open_guji_cv.steps.align_ref"):
        "steps.decide 同时是 align_ref、context_decide 两条「补 code_dep」SPLITS 项的一块（cv #2345，2026-12-01）；本步不 import 那一步的 Step 模块，本就只用 steps.decide 一块，按 seed_admit 拆分或自己那项合回（GM2）",
    ("char_decide", "open_guji_cv.steps.align_ref"):
        "steps.decide 同时是 align_ref、context_decide 两条「补 code_dep」SPLITS 项的一块（cv #2345，2026-12-01）；本步不 import 那一步的 Step 模块，本就只用 steps.decide 一块，按 seed_admit 拆分或自己那项合回（GM2）",
    ("cell_state", "open_guji_cv.steps.align_ref"):
        "steps.decide 同时是 align_ref、context_decide 两条「补 code_dep」SPLITS 项的一块（cv #2345，2026-12-01）；本步不 import 那一步的 Step 模块，本就只用 steps.decide 一块，按 seed_admit 拆分或自己那项合回（GM2）",
    ("group_decision", "open_guji_cv.steps.align_ref"):
        "steps.decide 同时是 align_ref、context_decide 两条「补 code_dep」SPLITS 项的一块（cv #2345，2026-12-01）；本步不 import 那一步的 Step 模块，本就只用 steps.decide 一块，按 seed_admit 拆分或自己那项合回（GM2）",
    ("glyph_near", "open_guji_cv.steps.align_ref"):
        "groups.registry 同时是 align_ref「补 code_dep」SPLITS 项的一块（cv #2652，2026-12-04，lib_gate_near 判同字组）；本步自己就用字组注册表、不 import align_ref，本就只用 groups.registry 一块（CV0）",
    ("decide_gate", "open_guji_cv.steps.align_ref"):
        "groups.registry 同时是 align_ref「补 code_dep」SPLITS 项的一块（cv #2652，2026-12-04，lib_gate_near 判同字组）；本步自己就用字组注册表、不 import align_ref，本就只用 groups.registry 一块（CV0）",
    ("align_ref", "open_guji_cv.steps.context_decide"):
        "steps.decide 同时是 align_ref、context_decide 两条「补 code_dep」SPLITS 项的一块（cv #2345，2026-12-01）；本步不 import 那一步的 Step 模块，本就只用 steps.decide 一块，按 seed_admit 拆分或自己那项合回（GM2）",
    ("char_decide", "open_guji_cv.steps.context_decide"):
        "steps.decide 同时是 align_ref、context_decide 两条「补 code_dep」SPLITS 项的一块（cv #2345，2026-12-01）；本步不 import 那一步的 Step 模块，本就只用 steps.decide 一块，按 seed_admit 拆分或自己那项合回（GM2）",
    ("cell_state", "open_guji_cv.steps.context_decide"):
        "steps.decide 同时是 align_ref、context_decide 两条「补 code_dep」SPLITS 项的一块（cv #2345，2026-12-01）；本步不 import 那一步的 Step 模块，本就只用 steps.decide 一块，按 seed_admit 拆分或自己那项合回（GM2）",
    ("group_decision", "open_guji_cv.steps.context_decide"):
        "steps.decide 同时是 align_ref、context_decide 两条「补 code_dep」SPLITS 项的一块（cv #2345，2026-12-01）；本步不 import 那一步的 Step 模块，本就只用 steps.decide 一块，按 seed_admit 拆分或自己那项合回（GM2）",
    ("cut_gate", "guji_book.quantangwen.jiazhu_split"):
        "cut_gate（11-27 起）只调 impl.keben.jiazhu_split.column_frac 量夹注列比例，不读人定切分 seg_overrides；"
        "全唐文 k8 起书仓已不 fork jiazhu_split，cut_gate 指纹从没含过旧的书仓 jiazhu_split，无可合回（2026-11-28，CV2）",
    ("row_segment", "open_guji_cv.gates.cut_gate"):
        "这条 SPLITS 是 cut_gate 新加 code_dep impl.keben.boundary_net（#2153）登的合项；row_segment 早就列着 boundary_net"
        "（11-26 字间界线判官，经别的 SPLITS 合回 seg_overrides），本来就不含 cut_gate 模块，无可合回（2026-11-29，CV2）",
    ("cut_gate", "open_guji_cv.feedback.seg_overrides"):
        "同上反过来：cut_gate 只为判官分旗用 boundary_net（由上面 cut_gate 那条 SPLITS 合回 cut_gate 一项），"
        "不读人定切分 seg_overrides，无可合回（2026-11-29，CV2）",
}


def _table() -> dict[str, dict[str, str]]:
    t: dict[str, dict[str, str]] = {}
    for e in ENTRIES:
        t.setdefault(e.module, {})[e.new] = e.old
    return t


_TABLE = _table()


def canonical(module: str, h: str) -> str:
    """模块 `module` 的代码哈希 `h` 在等价登记下的规范值（沿链走到头）。"""
    m = _TABLE.get(module)
    if not m:
        return h
    seen = set()
    while h in m and h not in seen:
        seen.add(h)
        h = m[h]
    return h


def book_tables() -> tuple[dict[str, tuple[str, str]], dict[str, tuple[str, str]]]:
    """(MOVED, FORKED) 并上当前工作区书仓 `code/equiv.yaml` 的登记（`core/book_code.py`，2026-11-09）。
    书仓里登记的只许是本书模块（`guji_book.<name>.…`）的键，不能改写 cv 模块的等价。"""
    from .book_code import load
    bc = load()
    if bc is None or not (bc.moved or bc.forked):
        return MOVED, FORKED
    pre = bc.pkg + "."
    mv = {**MOVED, **{k: v for k, v in bc.moved.items() if k.startswith(pre)}}
    fk = {**FORKED, **{k: v for k, v in bc.forked.items() if k.startswith(pre)}}
    return mv, fk

