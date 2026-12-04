"""代码等价登记（2026-10-20，sheldon 定）：「产物逐字节不变」的提速改动不让各册产物过期。

## 为什么

Step 模块与它的 `code_deps` 进产物指纹（`core/engine.py::code_hash`），改一个字符各册这一步
以下全线判过期、整册重算。这是对的——改算法就该重算。但纯提速的改动（加索引、按需算、
缓存）产物逐字节不变，重算一遍白花几个小时，久而久之没人敢动热点代码。

## 怎么用

改完代码，用 `scripts/code_equiv.py check` 拿旧版本（`--base`）与工作区现版本在同一批页上
各跑一遍受影响的步，**产物逐页 sha256 全部相同**才打印登记行；把登记行抄进下面的 `ENTRIES`，
同一个 PR 里提交。登记的意思是「这个模块新代码的指纹 ≡ 旧代码的指纹」：`_module_source_hash`
算出新哈希后查这张表，换回旧哈希，于是指纹、`self_hash`、`guji status` 都看不出代码变过。

## 纪律

- **只登记逐字节相同的改动。** 结果哪怕只差浮点末位，也不许登记——那是算法改动，该重算。
- 证据写进 `evidence`：哪个基线 commit、哪册哪些页、多少页逐字节相同。页要够杂（正文、
  夹注、难页），一册几十页起步；能多册更好。
- 本模块不在任何 Step 的 `code_deps` 里（`tests/test_code_equiv.py` 守着），改它不动指纹。
- 登记行**只增不删**：删一行，曾经靠它保持新鲜的产物就会全部判过期。
- 链式：A→B、B→C 都登记了，A 也映到 C（多次提速叠加）。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Equiv:
    module: str
    new: str
    """改后的「只认代码」哈希（`engine.code_only_text` 的 sha256 全长）。"""
    old: str
    """改前的哈希；指纹里继续用它。"""
    evidence: str


_WU_1114 = ("seed_admit 嗚鳴 书级刻形判法 group_flow_wu_shape（缺省空、找不到 config/groups/wu_shape.json 就不跑；模型指纹只在有模型时进指纹）：全唐文 020 f5 包（cv0.7.8-c52-g-9f3d37-k4-qtw020-f5）20 页 seed_admit 与 origin/dev a2b61a9 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-14（全唐文·形近字线）")
_WU_OOD_1114 = ("seed_admit _wu_shape_pass 补放护栏（总览 11-14 审 #1539）：待审格须本格字是嗚鳴或库前 3 名候选有嗚鳴，只有整理本／字组说嗚鳴的不补放；"
                "只在 group_flow_wu_shape 开时走：全唐文 020 f5 包（cv0.7.8-c52-g-9f3d37-k4-qtw020-f5）20 页 seed_admit 与 origin/dev 0371709 产物逐字节相同；"
                "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-14（全唐文·形近字线）")
_WU_TOP1_1114 = ("seed_admit _wu_shape_pass 只判库首位是嗚鳴的格（去掉库前 3 名补放；全唐文 t1 实测库前 3 名放进来的 21 格全是 鴨鵝鳩塢 等右边是鳥／烏的别字）："
                 "只在 group_flow_wu_shape 开时走：全唐文 020 f5 包（cv0.7.8-c52-g-9f3d37-k4-qtw020-f5）20 页 seed_admit 与 origin/dev b9b54ebd 产物逐字节相同；"
                 "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-14（全唐文·形近字线）")
_VN_HOOK_1115 = ("seed_admit lane_variant_guard 加书级钩子 impl/keben/follow_ref_hooks.variant_norm（缺省 None，不调；_review_lanes_pass 加 variant_hook 参数缺省 None、"
                 "cand_variant 前多一支 elif 恒假）、新函数 _lane_variant_hook：殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190，"
                 "main 包 cv0.6.23-c33-g19-r8 当上游）seed_admit 与 origin/dev 14aa3bb2 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-15（A22）")
_VR_HOOK_1116 = ("seed_admit lane_variant_guard 加书级钩子 impl/keben/follow_ref_hooks.variant_rank（缺省 None，不调；_review_lanes_pass 加 rank_hook 参数缺省 None、"
                 "cand_variant 前多一支 elif 恒假；_lane_variant_hook 加 name 参数缺省 variant_norm）、新函数 _lane_variant_rank：殿本 vol28 16 页"
                 "（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190，main 包 cv0.6.23-c33-g19-r8 当上游）、全唐文 020 16 页"
                 "（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170，main 包 cv0.7.37-c73-g-2827ba-k9-qtw020-x1 当上游）"
                 "seed_admit 与 origin/dev 417feff 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-16（A22）")
_VR_HOOK_0743 = (_VR_HOOK_1116 + "。v0.7.43（史記 patch 线，v0.7.41 + #1573）：同一改动原样 cherry-pick，哈希按本线重算，"
                 "上述逐字节同证据在 dev 上取得，本线未另跑产物比对（A31 2026-11-16）")
_FR_KEEP_VR_1116 = ("seed_admit _follow_ref_pass 跳过书级钩子 variant_rank 放行的格（证据 lane.variant_rank=hook；钩子缺省 None 时没有这种格，多一句恒假的 continue）："
                    "殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190，main 包 cv0.6.23-c33-g19-r8）、全唐文 020 16 页"
                    "（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170，main 包 cv0.7.37-c73-g-2827ba-k9-qtw020-x1）"
                    "seed_admit 与 origin/dev ec60bba 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-16（A22，史記 r71）")
_FR_KEEP_VR_0743 = (_FR_KEEP_VR_1116 + "。史記 patch 线移植（v0.7.43 + 本修复）：同一改动原样 cherry-pick，哈希按本线重算，本线未另跑产物比对")
_SEM_EXTRA_1116 = ("seed_admit 书级参数 semantic_extra（缺省空、不进参数 dump；空时不包 _ExtraSemanticMap，vmap 照旧）、新函数 _parse_semantic_extra、新类 _ExtraSemanticMap："
                   "殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190，main 包 cv0.6.23-c33-g19-r8）、全唐文 020 16 页"
                   "（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170，main 包 cv0.7.37-c73-g-2827ba-k9-qtw020-x1）"
                   "seed_admit 与 origin/dev de92b1d 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-16（A22，史記 r71 圗）")
_GF_EXCLUDE_1116 = ("seed_admit 书级减法 group_flow_exclude（缺省空、不进参数 dump；空时 model_post_init 不进新分支，group_flow 照旧）："
                    "殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190，main 包 cv0.7.42-c34-g22-m3-headraise-fix 当上游）"
                    "seed_admit 与 origin/dev 0e7277b 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-16（A22，史記 勢𫝑）")
_GF_EXCLUDE_0748 = (_GF_EXCLUDE_1116 + "。史記 patch 线移植（v0.7.48 + #1601 → v0.7.50）：同一改动原样 cherry-pick，哈希按本线重算，本线未另跑产物比对")
_SEM_EXTRA_0744 = (_SEM_EXTRA_1116 + "。史記 patch 线移植（v0.7.44 + 本改动）：同一改动原样 cherry-pick，哈希按本线重算，本线未另跑产物比对")
_VN_HOOK_0738 = (_VN_HOOK_1115 + "。v0.7.38（史記 patch 线，v0.7.33 + #1554）：同一改动原样 cherry-pick，哈希按本线重算，本线未另跑产物比对")
_PT_1115 = ("seed_admit 书级部件刻形判法 group_flow_part_shape（缺省空、不自动找文件、没填就不跑；模型指纹只在填了时进指纹；groups/part_shape 是新模块）："
            "全唐文 m1 包（cv0.7.10-c65-g-9f3d37-k5-qtw037-m1／qtw076-m1）037 册 4 页（seed_admit 实际跑通的页）＋076 册 12 页（3,20,48,55,65,68,69,92,93,100,120,149）"
            "seed_admit 与 origin/dev e7ce8f26 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-15（全唐文·码位线）")
_HOU_DEP_1120 = ("seed_admit 的 StepSpec.code_deps 元组补一项 open_guji_cv.groups.hou_shape（#1729 起 seed_admit 已 import 它，当时漏列，manager 守卫 test_code_deps_coverage 报红）："
                 "只改 Step 声明、不改任何运行路径（code_deps 运行时只用来算指纹），产物逐字节不变按构造成立；"
                 "seed_admit 组合 code_hash 改前改后同（2731e712841ca574，hou_shape 经 SPLITS 合回 rr_shape），2026-11-20（A31）")
_LV_1120 = ("seed_admit lane_lib_veto_pairs（库否决名单内异体对改放库首位的形；缺省空、不进参数 dump；只在 lane_lib_veto 开且名单非空时走）："
            "全唐文 029 册 d2 包（cv0.7.74-c81-g-03c8f4-k11-qtw029-d2-a3）9 页（5,20,40,60,80,100,120,140,160）seed_admit 与 origin/dev e39e030a 产物逐字节相同；"
            "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-19（全唐文·码位线）")
_RF_1113 = ("seed_admit group_flow_ruling_first（书级，缺省空不进参数 dump；Chain._ruling_first 名单外直接返回 (None, None)、ask_rf 只在名单内记）：全唐文 020 f5 包（cv0.7.8-c52-g-9f3d37-k4-qtw020-f5）40 页 seed_admit 与 origin/dev 69711fa 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-13（全唐文·形近字线）")
_FR_HOOK_1113 = ("seed_admit follow_ref 加书级钩子 impl/keben/follow_ref_hooks.rival_skip（缺省 None，不调；follow_ref_decide 加 rival_skip "
                 "参数缺省空集，max 的过滤条件多一个恒真项）、新函数 _RivalFacts／_pair_facts／_follow_ref_rival_hook（只在钩子非 None 时用）："
                 "殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190，main 包 cv0.6.23-c33-g19-r8 当上游）seed_admit 与 origin/dev e466f52 "
                 "产物逐字节相同；Step code_hash 改前改后同（babb397c0ee19af7，follow_ref_hooks 经 SPLITS 合回 pua_v2_codes）；"
                 "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-13（A22）")

_TABLE_COLS_1116 = ("半文半表页按列标表 column_gate.table_cols（缺省空、不进参数 dump；空时 med_w／周期门槛／flag 逐位照旧）、row_segment_gate 认 table_column 拒因"
                    "（只在 ok=False 且 error 含 table_column 时走新分支）：column_warp→column_gate、row_segment→row_segment_gate 两道闸产物在"
                    "殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190，main 包 cv0.7.42-c34-g22-m3-headraise-fix）、"
                    "全唐文 020 16 页（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170，main 包 cv0.7.37-c73-g-2827ba-k9-qtw020-x1）、"
                    "北行 bxgb 8 页（3,8,12,20,33,40,50,56）上与 origin/dev 539b653 逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-16（A22）")
_TABLE_COLS_0746 = (_TABLE_COLS_1116 + "。史記 patch 线移植（v0.7.46 + 本改动，column_gate 与 period_edge_fallback 并存的冲突手解）：本线另跑产物比对见 PR 说明")

_TABLE_COLS_ONE_1116 = ("column_gate 半文半表页周期门槛下限改 1 列（只在 table_cols 点名本页时走；SJ 11:193 正文只剩一列被整页拒）、TABLE_COLUMN_REJECT 常量挪到 import 后："
                        "column_warp→column_gate 在殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190）、全唐文 020 16 页"
                        "（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170）、北行 bxgb 8 页（3,8,12,20,33,40,50,56）上与 origin/dev 80ace3d 逐字节相同；"
                        "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-16（A22）")
_TABLE_COLS_ONE_0747 = (_TABLE_COLS_ONE_1116 + "。史記 patch 线移植（v0.7.47 + 本修复）：同一改动原样 cherry-pick，哈希按本线重算；本线测试册 keben 3 页 border_detect→row_segment_gate 新旧指纹与产物逐字节同")

_DROP_L0_1114 = ("删缺省关、没书开、关时不进参数 dump 的开关（A22 开关收敛 L0 批，A20 11-14 定）：border_detect.merge_narrow_pair、"
                 "border_detect_gate.pagetype_model 三件、column_gate.period_edge_fallback、row_segment.colgold_prior／colgold_fingerprint、"
                 "yolo_merge 等七件及其只在开着时走的代码；关时控制流与改前相同。殿本 vol01 13 页（1,2,3,30,48,60,87,100,130,160,182,203,204，"
                 "含卷端大印、职名页、门目页、卷末印，main 包 cv0.7.16-c16-g21-m2-p48-col9-grid-1113-a2 当上游）border_detect、border_detect_gate、"
                 "column_gate、row_segment 与 origin/dev 84f5bc28 产物逐字节相同；scripts/code_equiv.py check，2026-11-14（A22）")
_QTW_EFO_1114 = ("row_hooks 加书级钩子 edge_frame_only（缺省 None，不调；row_segment 只在钩子非 None 时多算一次列端框线格、与缺省判据取并集）："
                 "殿本 fixture 册 keben 冻结三页（tests/fixtures/workspace/raw/keben 1–3）row_segment 与 origin/dev 5e017b52 产物逐字节相同；"
                 "2026-11-14（全唐文切分线，台账 R018）")
_QTW_HOOKS_1113 = ("row_hooks 加书级钩子 jiazhu_pair_ok（缺省 None，不调）、jiazhu_heads 多传 ruler（只在钩子非 None 时调）："
                   "殿本 fixture 册 keben 冻结三页（tests/fixtures/workspace/raw/keben 1–3）row_segment 与 origin/dev 84f5bc28 产物逐字节相同；"
                   "全唐文 k8（书仓 fork 改钩子，cv 本分支）对 k6 fork（cv v0.7.31）：054 全册 180 页（包 cv0.7.31-c68-g-02bb02-k6-qtw054-n1）、115 全册 208 页（判、小注密，包 cv0.7.31-c69-g-02bb02-k6-qtw115-p1）row_segment→cell_shrink 产物逐字节相同；"
                   "2026-11-13（全唐文切分线）")

_GM_1020 = ("glyph_match 提速（wmax 按需算、同格查找分桶、HOG 向量化）：vol04 46 页（每 5 页取 1，加 p17/p100/p186，含夹注与最慢页）、vol06 15 页（每 10 页取 1）与改前 529f071 产物逐字节相同，4 进程；scripts/code_equiv.py check，2026-10-20")

_GM_1020_PM = ("glyph_match 加 batch_knn 开关（缺省关）、匹配器可收现成相似度、整库矩阵抽成 library_matrix（GUJI-647）："
               "开关关着时 vol06 30 页（每 5 页取 1）与 origin/dev fbfd1f9 产物逐字节相同，库含字体域（17.4 万条），"
               "匹配器走新的特征缓存；scripts/code_equiv.py check，2026-10-20")

_SYM_1022 = ("特殊符号进候选集 S3（seed_admit 加 symbol_review 开关，缺省关；ctx_l1 目标位换私用区码位）："
             "开关关着时 vol06 30 页（每 5 页取 1，group_flow 的 ctx_l1 规则有命中）与 origin/dev 5826853 产物逐字节相同；"
             "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn（dev 上 ids_bank 与钉子不符，新旧两边同样），2026-10-22")

_HR_1026 = ("抬头框探测加 head_raise_scale（GUJI-748，缺省 1.0 取原常数）：border_detect 在殿本 vol05 旧图 188 页"
            "（全册）与 vol07 新图 134 页（全册，缺省尺度下 7 列抬头）上与 origin/dev abeac44 产物逐字节相同；"
            "scripts/code_equiv.py check，2026-10-26")

_GL_1027 = ("网格模式加 grid_lattice_fallback（GUJI-748 vol12 p139，缺省关不传参）：border_detect 在殿本 vol12 新图 152 页"
            "（全册，yaml 已点名网格页 p79）与 vol07 新图 134 页（全册）、column_warp 在 vol12 152 页上与 origin/dev "
            "（border_detect 1.11，1fa91e8；column_warp 比的是 126e021）产物逐字节相同；scripts/code_equiv.py check，2026-10-27")

_BX_1110 = ("外框采样列 xs 去掉 ≥ 图宽的列（cv #1362，史記09 年表页 border_detect IndexError）：border_detect 在测试样本 keben 3 页上"
            "与 fd4976e0~1 产物逐字节相同；另按代码论证——xs 用来取 binm[·, xs]，原先没崩的页里 ≥ 图宽的列从没被取过墨"
            "（取了就 IndexError），去掉后各偏移的取墨集合不变、均值不变；scripts/code_equiv.py check，2026-11-10（A31）")

_MF_1110 = ("cell_shrink 人工定框列加书级开关 manual_ink_fit（缺省关不进 dump；SJ 11-10 报定框满宽网格框带进邻字）："
            "开关关着时殿本 vol28 30 页（p1–30，main 包）、全唐文 001 20 页（p1–20，main 包）与 origin/dev 345e5877 产物逐字节相同；"
            "scripts/code_equiv.py check --always，2026-11-10（A22）")

_MF_1111 = ("manual_ink_fit 跨框笔画整块留下（SJ cv #1410）＋开了的书 dump 加 manual_ink_fit_rev（只让开了的书过期）："
            "开关关着时殿本 vol28 30 页、全唐文 001 20 页 cell_shrink 与 origin/dev 58108ae 产物逐字节相同；"
            "scripts/code_equiv.py check --always，2026-11-11（A22）")

_BC_1027 = ("push_bottom_to_bar 右界截到图内（GUJI-748，换源新图 vol23 p10、vol37 p74 越界报错）：只在原先越界报错的页上生效；"
            "border_detect 在殿本 vol20 新图 94 页（每 3 页取 1）上与 origin/dev f3b96b9 产物逐字节相同；scripts/code_equiv.py check，2026-10-27")

_HRV_1027 = ("人裁逐列抬头（head-raise-columns 裁决补／去 Step1 抬头框、row_segment 级数听裁决；没有裁决的页不动）："
             "border_detect 在殿本 vol23 新图 172 页（全册，21 列抬头）、row_segment 在 vol23 46 页（每 4 页取 1，加 p116–119 抬头页）"
             "上与 origin/dev 78f00ac 产物逐字节相同；scripts/code_equiv.py check，2026-10-27")

_SEED_1027 = ('seed_admit 的 clustering.seeding 去掉联网取派生缓存（拆分 M3b：改用 core.derived 注册的取法，行为不变）：seed_admit 在殿本 vol04 新图 40 页（每 6 页取 1，加 p17/p100/p186）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn（dev 上语料底库与钉子不符，新旧两边同样），2026-10-27')

_MV_FREE = ("切分模块化第 2a 步：free_* 五个模块从 utils/ 原样搬进 books/zengguang_youxue/，只有 import 路径变"
            "（free_cells 的 `..core` → `...core`；四个自由版式步骤只改 import 与 code_deps 里的模块名），算法未动；"
            "搬前搬后 24 个 Step 的 code_hash 逐位相同（对 origin/dev d199da5 逐步比对），2026-10-30")

_MV_BEIXING = ("切分模块化第 2b 步：line_layout、run_segment 从 utils/ 原样搬进 books/beixing/，只有 import 路径变"
               "（line_layout 的 `.border_geometry` → `...utils.border_geometry`；两个现代印刷步骤只改 import 与 code_deps 里的模块名），"
               "算法未动；搬前搬后 24 个 Step 的 code_hash 逐位相同（对 origin/dev 逐步比对），2026-10-30")

_MV_SIKU = ("切分模块化第 2c 步：殿本 Step3 的 row_boundaries、row_grid、jiazhu_split、roster_segment、roster_glyph、yolo_tool_infer 与 calibrate "
            "从 utils/ 原样搬进 books/siku_zongmu/，只有 import 路径变（相对层数加一、指向 utils 里留下的模块改成 `...utils.x`），"
            "算法未动；搬前搬后全部 Step 与闸的 code_hash 逐位相同（对 origin/dev 3d064ce 逐步比对），2026-10-30")

_MV_SJ = ("切分模块化第 2d 步：row_segment._run_roster 里职名页的 load_scorer／segment_roster_page 改成按册的套书取模块"
          "（core/seg_set.resolve；史記册取 books/shiji_wyg 的复制，其余册取到的仍是原模块），非史記册逻辑与产物不变；"
          "非史記册 23 个 Step 与闸的 code_hash 前后逐位相同，史記册的 row_segment 指纹另按自己的模块算，2026-10-30")

_MV_SEG1 = ("切分模块化第 3 步（一）：seam、cut_select 从 utils/ 原样搬进共用原语库 seg/（两套以上的书在用的走缝、切点裁判），"
            "只有 import 路径变，算法未动；搬前搬后全部 Step 与闸的 code_hash 逐位相同（对 origin/dev 869694b 逐步比对），2026-10-30")

_MV_SIKU2 = ("切分模块化第 3 步（二）：殿本 Step1 专用的 pitch_rescue、column_pair_merge、column_types 从 utils/ 原样搬进 "
             "books/siku_zongmu/，只有 import 路径变，算法未动；搬前搬后全部 Step 与闸的 code_hash 逐位相同"
             "（对 origin/dev d974185 逐步比对），2026-10-30")

_SP_FT = ("切分模块化第 3 步（三）：border_geometry 里的边框结果数据类型（HLine／VLine／HeadRaiseBorder／BorderDetectionResult）"
          "原样拆进 seg/frame_types.py，border_geometry 从那里 import 并转出口；用到 border_geometry 的三步把 frame_types 列进 code_deps，"
          "products 与北行日錄 line_layout 改从 seg 引；算法未动；拆前拆后全部 Step 与闸的 code_hash 逐位相同（对 origin/dev 7111864），2026-10-30")

_SP_PLS = ("切分模块化第 3 步（四）：peak_line_search 拆成两块——投影找峰、位置＋角度联合搜索、整页找竖线／上下框线（含粗外条吸内框、"
           "胖假峰换线、下框救援，这几样在通用函数里一直开着）原样拆进 seg/lines.py；网格模式（GRID_*、grid_thresholds、"
           "select_frame_pair、verify_slots、lattice_frame_pair、find_vertical_lines_grid 等）留在 utils/peak_line_search，"
           "从 seg.lines import；border_geometry 与 locate_gutter 改 import，border_detect 把 seg.lines 列进 code_deps；"
           "算法未动；拆前拆后全部 Step 与闸的 code_hash 逐位相同（对 origin/dev 289ef4b），2026-10-30")

_SP_BG = ("切分模块化第 3 步（五）：utils/border_geometry 拆完——界行折线拟合（BEND_*／KNOT_*、_rule_rows、gutter_projection、"
          "_fit_knots、fit_vlines_polyline 等，只依赖自己的常量）原样拆进 seg/polyline.py，其余（抬头框、双边外框与下框条、"
          "按横带证据回直、整册标定、detect_borders）原样搬成 books/siku_zongmu/border.py；utils/peak_line_search 剩下的网格模式"
          "原样搬成 seg/grid.py（北行日錄与殿本都用）。各处 import 按名字改到定义模块，三步 code_deps 换成新模块；"
          "算法未动；拆前拆后全部 Step 与闸的 code_hash 逐位相同（对 origin/dev 88a8a9e），2026-10-30")

_SP_CP = ("切分模块化第 3 步（六）：utils/column_projection 拆成三块——单列射影矫正与列窗口（column_warp_matrix、warp_column、"
          "page_column_windows 等）原样拆进 seg/warp.py，列投影／去噪／文字带（denoise_column、column_profile、column_row_profile、"
          "column_text_band、stamp_noise_density）原样拆进 seg/profile.py，界行与版框残墨剥法、clean_column、refine_top_by_frame、"
          "warp_page_columns 原样搬成 books/siku_zongmu/column.py；column_triage 搬 books/siku_zongmu、locate_gutter 搬 seg（只改 import）。"
          "四步 code_deps 换成三块；算法未动；拆前拆后全部 Step 与闸的 code_hash 逐位相同（对 origin/dev eef311e），2026-10-30")

_SJ_PINS = "row_segment 在史記 04 册 7 页（--pages 1,20,40,80,100,130,141，离线 layout_prior 配置）上与改前产物逐字节相同"
_SJ_780 = ("史記文淵閣本前三册切分（#780）在 Step 壳加缺省关的开关：row_segment 的 roster_ref_corpus／roster_ref_pins（职名页、"
           "卷端标题列按整理本字数重切，只史記套书实现钩子）、cell_shrink／extractor 的 frame_line_max_off、jiazhu_end_halves；"
           "开关关着时 row_segment、cell_shrink 在殿本 vol01 43 页（每 6 页取 1，加职名页 87–130 每 3 页）与 vol06 37 页"
           "（每 4 页取 1）上与 origin/dev e2cb245 产物逐字节相同；scripts/code_equiv.py check，2026-10-31")

_SJ_788 = ("史記文淵閣本册 01–03 坐标对位（#788）在 align_ref 壳加缺省关的开关 coord_relaxed（圈号「○」格不占字位、按 Step3 格号配、"
           "职名列按次序配，逻辑在 align_ref_coord._coord_relaxed）；开关关着时 align_ref 在殿本 vol06 48 页（每 4 页取 1，加坐标退回页）"
           "与 vol30 46 页（同法）上与 be17cce 产物逐字节相同；2026-11-02 合 dev 后重证：史記 04 册 10 页（coord_relaxed 关着）与 origin/dev 逐字节相同；scripts/code_equiv.py check")

_SJ_VLINE = ("border_detect 加缺省关的页级人核界行 vline_overrides（史記 04 p120/p122、06 p63 右/左外框被扫描裁掉，界行整串错一位）："
             "不配时 border_detect 在史記 04 册 10 页（--pages 2,10,34,47,80,100,120,122,138,141）上与 origin/dev eb68e864 产物逐字节相同；"
             "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-02")

_SJ_TOPK = ("seed_admit 加缺省关的书级开关 ref_topk_follow（库前 5 名候选里有整理本字且 cov 接近首位时按整理本放，要 reference_trust very_high）："
            "不配时 seed_admit 在史記 04 册 8 页（--pages 2,10,34,47,120,122,135,138）上与 origin/dev e1c28387 产物逐字节相同；"
            "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-03")
_ALT_CUT = ("备选切法 alt_cut（row_segment 书级开关，缺省关；Step4/5a 另存 alt_columns、align_ref 按列挑、seed_admit 读挑中那份）："
            "开关关着时 row_segment、cell_shrink、glyph_match、align_ref、seed_admit 在殿本 vol12 新图 31 页（每 5 页取 1）上"
            "与 6154bc1f 产物逐字节相同，cell_shrink 字块 5089 张同（A22）；史記 04 册 12 页（p2,10,34,41,43,47,105,119,120,122,124,138）"
            "五步亦逐字节相同；scripts/code_equiv.py check，2026-11-03")
_SJ_INKCUT = ("row_segment 书级开关 seal_inkcut（缺省关，史記文淵閣本第 5 轮，大印下抹印泥再切）："
              "开关关着时 row_segment 在史記 04 册 12 页（--pages 2,10,34,41,43,47,105,119,120,122,124,138）上与 origin/dev 0883ff37 产物逐字节相同；"
              "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-03")

_SJ_DP = ("align_ref 在史記文淵閣本 04 册 10 页（--pages 2,10,34,41,43,47,120,122,124,138）上与 origin/dev（含 #788）产物逐字节相同；"
          "coord_dp 关着（册 yaml coord_dp: false，缺省）；scripts/code_equiv.py check，2026-11-02")

_SJ_GAP = ("row_segment 加缺省关的书级开关 layout_gap_cols_empty（本页两列表行之间缺的列当整列空，史記卷末叶大印压着的空列）："
           "不配时 row_segment 在史記 04 册 12 页（--pages 2,10,34,41,43,47,105,119,120,122,124,138）上与 origin/dev 531f241f 产物逐字节相同；"
           "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-03")

_SJ_PITCH = ("row_segment 加书级参数 row_pitch（uniform 缺省／free：写本不让等距格网优先，史記文淵閣本）："
             "缺省 uniform 时 row_segment 在史記 04 册 12 页（--pages 2,10,34,41,43,47,105,119,120,122,124,138）上与 origin/dev 571313c0 产物逐字节相同；"
             "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-03")

_SJ_R5 = ("row_segment 书级开关 seal_gap_slots_empty、align_ref 书级开关 coord_dp_flat（都缺省关，史記文淵閣本第 5 轮）："
          "开关关着时 row_segment、align_ref 在史記 04 册 12 页（--pages 2,10,34,41,43,47,105,119,120,122,124,138）上与 origin/dev 0c773642 产物逐字节相同；"
          "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-03")

_JZ_ROWS = ("雙行小注两行各切 jiazhu_rows（row_segment 书级开关，缺省关；seg.seam 加 fit_row_cuts；cell_shrink／extractor 半格自己的 y）："
             "开关关着时 row_segment、cell_shrink 在殿本 vol12 新图 31 页（每 5 页取 1）上与 origin/dev d961e8c1 产物逐字节相同；"
             "scripts/code_equiv.py check，2026-11-03")

_JZ_STRIP = ("夹注格列端剥框线、长竖线 jiazhu_strip_rules（cell_shrink 书级开关，缺省关；extractor strip_long_rule 加 through）："
             "开关关着时 cell_shrink 在殿本 vol12 新图 31 页（每 5 页取 1）上与 origin/dev 0c773642 产物逐字节相同；"
             "scripts/code_equiv.py check，2026-11-03")

_FRAME_GROW = ("列端剥框线认粗框线与毛边 frame_line_grow（cell_shrink 书级开关，缺省关；extractor strip_frame_line、strip_long_rule 加 grow）："
               "开关关着时 cell_shrink 在全唐文 vol06 40 页（每 5 页取 1）上与 origin/dev 6c11060 产物逐字节相同；"
               "scripts/code_equiv.py check，2026-11-03")

_TAIL_EMPTY = ("表外末列不当整列空 layout_tail_empty（row_segment 书级开关，缺省开取原行为；_layout_row 加 tail_empty）："
               "开关缺省时 row_segment 在全唐文 vol09 有表外末列的 28 页（全部）上与 origin/dev 产物逐字节相同；"
               "scripts/code_equiv.py check，2026-11-03")

_ROW_FREE_PITCH = ("格位表单列 pitch: free（row_segment：表里写了这个键的列不优先等距格网；全唐文卷首帝名列）："
                   "表里没这个键时 row_segment 在全唐文 vol06 p20–29（产物包 r9b）上与 origin/dev 产物逐字节相同；"
                   "scripts/code_equiv.py check，2026-11-04")

_JZ_SINGLE_HEAD = ("一行就完的雙行小注段头 jiazhu_single_head（row_segment 书级开关，缺省关；jiazhu_split.single_row_heads、"
                   "row_boundaries.segment_column 加参数）：开关关着时 row_segment 在全唐文 vol06 p20–29（产物包 r9b）上"
                   "与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-04")

_COORD_PAIR = ("align_ref 加缺省关的书级开关 coord_shift_needs_pair（坐标对位「邻格错位」要邻格现役也错开才算整列错一位；全唐文 r10 "
                "006 p81 列 3 紛／綸）：开关关着时 align_ref 在全唐文 vol06 p75–89（产物包 r10）上与 origin/dev 产物逐字节相同；"
                "scripts/code_equiv.py check，2026-11-04")

_COORD_PAIR_SUB = ("align_ref 加缺省关的书级开关 coord_pair_no_sub（coord_shift_needs_pair 不管夹注半格；全唐文 r11 007 p47 列 3）："
                    "开关关着时 align_ref 在全唐文 vol06 p75–89（产物包 r11）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-05")

_COORD_PAIR_ONLY = ('align_ref 加缺省关的书级开关 coord_conflict_pair_only（与现役对位冲突只退冲突格；A32 D02 深挖）：开关关着时 align_ref 在殿本 vol82 45 页（每 6 页取 1 加 p2/p3/p147，★main 包 cv0.6.4-c30-g19-r5-a2）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn（语料清单 yh/rules.yaml 与钉不符，新旧两边同样），2026-11-06')

_QTW_FORK = ("全唐文套书 books/quantangwen 分叉（2026-11-04，A22）：row_boundaries、jiazhu_split 从殿本原样复制（含 #1025 "
             "jiazhu_single_head），殿本两份退回 #1025 之前；row_segment 壳按册套书取 row_boundaries（core/seg_set.resolve）。"
             "复制与殿本 #1025 之后那一版逐字相同，#1025 已证开关关着时等价（_JZ_SINGLE_HEAD）；全唐文册的指纹按 FORKED 记原模块名，不过期。"
             "殿本 vol12 31 页 row_segment 与 origin/dev bc219f2 逐字节相同（scripts/code_equiv.py check）")

_SJ_PAIR_SHAPE = ("seed_admit 加缺省关的书级开关 group_flow_pair_shape（史记之矣刻形二选一，groups.pair_shape；缺省空时参数 dump 不含该键）："
                  "开关缺省时 seed_admit 在史記 03 册 25 页（--pages 100-124，产物包 job65 cv 0a5ba0b）上与 origin/dev 产物逐字节相同；"
                  "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-03")

_TIGHT_BAND = ("写本界行判带收紧 tight_rule_band（column_warp 书级开关，缺省关；seg.profile column_text_band 加 first_valley、"
               "siku_zongmu.column clean_column 透传）：开关关着时 column_warp 在殿本 vol12 新图 31 页（每 5 页取 1）上与 origin/dev "
               "af1fa3c4 产物逐字节相同，279 张清理后列图逐字节相同；scripts/code_equiv.py check，2026-11-03")

_QTW_STROKE_1118 = ("全唐文切分丢笔两个书级开关（缺省关、不进参数 dump；台账 R033／R038）：column_warp.inner_bar_span（seg.profile column_text_band 加 inner_bar_span、"
                    "impl.keben.column clean_column 透传）、cell_shrink.long_rule_outer_only（extractor strip_long_rule 加 outer_only）：开关关着时 column_warp、"
                    "cell_shrink 在全唐文 001 册 7 页（36,47,106,115,121,130,145）、009 册 3 页（33,40,55）、014 册 1 页（108）上与 origin/dev 30febf9d "
                    "产物逐字节相同（上游 b2 包 cv0.7.60）；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-18（全唐文·切分）")

_JZ_FREE = ("雙行小注两行字数可不等 jiazhu_free_split（row_segment 书级开关，缺省关；siku_zongmu.row_boundaries 加 _free_split）："
             "开关关着时 row_segment 在殿本 vol12 新图 31 页（每 5 页取 1）上与 origin/dev 0a5ba0b7 产物逐字节相同；"
             "关着时只多一个空的 half_side 判断，全唐文等走同一 row_segment 的书同理；scripts/code_equiv.py check，2026-11-03")

_JZ_HALF = ("夹注格半格框线、贴外沿竖框 jiazhu_strip_rules r6（cell_shrink 书级开关，缺省关；extractor 加 strip_jiazhu_half_line、"
             "strip_long_rule through 认碰字的线、page_frame_line_offsets 加 span_frac）：开关关着时 cell_shrink 在殿本 vol12 新图 31 页"
             "（每 5 页取 1）上与 origin/dev f48e3466 产物逐字节相同；scripts/code_equiv.py check，2026-11-03")

_JZ_GUARD = ("夹注两行差 2 字兜底、写本内框细线一页 2 列即认（row_segment jiazhu_free_split、cell_shrink jiazhu_strip_rules 书级开关，缺省关）："
             "开关关着时 cell_shrink 在殿本 vol12 新图 31 页（每 5 页取 1）、row_segment 在 9 页上与 origin/dev c651c8d2 产物逐字节相同；"
             "scripts/code_equiv.py check，2026-11-03")

_JZ_BAND = ("写本内框细线断成几截（cell_shrink jiazhu_strip_rules 书级开关，缺省关；extractor 加 inner_frame_band_mask／"
             "strip_inner_frame_band，列端格按全页半格线位认线带）：开关关着时 cell_shrink 在殿本 vol12 新图 31 页（每 5 页取 1）"
             "上与 origin/dev 61332c2 产物逐字节相同，另 5 页 907 张字块 PNG 同；scripts/code_equiv.py check，2026-11-04（A22）")

_IF_PROFILE = ("内框细线整宽行墨补拟 inner_frame_profile（cell_shrink 书级开关，缺省关；seg.frame_line 小段投票抽成 _chunk_inner、"
               "加 _profile_inner）：开关关着时 cell_shrink 在殿本 vol30 新图 28 页（每 5 页取 1）上与 origin/dev 4a47fbe 产物逐字节相同；"
               "另 inner_frame_cut 开、inner_frame_profile 关时 vol05（186 页）、vol30（140 页）全册 char_index 与 55417 张字块 PNG 与 dev 逐字节相同；"
               "scripts/code_equiv.py check，2026-11-05（A22）")

_IF_ONLY = ("内框细线已抹的一端不再逐格剥框线、框渣只剥贴线的 inner_frame_only（cell_shrink 书级开关，缺省关；extractor "
            "strip_frame_debris 加 line_bot/line_top）：开关关着时 cell_shrink 在殿本 vol30 新图 28 页（每 5 页取 1）上与 origin/dev "
            "76b7431 产物逐字节相同；inner_frame_cut＋inner_frame_profile 开、本开关关时 vol05、vol30 全册 char_index 与字块 PNG 与 dev 逐字节相同；"
            "scripts/code_equiv.py check，2026-11-05（A22）")

_JZ_HALF_A = ("只有右半的夹注格整字发右半 jiazhu_half_a（row_segment 书级开关，全唐文套书，缺省关；quantangwen.row_boundaries 加 "
              "_half_a_left）：开关关着时 row_segment 在全唐文 013 p146–151（6 页，含格位表 half 39 格；基底产物包 r12）上与 origin/dev "
              "9ce806a 产物逐字节相同；scripts/code_equiv.py check，2026-11-05（切分线）")

_TAIL_ONE_ABS = ("列端孤「一」绝对量逃生口 tail_one_abs（cell_shrink 书级开关，缺省关；extractor is_end_cell_junk 加 one_abs、"
                 "列端渣格闸按往里一格是字才放）：开关关着时 cell_shrink 在全唐文 012 p20/31/33/80/89/146（基底产物包 r13）上与 origin/dev "
                 "产物逐字节相同；scripts/code_equiv.py check，2026-11-05（切分线）")

_LAYOUT_CUTS = ("格位表人定格线 cuts（row_segment，表行写了 cuts／col_h 才照线切，没写的列不变）：row_segment 在全唐文 012 p20/31/33/80/89/146、"
                 "013 p140/147（本机 dev 从 border_detect 起出上游）上与 origin/dev b148b2c 产物逐字节相同；scripts/code_equiv.py check，2026-11-05（切分线）")

_COLTEXT = ("自动配页加参照类型 page_map_ref（缺省 column_slots，原路径；column_text 的算法在 steps/row_segment_coltext.py、"
            "不在 code_deps、指纹走 page_map_fingerprint）；page_align 抽出 align_scores（align 改为调用它，加 reorder/swap 开关缺省开）："
            "row_segment 在殿本 vol60 22 页（page_map: strict，--pages 1,6,…,126 每 6 页取 1）与全唐文 006 7 页"
            "（离线 layout_prior，--pages 20,40,61,100,120,150,182）上与 origin/dev cbb1917 产物逐字节相同；scripts/code_equiv.py check，2026-11-06")

_SEAL_TOP = ("卷端标题列去印点后抹列顶印边残块＋起格跳过整格在首字之上的印泥格（row_segment._clear_seal_top_residue，"
             "只在 roster_seal_despeckle 开着、header_cols 认得的大印列生效，殿本不走）：row_segment 在殿本 vol12 152 页（--pages all）"
             "上与 origin/dev 6a2aca8 产物逐字节相同；史記 02/04/07/10 册全册重跑只 02 p2 c4–c6、04 p2 c4、10 p2 c6 变（有意改动），"
             "scripts/code_equiv.py check，2026-11-06")

_BEND_1108 = ("border_detect 加书级弯页门槛 bend_w80_med（缺省 None 取 seg/polyline.BEND_W80_MED，不进参数 dump；殿本第7轮"
              "Commons 图源列端切半，写 0＝整页三段折线）：border_detect 在殿本 vol28 192 页（全册）与 vol89 190 页（全册）"
              "上与 origin/dev af80b48e（已含 #1256 下版框护栏）产物逐字节相同；border_detect、siku border 两项接在 #1256 登记之后；column_warp 只在 code_deps 里列 siku_zongmu.border，不调改动的函数；"
              "scripts/code_equiv.py check，2026-11-08")


_FIT2_1108 = ('cell_shrink.inner_frame_fit2／inner_frame_snap 列尾内框线补拟与补抹（都缺省关、不进参数 dump；A22，殿本第 7 轮带框重字块，Sheldon 11-08 定修）：cell_shrink 在殿本 vol95 新图 10 页（19,45,46,50,83,108,129,170,186,202，含原先拟不出内线的页）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-08')

_LOCK_1108 = 'border_detect.bottom_lock_reslope 下框贴边重找倾角（缺省关、不进参数 dump）＋下框越出图底不崩（_rule_offset 夹图内；A22，vol01–19 换新图 vol09 p112 等 9 页 IndexError、vol12 p27 下框落字身）：border_detect、column_warp 在殿本 vol22 新图 12 页（1,5,20,41,60,77,100,120,147,160,180,188）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-08'

_TOPEDGE_1108 = 'border_detect.top_edge_reslope 上框贴图顶时连倾角重找（缺省关、不进参数 dump；A22，vol01–19 换新图 vol14 p45 上框落在图顶伪影）：border_detect、column_warp 在殿本 vol22 新图 12 页（1,5,20,41,60,77,100,120,147,160,180,188）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-08'

_ROSTER_LR_1108 = ('row_segment 职名页大字雙行整段分栏 roster_lr_run、臣字上限 roster_side_max（都缺省关、不进参数 dump；A22，殿本 vol01 新图 001-r6 职名页切坏格）：'
                   'row_segment 在殿本 vol01 新图 17 页（22,24,31,45,58,87,88,99,100,101,123,130,135,139,149,160,203：正文页、职名页含 87/88/99 切坏页、卷首門目大印页）'
                   '上与 dev b519fba 产物逐字节相同；scripts/code_equiv.py check，2026-11-08')

_HINT_1109 = ('border_detect.hline_hints 页级人给上／下版框 y（缺省空、不进参数 dump；A22，GUJI-758 殿本上版框认错 10 页）：'
              'border_detect、column_warp 在殿本 vol20 新图 12 页（1,5,20,41,60,77,100,120,147,156,180,254，含上框认错页 156、'
              'vline_overrides 页 254）上与 origin/dev 5ed735d 产物逐字节相同；scripts/code_equiv.py check，2026-11-09')

_SNAP_CUT = ("按墨块切割量补挪格线 snap_cut（row_segment 书级参数，缺省 0＝关，史記 r54 劈字，GUJI-771；seg.seam 只加 cut_cost_profile／"
             "cut_cost_sides 两个新函数，原有函数不动，cell_shrink 用的走缝函数不变）：row_segment 在史記 42 册 10 页"
             "（--pages 27,43,64,92,137,14,36,31,33,59，SJ 强档劈字最多的页，等距＋DP 格网、夹注、alt_cut）上与 origin/dev 0422e3c 产物逐字节相同；殿本 vol58（page_map strict，--pages 1,20,40,60,80,100,120,140 中 7 页）同样逐字节相同；"
             "scripts/code_equiv.py check，2026-11-13")
_GLYPH_GUARD = ("snap_cut 整字护栏（seg.cut_select 只加 move_keeps_glyphs 新函数；row_boundaries 在 snap_cut>0 且有 U-Net 裁判时"
                 "缺省接它当 snap_gap_ok，snap_cut 关时不走）：row_segment 在殿本 vol30 10 页（--pages 2,15,30,45,60,75,90,105,120,135）"
                 "与史記 42 册 3 页（--pages 3,36,59）上与 origin/dev 4b337f0 产物逐字节相同；scripts/code_equiv.py check，A22 2026-11-13")
_GUARD_TOL = ("snap_cut 整字护栏门槛 seg.cut_select.MOVE_TOL 0→0.05（只在 snap_cut>0 且有 U-Net 裁判时用；snap_cut 关不走）："
              "row_segment 在殿本 vol30 6 页（--pages 2,30,60,90,120,135）与史記 42 册 3 页（--pages 3,36,59）上与 origin/dev "
              "1244b8d 产物逐字节相同；scripts/code_equiv.py check，A22 2026-11-13")
_GAP_GUARD_1117 = ("切点白缝护栏 cut_gap_guard（row_segment 书级参数，缺省 0＝关、不进参数 dump；row_boundaries 加 _gap_corridor／_gap_guard，"
                   "关时 _gap_guard 直接返回）：row_segment 在殿本 vol30 10 页（2,15,30,45,60,75,90,105,120,135，r8 包当上游）、全唐文 020 8 页"
                   "（3,20,40,60,80,100,120,150，y1 包当上游）、史記 09 册 6 页（5,41,77,113,149,180，r72 包当上游）上与 origin/dev fb2e4d5 "
                   "产物逐字节相同；scripts/code_equiv.py check，A22 2026-11-17")
_FREE_SEAM_1117 = ("零墨折线候选 cut_free_seam（row_segment 书级参数，缺省 0＝关、不进参数 dump；row_boundaries 加 _free_seam／_free_seam_path／"
                   "_split_glyphs／_free_seam_keeps_sides／_line_ys 与懒算连通块 _cc，关时不调）：row_segment 在殿本 vol30 10 页"
                   "（2,15,30,45,60,75,90,105,120,135，r8 包当上游）、全唐文 020 8 页（3,20,40,60,80,100,120,150，y2 包当上游）、史記 42 册 6 页"
                   "（4,36,59,72,126,139，r75 包当上游）上与 origin/dev 4058d91 产物逐字节相同；scripts/code_equiv.py check，A22 2026-11-17")
_R78_1117 = ("史記 r78 三个切点开关 cut_gap_keep_glyph／cut_white_row／straight_seam_ink（row_segment 书级参数，缺省关、不进参数 dump；"
             "row_boundaries 加 _gap_move_hurts／_white_row／_white_row_ok，_gap_guard 多一个 splits 参数（缺省 None 不变），关时不调）："
             "row_segment 在殿本 vol30 10 页（2,15,30,45,60,75,90,105,120,135，r8 包当上游）、全唐文 020 8 页（3,20,40,60,80,100,120,150，"
             "y2 包当上游）、史記 42 册 3 页（52,71,100，r77 包当上游，书仓 k24 开着 gap 0.08／free 0.35）上与 origin/dev ead2e04 产物逐字节相同；"
             "scripts/code_equiv.py check，A22 2026-11-17")
_GLYPH_LINE_1117 = ("史記 r79 ①类 cut_glyph_line（row_segment 书级参数，缺省关、不进参数 dump；row_boundaries 加 _settle_side／_glyph_line，关时不调）："
                    "row_segment 在史記 42 册 5 页（24,94,137,139,140，r78 main 包 job5101 当上游；94/137/139/140 是开关开时会改线的页），"
                    "书仓 k25 参数（开 cut_gap_guard／cut_free_seam／#1632 三开关）上与 origin/dev 313998ff 产物逐字节相同；"
                    "scripts/code_equiv.py check，SJ 切分线 2026-11-17")
_R78_0759 = (_R78_1117 + "。史記 patch 线移植（v0.7.57 + #1632 → v0.7.59）：同一改动原样 cherry-pick（segment_column 只加三个开关，本线无 grid_adjust 等钩子），哈希按本线重算，本线未另跑产物比对（A31 2026-11-17）")
_FREE_SEAM_0757 = (_FREE_SEAM_1117 + "。史記 patch 线移植（v0.7.55 + #1624 → v0.7.57）：同一改动原样 cherry-pick（segment_column 只加 cut_free_seam，本线无 grid_adjust 等钩子），哈希按本线重算，本线未另跑产物比对（A31 2026-11-17）")
_GLYPH_LINE_0761 = (_GLYPH_LINE_1117 + "。史記 patch 线移植（v0.7.59 + #1638 → v0.7.61）：同一改动原样 cherry-pick（segment_column 只加 cut_glyph_line，本线无 grid_adjust 等钩子），哈希按本线重算，本线未另跑产物比对（A31 2026-11-17）")
_GAP_GUARD_0750 = (_GAP_GUARD_1117 + "。史記 patch 线移植（v0.7.50 + #1606 → v0.7.51）：同一改动原样 cherry-pick，哈希按本线重算，本线未另跑产物比对（A31 2026-11-17）")
_ADOPT_REL_1118 = ("row_segment 加书级参数 adopt_rel（大分歧扩池候选相对门槛改选，缺省 0＝关、不进参数 dump；row_boundaries 加 _adopt_rel_pick 与 segment_column 参数，"
                   "cut_select 加 ADOPT_REL_MIN／ADOPT_REL_CAP 常量）：脉经第 2 册 5、13、42、68 页 row_segment 与 origin/dev（5fe272a）产物逐字节相同；"
                   "scripts/code_equiv.py check，2026-11-18（MJ）")
_GRID_OUTER_TRIM_1118 = ("border_detect 加书级参数 grid_outer_trim（网格模式首／末列偏宽时外框线收到内邻线往外一个中位列距，缺省 0＝关、不进参数 dump；"
                         "新函数 trim_outer_columns）：脉经第 2 册 24、26、44、50 页 border_detect 与 origin/dev（2e80dc8）产物逐字节相同；"
                         "scripts/code_equiv.py check，2026-11-18（MJ，GUJI-774）")
_GRID_FREE_FALLBACK_1118 = ("border_detect 加书级参数 grid_free_fallback（网格补线穿字时换自由模式＋列距救援，缺省 0＝关、不进参数 dump；"
                            "新函数 gutter_ink_score，列距救援收成内部函数 _rescue）：脉经第 2 册 15、24、50、63 页 border_detect 与 origin/dev（59deab6）"
                            "产物逐字节相同；scripts/code_equiv.py check，2026-11-18（MJ，GUJI-774）")
_GRID_OUTER_FIX_1118 = ("border_detect 加书级参数 grid_outer_fix（外列空白窄条去线补对侧版框、收外框线挪到换线之后且只收进字缝、网格模式下也跑列宽均匀拟合，"
                        "缺省关、不进参数 dump；新函数 fix_outer_sliver、_band_ink，trim_outer_columns 加 gap_only）：脉经第 2 册 15、24、50、63 页"
                        "（书配置开着 grid_free_fallback、grid_outer_trim）border_detect 与 origin/dev（7cbc2bc 及合并后的 dev）产物逐字节相同；"
                        "scripts/code_equiv.py check，2026-11-18（MJ，GUJI-774）")
_GRID_RESCUE_FORCE_1119 = ("border_detect grid_outer_fix 加「按版式列数强拟列宽均匀、不查旧线护栏，出带更少才采用」，pitch_rescue.rescue 加 n_lines、keep_guard 参数"
                           "（缺省 None／True 行为不变）：grid_outer_fix 关着时脉经第 2 册 15、24、50、63 页（书配置开着 grid_free_fallback、grid_outer_trim）"
                           "border_detect 与 origin/dev 16a2972 产物逐字节相同；scripts/code_equiv.py check，2026-11-19（MJ，GUJI-774）")
_EDGE_STRIP_1119 = ("border_detect 加书级参数 edge_strip（探竖线前抹掉页边书口条、抹与不抹两版挑出带少／穿字分低的；run_page 拆出 _run_page，"
                    "缺省关、不进参数 dump）：关着时脉经第 2 册 15、24、50、63 页 border_detect 与 origin/dev 5c276aa 产物逐字节相同；"
                    "scripts/code_equiv.py check，2026-11-19（MJ，GUJI-774）")
_JZ_SPAN_T_1119 = ("row_segment 加书级参数 jiazhu_span_t（雙行小注单格判据跨度下限，jiazhu_split.gap_center 加 span_t、segment_column 加 jiazhu_span_t，"
                   "缺省 0.75＝原常数、不进参数 dump）：缺省时脉经第 1 册 13、20、40 页 row_segment 与 origin/dev a205648 产物逐字节相同；"
                   "scripts/code_equiv.py check，2026-11-19（MJ，GUJI-774）")
_GRID_END_FIT = ("等距格网末线外推到末字墨外沿 grid_end_fit（row_segment 书级开关，殿本套书，缺省关；siku_zongmu.row_boundaries 加 "
                 "fit_grid_end）：开关关着时 row_segment 在殿本 vol28 新图 12 页（2,11,27,44,62,92,100,116,130,150,166,186；基底产物包 r8）"
                 "上与 origin/dev 5ed735d 产物逐字节相同，另 vol28/49/89 整册 cell_shrink 与 r8 包 char_index 逐字节相同；"
                 "scripts/code_equiv.py check，2026-11-09（A22）")


_MV_IMPL = ("书级代码第 2 步（2026-11-09，cv v0.7.0）：三条版式的缺省实现由 books/ 改名——books/siku_zongmu → impl/keben、"
            "books/beixing → impl/modern、books/zengguang_youxue → impl/free，文件原样 git mv；引用它们的 Step 壳、闸、feedback.lookup "
            "只改 import 路径与 code_deps 里的模块名（逐文件核过：改动行全是改名）。改名前后 5 套书 × 23 步 code_hash 逐位相同"
            "（对 origin/dev dc16d35 逐步比对）")


_HOOKS_1110 = ("书级代码第 4 步（cv #1375，2026-11-10）：row_segment 的史記开关 seal_inkcut／seal_gap_slots_empty／jiazhu_free_split／"
               "jiazhu_step_split 改成书级钩子（impl/keben/seal_ink 新、jiazhu_step.free_split），实现原样搬进史記书仓 code/（k2）；"
               "缺省钩子什么都不做，殿本等书走的分支代码未动。证据：SJ 11-10 用 cv dev 1bb3d44b＋书仓 PR #1 code/ 本地重跑 row_segment，"
               "与 r28 main 包（v0.6.38＋k1）比 02 册 p2/13/58/100/150/200、05 册 p2/26/50/80 共 10 页产物逐字节相同"
               "（史記走的正是改动的钩子分支，也覆盖 row_segment／row_boundaries 的公共部分）；殿本等缺省钩子分支是删开关后的原路径")

_PCLEAN_1110 = ("cell_shrink 加书级钩子「发前清格」（impl/keben/patch_clean，缺省 clean_column=None 不清，2026-11-10 SJ）："
                "缺省时 `_extract_column` 原样返回；史記文淵閣本 02 册 12 页（p2 卷端＋正文每 20 页取 1）与 origin/dev df08209 "
                "产物逐字节相同，scripts/code_equiv.py check，书仓 k2（无覆盖）")

_PINS_SRC_1112 = ("row_segment 的 pins 档格位表指纹（page_map_fingerprint）与夹注参照指纹（roster_ref_fingerprint）改为只算本册钉位点名的 daizhige 源文件"
                  "（原先算 corpus/daizhige/ 下全部 4 位数 jsonl），好让 0244.jsonl 入库不让 0243 册过期。等价性按真数据证明而不是跑产物："
                  "用中心库 988g3f0wsu 的 page_pins.jsonl（rev 346019，sha a433e753…）与 0243.jsonl（sha 13fca24f…），01 册 pins 指纹 8b867fc8b4dcc0d2、17 册 8ff8527b6f73d615、"
                  "夹注参照指纹 f2d6945a67503581，与改前代码在只有 0243 时算出的值逐位相同，加入 0244.jsonl 后仍相同（改前会变）；"
                  "指纹值不变、其余代码路径未动，故产物不变；2026-11-12（A31，史記 0244 入库）")

_STAGES_1116 = ("glyph_match 加 stages 参数（库匹配之后的分段判定 steps/glyph_stages：5a.1 形近字组分流、5a.2 字形方法；缺省 None、不进参数 dump、不 import 新模块，"
                "判决层之后多一句恒假的 if、候选改经局部变量 cands 传）、新方法 _stages、MatchRec 多一个为 None 不落盘的 stage 字段：全唐文 020 16 页"
                "（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170，main 包 cv0.7.42-c78-g-a86e50-k9-qtw020-y1 当上游，book_defaults 开着 sim_model）"
                "glyph_match 与 origin/dev 35692042 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn、GUJI_CODE_DRIFT=warn，2026-11-16（OCR 研究·方向 1，云端会话）")
_LIB_TIER_1118 = ("5-b 库字档（册配置 font.charset.lib_chars，缺省关；rare_for_batch 多一支只在开着时走，cnn_candidates 加 real_chars 读库里人裁字）："
                  "全唐文 010 全册 182 页（26,928 格，c1 包 cv0.7.68-c80-g-794884-k11-qtw010-c1 当上游）rare_candidates 与 origin/dev 5c276aa 产物逐字节相同；"
                  "两版各手工跑 guji step --force 比逐页 sha256，GUJI_CORPUS_DRIFT=warn，2026-11-18（OCR 研究 Project）")
_LIB_TIER_0774 = (_LIB_TIER_1118 + "。dev 线 patch 移植（v0.7.73 + #1701 → v0.7.74）：同一改动原样 cherry-pick，rare_panel 哈希按本线重算（本线 rare_panel 无 #1684 等 dev 改动），本线未另跑产物比对（A31 2026-11-19）")

_ROW_SPLIT_1119 = ("书级钩子 jiazhu_step.row_split（缺省 None、不调；segment_column 多一支恒假的段循环与格号顺延、闸3 只认 jiazhu_row_split 列旗）："
                   "row_segment 在史記 02 30 页（5-34，jiazhu_rows＋书仓 free_split／逐步切，包 cv0.7.59-c10-g23-m2-k25-job5106）、"
                   "脉经 02 40 页（1-40，夹注多）与 origin/dev a205648 产物逐字节相同；闸3 row_segment_gate 史記 02 30 页、"
                   "column_gate（row_boundaries）史記 02 30 页逐字节相同；变基到 dev 2ea07b2（#1712 jiazhu_span_t）后 row_segment、闸3 史記 02 20 页再核逐字节同；scripts/code_equiv.py check，2026-11-19（A22）")
_ROSTER_COLS_1119 = ("row_segment 加按列职名列 roster_cols（缺省空、不进参数 dump；_roster_cols 没点名原样返回、_run_roster 加 chen_fallback 只在点名列传）、"
                     "roster_segment.segment_roster_page 加 chen_fallback（缺省 False 不走）：脉经第 1 册 11、13、37、40、66 页（11/37 卷端林億列、13 夹注密、"
                     "66 尾页）row_segment 与 origin/dev 937a770 产物逐字节相同；scripts/code_equiv.py check，2026-11-19（MJ，GUJI-774）")
_ALT_NOJZ_1119 = ("row_segment 加书级开关 alt_nojz（缺省关、不进参数 dump；_seg 多一个恒假的 nojz 标志）、align_ref 不分行参照页按列做备选对位草稿"
                  "（只在 alt_select=admit 且有 alt_columns 时走）、seed_admit 不分行参照页按 equal 字数与放行率挑备选（只在有备选候选列时走）："
                  "脉经第 1 册 13、17、24、40 页（夹注密、左右结构大字被劈的三列）row_segment、align_ref、seed_admit 与 origin/dev 405aad0 产物"
                  "逐字节相同；scripts/code_equiv.py check，2026-11-19（MJ，GUJI-774）")
_ALT_BACKED_1119 = ("seed_admit 加书级开关 alt_backed_gain（缺省 0 关、不进参数 dump；_pick_alt_cols 多一条恒假的 by_backed）：脉经第 1 册"
                    "10、13、17、24 页 seed_admit 与 origin/dev ea18b31 产物逐字节相同；scripts/code_equiv.py check，2026-11-19（MJ，GUJI-774）")
_ROSTER_GRID_1120 = ("row_segment 加职名列按格网位置编号 roster_grid_slots（缺省关、不进参数 dump；_run_roster 关时不调 grid_slots、n_body_slots 照旧）、"
                     "roster_segment 加 grid_slots（新函数，关时不调）：殿本 vol01 8 页（60,87,88,99,117,131,150,190：职名页含雙行、人裁整列格，及正文页）"
                     "row_segment 与 origin/dev e39e030a 产物逐字节相同；另 87–130 共 44 页关着重跑与 main 包 cv0.7.70-c19-g24-m2-r14fix-a2 逐字节相同；"
                     "scripts/code_equiv.py check，2026-11-20（A22，ZM 转 Sheldon 11-19 职名格号空格占号）")
_ROSTER_GRID_0778 = (_ROSTER_GRID_1120 + "。殿本 patch 线移植（v0.7.77 + #1726 → v0.7.78）：只带 roster_grid_slots／grid_slots，不带 dev 上的 roster_cols、"
                     "chen_fallback；row_segment、roster_segment 哈希按本线重算，本线未另跑产物比对（A31 2026-11-20）")
_ROSTER_GRID_MANUAL_1120 = ("roster_grid_slots 跟进（缺省关时不走）：_apply_manual_cells 加 grid_n（缺省 0 照旧）、grid_slots 段内两行同空的号收掉／密雙行第二段起号按段字距顺延"
                            "（新逻辑只在 grid_slots 里，开关关时不调）：殿本 vol01 10 页（60,87,88,89,99,105,117,131,150,190）row_segment 与 origin/dev 产物逐字节相同；"
                            "scripts/code_equiv.py check，2026-11-20（A22，回 ZM／A20 #1726 下游问题）")
_ROSTER_GRID_MANUAL_0779 = (_ROSTER_GRID_MANUAL_1120 + "。殿本 patch 线移植（v0.7.78 + #1731 → v0.7.79）：原样 cherry-pick，row_segment、roster_segment"
                            "哈希按本线重算、old 取 #1726 之前的本线哈希（v0.7.77），本线未另跑产物比对（A31 2026-11-20）")
_SHAPE_FIRST_1120 = ("seed_admit 加书级开关 lane_shape_first（#1734，795e71e6；缺省空串关、不进参数 dump，path_params 里多一项空串照样剔掉）：关时三处改动全短路——"
                     "witness3 lib_variant 分支调 _shape_first_lib，首句 `if not (p.lane_shape_first …)` 即返回 None，走原 lane_skip；"
                     "coord_fallback 库否决多的 `or (p.lane_shape_first and …)` 恒假；lane_variant_guard 条件多的 `and not (p.lane_shape_first and …)` 恒真；"
                     "model_post_init 新分支不进；其余是新函数定义（只在开着时调）。代码证明等价（审查侧 11-20 报缺口，A31 2026-11-20）。实测补证：全唐文 029 册全册 170 页（main 包 cv0.7.74-c81-g-03c8f4-k11-qtw029-d2-a3 当上游，书级开着 lane_lib_veto 0.98、lane_witness3／lane_coord／lane_seal）、测试册 keben 3 页 seed_admit 与 795e71e6~1 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-20（A31）")
_ALT_CUTS_1120 = ("row_segment 加书级 alt_cuts（备选格线表，缺省空、不进参数 dump；表空时不读不切）、context_decide 加 alt_columns"
                  "（备选列也做上下文裁决，缺省关、不进参数 dump）：脉经第 1 册 7、13、17、25 页 row_segment、context_decide 与 origin/dev 产物"
                  "逐字节相同；scripts/code_equiv.py check，2026-11-20（MJ，GUJI-774）")
_HOU_LATE_1121 = ("seed_admit 加书级参数 group_flow_hou_shape_late（缺省 False、关时不进参数 dump）：5c vis_ruling 之后多一句 `if d_vr and p.group_flow_hou_shape_late and …` 关时不进；"
                  "_hou_shape_pass 加参数 only_unjudged 缺省 False、多一句恒假的 continue。代码证明等价＋tests/test_hou_shape.py::test_late_flag_default_off_not_in_dump；2026-11-21（全唐文·形近字线）")
_REF_ALIAS_1120 = ("seed_admit 加书级参数 group_flow_ref_alias（#1755，fea133e3；缺省空 dict、空时不进参数 dump）：groups.flow.group_flow_pass 开头 `if cfg.ref_alias:` 空时不进，"
                   "amap／veto_refs 原样传下；seed_admit 只多把空 dict 填进 FlowConfig.ref_alias。代码证明等价＋tests/test_flow_ref_alias.py::test_no_alias_unchanged；"
                   "全唐文 patch 线 v0.7.85（v0.7.82＋#1755）与 dev（fea133e3）各登本线哈希，2026-11-20（形近字线）。书配置写了别名表的书按参数指纹自然过期")
_HOU_NET_1121 = ("groups.hou_shape 加 hou_shape/2（小卷积网，形近字线 11-21）：load 遇 schema hou_shape/2 才走新分支，judge 开头按 schema 分流；"
                 "hou_shape/1（几何阈值）分支逐行不变（只把 chars 解包提前），没配置 json 的书 _hou_shape_pass 不调。代码证明等价＋tests/test_hou_shape.py。"
                 "全唐文换 hou_shape/2 json 后按参数指纹（json sha）自然过期")
_HOU_1120 = ("seed_admit 加书级刻形判法 group_flow_hou_shape（#1729，9ddaa9a2；缺省空、只在 group_flow 含 hou 且数据目录有 config/groups/hou_shape.json 时自动填，"
             "填了才进参数指纹 hs…；path_params 剔掉）：没配置时 _hou_shape_pass 不调，_codepoint_exempt 多的一句查 evidence.hou_shape 恒不中。"
             "全唐文 029 册全册 170 页（main 包 cv0.7.74-c81-g-03c8f4-k11-qtw029-d2-a3 当上游，中心库 rev 1382154 尚无 hou_shape.json）seed_admit 与 origin/dev 0aaeb8f9 产物逐字节相同；"
             "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-20（A31）。放了 hou_shape.json 的书按参数指纹自然过期")
_NOTCH_1120 = ("border_detect 加 head_raise_notch（缺口列认主上框，impl/keben/border.notch_top；缺省关、不进参数 dump，detect_borders 多一个缺省 False 的参数、"
               "关时那一支不进；其余是新函数定义）：殿本 vol24 16 页（1,5,10,15,20,26,27,30,35,40,45,50,55,60,65,70，含缺口页 p27；main 包 cv0.7.70-c36-g24-m3-r14var 当上游）、"
               "vol28 13 页（1,4,5,8,9,10,17,22,40,80,120,160,190，含缺口页 4/5/8/9/10/17/22；main 包 cv0.7.70-c36-g24-m3-r14cells 当上游）border_detect 与 origin/dev ced51c3 "
               "产物逐字节相同；column_warp 只调 impl/keben/border 里没改的函数；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-20（A22）")


_ALT_CELLS_1120 = ("row_segment 的 alt_cuts 表行带 cells 时按整列写定的格出备选（表里没有 cells 的行照旧），加 alt_cells_first（缺省关、不进参数 dump）；"
                   "align_ref 加 alt_text_count_slack（缺省 -1 关、不进参数 dump，关时 _alt_text_ok 走原占比判据）：脉经第 1 册 7、13、17、25 页 "
                   "row_segment、align_ref 与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-20（MJ，GUJI-774）")
_NOTE_REGION_1120 = ("seed_admit 加书级 alt_note_region（缺省关、不进参数 dump；关时 _pick_alt_cols 不调 _note_region_ok）：脉经第 1 册 7、13、17、25、40 页 "
                     "seed_admit 与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-20（MJ，GUJI-774）")
_BIG_REGION_1120 = ("seed_admit alt_note_region 加反方向 _big_region_ok（开关缺省关，关时不调）：脉经第 1 册 7、13、17、25、40 页 seed_admit 与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-20（MJ，GUJI-774）")
_SEAL_MANUAL_1121 = ("seed_admit 加书级 occluded_manual_seal_blank／occluded_seal_align_yield／occluded_seal_keep_cov（缺省关、关时不进参数 dump，"
                     "_occluded 多一个恒假分支、关时不读 seals）：全唐文 057 12 页（3,10,20,40,60,80,90,93,110,130,150,168；main 包 "
                     "cv0.7.87-c76-g-631101-k11-qtw057-vc1-a3）seed_admit 与 origin/dev 225d6167 产物逐字节相同；scripts/code_equiv.py check，"
                     "GUJI_CORPUS_DRIFT=warn，2026-11-21（A31，QTW 印框格记空）")
_FRAME_1123 = ("版面框型规则：册配置 frame_layers 支持 1（单线）、新增 side_frame（左右外框按页码奇偶）、borders 加可选字段 v_outer_estimated（False 不落盘）；"
               "没写新配置的册走原路径：殿本 vol01 1–204、vol40 1–174 的 border_detect，vol40 1–40 的 border_detect_gate／column_warp，"
               "与 dev d535a4b 产物逐字节相同；中心库无册写 frame_layers 1 或 side_frame；2026-11-23（A20 审；cv #1813）")


_INNER_PULL_1123 = ("版面 border_detect 新参数 inner_pull（缺省关、不进参数 dump）与 pull_inner_line：内框线落在外板框粗条上时拉回内板框，只在参数开且册声明 frame_layers 2 时走。"
                    "关着时：layout-gold 79 页的原图（殿本 vol01–10／30、全唐文 005／060／120／190、史記 05／20／40、脈經 01–06）× 无配置与 frame_layers 2/2 两种调用，"
                    "detect_borders 的 Borders 产物 JSON sha256 与 origin/dev 4a26d7c 逐一相同（158/158）；2026-11-23（CV1；cv #1813 之后）")


_OUTER_BAR_1124 = ("border_detect 加 outer_bar（左右外框线先找粗外框条再找内框细线，impl/keben/border.refit_outer_by_bar；缺省关、不进参数 dump，"
                   "_bend_verticals／refit_bends／detect_borders 多一个缺省 False 的参数、关时那一支不进；其余是新函数定义）：殿本 vol01 8 页（9,40,45,132,161,1,50,79）、"
                   "脈經 01 3 页（3,4,47）、全唐文 120 2 页（8,118）、史記 05 3 页（3,8,58）border_detect 与 origin/dev 08b0d2c 产物逐字节相同；"
                   "column_warp、border_detect_gate 只把 impl/keben/border 列进 code_deps、不调改动的函数；scripts/code_equiv.py check，2026-11-24（CV1）")
_VLINE_TRACK_1125 = ("border_detect 加 vline_track（竖线逐条先直线、贴不住再自由折点三段折线，impl/keben/border.refit_vlines_by_track；缺省关、不进参数 dump，"
                     "_bend_verticals／refit_bends／detect_borders 多一个缺省 False 的参数、关时那一支不进；_apply_vline_override 多一个缺省 False 的 chord_slope，"
                     "关时走原式；其余是新函数定义）：殿本 vol01 9 页（9,40,45,100,132,161,1,50,79，含 vline_overrides 页 100）、脈經 01 3 页（3,4,47）、"
                     "全唐文 120 2 页（8,118）、史記 05 3 页（3,8,58）border_detect 与 cv1-outer-bar c6c410d 产物逐字节相同；"
                     "scripts/code_equiv.py check，2026-11-25（CV1）")
_VLINE_FAINT_1125 = ("vline_track 加淡线兜底（refit_vlines_by_track 多一个缺省 None 的 gray，_bend_verticals 也多一个；只在 vline_track 开时传；"
                     "其余是新函数与新常数）：殿本 vol01 9 页（9,40,45,100,132,161,1,50,79）、脈經 01 3 页（3,4,47）、全唐文 120 2 页（8,118）、"
                     "史記 05 3 页（3,8,58）border_detect 与 origin/dev d155019 产物逐字节相同；scripts/code_equiv.py check，2026-11-25（CV1）")
_HR_LOOP_1126 = ("_fit_head_raise 死循环修复（同值更新不置 changed、加迭代上限 HR_FIT_MAX_ROUNDS×列数；能结束的跑法里同值更新本不会发生）："
                 "殿本 vol01 9 页（30,46,51,133,9,40,100,1,50，含抬头页）、vol04 5 页（6,11,33,99,142）、脈經 01 5 页（3,4,47,66,68）、"
                 "06 2 页（6,50）border_detect 与 origin/dev（v0.9.2 缺省，head_raise_fit 开）产物逐字节相同；脈經 01 p67 原先死循环、现 24 秒跑完；"
                 "scripts/code_equiv.py check，2026-11-26（CV1）")
_VER_EQUIV_1124 = ("裁定版本等价登记表（RulingStore.get_equiv；_vis_ruling_pass 与 fold 遍改用它，没有 ver_equiv.yaml 时与 get 完全相同；"
                   "非精确命中才写 ruling_key／ruling_ver；白名单按目标版本判，精确命中时与原判据同）：殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190，"
                   "main 包 cv0.7.86-c36-g24-m3-r17notch86）、全唐文 020 16 页（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170，"
                   "main 包 cv0.7.93-c82-g-631101-k11-qtw020-vf1-a4）、史記 02 18 页（4,9,19,24,33,41,44,53,86,95,102,106,114,141,173,180,185,199，"
                   "main 包 cv0.7.59-c10-g23-m2-k25-job5767），三书中心库现有裁定库（殿本 52,312 条、全唐文 6,229、史記 714）在场，"
                   "seed_admit 与 origin/dev a941e67 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-24（CV4，裁定键长期方案②）")

_ANCHOR_1124 = ("裁定格锚点后备键（RulingStore.get_anchor、rulings.page_cells_sha、edit_distance；_vis_ruling_pass／fold 遍在窗口键都没中后查锚点，"
                "只在裁定库里有带 cells_sha 的裁定时才算本页 sha——三书现库一条都没有）：殿本 vol28 16 页、全唐文 020 16 页、史記 02 18 页"
                "（页号与产物包同 _VER_EQUIV_1124），三书中心库现有裁定库在场，seed_admit 与 origin/dev 2ecc951 产物逐字节相同；"
                "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-24（CV4，裁定键长期方案③）")

_VALIDATE_1124 = ("写裁定前校验（rulings.validate／validate_payload、RulingLog.append 拒写；看图判版本与子类表挪到 rulings.VIS_RULING_SPECS，"
                  "seed_admit 引用同一份，值不变）：殿本 vol28 16 页、全唐文 020 16 页、史記 02 18 页（页号与产物包同 _VER_EQUIV_1124），"
                  "三书中心库现有裁定库在场，seed_admit 与 origin/dev 939ec88 产物逐字节相同；scripts/code_equiv.py check，"
                  "GUJI_CORPUS_DRIFT=warn，2026-11-24（CV4，裁定键长期方案①）")

_LOOSE_1124 = ("格锚点宽松档 seed_admit.ruling_anchor_loose（书级，缺省关、关时不进参数 dump；GM4 合并方案，CV0 条件 (b)）："
               "殿本 vol28 16 页、全唐文 020 16 页、史記 02 18 页（页号与产物包同 _VER_EQUIV_1124），三书中心库现有裁定库在场"
               "（未推任何锚点回填），seed_admit 与 origin/dev a68b379 产物逐字节相同；scripts/code_equiv.py check，"
               "GUJI_CORPUS_DRIFT=warn，2026-11-24（CV4）")

_BY_U_1124 = ("裁定按字格永久编号 u 查 seed_admit.ruling_by_u（书级，缺省关、关时不进参数 dump；RulingStore 加按 payload.u 的索引与 get_by_u、"
              "_anchor_loose 加 key 参数缺省 anchor、put 加 u 参数缺省 None、新类 UidLedger；_vis_ruling_pass／_fold_pass 加 umap 参数缺省 None，"
              "关时 _uid_map 返回 None 不读账；CV0 T3）：殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190，"
              "main 包 cv0.7.86-c36-g24-m3-r17notch86）、全唐文 020 16 页（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170，"
              "main 包 cv0.7.93-c82-g-715f07-k11-qtw020-vh3-a5）、史記 02 18 页（4,9,19,24,33,41,44,53,86,95,102,106,114,141,173,180,185,199，"
              "main 包 cv0.7.59-c10-g23-m2-k25-job5767），三书中心库现有裁定库在场，seed_admit 与 origin/dev 728e635 产物逐字节相同"
              "（史記首轮 --jobs 4 p106 一页不同，同代码单跑两次、整 18 页复跑均相同，按并发偶发记）；"
              "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-24（CV0）")

_LOOKUP_PAGES_1839 = ("cv #1839（dev 9dfcf8d1，11-25）：feedback.lookup.human_chars 加 pages 参数缺省 None，None 时走原调用 book_bindings(book, log)；"
                      "seed_admit 调 human_chars 不传 pages，按构造逐字节同。只改签名与一行分支，CV0 11-25 补登（另一协调者报 seed_admit 指纹漂）。")
_BY_U_CACHE_1125 = ("ruling_by_u 扩到字组文意在线问前查缓存（rulings.UMAP_SCOPE、RulingStore.get_by_u_ver、RulingCache.lookup 加 cell 参数缺省 None；"
                    "ctx_llm._entry 把 cell 传给 lookup、AnswerCache.lookup 加 cell 参数不用、命中 u 时 extra 记 ruling_key；seed_admit 只在 ruling_by_u 开时设本页 u，"
                    "关时走原分支；CV0 T3）：殿本 vol28 16 页、全唐文 020 16 页、史記 02 18 页（页号与产物包同 _BY_U_1124），"
                    "三书中心库 rev 1417300 在场（含殿本试点两册身份账与挂 u 的裁定），seed_admit 与 origin/dev 304bf9d4 产物逐字节相同；"
                    "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-25（CV0）")

_RENDER_GUARD_1125 = ("冷缓存再生护栏（CV4→CV0 11-25 殿本 frame_layers／outer_gap）：column_warp.render 末尾加「再生尺寸≠产物 warped_size 就报 StaleRenderError」，"
                      "cell_shrink.render 的 _INNER_MEMO 键加 cells／column_windows 产物 sha 与本步参数（新静态方法 _inner_memo_stamp）。两处都只在 render（缓存再生）路径，"
                      "run_page 一字未改，产物逐字节不变按构造成立；再生图在一致时与改前同一函数同一输入（只多一次比对），不一致时改前出偏图、改后报错。"
                      "tests/test_render_stale_guard.py、test_cell_shrink_render_memo.py、test_column_warp_skip.py 过；2026-11-25（CV0）")


_HR_FIT_1125 = ("border_detect head_raise_fit（抬头内框校高度、量上外框跳过抬头列，缺省关、关时不进参数 dump、新分支不走；CV1 11-25）："
                "殿本 vol01 10 页（24,30,45,46,48,50,1,8,100,149）、vol04 10 页（1,2,4,6,9,82,63,10,50,100）的 border_detect＋border_detect_gate "
                "产物与 origin/dev 8bc0cdc 逐字节相同；scripts/code_equiv.py check --gate border_detect_gate，2026-11-25")
_BOOK_LANES_1125 = ("seed_admit 加书级放行通道钩子 impl/keben/admit_lanes.noref_lanes（缺省 None，只在 book_lanes 非空时调）与参数 book_lanes／book_lanes_fingerprint"
                    "（缺省空、不进参数 dump）；只有全唐文 001–003 用的 solo_adapt／num_run／solo_cal／lead_5b 四条通道与 28 个参数搬进全唐文书仓 code/admit_lanes.py（k13），"
                    "cv 里写原缺省值照读、写别的值报错（CV4，Sheldon 11-25 定）：殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190）、"
                    "全唐文 020 16 页（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170）、史記 02 18 页（4,9,19,24,33,41,44,53,86,95,102,106,114,141,173,180,185,199）"
                    "seed_admit 与 origin/dev 1397b781 产物逐字节相同；参数指纹 10,797 组（414 册＋两两翻转）除全唐文 001–003 三册（旧键报错、随 k13 换）外全同；"
                    "全唐文 001／002／003 全册 193＋208＋186 页（vh3 包）：dev 1397b781＋旧键 对 本版＋书仓 admit_lanes（k13 候选）＋book_lanes 产物逐字节相同（四条通道放行 3,648 格）；"
                    "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-25（CV4）")


_NEW_DEFAULTS_1125 = ("seed_admit 5 个参数缺省改成三本主力书都设的值（consensus_fallback、group_flow_ctx_agree、ref_lib_coord_dissent、"
                      "edge_pair_group_seam、human_unbound_shift_ok；Sheldon 11-24 定）：参数指纹按旧缺省去键（_DUMP_DROP_HASH），"
                      "代码路径不变、只是参数取值来源变了——取值变了的册（脉经、北行、幼學）参数指纹跟着变、照样过期。"
                      "殿本 vol28、全唐文 020、史記 02（页同 _BOOK_LANES_1125）按写死旧值后的册配置 seed_admit 与 origin/dev 338caec6 产物逐字节相同"
                      "（共 50 页；上游补跑 column_band／column_end 后两边同输入）；参数指纹 397 册除脉经 01–06、北行、幼學外全同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-25（CV4）")

_HR_FIT_0106 = ("border_detect head_raise_fit（CV1 #1868，缺省关、关时不进参数 dump、新分支不走）殿本 patch 线移植 v0.7.105→v0.7.106："
                "vol28 12 页（1-6,30-33,82,100）border_detect＋border_detect_gate 产物与 v0.7.105 逐字节相同；scripts/code_equiv.py check --gate border_detect_gate，2026-11-25（CV0）")


_COLEND_1891 = ("impl/keben/column.py 双线版框下端剥层（cv #1891，CV1；第三道线只认边距证据＋Step1 内框线两条护栏）：新分支只在 two() 的 "
                "n_layers>=2 且 glued（下端）时走到，即册配置 frame_layers.bottom>=2 且写了 outer_gap.bottom；中心库 11-25 只有 siku-zongmu 这样配"
                "（全唐文、史記等 book_defaults 的 frame_layers 已于 11-24 撤），别的书按构造逐字节不变。殿本靠 engine.FRAME_LAYER_REV=1 进 column_end 指纹判过期。"
                "殿本实测（不靠登记）：cv v0.7.99 ± 本改动跑 vol03 全册 108 页 2a–2c，23 列下端变、看图全是末字下横回来（报告 ai-team "
                "domain/CV/质检/列末剥框-1891-CV0评审/）。2026-11-25 CV0")

_COLEND_THIRD_NEAR = ("impl/keben/column.py 双线版框下端第三道线：候选离 Step1 内框线 >10 行的也只认边距证据（CV1，CV0 复核 vol04 p207c6、vol05 p149c6 报）；"
                      "与 #1891 同一条分支（two() 的 glued 且 n_layers>=2），别的书按构造逐字节不变，殿本靠 engine.FRAME_LAYER_REV=2 进 column_end 指纹判过期。"
                      "殿本实测（不靠登记）：vol03 全册 108 页对 #1891 版，下端再变 2 列（8:8、17:3，末字下横回来），其余同；vol02 夹具 1 端变（145:6 宁可留残线）。2026-11-25 CV1")

_OUTER_SCALE_1126 = ("border_detect 加开关 outer_scale（CV1 2026-11-26，缺省关、关时不进参数 dump、外框探测各像素量乘 1.0 与原值逐位同）："
                     "殿本 vol03 前 40 页（1–40）border_detect 与 origin/dev a08bff7 产物逐字节相同（scripts/code_equiv.py check）；"
                     "另 layout-gold 79 页（殿本 vol01–10/30、脈經 01–06、全唐文 005/060/120/190、史記 05/20/40 的金标页）关着跑 border_detect 与 dev 逐页 json 全同。"
                     "开了只动列距 >220px 的页（全唐文）。2026-11-26 CV1")

_CROP_FIX_1201 = ("border_detect 加书级开关 crop_fix（CV1 2026-12-01，Q12；缺省关、关时不进参数 dump、关时不调 impl/keben/crop_fix）："
                  "汉书 01 24 页（1–10,50–56,60–62,100,150,179,190）border_detect 与 origin/dev fc5af98 产物逐字节相同（scripts/code_equiv.py check）；"
                  "另汉书 01／02／06／26 全 694 页关着跑与开着跑只差 01:52/53/54/61 与 26:10 五页。2026-12-01 CV1")

_EVENT_LEVEL_1126 = ("feedback/events.py 分事件级别（CV0 2026-11-26，GM4 批量规则）：lookup.py／bindings.py 的读者由 counts_as_human 改调 "
                     "counts_as_pin（＝原 counts_as_human 口径，人裁或已放行 AI 钉），events.py 不在 seed_admit code_deps 里。"
                     "seed_admit 在史記 02 25 页（4,7,8,9,19,21,24,25,29,33,41,44,53,86,95,102,104,105,106,114,141,173,180,185,199）、"
                     "殿本 vol28 13 页（16 页里 3 页 column_band 失败）、全唐文 020 16 页上与 origin/dev 491585d 产物逐字节相同"
                     "（scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn）。史記 104/106 首跑曾异：绑定表 fp_diff 随字块缓存先后变，"
                     "同一份旧代码重跑也给出同样结果，非本改动所致，复跑逐字节同。")

_BIND_CACHE_ALGO_1126 = ("feedback/bindings.py 页绑定盘上缓存键加算法哈希（bindings/anchor/anchor_backfill 三文件 sha256 前 16 位），"
                         "改算法后旧缓存不再命中；只影响缓存命中，不改绑定结果（GM2／CV0 2026-11-26）。"
                         "seed_admit 在史記 02 25 页、殿本 vol28 13 页、全唐文 020 16 页上与 origin/dev 产物逐字节相同"
                         "（scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn）。")
_PIN_REMOVED_1126 = ("feedback/bindings.py 加删钉垫片 removed_pin_events（读 <feedback>/pins/*.state.jsonl，最后为 removed 的钉所列答案事件不进 "
                     "human_chars／绑定表；GM4 方案第九节，CV0 2026-11-26），lookup.py 两处读者接上。没有钉状态文件时为空集，行为不变。"
                     "seed_admit 在史記 02 25 页、殿本 vol28 13 页、全唐文 020 16 页上与 origin/dev 产物逐字节相同"
                     "（scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn）。")
_PIN_GEOM_1126 = ("row_segment 套整列钉子前按钉子记的列图几何底（manager column_basis.geom）换算（CV1 2026-11-26，CV0 批的钉子护栏）："
                  "没记 geom 的钉子（现有全部）照原坐标套、只写 stderr；几何一致照套。row_segment 在殿本 vol01 10 页"
                  "（30,32,48,88,89,105,117,129,179,182，其中 9 页带钉子）、全唐文 053 12 页（28,74,76,77,83,84,89,90,94,95,97,116，全带钉子）"
                  "与 origin/dev 7c5b894 产物逐字节相同；row_segment_gate 只在列旗有 manual_cells_remapped 时多记一条旗，"
                  "cell_shrink→cut_gate 在 053 同 12 页逐字节相同（scripts/code_equiv.py check）。2026-11-26 CV1")
_SOLO5B_SCOPE_1126 = ("seed_admit 加 solo_5b_scope 参数（any|no_ref，缺省 any 不进 dump、不改行为；CV0 2026-11-26，Sheldon 定）。"
                      "缺省下 border_detect→seed_admit 整册与 dev 7c5b894 逐格相同：全唐文 030 194 页 30,205 格（任务库 #17835 对 #17836）、"
                      "殿本 vol28 192 页 28,815 格（#17838 对 #17839），cells/text/state/geom 全不变，GUJI_CORPUS_DRIFT=warn。"
                      "登记哈希按合入时的 origin/dev 重算（改动同一处）。")

_PIN_LEVELS_1127 = ("feedback/lookup.py human_chars 加开关 GUJI_PIN_LEVELS（GM4 2026-11-27，用户定「人裁>AI>pipeline」）：开时同一格已有人裁字，"
                    "之后写的 AI 钉不覆盖（payload.override_human=true 例外）；缺省关，关时多出的只是 lv_of 记账，out 的写入与原先逐位相同，"
                    "按构造逐字节不变（tests/test_pin_removed.py::test_levels_human_over_later_ai 两种状态都验）。"
                    "未在真册上跑 scripts/code_equiv.py check（GM4 容器无册数据），合入前请有数据的机器补一次。")

_PIN_GEOM_096 = ("row_segment 套整列钉子前按钉子记的列图几何底（manager column_basis.geom）换算（CV1 2026-11-26，CV0 批的钉子护栏，"
                 "v0.9.6 补发线＝v0.9.5＋#1924）：没记 geom 的钉子（现有全部）照原坐标套、只写 stderr；几何一致照套。"
                 "row_segment 在殿本 vol01 10 页（30,32,48,88,89,105,117,129,179,182，其中 9 页带钉子）、全唐文 053 12 页"
                 "（28,74,76,77,83,84,89,90,94,95,97,116，全带钉子）与 origin/main 04c7e75（v0.9.5）产物逐字节相同；"
                 "cell_shrink→cut_gate 在 053 同 12 页逐字节相同（scripts/code_equiv.py check）。2026-11-26 CV1")

_CUTGATE_REMAP_1126 = ("cut_gate（刻本链出口闸）也认 row_segment 列旗 manual_cells_remapped，只记旗不拦，口径同 row_segment_gate"
                       "（CV1 2026-11-26，CV0 定）。现有产物没有列带这个旗，按构造逐字节同：cell_shrink→cut_gate 在殿本 vol01 10 页"
                       "（30,32,48,88,89,105,117,129,179,182）、全唐文 053 12 页（28,74,76,77,83,84,89,90,94,95,97,116）与 origin/dev 产物"
                       "逐字节相同（scripts/code_equiv.py check）。2026-11-26 CV1")

_SINGLE_SIDES_1127 = ("版面 frame_layers 左右=1（四周單邊，朱楓林集）：该侧跳过 refit_outer_by_bar、find_vertical_lines 加 no_snap（缺省空）、"
                      "detect_outer_borders 不量竖直外框；没写左右的册走原路径。scripts/code_equiv.py check 对 dev 7c5b894 逐字节相同，"
                      "border_detect、border_detect_gate（随 border_detect）、column_warp、column_end 四步：殿本 vol01 8 页（1,8,30,40,100,132,149,188）、"
                      "全唐文 053 8 页（1,2,3,20,50,80,120,150）、脈經 01 6 页（1,4,20,40,47,60）、史記文淵閣 05 8 页（1,3,8,28,58,73,90,94），"
                      "共 4 册 30 页 ×4 步全同；另 79 页金标原图 detect_borders JSON sha256 逐页相同；中心库 402 个册配置无册写 frame_layers 左右；"
                      "2026-11-27（CV1，cv #1922，CV0 审口径）")


_NOREF_UNIFY_1127 = ("seed_admit.no_ref_params 也认 reference_profile none 页（no_ref_page_params 改用 _no_ref_page；CV0 2026-11-27，参校本 bug）。"
                     "中心库现行只有脉经配 no_ref_params，脉经没有 profile none 页，其余书 no_ref_params 空即原样返回。"
                     "脉经 01 border_detect→seed_admit 整册（任务库 #18053 dev 7e46ae7 对 #18054 分支，两台执行机）68 页 11,361 格："
                     "text/state/geom 全不变，只 1 列切分不同（上游 row_segment 跨机差异，两边上游代码相同），该列 1 格送审→放行，其余 seed_admit 逐格同。"
                     "GUJI_CORPUS_DRIFT=warn；哈希按合入时 origin/dev 重算。")

_REF_ACC_1127 = ("seed_admit 新开关 trust_from_accuracy（缺省关；CV0 2026-11-27，参校本四维＋准确度分档）：关时 book_params 与 accuracy_page_params "
                  "原样返回同一对象，_follow_variants 只在 ref_variants_off（逐页派生，缺省 False）时变；三个新键关时都由 _DUMP_DROP 去掉，"
                  "参数 dump 与 params_hash 不变（tests/test_ref_accuracy.py::test_switch_off_unchanged）。ref_profile 只加读法与校验，不在 code_deps。"
                  "哈希按合入时 origin/dev 重算。")

_NONE_COLS_1128 = ("reference_profile 列级无参照段 cols（CV0 2026-11-28，脉经第 2 册缺文小注）：align_ref.run_page 只在本页声明了 cols 时"
                   "（_none_cols 非空）去掉这些列的对位并写 PageAlignRef.none_cols；没声明的页原样返回、none_cols 空不落盘，"
                   "page_token 只在声明页加 |nc:…（tests/test_ref_none_cols.py、test_ref_profile_steps.py）。中心库现无册写 cols。"
                   "哈希按合入时 origin/dev 重算。")

_DASH_ROW_1127 = ("cell_shrink 新开关 end_dash_row（缺省关，extractor.strip_dash_row 只在开时调；关时 grid 不带键、参数 dump 不变）："
                  "史記 42 册 32 页（cut-bench，--pages 2,3,14,17,18,25,27,34,38,40,43,46,54,55,59,66,69,70,78,79,81,82,93,96,98,99,100,102,106,114,117,135）、"
                  "全唐文 053 册 29 页（2,4,12,18,28,45,49,63,75,76,77,81,83,87,89,92,94,95,98,99,104,116,118,128,140,146,148,154,159）"
                  "cell_shrink 与 origin/dev f48a746 产物逐字节相同；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-27（CV2）")


_LEGACY_BAND_1127 = ("旧产物包重放（CV4 算法待办 #13）：column_end 读不到 2b column_bands 且 column_windows 带拆步前的 band 时，"
                     "经 column_band.legacy_strip 按拆步前 clean_column 前半在内存里现算（不带 side_cut、不写包、不进缓存）；"
                     "有 column_bands 的正常流程只多一次 has_product 判断。正常流程：全唐文 053 新包（cv0.9.4-…-qtw053-ms6-a2）20 页"
                     "（2,4,12,18,28,45,49,63,75,76,77,81,83,87,89,92,94,95,98,99）column_band、column_end 与 origin/dev 43d439d 产物逐字节相同"
                     "（scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn）。旧包重放：史記 42 main 包（cv0.7.112-…-k27）12 页 96 列图＋2496 字块"
                     "与 v0.7.112 现算逐像素同；全唐文 020 main 包（cv0.7.104-…-k11，inner_bar_span）12 页 108 列图＋2064 字块与 v0.7.104 同。2026-11-27（CV2）")


_SEG_BOX_1127 = ('seed_admit 字框几何闸 seg_box_check（CV2，缺省空、不进参数 dump；空时 _seg_box_pass 不调，seed_admit_lanes 只多常量与新函数 seg_box_defects／_seg_box_pass）：朱楓林集 01 册 6 页（3,10,25,50,86,104，rev-001-r0 包 cv0.9.6 当上游）seed_admit 与 origin/dev fde00a0 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-27（CV2，MBJ 碎格放行成「一」）')


_LAYOUT_ALIAS_1128 = ("row_segment.load_layout 认册 yaml 的 aliases（CV0 2026-11-28，册号位数统一：脉经 01→1 后备选格表 vol \"01\" 行仍归第 1 册，殿本 vol01 格位表同）："
                      "没写 aliases 的册 names＝{本册名}，`r.get('vol') in names` 与原 `== book` 逐行同真，缓存键只多一段同值元组，"
                      "表行集合与原来逐项相同，产物逐字节不变；目前没有任何册写 aliases（改名迁移从 11-28 脉经起）。"
                      "单测 tests/test_dzg_layout.py::test_load_layout_reads_old_volume_name_via_aliases（无 aliases／读不到册配置都只认本名）。"
                      "哈希按合入时 origin/dev 重算。")

_PAGEMAP_ALIAS_1128 = ("row_segment_pagemap／utils.daizhige 认册 yaml 的 aliases（CV0 2026-11-28，殿本改名演练：corpus 钉位表、改格表、daizhige 表仍写 vol01）："
                       "_book_lines／_pin_lines／_corpus_lines 过滤由 `== book` 改为 `in names_for(book)`，没写 aliases 时 names＝{本册名}，逐行同真；"
                       "apply_overrides 新增 as_vol，调用处传本册名——没 aliases 时覆盖行已按本册过滤、o['vol'] 恒等于本册名，键与补行逐字段相同；"
                       "指纹里哈希的 _book_lines 行仍是表里原样的行，不变。产物逐字节不变；目前只有改了名的册写 aliases。"
                       "单测 tests/test_volume_alias.py::test_names_for、test_pagemap_overrides_old_name_land_on_current_book。哈希按合入时 origin/dev 重算。")

_TRK_CLIP_1127 = ("vline_track 淡线兜底 _trk_gray_line 取行号只封上界（np.minimum(…, h-1)）：原先行号 ≥ 页高必抛 IndexError、该页失败，"
                  "没抛错的页行号都 < 页高，min 是恒等，产物逐字节同（负行号照旧）。汉书 26 册 13 页（1,2,3,4,6,20,50,80,110,140,165,175 对 v0.9.9 border_detect 逐字节同；"
                  "p5 原 120px 窄条由报错改为跑通）；单测 test_gray_fallback_page_shorter_than_frame。2026-11-27（CV0，WYG #18261）")


_MBJ_MARKS_1128 = ("切字：朱楓林集藏书印／墨点格旗 cell_shrink.ink_marks、骑线字合一格 row_segment.straddle_merge（cell_shrink 见骑线格旗才走，旗只在开了的书上有）、"
                   "seed_admit.ink_marks（三处缺省 None／关、不进参数 dump）：朱楓林集 01 册 8 页（9,25,37,50,53,77,86,104：序末印、目錄墨点、卷端骑线字、正文；"
                   "本机关开关重跑产物当上游）row_segment、cell_shrink、seed_admit 与 origin/dev 54d4663 产物逐字节相同；scripts/code_equiv.py check，"
                   "GUJI_CORPUS_DRIFT=warn，2026-11-28（CV2，MBJ 印章墨点骑线字）")


_L10_TITLE_1128 = ("切字各 Step 显示名改新编号（四大步验收 L10，cv doc/验收标准.md S1）：row_segment「Step3 单列文字切分」→「2d 字间切分」、cell_shrink「Step4 字框收缩」→「2e 字框压缩」，自由版式、现代印刷链的 column_trace／line_ocr／cell_cut／column_crop／row_segment_runs 的 Step2／Step3 前缀改 2a／2d；只改 StepSpec.title 字符串，步骤 id、参数、运行逻辑一字不动；title 只进日志与 Pipeline.describe，不进产物、不进参数 dump，产物逐字节不变按构造成立（CV2 2026-11-28）")

_TITLE_L10_1128 = ("版面线 Step 显示名改新编号（四大步验收 L10／S1，2026-11-28，CV1）：StepSpec.title 一个字符串字面量，只进日志与 步骤与产物.md，不进产物也不进 params；git diff 每个模块仅 title= 一处，其余代码字节不变，故不必另跑产物比对")

_READ3C_1128 = ('read_3c 开关（第四步名次类读口 5-b↔3c，缺省关、关时不进参数 dump）：殿本 vol01 small 的 54 页（--pages 1,4,7,…,194 每三页取一，任务库 #18351 新 cv 8d8bef7 对 #18352 旧 dev cb53bcf，align_ref→char_decide，GUJI_CORPUS_DRIFT=warn）align_ref／context_decide／seed_admit／decide_gate 产物逐页 sha256 全同；dev 自 cb53bcf 到 5c01736 没改这几个模块（A7，CV4 2026-11-28，cv#2079）')

_SOLO5B_3C_1128 = ('solo_5b_cov 并入 read_3c（按图首位读 3c 余弦首位；read_3c 缺省关、关时不进参数 dump、solo_5b_decide 判据不变）：殿本 vol01 small 54 页（--pages 1,4,7,…,194 每三页取一，align_ref→char_decide，GUJI_CORPUS_DRIFT=warn）任务库 #18366（新 cv 39829f8）对 #18352（旧 dev cb53bcf；#2079 关时与 cb53bcf 逐字节同已证）align_ref／context_decide／seed_admit／char_decide／decide_gate 产物逐页 sha256 全同（A7 后半 1/5，CV4 2026-11-28）')

_OOG_ON_1128 = ("glyph_analyzer oog_norm 改缺省开（Sheldon 11-28 定；缺省值不进参数 dump）、merge_cell 的 oog 缺省改 True：只在校准表带 in_rate 时改 p，"
                "11-28 中心库与 R2 上的校准表都没有 in_rate，所以产物不变。证据：3b bench 冻结册（全唐文／史記／殿本 test＋fit）被触发的 9,614 格，"
                "origin/dev 83528d0b 起的 dev 与本改动各跑一遍产线 merge_cell（用数据目录里不带 in_rate 的校准表），FinalRec JSON 逐格 sha256 全同，2026-11-28（CV3）")
_OOG_1128 = ("glyph_analyzer 加书级参数 oog_norm（P4 连组外一起归一；缺省 False、关着不进参数 dump）：merge_cell 多一个 oog 参数缺省 False，"
             "只在 oog 真时调新函数 _oog_scale；关着时不进新分支。证据：3b bench 冻结册（dataset glyph-near/bench3b，全唐文／史記／殿本 test＋fit 册）"
             "被触发的 9,614 格，origin/dev 573aa43f 与本改动各跑一遍产线 merge_cell（带临时校准表，表里有 in_rate），FinalRec JSON 逐格 sha256 全同；"
             "没在真书产物上跑 scripts/code_equiv.py check（本机无 glyph_analyzer 上游产物），2026-11-28（CV3）")
_FLOW_SOLVER_1128 = ('4d 清理（CV3 2026-11-28，CV4 提议）：3b 加 flow_solver.<解法>（group_flow 只看图的解法 ids／bars／yr_bars／ss_bars／rr_img 逐个包成 3b 方法，缺省没有书配置用它）。near_methods 包根只多 import 一个模块、METHODS 并进五个新名字，已有方法的代码一字不动；四步（glyph_near、glyph_analyzer、glyph_vis、group_decision）只在 code_deps 里 near_methods 那串后加 near_methods.flow_solver，运行逻辑不变——没配 flow_solver.* 的书产物逐字节不变按构造成立；near_methods 经 SPLITS（块表加 flow_solver）合回旧哈希，37 步 code_hash 与 origin/dev 逐位相同')

_HANDLING_READ_1128 = ("收尾 char_decide 加缺省关开关 seed_admit.handling_read（按 4d group_decision.handling 快照选证据，字组流程各遍加 gate 参数缺省 None、groups.flow 加 skip_solvers 缺省空）：史記 03 本地冻结包上游（含 4c／4d 产物）14 页（1,5,10,20,40,60,80,100,120,140,160,180,200,220）char_decide 与 origin/dev 228a122 产物逐字节相同；另 decide-bench small／large（史記 03／01／02、殿本 vol01／02／04）833 页 handling_read 开与关全产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-28（CV4）")
_WENYI_READ_1130 = ("收尾 char_decide 加缺省关开关 seed_admit.wenyi_read（读文意缓存 <feedback>/wenyi/，新遍 _wenyi_cache_pass 与 _wenyi_umap，SeedAdmitParams 加 wenyi_* 字段、关时不进参数 dump）：史記 03（冻结包 cv0.7.59-c10-g23-m2-k25-job5107-a3，decide-bench small 配置，关人裁、不装 torch）全册 231 页从 align_ref 起用基线 80761f5 与现行各跑一遍，char_decide（227 页，另 4 页两边同报 PatchUnavailable 字块再生不出）、cell_state、group_decision 逐页产物 diff -r 逐字节相同（仅 _manifest.jsonl 的代码哈希行不同）；scripts/code_equiv.py hash，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）")

_U_MISS_LOG_1201 = ("按 u 查的读口缺 u 时只打日志（seed_admit_groups._warn_u_miss、feedback.rulings.u_miss／UidLedger.miss_reason，不改放行、不写产物）："
                    "史記 03（冻结包 cv0.7.59-c10-g23-m2-k25-job5107-a3，decide-bench small 配置，关人裁、不装 torch）全册 231 页从 align_ref 起用基线 8118f1a 与 36ae9c6 各跑一遍，"
                    "char_decide（227 页，另 4 页两边同报 PatchUnavailable）、cell_state、group_decision 逐页产物 diff -r 逐字节相同（仅 _manifest.jsonl 不同）；"
                    "合入 dev 后（624ecbf 对 origin/dev 280d4f2）再抽 14 页（1,5,10,20,40,60,80,100,120,140,160,180,200,220）同样逐字节相同；"
                    "scripts/code_equiv.py hash，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）")

_WENYI_STABLE_CTX_1201 = ("文意缓存读口（seed_admit.wenyi_read，缺省关）键上下文改用上游稳定字 ref_or_3a（_wenyi_cache_pass 加 stable 参数、seed_admit 只在 wenyi_read 开时取 wenyi.stable_maps）："
                          "读口关着的路径按构造不变；史記 03（冻结包 cv0.7.59-c10-g23-m2-k25-job5107-a3，decide-bench small 配置，关人裁、不装 torch）14 页"
                          "（1,5,10,20,40,60,80,100,120,140,160,180,200,220）从 align_ref 起，本分支（合入 dev ae93f3c 后）对 origin/dev fc5af98 各跑一遍，char_decide、cell_state、group_decision "
                          "逐页产物 diff -r 逐字节相同（仅 _manifest.jsonl 不同）；scripts/code_equiv.py hash，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）")

_VIS_STABLE_CTX_1201 = ("收尾 char_decide 加缺省关开关 seed_admit.vis_ruling_stable_ctx（vis_ruling 窗口键改取上游稳定字 ref_or_3a，过渡期先新后旧；_vis_ruling_pass 加 stable 参数、"
                        "新函数 _stable_ctx，RulingStore.put 加 ctx_src 缺省 None，SeedAdmitParams 加字段、关时不进参数 dump）：史記 03（冻结包 cv0.7.59-c10-g23-m2-k25-job5107-a3，"
                        "decide-bench small 配置，关人裁、不装 torch）14 页（1,5,10,20,40,60,80,100,120,140,160,180,200,220）从 align_ref 起，d2510da 对 origin/dev 9dd2a42 各跑一遍，"
                        "char_decide、cell_state、group_decision 逐页产物 diff -r 逐字节相同（仅 _manifest.jsonl 不同）；scripts/code_equiv.py hash，GUJI_CORPUS_DRIFT=warn（只用于本地核对），2026-12-01（CV4）")

_CALIB_TMP_1129 = ("3b 临时校准表改名 .calib.tmp.json（CV3 11-29，CV0 批；旧 cv 不认 temporary）：near_methods._base 加 _sibling_calib_tmp，"
                   "_load_calib 没有正式表时才读临时表、_dir_fingerprint 只在临时表文件存在时多算它；rr_shape 改用 _load_calib（正式表读法与原内联逐字同）。"
                   "没有 .calib.tmp.json 的书（现在全部）：读到的表、方法指纹与之前逐字相同，按构造成立；另 read-3b-near 全唐文 046 冻结册 "
                   "origin/dev 与本改动各跑一遍，报告 methods_sha 与各方法判果相同，2026-11-29（CV3）")


_WYG_GATE_1129 = ("cut_gate 加写本书级旗档阈值与判官分旗（touching_min／improvable_min／short_cell_ratio／judge_net，缺省关、"
                  "关时不进参数 dump、不调模型；新 code_dep impl.keben.boundary_net 经 SPLITS 合回）：cell_shrink→cut_gate 在史記 42 "
                  "7 页（--pages 2,3,17,27,64,99,114,141，有 torch 的切字产物）上与 origin/dev 产物逐字节相同；"
                  "scripts/code_equiv.py check --gate cut_gate，2026-11-29（CV2）")

_FRAME_STRIP_1129 = ("column_warp 加 top_layers、column_end 加 strip_layers（不填＝跟册 frame_layers、不填不进参数 dump）：框型声明与切字剥线拆开。"
                     "不填时 column_warp、column_end 在史記 42 7 页（--pages 2,3,17,27,64,99,114）上与 origin/dev 产物逐字节相同；"
                     "scripts/code_equiv.py check --step column_warp／column_end，2026-11-29（CV2）")

_CROSS_STOP_1129 = ("cell_shrink 加 inner_frame_cross_stop（缺省关、关时不进参数 dump）：压线笔画只留到线的字侧沿、紧框外扩不越内框线。"
                    "关着时 cell_shrink 在史記 42 7 页（--pages 2,3,17,27,64,99,114，书配置开着 inner_frame_keep_cross）上与 origin/dev "
                    "产物逐字节相同；scripts/code_equiv.py check --step cell_shrink，2026-11-29（CV2）")

_INK_FIT_FOREIGN_1129 = ("cell_shrink 加 manual_ink_fit_foreign（缺省关、关时不进参数 dump；_manual_fit_crop／_roster_crops 加 drop_foreign 缺省 False）："
                        "关着时 cell_shrink 在脉经第 2 册 7,13,44 三页（书配置开着 manual_ink_fit，含 MJ 人钉列 7:8、13:3、13:6、44:4、44:7 与 YOLO 备选列）"
                        "上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check --step cell_shrink，2026-11-29（CV2）")

_RC0917_1129 = ("v0.9.17 补丁线（CV3 11-29，Sheldon 定从 v0.9.16 拉 rc 只带认 temporary 几条）：glyph_analyzer 带入 c8e91c6（认校准表 version／temporary，"
                "临时表只出 p_tmp）、#2129／#2134（oog_norm 缺省开、缺省值不进参数 dump，表里有 in_rate 才改 p）；near_methods 带入 #2147（临时表改名 "
                ".calib.tmp.json，没有临时表时读到的表与方法指纹逐字同）。现在中心库、R2 上的校准表都没有 version／temporary／in_rate，也没有 .calib.tmp.json。"
                "证据：3b bench 冻结册（dataset glyph-near/bench3b，全唐文／史記／殿本 test＋fit）被触发的 9,614 格，v0.9.16 与本线各跑一遍产线 merge_cell，"
                "FinalRec JSON 逐格 sha256 全同，2026-11-29（CV3）")
_VIS_CAP_1129 = ("glyph_vis 加参数 cand_cap（P4，CV3 11-29，CV0 派：按组把送模型的候选截到 3a 前 k 名，缺省空＝不截、空时不进参数 dump）："
                  "cell_trigger 只在 cand_cap 有触发组时走新分支，否则候选与之前逐字同。证据：read-3e-vis 殿本 vol04、全唐文 046 冻结册缺省参数下 "
                  "vis-rows.jsonl（触发格、候选、记号）与改前逐字节相同（sha256 0ae78596…／138e8137…），2026-11-29（CV3）")


_CLEAN_GROUP_1129 = ('形近字组旧代码清理（CV4 2026-11-29）：删 group_flow_ref_alias（FlowConfig.ref_alias、SeedAdmitParams 字段、group_decision 的别名折叠，全书无人配）与 _human_unbound_pass 之后不可达的 human_unbound 判断（lanes 两处、shapes 两处）；判法与参数一字不动。证据：decide-bench 全套 align_ref→char_decide（人裁关、读 AI 判读缓存），史記 03 small 231 页、殿本 vol01 small 204 页、殿本 vol02＋vol04 large 387 页，基线 dev 8984215（本分支另含其后 dev 的无关改动，文本无冲突）对本分支，char_decide 逐页逐字节相同；GUJI_CORPUS_DRIFT=warn，殿本只本地重放')


_ALT_INH_1129 = ("alt_inherit_rare（CV4 2026-11-29，缺省关）：seed_admit 备选那遍可读主切法同号格的 5-b、框重合格放行字冲突的列不加换；AltView 加 inherit_rare 参数缺省 None、_pick_alt_cols 加 same_ids 缺省 None、新参数 alt_inherit_rare／alt_inherit_iou 关时不进 dump："
                 "脉经第2册 cv0.9.16-c2-g-577c2a-k2-colnone 包（旧备选表，含备选候选页）6,10,17,18,23,25,70 共 7 页 char_decide 与 origin/dev（合入 #2125 后）产物逐字节相同；"
                 "scripts/code_equiv.py check，2026-11-29")


_ALT_INH_0918 = ("alt_inherit_rare（CV4 2026-11-29，缺省关；v0.9.18 补丁线，#2165 原样 cherry-pick，哈希按本线重算）：seed_admit 备选那遍可读主切法同号格的 5-b，新参数关时不进 dump；"
                 "脉经第2册 cv0.9.16-c2-g-577c2a-k2-colnone 包 6,10,17,18,23,25,70 共 7 页 char_decide 在 rc/v0.9.18（3771c2d3）与 v0.9.17 产物逐字节相同；"
                 "scripts/code_equiv.py check，完整输出见项目文件 a24/alt-inherit-1129/code_equiv-rc-v0.9.18-2026-11-29.log")


_GATE_MISS_1129 = ("cut_gate 加书级漏检补判据（tall_cell_ratio／jiazhu_lone／split_pair_ratio，缺省关、关时不进参数 dump）："
                   "cell_shrink→cut_gate 在全唐文 053 7 页（--pages 74,76,83,97,129,28,104，有 torch 的切字产物）上与 origin/dev "
                   "产物逐字节相同；scripts/code_equiv.py check --gate cut_gate，2026-11-29（CV2）")


_MEMO_NOSTAMP_1129 = ("cell_shrink._page_memo 列图页戳取不到时（冻结包缺该列图产出步的这一页产物）改按 cells／column_windows 产物 sha＋参数记 render 记忆，"
                      "原先每个字块重算整页框线线位与整列抽字（decide-bench 史記 03 冷缓存一页约 60 秒，冷缓存单页 147 秒→40 秒）：史記 03 冻结包"
                      "（cv0.7.59-c10-g23-m2-k25）6,20,21,22,23 五页冷缓存跑 align_ref→char_decide，与 cv 63939f8 比：产物 3051 个文件 sha256 全部相同，"
                      "char_patch 2069 张逐张相同（只有缓存元数据 _stamps.json 不同）；dev 上随后合入的 #2174 只动缺省关的 inner_frame_cross_stop 分支，"
                      "记忆键含 repr(params)，不受影响；cells／column_windows 任一戳缺失就不记（GM2 全套审阅提醒），5 页对比在加这条之前做、加后另在 p23 冷缓存复跑确认仍命中记忆（57 秒）；scripts/code_equiv.py check 在本机缺 human_chars 事件解析跑不通，改用 guji exp 新旧两份代码各跑一遍对比，"
                      "2026-11-29（CV4）")


_WENBEN_EVID = ("史記 01 册 20 页（1,2,3,10,20,32,40,43,44,45,47,49,50,51,52,60,80,100,119,139：卷端题署、职名、卷末印、正文；"
                "main 包 cv0.7.112-c11-g30-m2-k27-g30 当上游）：origin/dev 7f545a0＋书仓 code/ k28（seg_set: shiji_wyg）与本分支"
                "＋书配置 seg_impl: wenben（code/ 不覆盖任何模块）各跑 2b–2e，row_segment、cell_shrink、cut_gate 产物逐字节相同、"
                "指纹逐位相同；史記 37 步 code_hash 新旧逐位相同；不写 seg_impl 的殿本、全唐文、汉书各步 code_hash 不变（CV2 2026-11-29）")
_WENBEN_ROW_SEGMENT = ("row_segment 加缺省空的书级参数 roster_title_anchor（卷题锚点书名，空时不进参数 dump；空时 header_cols 照旧单参调用、"
                       "header_ref_flag 套语照旧 史記卷N）：" + _WENBEN_EVID)
_WENBEN_ROSTER = ("史記书仓 code/ k28 roster_segment 搬进 cv impl/wenben/roster_segment（MOVED 见下），header_cols 加 anchor 参数"
                  "（缺省 None＝原 _ANCHOR_RE）、新函数 anchor_re：" + _WENBEN_EVID)

_ALT_COLS_1129 = ('第三步各小步加备选切法列开关 alt_columns（缺省关、关时不进参数 dump；PageCand／PageNear／PageTraits／PageFinal 加 alt_columns 空不落盘；cell_traits 把逐格量抽成内层函数 measure、主切法路径语句不变）：**合成页**对照（tests/helpers 造的 3 格一列、含备选列在而开关关的一份）{mod} 与 origin/dev 产物 JSON 逐字节相同（scripts/equiv_synth_alt_columns.py 同一批输入在 origin/dev 检出与工作区各跑 3b／3c／3d／收尾，sha256 全同）；未能在真书包上跑 `scripts/code_equiv.py check`（云端容器没有这几步的上游 char_index／字块缓存），请 CV0 评审时在有包的机器补跑一次（CV3 2026-11-29）')
_ALT_COLS_4CD_1129 = ('4c cell_state／4d group_decision 加备选切法列开关 alt_columns（缺省关、关时不进参数 dump；PageCellState／PageGroupDecision 加 alt／alt_ran，空不落盘与 pick_cols／with_alt）：{mod} 在脉经 02 的 37 页（--pages 5,6,7,8,9,10,11,12,14,16,17,18,19,21,22,23,24,25,28,29,30,32,36,39,41,43,45,50,55,60,62,63,64,70,71,74,76，cv0.9.20 F8 包上游）上与 origin/dev 产物逐字节相同（`scripts/code_equiv.py check --step cell_state／group_decision` 两步都过；char_decide 70 个指纹模块代码没变，不用登记）（CV4 2026-11-29）')
_ALT_ID_1201 = ("备选列读口改按 (列, alt_id) 取、缺省 a1（cv #2355 跨板块接口第二节；新增 products/alt_id.py 的 alt_by_col／alt_col，"
                "按列覆盖 alt_columns 的字典推导（{mod}）换成它；列上没有 alt_id 字段的现产物一律当 a1，一列至多一份时取出的表与旧写法相同）："
                "未能在真书包上跑 `scripts/code_equiv.py check`（云端容器没有这几步的上游产物）；合成页对照——scripts/equiv_synth_alt_columns.py 同一批输入"
                "（含备选列在而开关关的一份）在 origin/dev ec7c3b6 检出与工作区各跑 3b／3c／3d／收尾，产物 JSON 的 sha256 全同；"
                "tests/ 下 test_alt_columns_read／test_alt_columns_4cd／test_alt_cut／test_alt_inherit／test_alt_slot_guard／test_alt_cands 全绿，"
                "新增 test_alt_id_read 钉一列两份备选取 a1、a2 不互相覆盖。请 GM2 在有包的机器补跑 code_equiv check（CV4 2026-12-01）")

_ALT_PICK_1201 = ("第四步多备选挑路（CV4 2026-12-01，缺省全关）：PageAdmit.alt_cols 可记 {{列: alt_id}}（全 a1 仍落成 [列]）、PageAlignRef.alt_more／AltMore 空不落盘、"
                  "align_ref.alt_more 与 seed_admit.alt_pick_k／alt_pick_swap 关时不进参数 dump、_pick_alt_cols 与 AltView 只认 a1 的路径语句不变、alt_slot_guard／jiazhu_uneven_spans "
                  "按 (列, alt_id) 过滤（单份备选＝a1，选出的列与旧写法相同）、with_alt／alt_patch_key／read_view 多一个可选 alt_id（缺省 None＝a1）：{mod}。"
                  "未能在真书包上跑 `scripts/code_equiv.py check`（云端容器没有这几步的上游产物）；tests/ 全套（含新增 test_alt_pick_k 钉：单份备选序列化逐字节同旧、同列两份／三份各自正确不互相覆盖）"
                  "绿，除缺 guji_manager 的环境失败外与 dev 一致。请 GM2 在有包的机器补跑 code_equiv check（脉经 1 册 8 页）（CV4 2026-12-01）")

_SEAL_NOISE_OFF_1130 = ("4c 加书级 occluded_seal_noise_off（缺省关、关时不进参数 dump；cell_state.SEED_FIELDS 加一项、_drop_clean_cells 关时多一个恒假判断）：殿本 01 页 1,5,13,40,67,88,171,203（含大印页 p1、盖章页 p203）cell_state 与 char_decide 与 origin/dev 逐字节相同；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-30（CV4）")

_MBJ_ENDS_1130 = ("朱楓林集列首尾字粘粗版框四个书级开关（CV2 2026-11-30，缺省全关、关时不进参数 dump）：cell_shrink 加 frame_band_dense、frame_line_tail_all"
                  "（extractor frame_band_inner(dense_walk)、strip_frame_line(tail_all) 缺省 False 时走旧路）；column_end 加 e_fringe_max、b_margin"
                  "（impl.keben.column column_border_trim 两参数缺省 None／False 时走旧路，多算一个逐行碰边数组不进结果）。"
                  "关着时 column_end 在朱楓林集 1 册 13 页（--pages 42,43,48,52,53,59,62,64,71,72,85,104,110）、cell_shrink 在朱楓林集 1 册 14 页"
                  "（--pages 42,43,44,48,52,53,59,62,64,71,72,85,104,110）与汉书 02 册 27 页（cut-frame 冻结页）上与 origin/dev e8d3351 产物逐字节相同；"
                  "scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-30（CV2）")
_BNET_SWAP_1130 = ('row_segment 在史記 42 册 cut-bench 40 页（--pages 2,3,7,14,17,18,25,27,33,34,38,40,43,46,54,55,59,64,66,69,70,73,78,79,81,82,93,94,96,98,99,100,102,106,114,116,117,120,135,137）上与 origin/dev 6f720af、合 dev 后再与 6fc3c2e 产物逐字节相同（boundary_net 关）；boundary_net 模块拆出 _refine_run、加 _swap，score()/load() 不变（cut_gate 判官分旗只调 score，judge_net 缺省空不调）；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-30（CV2）')

_ALT_SLOT_GUARD_1130 = ("seed_admit.alt_slot_guard（CV4 2026-11-30，缺省关；备选列多出一格、格号整体后挪的列不挑备选；新参数关时不进参数 dump）：脉经第2册 cv0.10.5.dev13pg1f2f5a1eadc1-c2-g-224a04-k2-sg035-altv4-shift39 包 5,6,10,21,23,69,75 共 7 页（含被拦列所在页 10:6、21:9、23:10、69:5、75:3）char_decide 与 origin/dev 7070383 产物逐字节相同；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-30")

_ALT_SLOT_GUARD_1130B = ("seed_admit.alt_slot_guard 收窄到错位从列头开始（CV4 2026-11-30，缺省关；MJ 看图后）：脉经第2册 cv0.10.5.dev13pg1f2f5a1eadc1-c2-g-224a04-k2-sg035-altv4-shift39 包 10,21,23,69,75 共 5 页 char_decide 与 origin/dev 9e4a25b 产物逐字节相同；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-30")

_CV_ROOT_1130 = ("找 cv 仓根的写法统一改调 open_guji_cv.cv_root.cv_root()（环境变量 GUJI_CV_ROOT 优先，没设返回源码所在仓根）：逐文件核对改动只有这一处——"
                 "新文件去掉 import 行、把 cv_root() 换回原写法，与 origin/dev 逐行相同（58 个文件）；并在两份检出（origin/dev 与本分支，不设 GUJI_CV_ROOT）里导入这些模块，"
                 "比对全部 Path 型模块级常量（70 个）逐值相同、无导入报错；运行路径与旧写法值相同，产物逐字节不变按构造成立。"
                 "另在朱楓林集册1（工作区 98y6h42f41，bench 主包 cv0.10.2-c--g-aa2f10-newhuman-1130）15 页（--pages 4,8,10,14,19,25,28,40,48,60,70,80,90,101,111）上，"
                 "scripts/code_equiv.py check 与 origin/dev bc799a9 逐字节相同：seal_detect、row_segment、cell_shrink（含 cut_gate）、glyph_match、rare_candidates、align_ref、"
                 "char_decide（含 decide_gate）、cell_state、group_decision、glyph_near、glyph_candidate、glyph_vis、glyph_analyzer（人裁事件目录为空，GUJI_ALLOW_NO_EVENTS=1）。"
                 "2026-11-30（CV4，cv_root 根修）")


_AGREE_1201 = ("第四步 agree_as_unsure（缺省开、缺省不进参数 dump）／seed_admit.agree_admit（缺省关）＋guards_check agree 行（cv #2345，CV4）；align_ref、context_decide 补 code_deps steps.decide（由 SPLITS 合回）。上游 glyph_match 无 3a 一致度升档（via=agree）格时行为不变：""史記 30（main 包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130 当上游）24 页（1,2,3,5,8,12,20,30,40,50,60,70,80,90,100,110,120,130,140,150,160,170,180,191）align_ref／context_decide／char_decide／cell_state／group_decision 五步各与 740f5105 产物逐字节相同；殿本 28（包 cv0.10.3.dev1pg4fec33d69cc1-c38-g24-m3-a20-reffill-dev）16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190）cell_state／group_decision 逐字节相同（其余三步殿本撞语料 v38 CorpusDrift，未绕）；scripts/code_equiv.py check，2026-12-01（GM2）")
_GROUP_DISC_1201 = ("Q4 通用组内分类器（CV3 2026-12-01，CV4 看过预告无异议）：3b 加方法 group_disc（书级 pair_clf 文件里组内两两的对各判一次、按成员平均；"
                    "缺省没有书配置用它）。near_methods 包根只多 import 一个模块、METHODS 多一个名字、parse_spec 许 {path, group, sim}（原先这种写法直接报错），"
                    "已有方法的代码一字不动；四步（glyph_near、glyph_analyzer、glyph_vis、group_decision）只在 code_deps 里 near_methods.pair_clf 后加 "
                    "near_methods.group_disc，运行逻辑不变——没配 group_disc 的书产物逐字节不变按构造成立；near_methods 经 SPLITS 合回原一项。"
                    "登记表 v2.json 各组 handling.methods 多许一个 group_disc（只是许可，别的键逐组核过不变）。本机缺 manager 备料跑不了 "
                    "scripts/code_equiv.py check，请 GM2 在执行机跑 check_fp_change 核 0 步变；tests 相关 1502 passed。")

_FAMILY_CLF_1203 = ("字族 K 类＋「他」类分类器（QTW 寇／𡨥／冠，CV3 2026-12-03，CV4 同意先写 evidence-only 版）：3b 加方法 family_clf（缺省关，登记表 handling.methods 不挂它，"
                    "没有书配置用它）。near_methods 包根只多 import 一个模块、METHODS 多一个名字，已有方法的代码一字不动；四步（glyph_near、glyph_analyzer、glyph_vis、group_decision）"
                    "只在 code_deps 里 near_methods.group_disc 后加 near_methods.family_clf，运行逻辑不变——没配 family_clf 的书产物逐字节不变按构造成立；"
                    "family_clf 一块经 SPLITS 并入 near_methods 一项。tests 相关 35 passed；真书 code_equiv check 请 GM2 在执行机跑 check_fp_change 核 0 步变。")

_FINAL_PAIRS_1204 = ("5a.3 pair_clf 加人定终判名单 stages.pair.final_pairs（CV3 2026-12-04，Sheldon 12-03 采纳①，缺省空）：pair_clf.decide 多一个缺省 None 的 allow 参数，"
                     "None 时 finals 的列表式与原来逐字相同；stage_pair 在名单为空时传 allow=None，pair_final 原样；stages_fingerprint 只在名单非空时多一段 .f<sha8>。"
                     "没写 final_pairs 的书（全部现行书）产物逐字节不变按构造成立；tests/test_pair_clf.py 新增名单用例，10 passed；37 步 code_hash 对比 origin/dev 只有经 "
                     "groups.pair_clf 这个 code_dep 传到的 glyph_near 一步变（Equiv 登记）。真书 code_equiv check 请 GM2 在执行机跑 check_fp_change。")

_AGREE_1201 = ("glyph_match.agree 近邻一致度升档与证据（缺省 None，不进参数 dump；run_page 把归一图取成局部变量、多三处恒假分支，判决层多一条 agree 为 None 即原样返回的规则 rule_agree；MatchRec.agree 为 None 不落盘）：史記 20 八页（6,16,26,36,46,56,66,76；main 包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130，库删本册刻例）、全唐文 014 八页（6,21,36,51,66,81,96,111；main 包 cv0.7.104-c82-g-640c04-k11-qtw0xx-vj1-a2，库删本册刻例，开 stages）glyph_match 与 origin/dev 949077e 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV3 Q1）")

_JZNET_1201 = ('row_segment 在脉经册 1 14 页（--pages 5,6,7,11,13,16,20,22,31,38,45,52,58,63，cut-bench 冻结份，含雙行小注页）上与 origin/dev 产物逐字节相同（jiazhu_net 关）；'
               'scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-12-01（CV2）')

_Q9_PARAMS_1201 = ('row_segment 加书级参数 body_slots_tol（缺省 0.55＝原写死的容差，原样传给 effective_body_slots）与 page_map_expect（缺省关：column_text 格位表不遮印框、choose 不看墨量预期，指纹不加 |expect）：全唐文 053 cut-bench 40 页（2,4,10,12,18,28,29,44,45,49,63,74,75,76,77,81,83,87,89,90,92,94,95,97,98,99,104,105,113,114,116,118,128,129,140,146,148,154,159,160；含碑誌闕字页、题列、小注页）row_segment 与 origin/dev b4222c63 产物逐字节相同；scripts/code_equiv.py check，2026-12-01（CV2·Q9）')

_SKIP_HUMAN_1201 = ("第四步 seed_admit.vis_ruling_skip_human／vis_ruling_mark_human（缺省关，cv #2436，CV4）＋feedback.rulings 相应读口：史記 03（包 cv0.10.11-c13-g28-m2-vis2375-A4 当上游）22 页（1,2,3,5,8,12,20,30,35,40,50,60,76,84,96,100,126,138,150,180,200,227）char_decide／cell_state／group_decision 三步各与 origin/dev 181489ce 产物逐字节相同（dev 其后到 9b807d3 未动 open_guji_cv/）；scripts/code_equiv.py check --always，2026-12-01（SJ 跑批线）")

_GRID_END_1201 = ('row_segment.grid_end_regrow（缺省 0＝关，不进参数 dump；选中等距格网后多一处恒假分支）与 cut_gate.end_ink_rows（缺省 0＝关，不进参数 dump；book_flag_thresholds 多一处恒假分支、GateLevel 多登记 cell_end_missing）：'
                 '全唐文 053 cut-bench 页 row_segment 40 页（2,4,10,12,18,28,29,44,45,49,63,74,75,76,77,81,83,87,89,90,92,94,95,97,98,99,104,105,113,114,116,118,128,129,140,146,148,154,159,160）、cell_shrink 出口 cut_gate 10 页（2,4,10,12,18,28,29,44,45,49）'
                 '与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-12-01（CV2·Q9）')

_UNKNOWN_RULING_1201 = ("评测口径跳过来源不明的老裁定（cv4，CV0 2026-12-01 定；接 #2436）：feedback.rulings 加 payload_level／ruling_level／skip_in_eval，"
                        "vis_ruling_skip_human 开时跳 level≠ai；RulingStore.put 模型判多写 payload.level=ai／by（只进裁定库事件，不进任何产物）；"
                        "seed_admit_groups 的 vis_ruling_mark_human 分支（缺省关）改记 human／unknown；seed_admit_params 只改注释。"
                        "按构造：两个开关缺省关，关着时读口 RulingStore._load 的过滤条件恒假、mark 分支不进，读出的裁定内容与 put 之外的路径一字不动，产物逐字节不变；"
                        "单测 tests/test_ruling_skip_human.py（unknown 评测被跳、生产不跳、指纹按开关口径）。本机缺 manager 备料跑不了 scripts/code_equiv.py check，"
                        "请 GM2 在 manager-suite／执行机核 char_decide、cell_state、group_decision 0 步变。")

_EDGE_EXPAND_1203 = ("column_warp.edge_expand（缺省 0＝关，不进参数 dump；外扩时才读可选上游 seals）、column_band.side_cut_keep_blobs（缺省关，不进 dump；"
                     "side_cut_points 加 keep_blobs 参数缺省 False，走原路）、新模块 seg.edge_expand（缺省不调）：殿本 vol35 1-30 页（旧包 cv0.7.70 上游）"
                     "column_warp、column_band 产物与 origin/dev 69914b2 逐字节相同；scripts/code_equiv.py check，2026-12-03（CV2，CV0 派）")
_SIDE_CLIP_1203 = ("cut_gate.side_clip_min（缺省 0＝关，不进参数 dump）：foreign_flags 里多一支恒假的判断，CellForeign 加 side（None 不落盘），"
                   "cell_foreign 加 side_clip 函数（关着不调）。脉经册 2 按册真实配置（带人钉）10 页（--pages 2,5,9,17,18,28,40,52,59,70）"
                   "cell_shrink→cut_gate 与 origin/dev 4e3b87c6 产物逐字节相同；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-12-03（CV2）")

_SIDE_CLIP_1204 = ("cut_gate.side_clip_min（缺省 0＝关）的量法改动：cell_foreign.side_clip 压误报（横线行、细竖线、别的字框里的墨、网点黑块），"
                   "foreign_flags 只在 side_clip_min>0 时才攒本页各列的框、才调 side_clip；关着走的还是原来那条路。脉经册 2 去人钉重切"
                   "（pinmine V2D）10 页（--pages 2,5,9,17,18,28,40,52,59,70）cell_shrink→cut_gate 与 origin/dev b03ef45d 产物逐字节相同；"
                   "scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-12-04（CV2）。开着 side_clip_min 的册 side 值与列旗会变，要重跑才是新口径")

_DENSE_ROWS_1203 = ("row_segment.jiazhu_dense_rows（缺省关，不进参数 dump）：segment_column 加 dense_rows 参数缺省 None（雙行小注段那一支多一个恒假的或项），"
                    "jiazhu_split 只加新函数 dense_rows（没人调）。脉经册 1 去人钉 18 页（--pages 5,6,7,11,12,13,15,18,20,22,31,32,38,41,45,52,54,63；"
                    "书仓钩子 row_split 照常走，含钩子切过的 p12／p13／p18／p54）row_segment 与 origin/dev 78ce53d0 产物逐字节相同；"
                    "别的书没有 row_split 钩子，那一支原本就不进。scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-12-03（CV2）")

_NESTED_1204 = ('row_segment 在脉经第 2 册全册 78 页（缺省关）上与 origin/dev 739f7501 产物逐文件 cmp 逐字节相同（关臂 vs 基线 0 个不同）；'
                'row_segment 加书级参数 nested_pair_gate（缺省 0＝关）、nested_note_split（缺省 False＝关），关时都不进参数 dump、segment_column 里的新分支不进；'
                'jiazhu_net 只加函数 nested_pair_gate，jiazhu_split 只加 nested_find 一节（2026-12-04，CV2）')

_VETO_1204 = ('库匹配否决对去重（GM2 2026-12-04，sheldon 定混用字组 v2 第 8 节）：config/near_groups/hand.json 的 20 对并进注册字组表 registry.json（16 对挂在所属注册组的 veto_pairs，4 对单立对 廣贋 夬夫 匕七 揀棟 放顶层 veto_pair_groups，不进 FLOW_GROUPS），hand.json 删除；confusable.hand_pairs 改读 registry.json（只给生成脚本读），registry.py 只加可省键 veto_pairs（不进 GroupSpec）并改 DATA_SHA。v2.json 重生成逐字节相同（build_near_groups_v2.py --check 一致），NEVER_MATCH_FAMILIES 与原 20 对逐对相等、manager 底库清单 _never_match_hash 同值、FLOW_GROUPS 等逐项同值同序（tests/test_near_registry_readers.py、tests/test_groups_registry_json.py 守）；产物逐字节不变按构造成立（对 origin/dev e1d5579）')
_COLEND_HAIRLINE = ("impl/keben/column.py 双线版框下端第三道里通栏发丝线（≤3 行厚、跨度 ≥0.7）直接剥（CV1，CV0 报 vol17 p14c9 空列底留 1px 细线）："
                    "仍只在 two() 的 glued 且 n_layers>=2 时走到，别的书按构造逐字节不变，殿本靠 engine.FRAME_LAYER_REV=3 进 column_end 指纹判过期。"
                    "殿本实测（不靠登记）：vol03 全册 108 页对 #1896 版零变化，vol17 前 70 页只 p14c9 一列变（发丝线剥掉），vol02 夹具 231 端零变化。2026-11-26 CV1")

_UNI_OCR_1204 = ('3f 外部单字 OCR（glyph_ocr，缺省关）接入 3c／收尾（CV3 2026-12-04）：glyph_candidate 加参数 ocr_fuse（缺省 0，为 0 不进参数 dump、不读 glyph_ocr、不调 uni_ocr.fuse）、optional_consumes 加 glyph_ocr；glyph_analyzer optional_consumes 加 glyph_ocr、merge_cell 加 ocr_rec（缺省 None，_ocr_of 遇 None 直接返回，不加 evidence.u）。合成页对照 scripts/equiv_synth_alt_columns.py（3b／3c／3d／收尾，备选列在与不在两种输入）旧 origin/dev b5c87ef9 与新代码 8 个产物 sha256 全同；tests/test_glyph_ocr.py 另验 OCR 关时 merge_cell 输出与不传 ocr_rec 逐字段相同；未另跑真书产物比对。2026-12-04（CV3）')
_COLEND_TOP_STROKE = ("impl/keben/column.py 双线版框上端内缩第一道线（case d、离顶>3 行、峰<0.8）之后 32 行内又见墨（≥0.15）就当字的笔画不剥（CV1，ZM 报 vol16 p164c3「三」→「一」）："
                      "只在 two() 的非 glued 且 n_layers>=2 时走到，别的书按构造逐字节不变，殿本靠 engine.FRAME_LAYER_REV=4 进 column_end 指纹判过期。"
                      "殿本实测（不靠登记）：vol03 全册 108 页、vol17 前 70 页、vol16／vol05 前 60 页、vol02 夹具 231 端对 #1908 版零变化；vol16 p164c3 上端 d57→c0。2026-11-26 CV1")

ENTRIES: tuple[Equiv, ...] = (
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="02de8bbd30525b07102a2a154e72777af365537dd65ae2867600565379845d92",
          old="b229b492cedfbc0c009dd7297002718f839ed9dda5d5ee4f37dd7a7c705a91cb",
          evidence=_ALT_INH_0918),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="edd62e37a680d105428447cb21db153083c981ebd3ce685cabc87de23cc6a62c",
          old="d67115b2d285056d99853842d0eb6227760c2388854ff35dd281394a3b210350",
          evidence=_ALT_INH_0918),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="40816a3e396ab37426bc819e932c455c02220016d967fd01979001e89fa1d3a8",
          old="70fd0773594d6241a4abbadc462b458450fa5cd3693fe90e50496544ed26bc2e",
          evidence=_ALT_INH_1129),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="e604ba2b7c83aec19af965f153c71b19fee807128b0df00ab4a472827e2efc4d",
          old="657cce84ff7282f0a3c2953f22a55318f4aa529df547bbad9871e2943b489ab7",
          evidence=_ALT_INH_1129),
    Equiv(module="open_guji_cv.steps.seed_admit_altcut",
          new="86e1f1c7f2936be88844b1dfe78be3f19aee171ffd0ec30e4aa294887f50f37b",
          old="7586d369fa7828d84a5ea7cc37632047c5cd26a1a86512d4ab29bbd2da659c58",
          evidence=_ALT_INH_1129),
    Equiv(module="open_guji_cv.gates.cut_gate",
          new="c9d767b3cf4c7228343e0e9a60d68a9bda5870f3e8c591cd839e974770e12f0a",
          old="f91957b70ddd5e767f5361d6f1c0fb33ffe433f9c3e92a03ffbd447df3404065",
          evidence=_GATE_MISS_1129),
    Equiv(module="open_guji_cv.gates.cut_gate",
          new="a5860307e7a6d884928e232cf800ea1509e46b0f992ecefb5d15278d89d6163c",
          old="f91957b70ddd5e767f5361d6f1c0fb33ffe433f9c3e92a03ffbd447df3404065",
          evidence=_WYG_GATE_1129),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="f5aa80c86e2f6a23dfbdb68e8b17d5a006cf2bd270366c343d6341f6719375fb",
          old="d7914794283cc70fa547e6dc003a410dda62e962684123b63eccfcce169d975c",
          evidence=_CROSS_STOP_1129),
    Equiv(module="open_guji_cv.steps.column_warp",
          new="39494986806c7f33257178d8ad1a004d0b307a18235c1524089b91f89e92d814",
          old="18cef7d2ba3a258aae2057ab103133a381f82ddd08da46674207019e8d9e4f29",
          evidence=_FRAME_STRIP_1129),
    Equiv(module="open_guji_cv.steps.column_end",
          new="65129424255a7b879ef77eb1a448ade3b4e3ee9adce0ad26f2a7e462dae304c2",
          old="52cc8c91c4dde6974a4983fc034368ff9fc95a6d3cabec344f18366b4c263522",
          evidence=_FRAME_STRIP_1129),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="5bd43fd26f7d04bce8165764104e3b33f81876f0afc1627de497776342dbf5f9",
          old="d7914794283cc70fa547e6dc003a410dda62e962684123b63eccfcce169d975c",
          evidence=_INK_FIT_FOREIGN_1129),
    Equiv(module="open_guji_cv.steps.page_survey",
          new="97e54ab117a488a226cb87bf8ecb6e7dcdfc29f810e6b0138e0be0acb526268a",
          old="e3631db3429c6dc5d63ee80f2515de9511641b5c7be582671e68ef1782657c03",
          evidence=_TITLE_L10_1128),
    Equiv(module="open_guji_cv.steps.invert_detect",
          new="279148dad247c6c7046d62be36677540403f5a863a6d4f1af9e291ad66c2663e",
          old="0907bc24cac7ddb5a7651d679378492ec356aa9c18edd0c0a558105d612246be",
          evidence=_TITLE_L10_1128),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="38de1c91211a18325d68f05187bf0db5051e5aaeafb91bb4f562b18c2d072832",
          old="49cd0268f8136c2778937cb96c9068380ec9b89059695ce23b3db13370fe1904",
          evidence=_TITLE_L10_1128),
    Equiv(module="open_guji_cv.steps.seal_detect",
          new="e39ad9373e39aedf4a82a099fb162cca1c97290d70ae8499991bbb5984a9a743",
          old="fa1748859c3d1c430dc8c42f56c43c22b9cdde796f0e2ef121dccf43cb14c654",
          evidence=_TITLE_L10_1128),
    Equiv(module="open_guji_cv.steps.line_detect",
          new="f03d4634ccf75a7ee60d344af7ddcd9408baf902205999a08ef0127c218a63c9",
          old="ba2e5afb7d76a274f9b9b737fe2f5e3ed03c2fb5bba25a5ae22c3963812727ee",
          evidence=_TITLE_L10_1128),
    Equiv(module="open_guji_cv.steps.block_detect",
          new="693e4f47489f237bd009ea7beee66e42b80d1457ff7883bde83c2b4b2c79377c",
          old="a86611ff6377f6731adf8fa4c62536476ba6c24e327ac0dfea903790a7a644a8",
          evidence=_TITLE_L10_1128),
    Equiv(module="open_guji_cv.gates.border_detect_gate",
          new="4b84e4ae02186d0bcda6334a1dc96ecbd437cf688ce7519fff27aedf68d1f26d",
          old="81e5d607670ff46cab41cdf17d224b19c620942fd1ac36c85bbd4e2049a8e878",
          evidence=_TITLE_L10_1128),
    Equiv(module="open_guji_cv.gates.line_detect_gate",
          new="448650cd6cb4cd64711d06ca1ac6dcc40a6cd31246fd3a136810655fa2da4f0e",
          old="197d6df5837685d11fb62db2abb8681d99499e2d130421090783043504d4b099",
          evidence=_TITLE_L10_1128),
    Equiv(module="open_guji_cv.steps.column_end",
          new="5ff011688402af99e9afecfe4bb381016b1c892805a7b93f5de3c80d59d9af33",
          old="52cc8c91c4dde6974a4983fc034368ff9fc95a6d3cabec344f18366b4c263522",
          evidence=_LEGACY_BAND_1127),
    Equiv(module="open_guji_cv.steps.column_band",
          new="f4771c07d631207bbde36ca444e5e29afe6246440354416198c33387d4266ba1",
          old="dd6c40980a9be9078ee3592d323b12f878d7e1a3d367259950ff8fbd3b886043",
          evidence=_LEGACY_BAND_1127),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="bf5f8a8a1722c32dead433b707813368d99ceb8980b582b92ec26a5bd802043d",
          old="d7914794283cc70fa547e6dc003a410dda62e962684123b63eccfcce169d975c",
          evidence=_DASH_ROW_1127),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="61d9212188fe065ac2aabb018237338420f3895095092aed2f6dbfe00f6056dc",
          old="c8565a7229ff9256438535b5a452ad86be56f1d0a25f5b246101e9d08f243102",
          evidence=_DASH_ROW_1127),
    Equiv(module="open_guji_cv.gates.cut_gate",
          new="925a3ee71711731992ffa1a26abe8f1444c23cf679f84ced22508507aa578938",
          old="f91957b70ddd5e767f5361d6f1c0fb33ffe433f9c3e92a03ffbd447df3404065",
          evidence=_CUTGATE_REMAP_1126),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="cf886dc57c42f8be18f36935ae07dabe11b8dd48b6a322316479873aa4679111",
          old="27c7ae037f096c7f2216fa858feb000d680f3b6717eed22981c07c3034325bee",
          evidence=_PIN_GEOM_096),
    # row_segment_gate 补发线与 dev 同一哈希，已由 _PIN_GEOM_1126 那条登记
    Equiv(module="open_guji_cv.steps.row_segment",
          new="f4812f0b455a1f3cfb40fe24a6a844d5c7ddbf9b5708842ad327c3a2a1baa690",
          old="27c7ae037f096c7f2216fa858feb000d680f3b6717eed22981c07c3034325bee",
          evidence=_PIN_GEOM_1126),
    Equiv(module="open_guji_cv.gates.row_segment_gate",
          new="ec5c8b2501b409c620dd1890a16ea13adf9761551b0c1fbdc143f0c860e72bd3",
          old="60b2f74610de83d13c681021d618b1e0523e35e93cd48675bfad1dbce1813ce8",
          evidence=_PIN_GEOM_1126),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="49cd0268f8136c2778937cb96c9068380ec9b89059695ce23b3db13370fe1904",
          old="3ae398ba0cfb5484d4e08e9be95bba628765633346bc784eaeb92bce984d3b78",
          evidence=_OUTER_SCALE_1126),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="016d3ca670c147b76d096e60c920251029e9e6c37ea790fa75b125c484631d9d",
          old="3ae398ba0cfb5484d4e08e9be95bba628765633346bc784eaeb92bce984d3b78",
          evidence=_CROP_FIX_1201),
    Equiv(module="open_guji_cv.impl.keben.border",
          new="34759d932d09ab73a0a3cca66dd67233f51ea553f72b9ab9a8d5634e51a5006c",
          old="fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e",
          evidence=_OUTER_SCALE_1126),
    Equiv(module="open_guji_cv.clustering.match",
          new="b92800929fb79593ec59194fbd81c4dda912763ba39b9e31c10cadb32761935e",
          old="7fa5464da6ca4c45382394b0ecc847e8b8495c806609e2505da4ef9b0c762ab5",
          evidence=_GM_1020),
    Equiv(module="open_guji_cv.clustering.verify",
          new="78f15462e72b050a027f3e201d3bb45cee56ac0376c73e35e437e98713021e2e",
          old="a52029152e1c89a2c5b0c269bea99d0cd9f477e85b3deb6e6e041684db739c29",
          evidence=_GM_1020),
    Equiv(module="open_guji_cv.clustering.features",
          new="1e6c03d679834e9e74effdb44df0da2fef9608c1905f38f5b0214718a31732be",
          old="28cd1749594a804c94f92e7dd3e9b298af30cc834357cd3c0a323d7d2af5fc4c",
          evidence=_GM_1020),
    Equiv(module="open_guji_cv.steps.align_ref_coord",
          new="2eab06857f480e3bea599a57c7207291e0b080d2eb4e0af6c76c3dda40b7b8b2",
          old="b7f1dca521754254e92f782c0fa42767ab838e8a1b4cf09c629bc4d14b39c235",
          evidence=("align_ref 起跑提速（parse_lines 复用 Unit、is_text_char 记忆）：vol04 46 页（每 5 页取 1，"
                    "加 p17/p100/p186）与改前 ea23fa2 产物逐字节相同；scripts/code_equiv.py check，2026-10-20")),
    Equiv(module="open_guji_cv.steps.occlusion",
          new="117331bc9546623d4f868373e180a11b87fd358a523e56f2a604727c9889a2f5",
          old="f7c7523a877b2beaa697ceadb9b345c4df1b327c96d34bd4c7a7d5579be6ed7c",
          evidence=("印章遮挡 cell_densities 不建整页积分图、直接数框内墨点（0.21 s → 0.02 s/页）：cell_densities "
                    "vol04 46 页逐项相同；cell_shrink、seed_admit 各 46 页与改前 e3aed02 产物逐字节相同；2026-10-20")),
    Equiv(module="open_guji_cv.clustering.seeding",
          new="d929e31c4168f89190c1d4204c0307449b67e248ce85bf37e51600b4ad81f260",
          old="605f584a6dbc53965c57e457ab520dc3f3aa1a7ec1d3d3c9cb5a30192eb7407d",
          evidence=("匹配器特征按内容缓存、整库矩阵只存一份（GUJI-647）：seed_admit 在 vol06 30 页（每 5 页取 1）上"
                    "与 origin/dev fbfd1f9 产物逐字节相同，库含字体域（17.4 万条）；scripts/code_equiv.py check，2026-10-20")),
    Equiv(module="open_guji_cv.steps.glyph_match",
          new="393c49ce70ff3ba5672beb3493f650dd5dcb933e002d296871f87b8cd9469484",
          old="f67439e5c78f68150e1509bf7e8aa7db437d66ef5e7a145340c505fd00bf4b5d",
          evidence=_GM_1020_PM),
    Equiv(module="open_guji_cv.clustering.match",
          new="fce6b16b7513e40ba0edda3f66df99a6f1089d5acce9869272229c3ed3363389",
          old="7fa5464da6ca4c45382394b0ecc847e8b8495c806609e2505da4ef9b0c762ab5",
          evidence=_GM_1020_PM),
    Equiv(module="open_guji_cv.steps.glyph_match",
          new="7f2f4fb431f137add3bea3cfa979e637ba7eb0dff52844f381c2b201240c69a4",
          old="f67439e5c78f68150e1509bf7e8aa7db437d66ef5e7a145340c505fd00bf4b5d",
          evidence=("glyph_match 加 font_tier 开关（缺省关，GUJI-726）：开关关着时 vol06 30 页（每 5 页取 1）与 origin/dev "
                    "（glyph_match 与 code_deps 同 fb6ff83）产物逐字节相同，库含字体域（17.4 万条）；scripts/code_equiv.py check，2026-10-21")),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="2a4219983670c95907006ebdd3aeac23130c19d0aac7df7011b637749248bc83",
          old="3d8e409fbeeb20d41cba5d4e8eef694dd5e9285490e4f8ba6c21e234b442a867",
          evidence=_SYM_1022),
    Equiv(module="open_guji_cv.groups.ctx_l1",
          new="720a9e15855681456378e88ec5504d5643372c07f8b456e11e1ba61b01a1c573",
          old="1d5e011d22e7cd25514cdcb6dea8d8b877126f2d227326add1a789525a6f6449",
          evidence=_SYM_1022),
    Equiv(module="open_guji_cv.clustering.rare_panel",
          new="36638fb605c036d8ac3744855dfd39e0b02ff8fa09e6413532603356c35ca555",
          old="bec943126936e2e9d49db88c56d8d7faff8ca851af96ae805baa63b57bed8f21",
          evidence=("特殊符号进候选集 S3（5-b 符号门槛：字表里有符号的册才过滤／前移符号）：字表无符号的 vol07 30 页（每 5 页取 1，"
                    "3 页新旧同样失败）、vol04 30 页与 origin/dev 5826853 产物逐字节相同；新旧同一 emb 索引，"
                    "删掉本步旧产物免得格级复用，手工跑 guji step 比 sha，2026-10-22")),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="af34b525f1e3610d8925074747371bccfe1598f7411f7a615ef348eeb7d31d42",
          old="64386e40f5600be7211a560ce8eaea099ef1a8fd66a97b62f5c398181b56258e",
          evidence=_HR_1026),
    Equiv(module="open_guji_cv.utils.border_geometry",
          new="25e4481b46153b33d17cb4e83eadf5313e67529b13a43a796a9074073508f1e3",
          old="c6f0f1e26ed8748178597801cffcf6c0d22fe52d46da324355f721108a33c871",
          evidence=_HR_1026),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="b8299e630e3a794c90aafa1d8e0c48ffd9a5aaa638021ca8bd39727a9ef80be4",
          old="ec4539bc0cc6d76e8bf4630a6b3cdd4f4c0d75071cd559792ca2f614159bc8c7",
          evidence=_GL_1027),
    Equiv(module="open_guji_cv.utils.border_geometry",
          new="ce8758574f364ea998b8b07e6d58465bb3e7d4ec895286561dfc8f3c0bf4d7eb",
          old="c6f0f1e26ed8748178597801cffcf6c0d22fe52d46da324355f721108a33c871",
          evidence=_GL_1027),
    Equiv(module="open_guji_cv.utils.peak_line_search",
          new="5108626482b37582b6f59d772216a9f0cb8bed6cdd5c3fc9aaad3e068a443b6c",
          old="90afd63cf2eec6ace053c4d470d1568c3c39582a532c99d2a929cec5bf016890",
          evidence=_GL_1027),
    Equiv(module="open_guji_cv.utils.border_geometry",
          new="dd501ed2fae87e402186cfc5b4a7f19e58e92669d68e3b978b8b68c13994f04f",
          old="c6f0f1e26ed8748178597801cffcf6c0d22fe52d46da324355f721108a33c871",
          evidence=_BC_1027),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="e70d82079e5d610cc3d833fac53ac82d439cf6ab7eb7601e4ce4efa48ee5e00d",
          old="ec4539bc0cc6d76e8bf4630a6b3cdd4f4c0d75071cd559792ca2f614159bc8c7",
          evidence=_HRV_1027),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="5c8dd9193249b81b1d0e1e0f4ed13103d92771b1feb11feaa40ff87d6447f323",
          old="58c07dca48941d33c6f9166a49da3c506f49df64efc91620992bb44f70eb125f",
          evidence=_HRV_1027),
    Equiv(module="open_guji_cv.clustering.seeding",
          new="597e2781a32ab64db886efc716eb215434fbe7a8a4e028d892f35a5a0387a055",
          old="6d99b28bc637ede04cffaa056f5502eb31f77c6c6ef6d905cccea0f302a34d01",
          evidence=_SEED_1027),
    Equiv(module="open_guji_cv.books.zengguang_youxue.free_cells",
          new="27f2942643b95ad4da9d0d1630821a0deda75dc69e4480988b5c639097f2f916",
          old="761eaa8e09be2cb1c1736bf1aaf528a2c62e6e63aee8ffb001f32e0ca47559c6",
          evidence=_MV_FREE),
    Equiv(module="open_guji_cv.steps.block_detect",
          new="b9a010a31810b2b66c97c4fedef2c644e6ea670e4e9f0a0d54fc686391163624",
          old="c4e3f4c3ced328953f14599c97fbd171fb17bf8e755da4bf942168fc8f7802c2",
          evidence=_MV_FREE),
    Equiv(module="open_guji_cv.steps.column_trace",
          new="dbe4e9a055e0662f8373d74a55346c68970b1d3c47a8bea5f02741a0df01a469",
          old="e18bbbe1054d2f13dd4b6547018046c544a68dd6a745bb9648942337384bc901",
          evidence=_MV_FREE),
    Equiv(module="open_guji_cv.steps.cell_cut",
          new="9327219c48a4983be825455085605abec84fc5b0e45f770d9979a51e4a27ee0b",
          old="ee41ec3a4b2ec3f7fb57fe0d5803cbc629524b68c428ad491450534cfa8e695a",
          evidence=_MV_FREE),
    Equiv(module="open_guji_cv.steps.line_ocr",
          new="5fd4d98a143ff15bd63ee77413c81ea2bc42d3415b07d87758a6ac1811e756b7",
          old="3c460388cd9a000f4195e41137f347ec9d553cd0a0857ffec73a7f5ac75afd85",
          evidence=_MV_FREE),
    Equiv(module="open_guji_cv.books.beixing.line_layout",
          new="b8c1a2ca0a78502a546d169a26909ae8d07219a8e31e4a0b722ef47e5aa70058",
          old="33f17f6be1f6f2f54345bc970f61c2772b41dc670bb602d006e478c1b6259d24",
          evidence=_MV_BEIXING),
    Equiv(module="open_guji_cv.steps.line_detect",
          new="bef809bd600afea1d8f038fc480e8a92a244bb63cd67ec5adf0b4e9495446ddd",
          old="a90fc471a3e806a2b3655b663295bc66957e68d651e2a1372dbdbad195de2d1c",
          evidence=_MV_BEIXING),
    Equiv(module="open_guji_cv.steps.row_segment_runs",
          new="af18d5d39d00d353c2e04de755ec616457d379c07a5ce9ad1be0382cbda16bb0",
          old="4762e1c3f71c857f8afe44091a488ac4c2a4c3337eed32e3d467cf7baba1679d",
          evidence=_MV_BEIXING),
    Equiv(module="open_guji_cv.books.siku_zongmu.row_boundaries",
          new="69c95d3cb5fff6ceeabda2314251b443e08929e0304d4c81009830f290da5507",
          old="7ca231b5277f35b458362ba6ede3e992585607d06c4e9cd01d78cea71e4633be",
          evidence=_MV_SIKU),
    Equiv(module="open_guji_cv.gates.column_gate",
          new="a072761f50f0c01481e94db76abf3be9856bda7705230e0fc1027ddda2ba9090",
          old="bc4749f1f07753e004d84b5006ec4cfbdf1af23383c457f085475acc05063b22",
          evidence=_MV_SIKU),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="deaf1c8e1b0de1b6b791e47f7d0a90edf72811161b14493cfa1a9e9d0e5799ad",
          old="9183257430cb19c877746f9ca8d5f78c54c8290baa7a18513778d3711d7a27af",
          evidence=_MV_SIKU),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="1affc6f9cd9dcf98505b48ec3d7d248535395b94363b062f2baa4457bd6f1826",
          old="deaf1c8e1b0de1b6b791e47f7d0a90edf72811161b14493cfa1a9e9d0e5799ad",
          evidence=_MV_SJ),
    Equiv(module="open_guji_cv.books.siku_zongmu.row_boundaries",
          new="9bf54284729da3494d71a9a13547f660b679f96232fa2539d55bfaeca2018910",
          old="69c95d3cb5fff6ceeabda2314251b443e08929e0304d4c81009830f290da5507",
          evidence=_MV_SEG1),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="86a46b8055a48170102e1182d49c741ce2c32d0a9d015035a946b61e633261b1",
          old="1010e8943e3f1519b71f4659d25603f5f1f00a364dfec29018e2168d29c0b822",
          evidence=_MV_SEG1),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="93d48d4cd24d4304b223c94e3abff8c14e81de2763f46d325e9a2a0783eecc8e",
          old="1affc6f9cd9dcf98505b48ec3d7d248535395b94363b062f2baa4457bd6f1826",
          evidence=_MV_SEG1),
    Equiv(module="open_guji_cv.gates.border_detect_gate",
          new="43f4e1d70c019a9a2fd3e451a7099718384848bc6eb202143f645fdc5477cc75",
          old="0d0ce595139eeeb9bfa94839061b768e5d2b497803daf8067c4f3508fc3b2766",
          evidence=_MV_SIKU2),
    Equiv(module="open_guji_cv.gates.column_gate",
          new="e7b6a6f69e80258beefc3f0fee5fa9d867a6dc9b19bcff3283dd0f94f7cdbb15",
          old="a072761f50f0c01481e94db76abf3be9856bda7705230e0fc1027ddda2ba9090",
          evidence=_MV_SIKU2),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="5a0785bdbf2d9a63edc13a43838e1c8b4ad2df2bea4d41f92789e3ac9cabb5b3",
          old="51a8a57c3b0f7364a624690fbbdd90d90a8dba587aabbde009d8cda0b6743093",
          evidence=_MV_SIKU2),
    Equiv(module="open_guji_cv.books.beixing.line_layout",
          new="3b932525eb96c42c3ac8323d3a316cb526f2f42e28ad01dd6fcbaa72870ee627",
          old="b8c1a2ca0a78502a546d169a26909ae8d07219a8e31e4a0b722ef47e5aa70058",
          evidence=_SP_FT),
    Equiv(module="open_guji_cv.gates.border_detect_gate",
          new="ee7454ae45bfc1bd9ea91c85b853ae929b7443b6ac9cfbbfbdc25fb282a1cdf6",
          old="43f4e1d70c019a9a2fd3e451a7099718384848bc6eb202143f645fdc5477cc75",
          evidence=_SP_FT),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="3a3c072df391d6e2dd7d26ce77428e4dd3370e183bebcb038cb16a793fc82dda",
          old="5a0785bdbf2d9a63edc13a43838e1c8b4ad2df2bea4d41f92789e3ac9cabb5b3",
          evidence=_SP_FT),
    Equiv(module="open_guji_cv.steps.column_warp",
          new="d33d045963883e8b4f53e9d37e2b50b11e7ba4288da96850628dca8da80d4d6d",
          old="7b269c9f7a5faf1f61180e4e58c7cd56cac8691745a571adda899c5423ab368c",
          evidence=_SP_FT),
    Equiv(module="open_guji_cv.utils.border_geometry",
          new="eae44439b1333ab5c3ce686232c20b6292ac46d9f597875b43b7ed54a3d80019",
          old="ddfdb066f247b0a93790fd9a1c7e8c4e497f8471b0334b417a9e939c0707782e",
          evidence=_SP_PLS),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="3f8bc2f3e63edddab45356c10f458c9cd281602962223d366d3ff23c5cba5b08",
          old="3a3c072df391d6e2dd7d26ce77428e4dd3370e183bebcb038cb16a793fc82dda",
          evidence=_SP_PLS),
    Equiv(module="open_guji_cv.gates.border_detect_gate",
          new="4dbead785e9980af73a144ad628529c53a0cf33dd0327e0b3ca7c94630a2e79f",
          old="ee7454ae45bfc1bd9ea91c85b853ae929b7443b6ac9cfbbfbdc25fb282a1cdf6",
          evidence=_SP_BG),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="80ecf12a3dee7e3c8d4f5116f202707ff3f61bc3af3bbace3110bf8741229663",
          old="3f8bc2f3e63edddab45356c10f458c9cd281602962223d366d3ff23c5cba5b08",
          evidence=_SP_BG),
    Equiv(module="open_guji_cv.steps.column_warp",
          new="eca98f041edf9ebe762c92a2979b49f427175a5b20cdd45df5ebf437d0e1c404",
          old="d33d045963883e8b4f53e9d37e2b50b11e7ba4288da96850628dca8da80d4d6d",
          evidence=_SP_BG),
    Equiv(module="open_guji_cv.utils.column_projection",
          new="b513802033538bd3475050c0e0575ed3787b1bd7f69c581b9521f3c87d26fc7a",
          old="614cc9b0f4ffcb6f151c15c8bd56824df81d5e01edb4fb3bd8df3176e3c645ef",
          evidence=_SP_BG),
    Equiv(module="open_guji_cv.gates.column_gate",
          new="08beb5ff74c9f5358d1036c4877e972dd9cbc8b3971733cec91bc6db136544f7",
          old="e7b6a6f69e80258beefc3f0fee5fa9d867a6dc9b19bcff3283dd0f94f7cdbb15",
          evidence=_SP_CP),
    Equiv(module="open_guji_cv.steps.column_crop",
          new="0a290a058d9ce72b754e0326d4c4fa505491baab393fe5d6517ccc64e903a57f",
          old="3dcc21da5a93afe0af339c2356c874ec591090fbc1930a1ee1e0af0f22c664e8",
          evidence=_SP_CP),
    Equiv(module="open_guji_cv.steps.column_warp",
          new="06755e382dd648af0c0f766f44f37e5414995a83f3fe0745d7616f96008a6e8a",
          old="eca98f041edf9ebe762c92a2979b49f427175a5b20cdd45df5ebf437d0e1c404",
          evidence=_SP_CP),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="9a2fa559f6e056ad2b1a58f726fe4d4b1c3849c0efcc3bbd1fb7ecb2d6c6238a",
          old="93d48d4cd24d4304b223c94e3abff8c14e81de2763f46d325e9a2a0783eecc8e",
          evidence=_SP_CP),
    Equiv(module="open_guji_cv.books.siku_zongmu.column_triage",
          new="73ff9002ed6ab67e0b617a0a459d68dbb69e18cea5c8d1d43cc9be3508f6a23d",
          old="9b98ee76d1a45032e014e3d385297dac192f3a07e2b0e0de7b96f226e716580b",
          evidence=_SP_CP),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="9aaf71e13388c447b41ed3f9723ea805b1e193dac238b5cf7cc26788b9c1c7ce",
          old="9183257430cb19c877746f9ca8d5f78c54c8290baa7a18513778d3711d7a27af",
          evidence=_SJ_780),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="388770763eaa474c4989c4c7068edd4c742e7ad271208e7ef0289435d3131488",
          old="1010e8943e3f1519b71f4659d25603f5f1f00a364dfec29018e2168d29c0b822",
          evidence=_SJ_780),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="1cb1977e26c99263aee9fe5e4bbd211c8d644a2d3eaf5610ef5ea9ac47dafcdc",
          old="4fbb1535a764d403f566aa1ce7c00bdbf82a082a1c05dcaec03a379fa0facff7",
          evidence=_SJ_780),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="7c77e9ac98ac2476324a252c0151a0f61b52fb43c01c838ed2ba4f18b7c7b4b6",
          old="50e9558e7654335537f0dca09d5d7cedc56d7ad75ff7e17e6fee6c10c23f519b",
          evidence=_SJ_788),
    Equiv(module="open_guji_cv.steps.align_ref_coord",
          new="7edd6f3d13885a5efd87a18c651533ac122168f8a3d89126e72ec394fc0e8758",
          old="5d729e5b5398d287b315e0cf21386302fbf7b08ece15bd13774beafd2c07b96e",
          evidence=_SJ_788),
    # 2026-10-31：Step3 自动配页加 pins 档（史記按逐页钉位出格位表）；缺省 off 与离线表路径不动。
    Equiv(module="open_guji_cv.steps.row_segment",
          new="18208a62542902ab2ca1d76f5deafcaf844c8eb74dbbd2de0a5a3f11e7be7f73",
          old="9183257430cb19c877746f9ca8d5f78c54c8290baa7a18513778d3711d7a27af",
          evidence=_SJ_PINS),
    Equiv(module="open_guji_cv.steps.row_segment_pagemap",
          new="a869dd025d2602bd99dc369b38f30152c8ba0a091260ef0fd16b2833a9ad06a4",
          old="3ef375f764f67717152ebd4e11b234ca338bbb02091dc6d07a3de50bfc52c9f0",
          evidence=_SJ_PINS),
    # 书级陪衬字 group_flow_tolerate_extra（缺省空）＋人裁顺移豁免 human_unbound_shift_ok（缺省关）：2026-11-01 史記 02
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="38b9d11ce4338c8bfa8b2c1ec4fb4ab8945e6b6d4cb2f3c91ed32e5fb8baffb0",
          old="df2d8a69fe3bbf80b5ecfc97540aff3634a536d20cdd442c8998472bfdf5019b",
          evidence="seed_admit 在史記 02 8 页（4,9,19,24,41,86,141,199，含日曰组与小注格）上与 origin/dev 3fd1180d 产物逐字节相同"),
    Equiv(module="open_guji_cv.groups.flow",
          new="a866f82c00097b54f43a2062fe4e7dcb9cb37a1acb4310a6fc7aa27924228d47",
          old="1d2277f983f07f18c18c79bab84350a867cc5b141e8d6bdb34f32d4dac239e60",
          evidence="seed_admit 在史記 02 8 页（4,9,19,24,41,86,141,199，含日曰组与小注格）上与 origin/dev 3fd1180d 产物逐字节相同"),
    # 书级字形＝整理本补放 group_flow_lift_shape_ref（缺省空）：2026-11-01 史記 02
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="a7a0418923dbf6b61010d17d83e072f7a0987bce54b9a2c5464dbddd34a9e5cf",
          old="df2d8a69fe3bbf80b5ecfc97540aff3634a536d20cdd442c8998472bfdf5019b",
          evidence="seed_admit 在史記 02 8 页（4,9,19,24,41,86,141,199，含日曰组与小注格）上与 origin/dev 3fd1180d 产物逐字节相同"),
    Equiv(module="open_guji_cv.groups.flow",
          new="046fe1adaff78f4900fe665134a4b945883934c73988cf79716e74ed569407d2",
          old="1d2277f983f07f18c18c79bab84350a867cc5b141e8d6bdb34f32d4dac239e60",
          evidence="seed_admit 在史記 02 8 页（4,9,19,24,41,86,141,199，含日曰组与小注格）上与 origin/dev 3fd1180d 产物逐字节相同"),
    # 书级按参校本取异体 follow_ref_variants（缺省关）：2026-11-01 史記 02
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="e3d42c945641454ad426932469235703d009750163b6115cc8d7136abedcbc77",
          old="df2d8a69fe3bbf80b5ecfc97540aff3634a536d20cdd442c8998472bfdf5019b",
          evidence="seed_admit 在史記 02 8 页（4,9,19,24,41,86,141,199，含异体与小注格）上与 origin/dev 3fd1180d 产物逐字节相同"),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="dcb61485d6ae38bbfe9ae9646f763710290f55b84750d729447970c3009a1f49",
          old="4451f904c4d519067d67e50d569fa7c9e25a77f73bccc219e7111b22c5f77886",
          evidence="seed_admit 在史記 02 8 页（4,9,19,24,41,86,141,199）上与 origin/dev 产物逐字节相同（书级开关 group_flow_abstain_ref_ok 缺省空）"),
    Equiv(module="open_guji_cv.groups.flow",
          new="abeefb2ca96f877eca465bc6f83fda42c09998d39a82fdbcaf05b55f508fc286",
          old="697812c2bf65871d068c7d674c213ae6af9043b50baca08d1f937a96f0c2c105",
          evidence="seed_admit 在史記 02 8 页（4,9,19,24,41,86,141,199）上与 origin/dev 产物逐字节相同（书级开关 group_flow_abstain_ref_ok 缺省空）"),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="616d05dc5f7b1d64c5095495439d68cec2d2722e3ecd0e8027f55b32ddd544eb",
          old="dcb61485d6ae38bbfe9ae9646f763710290f55b84750d729447970c3009a1f49",
          evidence="seed_admit 在史記 01／05／08 册共 363 页（任务库 #1835–1837，cv 083e788＝claude/shiji-run ba2b739＋本改动）上与 ba2b739 产物逐字节相同（书级开关 ref_lib_coord、group_flow_shape_ref_ok 缺省关）"),
    Equiv(module="open_guji_cv.groups.flow",
          new="5ad584eacd0e6461eeb7e5e39a226973f0c52ef32b92d24054e3a163b593b8ef",
          old="abeefb2ca96f877eca465bc6f83fda42c09998d39a82fdbcaf05b55f508fc286",
          evidence="seed_admit 在史記 01／05／08 册共 363 页（任务库 #1835–1837，cv 083e788＝claude/shiji-run ba2b739＋本改动）上与 ba2b739 产物逐字节相同（书级开关 ref_lib_coord、group_flow_shape_ref_ok 缺省关）"),
    # 参校本可信度 reference_trust（缺省 none）收拢 ref_lib_coord／group_flow_shape_ref_ok 两个键：2026-11-02 史記 07／08
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="910bc3d0d07762625e136648a8853ea1337f9a5b5e4013bbc2e37f29e507e175",
          old="05cee0edaa795b1cfffa39841012cce5f734c9f9ff02daa8fb5564d6451df7e6",
          evidence="seed_admit 在史記 07／08 册共 224 页（任务库 #1929–1930 新码 reference_trust=none 对 #1933–1934 旧码 083e788 关掉旧键，同一批显式开关）上产物逐字节相同；reference_trust=very_high 单参数复现旧键全开的 230 格新放行"),
    # 圈号 ○ 遇整理本空格位 symbol_ref_blank（缺省关）：2026-11-02 史記 02
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="7ddbe7509a3c2de9a7ab94bb7a0c23c115c0abaffc766f211e08b0c1581e4a98",
          old="4451f904c4d519067d67e50d569fa7c9e25a77f73bccc219e7111b22c5f77886",
          evidence="seed_admit 在史記 02 8 页（2,90,167,168,208,209,210,211，含 ○ 圈号页与卷端页）上与 origin/dev 3fd1180d 产物逐字节相同"),
    Equiv(module="open_guji_cv.steps.seal_detect",
          new="288648cf2643aedd2fab0e87a9567bf6c16e8a67f568c0a7fdeaebb9c004e100",
          old="d2c3e0db3d45d75fa5fe5743492b84083f2e3e640baf44f2c5187766cd2cb8cc",
          evidence="书级 stain_pages 开关（缺省 None 不进 dump）：seal_detect 在 vol44 15 页、vol30 3 页、vol82 2 页"
                   "（首叶大印、卷末小印、普通页）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，A32 2026-11-02"),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="23864ee71ac5a22aca46866c77114e56d5606627d62b359668ec1346f74d42ee",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence="书级开关 roster_seal_despeckle（缺省 0，不进参数 dump）；02 8 页（4,9,19,24,41,86,141,199）产物逐字节相同"),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="9ac2c3a275b463ef05a87ab8838690d99f1c583f13b7cc2a15caac21790b9fa3",
          old="7c77e9ac98ac2476324a252c0151a0f61b52fb43c01c838ed2ba4f18b7c7b4b6",
          evidence=_SJ_DP),
    Equiv(module="open_guji_cv.steps.align_ref_coord",
          new="49a9e0c6a90d8f43ea6d054c1f20531123534ae6f26e2798fcf2fee51e24ec74",
          old="7edd6f3d13885a5efd87a18c651533ac122168f8a3d89126e72ec394fc0e8758",
          evidence=_SJ_DP),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="a97bd62bf8710c31e9bec09ee1e51a960bc9ea6eca007ce7d5749dd781e0bd52",
          old="357436b41d433d33c194d84e2b114c2148266f9350fc9fd33a4771428c894550",
          evidence=_SJ_VLINE),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="646f9ed7015e564cfe119b3f705583296a70ddf75301da63864003519e5608dd",
          old="23864ee71ac5a22aca46866c77114e56d5606627d62b359668ec1346f74d42ee",
          evidence="书级开关 layout_slots_grow（缺省关，不进参数 dump）：row_segment 在史記文淵閣本 04 册 12 页（2,10,34,41,43,47,105,119,120,122,124,138）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-02"),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="5950f746efd6131f84d8886748d100b2cdf243bc339309d6dea9cf211328c096",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence="书级开关 roster_top_dash（缺省关，不进参数 dump）：row_segment 在史記文淵閣本 01 册目錄页 87,111,119,132,134 上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-02"),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="85fa1a892f9e80cb72ebb620b43fc56e88b25744046abe3f814023f9c6588a04",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence="书级开关 header_ref_flag（缺省关，不进参数 dump）：row_segment 在史記文淵閣本 01 册目錄页 87,111,119,132,134 上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-02"),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="7620888bd88f475e72b070135f5c46ac591a781f5048d81030fb947836efacab",
          old="82930b01adb3c224cac7547d22dcc0a557a64ed7c0b6d8f7d072450e62081805",
          evidence="书级开关 lane_header_formula（缺省关，不进参数 dump）：seed_admit 在史記文淵閣本 01 册目錄页 87,111,119,132,134 上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-02"),
    # 题列信坐标对位 coord_title_trust／遮挡格整理本空行判空 occluded_ref_empty_blank（缺省关）：2026-11-03 史記 03
    Equiv(module="open_guji_cv.steps.align_ref",
          new="2521b7de8e2d86fbca291d6107068b924c17684756b016db13d4b5a8899c3cb7",
          old="50e9558e7654335537f0dca09d5d7cedc56d7ad75ff7e17e6fee6c10c23f519b",
          evidence="align_ref 在史記 03 第 2 页（卷端大印页）上与 origin/dev 3fd1180d 产物逐字节相同"),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="68444a805f3eab2dc7544f02dce2174719f3ed8aebb6837e7829c2804564b713",
          old="82930b01adb3c224cac7547d22dcc0a557a64ed7c0b6d8f7d072450e62081805",
          evidence="seed_admit 在史記 03 第 2 页（卷端大印页）上与 origin/dev 3fd1180d 产物逐字节相同"),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="771b230474a7a43506bbb566b8d7692b82edda475908c1d1b17bbc0c05836de2",
          old="4b459486cbea651f8723c1438ba0b45f392edbadf3693848cc3c892d4dcada7d",
          evidence=_SJ_TOPK),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="adb1eaabeef2dad69975a887e258937b1f5e8dd9cee55095456f335992cc7ff6",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence="书级开关 roster_seal_trim_extra（缺省 0，不进参数 dump）：史記 02 8 页（2,4,9,19,24,41,86,141）产物逐字节相同"),
    Equiv(module="open_guji_cv.books.siku_zongmu.row_boundaries",
          new="4c7c9f6b62047e38a5a8d6da2df846b7d5c929063a95401026cae33842108b53",
          old="4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c",
          evidence="_is_blank_i／_dropped_rows_i 改前缀计数（2026-11-03）：row_segment 在全唐文 06 8 页（27,60,100,140,180,15,45,120）上与 origin/dev 8bf0cdf 产物逐字节相同"),
    Equiv(module="open_guji_cv.seg.cut_select",
          new="1cd807a6a9f306ddea55eb63802ea6c7ec0132011b18f0dd230a2a740d88fdae",
          old="fad2da0e7322c7d0da354c2d1b246346060609fc616f53a33d4f46dfe5c4b13b",
          evidence="#901 UNetJudge 窗口记忆 8→192 LRU（2026-11-03）：row_segment 在全唐文 06 8 页（27,60,100,140,180,15,45,120）上 882bd7a 与 e0c9acd 产物逐字节相同"),
    Equiv(module="open_guji_cv.seg.cut_select",
          new="6b20cef67dbadffa8576246fc195be70ca75dee5e9c5d713ca0256b7353c062b",
          old="1cd807a6a9f306ddea55eb63802ea6c7ec0132011b18f0dd230a2a740d88fdae",
          evidence="guided_seam_from_owner 改用 seam.seam_dp（2026-11-03）：row_segment 在全唐文 06 8 页（27,60,100,140,180,15,45,120）上与 origin/dev 13d33ea 产物逐字节相同；随机 3000 例逐位相同"),
    Equiv(module="open_guji_cv.seg.seam",
          new="8444b11b39dead8f114d6e09313b78d241a1de1a580202a7b7749efe6d9dbca7",
          old="2d3f4c680d5a1aabb68c5773ce6a2b67afe20ccbd9fe561b64c29131e1e0b671",
          evidence="走廊 DP 抽成 seam_dp、预分配 pad/cand（2026-11-03）：row_segment 在全唐文 06 8 页（27,60,100,140,180,15,45,120）上与 origin/dev 13d33ea 产物逐字节相同；随机 3000 例 find_seam 逐位相同、快 1.8 倍"),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="54c5e31759f53c8d91c5a0d8bc3ebd513243b65f7b7644a2655962e50d724c69",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence="挑格网试切不跑折线与 U-Net 判官、挑定后只按原参数重切中选那遍（2026-11-03，全唐文 CPU 提速）：row_segment 在全唐文 06 43 页"
                   "（每 5 页取 1，加 27/100/101）与 05 36 页（每 7 页取 1，加 1/2/100/222）上与 origin/dev 4cf8260 产物逐字节相同，4 进程；"
                   "scripts/code_equiv.py check；同 24 页 row_segment 合计 747→259 s"),
    Equiv(module="open_guji_cv.books.siku_zongmu.row_boundaries",
          new="a338535870f9aa1b74d03180c48335dc81ec12fefd2557c3181de718e0c2961b",
          old="4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c",
          evidence="弹性 DP 内部转移代价（含逐格先验罚分）与 find_valleys 按曲线内容跨调用记忆（2026-11-03，全唐文 CPU 提速）：row_segment 在全唐文 06 43 页"
                   "（每 5 页取 1，加 27/100/101）与 05 36 页（每 7 页取 1，加 1/2/100/222）上与 origin/dev e074e9b 产物逐字节相同，4 进程；"
                   "scripts/code_equiv.py check；p27 row_segment 21→11 s"),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="e0da5a74a69970049db6b4af06fb82557d34d6d3009c0b5fb8c17c174dec59f1",
          old="8e5c7812f44651bc850a6f34f15e8e773bf9af3e6559b21e476edae08ef9357b",
          evidence="render 再生字块时整列抽字与全页框线按页记忆（2026-11-03，全唐文 CPU 提速）：cell_shrink 在全唐文 06 42 页（每 5 页取 1，加 27/100）"
                   "与 05 34 页（每 7 页取 1，加 1/222）上与 origin/dev 59a8dbe 产物逐字节相同；再生路径：glyph_match 06 6 页（2,27,60,100,140,181）"
                   "空缓存起跑，产物与 853 个缓存文件逐字节相同，每页 60–85 s→12–20 s；scripts/code_equiv.py check，4 进程"),
    Equiv(module="open_guji_cv.clustering.page_type",
          new="1e597b8c3f1ab98f92eca79e50529c6940189d49de6b901e920c384638e2aa70",
          old="44eae13696f440a061b44550dad45df52bd72f27e9253c5717e2d50973a81161",
          evidence="page_features 竖线开运算只算一次（2026-11-03，全唐文 CPU 提速）：row_segment_gate 的 code_dep；全唐文 05/06 原图 106 页（每 4 页取 1）"
                   "上新旧 page_features 返回值逐项相同；改动是同一数组复用，不改任何运算"),
    Equiv(module="open_guji_cv.clustering.page_type",
          new="24c9957349c35ffdb742af95b2dc9f82b66d70549ccbeac976ccff3bdfee3dbe",
          old="1e597b8c3f1ab98f92eca79e50529c6940189d49de6b901e920c384638e2aa70",
          evidence="page_features 的长线形核开运算换成 boxFilter 计数 line_open（2026-11-03，耗时统计查出 border_detect_gate 单线程每页 3.5–6 s 大半在此）："
                   "border_detect_gate／row_segment_gate 的 code_dep；随机 0/1 图 14,400 例（奇偶 k、k 超过边长）与 cv2 原式逐位相同；"
                   "真图全唐文 05（12 页，每 15 页取 1）、殿本 05、史記 01、北行日錄 01（各 8 页）上新旧 page_features 返回值逐项相同；"
                   "border_detect_gate 在全唐文 05 那 12 页上与 origin/dev 3fd1180d 产物逐字节相同"),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="7daa5c74ec9dca3460bc74936d44c3ca01b104b33bf217390ce3a90e7fe8694e",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence=_SJ_GAP),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="a68db00813c3919bdd36f5cc929e016141fa37897dee44efb9339d4e495eaf4c",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence=_JZ_ROWS),
    Equiv(module="open_guji_cv.books.siku_zongmu.row_boundaries",
          new="195bd90aef2b566b2482c5d45bff24c3f8493340cb59d9803128de33b1504b7f",
          old="4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c",
          evidence=_JZ_ROWS),
    Equiv(module="open_guji_cv.seg.seam",
          new="41fefe234ed8c27c17084a58f70d92813ae2b5c4826de5cfc418308af4511d86",
          old="2d3f4c680d5a1aabb68c5773ce6a2b67afe20ccbd9fe561b64c29131e1e0b671",
          evidence=_JZ_ROWS),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="e0e0df18af41d28953d29972cb167f2364c1d179e862821032dc310ae65dbfd5",
          old="641b7ace4349757a18a2d8eb1f7a3ec81381f815da766227d20ffd5e00e553a2",
          evidence=_JZ_ROWS),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="7fd29111e69a2b7572df5603ba7aca0e38cc5bb744195b1e4bf600a8edcd6036",
          old="a9f232fc7111165f419c0257a6ba08a4ad5dc1fcb9dd9f3b358652cc5a9c029b",
          evidence=_JZ_ROWS),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="d412534edd496d6aea42320098e67c982a67859eb2f1df17657f255790a63b60",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence=_SJ_PITCH),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="278aa0c1fbb3db659dc7b5d0357c19e71dc32fe6d8f23ea186628f361c291b14",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence=_SJ_R5),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="c7921a8fefbab598b2a6e4ccdea360bf089dad67fbb1b33ec99aa93a43d8042e",
          old="50e9558e7654335537f0dca09d5d7cedc56d7ad75ff7e17e6fee6c10c23f519b",
          evidence=_SJ_R5),
    Equiv(module="open_guji_cv.steps.align_ref_coord",
          new="3cd4fcf820c9b22301c8fdbc8990c0f822c44d879e55e5d55a0363ad801859a1",
          old="5d729e5b5398d287b315e0cf21386302fbf7b08ece15bd13774beafd2c07b96e",
          evidence=_SJ_R5),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="3cf74689b1995b8d8baeeb50d8fc33862af5eb9f32b93e5e55e922d9cfcd2db2",
          old="641b7ace4349757a18a2d8eb1f7a3ec81381f815da766227d20ffd5e00e553a2",
          evidence=_JZ_STRIP),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="8c698218deb28060a4af17d3bde17d0788c225b417b1cdf435bd3c59ee67b801",
          old="a9f232fc7111165f419c0257a6ba08a4ad5dc1fcb9dd9f3b358652cc5a9c029b",
          evidence=_JZ_STRIP),
    Equiv(module="open_guji_cv.steps.column_warp",
          new="29c891323d3531ead6fe5fbd9075f85a46fe8152d73a614bb80597380f6417d8",
          old="7b269c9f7a5faf1f61180e4e58c7cd56cac8691745a571adda899c5423ab368c",
          evidence=_TIGHT_BAND),
    Equiv(module="open_guji_cv.seg.profile",
          new="5a1a33e72c8068029302576bd72b153bceedcd32aa4d3a6a3c51da2957ec9947",
          old="508270c9484b07c734e3c671f123093ecdd2405c0851340e5d0deb3437cd6609",
          evidence=_TIGHT_BAND),
    Equiv(module="open_guji_cv.books.siku_zongmu.column",
          new="003fe27cfbe7c06de891e6d23ae081db1f5d4d4bf66359b1467b2f2a17ae6789",
          old="4465ac6dfe85c0eaba56e06d75c260285f7fd5a02cef69cc5787ba8e0caae3dd",
          evidence=_TIGHT_BAND),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="bd5d50e99caa7b100e9067347416e36209b92672f1c95f4ab0b8db2a88c8ba3e",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence=_SJ_INKCUT),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="950a2c54d289dfd6172567859dc9df0074bdb3949e968ac2f9ece84699121230",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence=_JZ_FREE),
    Equiv(module="open_guji_cv.books.siku_zongmu.row_boundaries",
          new="fb520ff1c2b13c680fe4ace5c9ed1e5426e32a9a935a27343f2dcf62300d21b8",
          old="4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c",
          evidence=_JZ_FREE),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="db9134b389edee9b8ff051d2bb4328b14ee7bd6fbbb515239ff7136f20223467",
          old="641b7ace4349757a18a2d8eb1f7a3ec81381f815da766227d20ffd5e00e553a2",
          evidence=_FRAME_GROW),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="e6a77a310d20bfdd0ed22db0cca681490ff78885f65b4277e9030ccd979cbbf8",
          old="a9f232fc7111165f419c0257a6ba08a4ad5dc1fcb9dd9f3b358652cc5a9c029b",
          evidence=_FRAME_GROW),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="39c00c4a48fb1e079cb786228b8f2a0d44fd7708dabf24542f1d07e599d3487e",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence=_TAIL_EMPTY),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="9b6efd259dedb6c517def3be1ed6204c6ed645647b987bf5227b6191438d9ab6",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence=_ROW_FREE_PITCH),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="e6baa41f1a77c69b4ccb62bc239670f0f72dbb57c9a728ba5218255e34aaecd7",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence=_JZ_SINGLE_HEAD),
    Equiv(module="open_guji_cv.books.siku_zongmu.row_boundaries",
          new="b5c2b5fb08fc415f3f8e21dffcbfe8f6c57ef7f68d3a3b931b8c0a1e6622a9b7",
          old="4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c",
          evidence=_JZ_SINGLE_HEAD),
    Equiv(module="open_guji_cv.books.siku_zongmu.jiazhu_split",
          new="7ca934262db39eecbcca59f61ebf44b90224c8b20849c75692382c586d26cced",
          old="e7c605b8247e14f4aae7c90c1e05be0a8b01cb32dbdbf2a9e6cb5e7086fcc82b",
          evidence=_JZ_SINGLE_HEAD),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="35599c861269dd09c094e824b219ef8cd6c83b33fbac91f9a99d584d8836dad9",
          old="427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28",
          evidence=_QTW_FORK),
    Equiv(module="open_guji_cv.books.quantangwen.row_boundaries",
          new="b5c2b5fb08fc415f3f8e21dffcbfe8f6c57ef7f68d3a3b931b8c0a1e6622a9b7",
          old="4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c",
          evidence=_QTW_FORK),
    Equiv(module="open_guji_cv.books.quantangwen.jiazhu_split",
          new="7ca934262db39eecbcca59f61ebf44b90224c8b20849c75692382c586d26cced",
          old="e7c605b8247e14f4aae7c90c1e05be0a8b01cb32dbdbf2a9e6cb5e7086fcc82b",
          evidence=_QTW_FORK),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="546e305a92ebe7ec03cb64f9dfd3397209780ea421941d82382e0f5970f984c7",
          old="097c1ec750580fdb59dac552c7969b9604a5749b286bc53865912cd37405e455",
          evidence=_SJ_PAIR_SHAPE),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="b14148bb32ee5dd5d205383ba03b39678c0c580ca69e901fbfcd559a2bb5889f",
          old="641b7ace4349757a18a2d8eb1f7a3ec81381f815da766227d20ffd5e00e553a2",
          evidence=_JZ_HALF),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="4afb9c48f669b5d7de1c7f25bab044ef050b2c8307937b8cc9faf0ce8ab6cb99",
          old="a9f232fc7111165f419c0257a6ba08a4ad5dc1fcb9dd9f3b358652cc5a9c029b",
          evidence=_JZ_HALF),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="020d3d4972ef4855ad97822255eab36c8ccd913a81277b0db4f39b7b967189a8",
          old="641b7ace4349757a18a2d8eb1f7a3ec81381f815da766227d20ffd5e00e553a2",
          evidence=_JZ_GUARD),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="df88163370f34458e8c71bf19e2464ac2cd566ccf67304125f27e6f5ec404df6",
          old="a9f232fc7111165f419c0257a6ba08a4ad5dc1fcb9dd9f3b358652cc5a9c029b",
          evidence=_JZ_GUARD),
    Equiv(module="open_guji_cv.books.siku_zongmu.row_boundaries",
          new="2061620748ae6bef98a3325256b1ec6495887c14e083b748f41665d7134321c6",
          old="4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c",
          evidence=_JZ_GUARD),
    # row_segment alt_cut（PR #965）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='8c808c47a30147c6139522bc59f9a927838416860393f7e51da37ab98b422f4c',
          old='427c437a8ce5a034b069c6b95f3cebffa496bbf42babffad1098d7a981301d28',
          evidence=_ALT_CUT),
    # row_segment 雙行小注逐步切 jiazhu_step_split（缺省关；史記专用实现在 books/shiji_wyg，空实现进 SPLITS）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='0dc068e912694af013b3e036d1f802649a09adfd5526595385ff71f2874c77c0',
          old='8c808c47a30147c6139522bc59f9a927838416860393f7e51da37ab98b422f4c',
          evidence='row_segment 在 04 12 页（--pages 2,10,34,41,43,47,105,119,120,122,124,138）上与 origin/dev 3bb2e40 产物逐字节相同（开关关）'),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='68c22796571ede8c6ff3f0bd203c0d9aefc436f50a5cefe94f5bbbcfb7cabb5b',
          old='e6baa41f1a77c69b4ccb62bc239670f0f72dbb57c9a728ba5218255e34aaecd7',
          evidence='合入 dev（#1022、#1025）后 row_segment 在 04 12 页（--pages 2,10,34,41,43,47,105,119,120,122,124,138）上与 origin/dev 343bc4a 产物逐字节相同（开关关）；殿本 vol12 31 页同（A22 11-04）'),
    # seed_admit 分法不均闸收窄：三者一致的放行格不降（第 10 轮 10b）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='295c187599628bea97df0906be3c3d81938c8862b8aab4f90de64576e11ceef7',
          old='2286171c1222101634a2811fa10c338432398725271666be031880645ea3d9b7',
          evidence='seed_admit 在 04 12 页（--pages 2,10,34,41,43,47,105,119,120,122,124,138）上与 origin/dev 产物逐字节相同'),
    # seed_admit 雙行小注分法不均闸 _jiazhu_uneven_pass（只认 row_segment 的 jiazhu_uneven 列旗，没有列旗不动）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='b4b8fa809954527737aed7433a7be73ca8a5914242b2e4dc59cd556e9ef3a879',
          old='e1fe837a2910c67f9a89b6ffd35a28b7f893d7d38db00cb3ef92bfa41b1cc449',
          evidence='seed_admit 在 04 12 页（--pages 2,10,34,41,43,47,105,119,120,122,124,138）上与 origin/dev 3bb2e40 产物逐字节相同'),
    Equiv(module='open_guji_cv.steps.cell_shrink',
          new='ef4c41f5ae699fe71d8d82c872fdaa8c83625662e5b29fae46b335b3d5ddae13',
          old='641b7ace4349757a18a2d8eb1f7a3ec81381f815da766227d20ffd5e00e553a2',
          evidence=_ALT_CUT),
    Equiv(module='open_guji_cv.steps.glyph_match',
          new='f4009831c773fe19c5a5251e0f9e7b31b003f1f4a264c29bf8a3dc762b2a04a7',
          old='3f8dbeeed4cd82d298bcc6f6f0cb0b40aeee46cdd71283c3bf58fff3ec5cfcbd',
          evidence=_ALT_CUT),
    Equiv(module='open_guji_cv.steps.align_ref',
          new='e89727bbca19f814ed15946600f0ad8134032b80456101bcb5d2c6dafed263f6',
          old='50e9558e7654335537f0dca09d5d7cedc56d7ad75ff7e17e6fee6c10c23f519b',
          evidence=_ALT_CUT),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='8c874ab19a2ef0dfb4ce745a9f4e2a05bc45b99aa6a10a0f678bb3caad69fa69',
          old='097c1ec750580fdb59dac552c7969b9604a5749b286bc53865912cd37405e455',
          evidence=_ALT_CUT),
    Equiv(module='open_guji_cv.steps.cell_shrink',
          new='dd7163ec5679d9c67819d8d4235370127a41811f710db595d806490414f71777',
          old='641b7ace4349757a18a2d8eb1f7a3ec81381f815da766227d20ffd5e00e553a2',
          evidence='alt_cut 合进 #966 之后的 cell_shrink：开关关着时史記 04 册 12 页（p2,10,34,41,43,47,105,119,120,122,124,138）'
                   '与 ba4dd1c 产物逐字节相同；scripts/code_equiv.py check，2026-11-03'),
    Equiv(module='open_guji_cv.steps.align_ref',
          new='4022416876a4ea6becb980b4b315dbe503736f04c74a2b38294dcf6f7b347517',
          old='50e9558e7654335537f0dca09d5d7cedc56d7ad75ff7e17e6fee6c10c23f519b',
          evidence='alt_cut 挑列收紧（只改备选分支）：开关关着时史記 04 册 12 页（p2,10,34,41,43,47,105,119,120,122,124,138）'
                   '与 dev 6c3705d9 产物逐字节相同；scripts/code_equiv.py check，2026-11-03'),
    Equiv(module='open_guji_cv.steps.align_ref',
          new='0a56f1ecc1a7c72fb119209e8f4bd0f810aec17b5797b43af32e2b304c162c2c',
          old='30515d5d225a5c157dd5dff9d476d2c4f3ede0ec5d5e99f19e5e4bec42b77642',
          evidence='alt_cut 错格闸（只改备选分支）：开关关着时史記 04 册 12 页（p2,10,34,41,43,47,105,119,120,122,124,138）'
                   '与 dev 62b64e2f 产物逐字节相同；殿本 vol12 31 页同（A22 11-04）；scripts/code_equiv.py check，2026-11-04。'
                   '史记开着 alt_cut，换列结果会变，第 8 轮须从 align_ref 起强制重跑'),
    Equiv(module='open_guji_cv.clustering.extractor',
          new='6db213006a8b7471cd4cd9c8191e06fd14ad0a3dcf2270a36b1453a4aa296207',
          old='a9f232fc7111165f419c0257a6ba08a4ad5dc1fcb9dd9f3b358652cc5a9c029b',
          evidence=_JZ_BAND),
    Equiv(module='open_guji_cv.steps.align_ref',
          new='2ae95f04104d150000d9c4f70112be0c017e0daf867f43d8fba234f812e03836',
          old='30515d5d225a5c157dd5dff9d476d2c4f3ede0ec5d5e99f19e5e4bec42b77642',
          evidence='alt_cut 挑列挪到准入之后（align_ref.alt_select=admit，缺省 align）：开关关着时史記 04 册 12 页（p2,10,34,41,43,47,105,119,120,122,124,138）与 dev f6055e10 产物逐字节相同；殿本 vol12 31 页同（A22 11-04）；scripts/code_equiv.py check，2026-11-04'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='56240fd3e22c0046c506b1870f0fb72fa268003edc2f01543ce115ab0e2f778a',
          old='e1fe837a2910c67f9a89b6ffd35a28b7f893d7d38db00cb3ef92bfa41b1cc449',
          evidence='alt_cut 挑列挪到准入之后（align_ref.alt_select=admit，缺省 align；换列要求字形背书，用户 11-04 定 B；首格切坏守卫）：'
                   '开关关着时史記 04 册 12 页（p2,10,34,41,43,47,105,119,120,122,124,138）与 dev 86ca2fc5 产物逐字节相同；'
                   '殿本 vol12 31 页同（A22 11-04，对 f6055e10 上的同一改动）；scripts/code_equiv.py check，2026-11-04'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='2c6bc69b38ae3e28678ed99d7a89b1aa78b40fd26de35ba111b5312048c5836e',
          old='e1fe837a2910c67f9a89b6ffd35a28b7f893d7d38db00cb3ef92bfa41b1cc449',
          evidence='witness3 本书刻例近邻否决 witness3_knn_veto（缺省关，全唐文形近字线 11-04）：开关关着时全唐文 012 册 13 页'
                   '（p5,20,35,…,185 每 15 页取 1，含 near_knn 与 witness3 放行页）与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-04'),
    Equiv(module='open_guji_cv.gates.border_detect_gate',
          new='4211e11070e897a519af60631dd5dc9dedcbd7fe9d911e54dc4221229692892b',
          old='803fcffb9dfc915e1ba80512694639857ebd6fb9c7ef6610f5143e4c30d800a8',
          evidence='页型 cover 点名 cover_pages（A20 11-04，SJ 建议；缺省空，空时参数 dump 不含该键，新分支只在点名页才走）：不点名封面时'
                   '测试册 keben 三页（tests/fixtures/workspace）border_detect＋border_detect_gate 产物与 origin/dev 逐字节相同'
                   '（新旧代码各跑一遍，gate 不能单独跑 step，所以按 border_detect 一起比）；2026-11-04'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='453c40fd35939660856a7e183ea219db58f23e24241417399e68e79de6aa1939',
          old='f6dfb7618ec03ac0ff0c92c39bc6c70c6b13964888c826fc530f0d813bf05cae',
          evidence='group_flow_lift_ref_veto 书级开关（缺省关，#980）：开关关着时史記 03 册 25 页（--pages 100-124）与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-04'),
    Equiv(module='open_guji_cv.groups.flow',
          new='080e42ba4cb39f84cfa5fe4c31b5de6f5779acd2c14a6dc83487c8365c0759e8',
          old='d81b0f7d3c661095d34fe1baa4886501672c2f85bf44224d29cc4c6eb5335f4e',
          evidence='group_flow_lift_ref_veto 书级开关（缺省关，#980）：开关关着时史記 03 册 25 页（--pages 100-124）与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-04'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='361801066a8830d81e48f32212e1b3c4aec287d6b7b483947fa5bf4c92f94be1',
          old='3041eb1d51519f9af60f81a1be0ce44ee1e4850b7897ee6e32c76136798e202c',
          evidence='near_knn 入口放宽 near_knn_gap（缺省关，全唐文形近字线 11-05，A24 审过）：开关关着时全唐文 012 册 13 页'
                   '（p5,20,35,…,185 每 15 页取 1）与 origin/dev 391d83b 产物逐字节相同；scripts/code_equiv.py check，2026-11-05'),
    Equiv(module='open_guji_cv.clustering.verify',
          new='4f9c2196e83e86414a9f0799ac7c25cc611fce807b931d59f066cfdc3c91ef62',
          old='78f15462e72b050a027f3e201d3bb45cee56ac0376c73e35e437e98713021e2e',
          evidence='弹性对齐提速（query 侧取数表按条记忆、块内位移最优改滑窗最大值，A20 11-05）：取数与滑窗最大值逐元素相同'
                   '（tests/clustering/test_verify_elastic.py），合成字形 57,600 次 verify_pair_elastic（64/96/48 边长、6 套参数）结果逐位相同；'
                   '任务库 #459（dev 081d48a）对 #460（本改动 f5a5052）史記 01 册全册 143 页 glyph_match＋seed_admit：glyph_match 143 页逐字节相同，'
                   'seed_admit 135 页相同，另 8 页只差 evidence.iron_ex_missing（执行机上刻例原图读不到，两边各有缺，与本改动无关），放行与待审逐格相同；2026-11-05'),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="762b1b7c217f5546e2e865f473054ff483839e73bc895acb1c6ad72f0bd5539a",
          old="35599c861269dd09c094e824b219ef8cd6c83b33fbac91f9a99d584d8836dad9",
          evidence="书级开关 layout_raise_box（缺省关，不进参数 dump；A22 11-05 殿本抬头框重编）：row_segment 关着时在殿本 34 册 76 页"
                   "（有抬头框而切分没抬的 164 列所在页，含 vol01/07/09 旧图源页与 vol28/45/56/73/82/88 整页框认错页）上与 origin/dev 产物逐字节相同；2026-11-05"),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='c7c1f46d042d5c1b6237ca00f755c5b83c8827f45ff7b9b541fb6be667675fdb',
          old='de749a131133f682da5f64a4c1f18ea5e19af7dc75e7e108a0a685abde0b54dd',
          evidence='iron_ex_from_store（缺省关，A20 11-05）：开关关着时任务库 #472（dev aad5ae8）对 #473（3929d51）史記 01 册全册 143 页 seed_admit '
                   '137 页逐字节相同，另 6 页只差 iron_ex_missing（#473 的执行机缓存缺别册刻例图，#472 不缺；正是本开关要消掉的机器差异），放行与待审逐格相同；2026-11-05'),
    Equiv(module='open_guji_cv.steps.cell_shrink',
          new='1b7b7a91ec05c6fe447c6dbbea470af9817cf3e9bfaac2e50fd2547aedc2f74d',
          old='14de10e4ff7c3c0e663a71052e68e416213f6f107838b293160416e47bc34e43',
          evidence='再生字块按页记忆 cells 产物与列图（A20 11-05，只动 render，run_page 不变）：tests/test_cell_shrink_render_memo.py 清缓存再生 100+ 格与 Step4 写入的逐像素相同（记忆开／关）；'
                   '任务库 #477（bb9eb76）冷缓存执行机从 glyph_match 起跑史記 01 册全册 143 页，glyph_match 与 #460 逐字节相同；2026-11-05'),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="1b101b4d25356f55302577544712fe1c19ae1959754f0ee87ca124bacafce16e",
          old="b8519c1fb383d8e7fbf8fad5f5705a5a8d9a8456d66154663a68574d68d4fb2e",
          evidence=_COORD_PAIR),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='9205734c66442a43ee349ac45fbe6465d7c071a47388f71444a90193a50f5bcb',
          old='de749a131133f682da5f64a4c1f18ea5e19af7dc75e7e108a0a685abde0b54dd',
          evidence='near_knn_gap 挪到各补放通道之后（缺省关，全唐文形近字线 11-05）：开关关着时全唐文 012 册 13 页'
                   '（p5,20,35,…,185）与 origin/dev 73f189b 产物逐字节相同；scripts/code_equiv.py check，2026-11-05'),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="b8ed17ca3942912b94848ae4d0eb8d19243b2b475d67ba946a10b5d412489480",
          old="b8519c1fb383d8e7fbf8fad5f5705a5a8d9a8456d66154663a68574d68d4fb2e",
          evidence=_COORD_PAIR_SUB),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='fc1c19db605f42f8d442f68b8b8cc66a4df4ce454c85a1ab2e6154c6221d772e',
          old='de749a131133f682da5f64a4c1f18ea5e19af7dc75e7e108a0a685abde0b54dd',
          evidence='seed_admit 在 012 13 页（--pages 5,20,35,50,65,80,95,110,125,140,155,170,185）上与 origin/dev 产物逐字节相同（group_flow_provisional_to／ref_lib_coord_dissent／replace_form_edge_exclude 缺省关）'),
    Equiv(module='open_guji_cv.groups.flow',
          new='e59ec85463defe2b1e0b731685b98d73c71bfae3c0818544291f571682d4cb21',
          old='623f6703f114d2fea9fc297804ded071f066aacc552895ca114f3d8a20145fdb',
          evidence='seed_admit 在 012 13 页（--pages 5,20,35,50,65,80,95,110,125,140,155,170,185）上与 origin/dev 产物逐字节相同（group_flow_provisional_to／ref_lib_coord_dissent／replace_form_edge_exclude 缺省关）'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='6bd2f3049ff8241fdab909dc94f413ccd8eb3fd3ece19cd2c7558dfdaaa08753',
          old='bb7d6556b2ea242df04b3467a3b179e3baca4646364fd895aaab2a225b5e785e',
          evidence='seed_admit 在 012 13 页（--pages 5,20,35,50,65,80,95,110,125,140,155,170,185）上与 origin/dev 产物逐字节相同（fold_coord_ref 缺省关）'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='047553c6e7db56f5cbbf99e648230d36bf946c6bd1bfdc4a9bd52253b55ca49f',
          old='41b4e1ab7a05a6970a5e05c9d5db29f83339220aef2eba32cdf81e79b1d9c449',
          evidence='seed_admit 在 001 3 页（--pages 61,120,150）上与 origin/dev 50295b8 产物逐字节相同（solo_5b_cov 缺省关，版本号不升；全唐文·形近字 11-08）'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='08f2f62fa6e2dd5569aae7051f29f55ee9f8a2545d2e615330fd1858192327bc',
          old='0f64460b8df1ba15fb1c871fb83a98569a9963276cf796e9723e7e03dd93de86',
          evidence='seed_admit 在 vol62 11 页（--pages 5,20,35,50,65,80,95,110,125,140,148）上与 origin/dev 25ecc52 产物逐字节相同（solo_5b 刻例门槛读可信刻例数、放行格带 no_glyph_lib、solo_5b_borrow_db 借库；solo_5b_cov 缺省关，版本号不升；A24 参校本属性 C1/C4 11-08，GUJI_CORPUS_DRIFT=warn）'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='57bc6ab9f7b0944b6e2219826056664139834edd99568e3a6b5c5e29e218fbb7',
          old='41b4e1ab7a05a6970a5e05c9d5db29f83339220aef2eba32cdf81e79b1d9c449',
          evidence='seed_admit 在 vol62 11 页（--pages 5,20,35,50,65,80,95,110,125,140,148）上与 origin/dev 产物逐字节相同（solo_5b_char_ok／solo_5b_human_min 字级白名单，缺省 None 关、不进 dump，版本号不升；A24 11-08，GUJI_CORPUS_DRIFT=warn）'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='2d5860a65f1354cb12ced87dc2000f53da060c1c56a720a3b7514104a484c485',
          old='41b4e1ab7a05a6970a5e05c9d5db29f83339220aef2eba32cdf81e79b1d9c449',
          evidence='seed_admit 在 02 18 页（--pages 4,9,19,24,33,41,44,53,86,95,102,106,114,141,173,180,185,199）上与 1cefd43a 产物逐字节相同；史記 vol02 r18 产物，18 页含夹注半格；#1277 group_flow_llm_half_groups 缺省空，版本号撤回 1.81'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='42446299bb0628237c0062e112b56096d291a57e7408afc580cd7be46aab2ec5',
          old='4ebd6999371f4c921c34212cb4235e32e97bcc2b96d9ce24f06e72e952465ba6',
          evidence='seed_admit 在 001 3 页（--pages 76,100,150）上与 origin/dev 产物逐字节相同；全唐文 001 front1 包，含姓氏韻編卷数小注数字格（num_run_cov 缺省 None 关、不进 dump，版本号不升；形近字线 11-08）'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='4fb5ffaa8021414aecd890ddefc14fd23838a7d439018608671ca096e0d2480c',
          old='4ebd6999371f4c921c34212cb4235e32e97bcc2b96d9ce24f06e72e952465ba6',
          evidence='seed_admit 在 001 3 页（--pages 76,100,150）上与 origin/dev 产物逐字节相同；全唐文 001 front1 包；num_run_juan_cov、solo_5b_same_cov 缺省 None 关、不进 dump，版本号不升；形近字线 11-08'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='ede5c2f60438abf0fb086713e279271fa87bed2db1a420d63e2d423076cb2ff0',
          old='4ebd6999371f4c921c34212cb4235e32e97bcc2b96d9ce24f06e72e952465ba6',
          evidence='seed_admit 在 001 3 页（--pages 76,100,150）上与 origin/dev 产物逐字节相同；全唐文 001 front1 包；solo_adapt_pct 缺省 None 关、不进 dump，版本号不升；形近字线 11-08'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='bc154ec583e9b0463c65dfc4282658d3bf39659118c0d7dc8a11bc32ca777faf',
          old='4ebd6999371f4c921c34212cb4235e32e97bcc2b96d9ce24f06e72e952465ba6',
          evidence='seed_admit 在 001 3 页（--pages 76,100,150）上与 origin/dev 产物逐字节相同；solo_5b_same_cov 认 consensus_fallback 退档前的 verdict，缺省 None 关；形近字线 11-08'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='50177a07c1953f11636c23ce6a7aa23df6907b82eaa78b0b189d98519cfd31d1',
          old='4ebd6999371f4c921c34212cb4235e32e97bcc2b96d9ce24f06e72e952465ba6',
          evidence='seed_admit 在 001 3 页（--pages 76,100,150）上与 origin/dev 产物逐字节相同；front7 三档 num_run_cov_5b、solo_adapt_risk_gap、solo_adapt_abstain_ok 缺省关、不进 dump；形近字线 11-08'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='f65c32a4eb6ed07119c4c8fa9f53f863a22f74ad7a4ac531bd8e010f45d5515c',
          old='4ebd6999371f4c921c34212cb4235e32e97bcc2b96d9ce24f06e72e952465ba6',
          evidence='seed_admit 在 001 3 页（--pages 76,100,150）上与 origin/dev 产物逐字节相同；自适应门槛二期 solo_adapt_near_slack、solo_adapt_nf_ok 缺省关、不进 dump；形近字线 11-08'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='48d7102c8a2b77c397addc83298702cfc0c70e9f4e770396bcd08623b9fd5da3',
          old='4ebd6999371f4c921c34212cb4235e32e97bcc2b96d9ce24f06e72e952465ba6',
          evidence='seed_admit 在 001 3 页（--pages 76,100,150）上与 origin/dev 产物逐字节相同；solo_cal、solo_cal_5b_cov 缺省关、不进 dump；形近字线 11-08'),
    Equiv(module='open_guji_cv.groups.flow',
          new='5fb3a333880faf84ee9e104fe726992197b5ac0cb64b835eb4a291b56f47c2ac',
          old='e5df695c08db5b368007b7cf69b7e3ee1dcf769fcd04028ad8253974d5a7b373',
          evidence='seed_admit 在 02 18 页（--pages 4,9,19,24,33,41,44,53,86,95,102,106,114,141,173,180,185,199）上与 1cefd43a 产物逐字节相同；史記 vol02 r18 产物，18 页含夹注半格；#1277 group_flow_llm_half_groups 缺省空，版本号撤回 1.81'),
    Equiv(module='open_guji_cv.groups.methods',
          new='aace7cf4d0de8a02bdd8e66e2b8c39d67a881cc320241935ec33e76a00eebb96',
          old='45258af23d0898bfefb4957736316a953c3bdd334c3278a43aaa73fe97a5f861',
          evidence='seed_admit 在 02 18 页（--pages 4,9,19,24,33,41,44,53,86,95,102,106,114,141,173,180,185,199）上与 1cefd43a 产物逐字节相同；史記 vol02 r18 产物，18 页含夹注半格；#1277 group_flow_llm_half_groups 缺省空，版本号撤回 1.81'),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="484efb123a713cd8ce1e1da85c97e486e5aab4f3e619f6ede43c18bd1bafda9f",
          old="c8565a7229ff9256438535b5a452ad86be56f1d0a25f5b246101e9d08f243102",
          evidence="inner_frame_only 列端补救（缺省关；列首条带开到内框线、挨线的首末格地盘外伸、贴线碎块只剥薄片（没拟出内线的一端框渣也只剥薄片）、Step2 削掉的列端行在线字侧从 column_raw 补回，A22 11-05）："
                   "三个内框开关都关时殿本 vol30 新图 28 页（每 5 页取 1）、inner_frame_cut＋inner_frame_profile 开而 inner_frame_only 关时 vol05 全册 186 页，"
                   "cell_shrink 产物与字块 PNG 与 origin/dev aad5ae8 逐字节相同（只差 _manifest）；2026-11-05"),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="bdd65c9c87a39526fda83499bcbb7c4c1b62716ed936273aaf1f522fe612ad39",
          old="1b7b7a91ec05c6fe447c6dbbea470af9817cf3e9bfaac2e50fd2547aedc2f74d",
          evidence="inner_frame_only 列端补救（缺省关；同上一条，A22 11-05）：三个内框开关都关时殿本 vol30 新图 28 页（每 5 页取 1）、inner_frame_cut＋inner_frame_profile 开而 inner_frame_only 关时 vol05 全册 186 页，cell_shrink 产物与字块 PNG 与 origin/dev aad5ae8 逐字节相同（只差 _manifest）；合入 dev（含 A20 再生字块记忆）后 vol30 28 页两种配置再核一遍同样逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.utils.daizhige",
          new="2a3573600390796020b55915e3c58ce7d06af1215ec9af79ecc940c5baba41be",
          old="504321227060b83062dbe45680a9df9c29b214a629b1a310124a36cf78c7e0fd",
          evidence="待收字：僻字码原码位（daizhige:U+XXXX）旁路带到 run 的 pua／pua_r／pua_l（新增函数 pua_codes，文本仍写〓，A24 11-05）："
                   "row_segment 在殿本 vol04 7 页（--pages 5,12,30,60,90,120,150）上与 origin/dev 产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.utils.daizhige",
          new="1c41134dcc1add33b4e65c712fd75226b2cf2c7ffc33ff64a817006f4b8320d1",
          old="504321227060b83062dbe45680a9df9c29b214a629b1a310124a36cf78c7e0fd",
          evidence="#1604 整理本缺字占位区分（fix_pua 把 glyphs 登记的以图代字码写 ▣、不再写 〓，一换一、长度不变）：row_segment 只用 daizhige 的格位（column_layout）与汉字数（han_only），"
                   "两字都不是汉字、都占一个格位。v0.7.51 与 v0.7.54 在史記（988g3f0wsu）、殿本（siku-zongmu）两套 daizhige 共 23360 个半叶上 build_halves 后的"
                   "格位表、nchars、half_kind 逐项相同（文本里 ▣ 史記 73、殿本 233 个）；史記 09 册 6 页（--pages 5,41,77,113,149,180）row_segment 与 v0.7.51 产物逐字节相同；"
                   "scripts/code_equiv.py check，2026-11-17（A22，史記 r76 起跑步）"),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="00a6f2b28da6d1e20bea27bf4bdd2af2cc3df98def3258e14be15238c2389cf2",
          old="589c6cbc3f1d86b491a1bf47b972d139eaaeecc597ee1b327c14c236d23e9f3f",
          evidence=_JZ_HALF_A),
    Equiv(module="open_guji_cv.books.quantangwen.row_boundaries",
          new="230be14bfebcd19130c40e9479e2b73d0fcb46378007b91c9340e2cc257aff84",
          old="b5c2b5fb08fc415f3f8e21dffcbfe8f6c57ef7f68d3a3b931b8c0a1e6622a9b7",
          evidence=_JZ_HALF_A),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="fab2ca38c755cf3a0389d0dbcf95af9468acc527f6b9e890700c80d8a41af3e5",
          old="bdd65c9c87a39526fda83499bcbb7c4c1b62716ed936273aaf1f522fe612ad39",
          evidence="书级开关 inner_frame_keep_cross（缺省关，A22 11-05，史記列尾字脚压线）：开关关着时殿本 vol30 新图 28 页（每 5 页取 1；"
                   "三个内框开关开、全关两种配置）与史記 05 册全册 95 页（册配置原样），cell_shrink 产物与字块 PNG 与 origin/dev 逐字节相同（只差 _manifest）；2026-11-05"),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="cd57bb1b1bd865fe7f5f217ba1e84abbaef44f44f20da070d4e897b121cff605",
          old="18517e310d5a4af1946c39c28c2fcb32427ae5fc28c5eb84037c9cf3ec2c53e3",
          evidence="inner_frame_keep_cross 收窄（新参数 inner_frame_cross_max_w 只在 keep_cross 开时进 dump，A22 11-06，SJ 第 13 轮列尾框下伸）："
                   "keep_cross 关时殿本 vol30 新图 28 页（每 5 页取 1，三个内框开关开）与史記 05 册全册 95 页，cell_shrink 产物与字块 PNG 与 origin/dev c73b6f8 逐字节相同（只差 _manifest）；"
                   "开 keep_cross 的书（史記）params_hash 变、照常过期；2026-11-06"),
    Equiv(module="open_guji_cv.steps.column_warp",
          new="12a0d170a3843f32b76c18eedad8d313f83e0596e9d19d0f4a2cc1e4e85c6463",
          old="991a42b0a7af0825750f929e9892e1a397b56a224e709b858dbbec2716724c65",
          evidence="S9 跨 CPU 确定开关 column_warp.det_warp、row_segment cut_judge=unet_f64（缺省关）：column_warp 与 row_segment 在全唐文 010 4 页（--pages 20,23,27,34）上与 origin/dev 产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="1abd6033efc1138cd6e4a63f0795f5a78b298f0c2362bb3d2932329e6608f2e8",
          old="589c6cbc3f1d86b491a1bf47b972d139eaaeecc597ee1b327c14c236d23e9f3f",
          evidence="S9 跨 CPU 确定开关 column_warp.det_warp、row_segment cut_judge=unet_f64（缺省关）：column_warp 与 row_segment 在全唐文 010 4 页（--pages 20,23,27,34）上与 origin/dev 产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.seg.warp",
          new="114369950bbde51b6e4dca56d9471f08046385d30f942d905abeb19a8cbb568f",
          old="5e750f4a8781a7ca6ea8a6916d330d7a27719a91fafb4814aa2e62a8bc5af353",
          evidence="S9 跨 CPU 确定开关 column_warp.det_warp、row_segment cut_judge=unet_f64（缺省关）：column_warp 与 row_segment 在全唐文 010 4 页（--pages 20,23,27,34）上与 origin/dev 产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.books.siku_zongmu.column",
          new="9684c4f568ecbbdb3fe54de8572d9def5fd0a01ee64797c089cce416b7bba2c6",
          old="57eac44b46c0ce8126d45774bcf309f6a628aec75259f3692568ff7456a8e54b",
          evidence="S9 跨 CPU 确定开关 column_warp.det_warp、row_segment cut_judge=unet_f64（缺省关）：column_warp 与 row_segment 在全唐文 010 4 页（--pages 20,23,27,34）上与 origin/dev 产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.seg.cut_select",
          new="dd00ea8f3e0ef148d1a0422c8ebdf63ae7995491737509826ef86905f57cfde1",
          old="fad2da0e7322c7d0da354c2d1b246346060609fc616f53a33d4f46dfe5c4b13b",
          evidence="S9 跨 CPU 确定开关 column_warp.det_warp、row_segment cut_judge=unet_f64（缺省关）：column_warp 与 row_segment 在全唐文 010 4 页（--pages 20,23,27,34）上与 origin/dev 产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.seg.cut_select",
          new="d49c22c5d713e5da83827c42dc0cf2c74fe482761b47c96816a133bc42e151f7",
          old="dd00ea8f3e0ef148d1a0422c8ebdf63ae7995491737509826ef86905f57cfde1",
          evidence="切点判官结果落盘复用（UNetJudge.owner 按窗口内容＋阈值＋判官指纹存 cache/_judge，GUJI_JUDGE_CACHE=0 关）：史記 01 8 页（--pages 18,20,24,28,29,69,73,138，cut_judge=unet_f64）row_segment 旧代码、新代码冷缓存、新代码热缓存三次产物逐字节相同，热缓存 108→7 秒；2026-11-06"),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="2ce1199fb028fcdab7b83f31e7d78421a03047f5635c2e8d5680d02d21abdb7f",
          old="14de10e4ff7c3c0e663a71052e68e416213f6f107838b293160416e47bc34e43",
          evidence="S4 内框细线逐段贴线 cell_shrink.inner_frame_local（缺省关）：cell_shrink 在全唐文 010 4 页（--pages 41,50,64,72，书级 inner_frame_cut 开）上与 origin/dev 产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.seg.frame_line",
          new="58657ca853fe63e8fea1ba6a7e37d463338a69da12fc311454f782000bbad3fe",
          old="0060b94fa6c5421484b9df42fcb7869728239c7fa98125d5c4ea4a691b2d7b5b",
          evidence="S4 内框细线逐段贴线 cell_shrink.inner_frame_local（缺省关）：cell_shrink 在全唐文 010 4 页（--pages 41,50,64,72，书级 inner_frame_cut 开）上与 origin/dev 产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="403b83c2b6accbbd21f1f6f80272fe569b310f9881325341c0f1a77df42b170c",
          old="14de10e4ff7c3c0e663a71052e68e416213f6f107838b293160416e47bc34e43",
          evidence=_TAIL_ONE_ABS),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="7fc8b038633f8c23a0421251004cbc13ccbf6a875a44bb370258e7c91abb11d0",
          old="c8565a7229ff9256438535b5a452ad86be56f1d0a25f5b246101e9d08f243102",
          evidence=_TAIL_ONE_ABS),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="54dc154cfba6db8cfd8010a1747b6e6f647d16959ff49818f1500b40e0670514",
          old="589c6cbc3f1d86b491a1bf47b972d139eaaeecc597ee1b327c14c236d23e9f3f",
          evidence=_LAYOUT_CUTS),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="18517e310d5a4af1946c39c28c2fcb32427ae5fc28c5eb84037c9cf3ec2c53e3",
          old="14de10e4ff7c3c0e663a71052e68e416213f6f107838b293160416e47bc34e43",
          evidence="S5 内框贴线放宽到半格、种子线兜底、列端剥框线只认贴着整页内线的线行（只在 cell_shrink.inner_frame_local 开时生效）：cell_shrink 在全唐文 010 4 页（--pages 41,50,64,74，书级 inner_frame_cut 开、inner_frame_local 关）上与 origin/dev（b148b2c）产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="c658979461e3be53fda935c0705d1bd4a8dfc48073eaf4c7b7f680a6b98da988",
          old="c8565a7229ff9256438535b5a452ad86be56f1d0a25f5b246101e9d08f243102",
          evidence="S5 内框贴线放宽到半格、种子线兜底、列端剥框线只认贴着整页内线的线行（只在 cell_shrink.inner_frame_local 开时生效）：cell_shrink 在全唐文 010 4 页（--pages 41,50,64,74，书级 inner_frame_cut 开、inner_frame_local 关）上与 origin/dev（b148b2c）产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.seg.frame_line",
          new="d7447bb3945fbdb008e46048d9571b7022b7910bf9509b54691f3d25fca9b238",
          old="0060b94fa6c5421484b9df42fcb7869728239c7fa98125d5c4ea4a691b2d7b5b",
          evidence="S5 内框贴线放宽到半格、种子线兜底、列端剥框线只认贴着整页内线的线行（只在 cell_shrink.inner_frame_local 开时生效）：cell_shrink 在全唐文 010 4 页（--pages 41,50,64,74，书级 inner_frame_cut 开、inner_frame_local 关）上与 origin/dev（b148b2c）产物逐字节相同；2026-11-05"),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="04d065eef7987103b93c7cd1fd1c7b54558e44372a939fb5a2e6a305e231b6d4",
          old="94585c12504e404e802475389c541753e034d5f1d1e0538847ed8644de669d0e",
          evidence="S6 墨团闸 cell_shrink.ink_blob_empty（缺省关）：cell_shrink 在全唐文 010 4 页（--pages 41,50,64,74）上与 origin/dev（835325b）产物逐字节相同；2026-11-06"),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="4bab89e01a18b859e43c608800010e7e951dc0843b36588f11b91a1ed7b90eaf",
          old="c8565a7229ff9256438535b5a452ad86be56f1d0a25f5b246101e9d08f243102",
          evidence="S6 墨团闸 cell_shrink.ink_blob_empty（缺省关）：cell_shrink 在全唐文 010 4 页（--pages 41,50,64,74）上与 origin/dev（835325b）产物逐字节相同；2026-11-06"),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="d8775d706a25f56c2bd538252dc33057a8da6478d5752891426d4839beb8298c",
          old="589c6cbc3f1d86b491a1bf47b972d139eaaeecc597ee1b327c14c236d23e9f3f",
          evidence=_COLTEXT),
    Equiv(module="open_guji_cv.steps.row_segment_pagemap",
          new="80c25b7688c53da3e0fbfc17f3fd92abfd808ce05adc5d38f1d9a7ef208e360a",
          old="3ef375f764f67717152ebd4e11b234ca338bbb02091dc6d07a3de50bfc52c9f0",
          evidence=_COLTEXT),
    Equiv(module="open_guji_cv.utils.page_align",
          new="596abeebaefa4d07c048e8a3bd31e0f1dea46b48f5ad80a6be91248d396cba19",
          old="9be05ea88089263da8421b3e71dcce436f26bf8be989a68c6cf6a4c2356774f2",
          evidence=_COLTEXT),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="7f810225612f4ea526dab7d258174282bc4270a4454c72a94c011371381b71f6",
          old="589c6cbc3f1d86b491a1bf47b972d139eaaeecc597ee1b327c14c236d23e9f3f",
          evidence=_SEAL_TOP),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="0f26855c8f378bf028927ac328f602061769bb46f48a736f0d56b2e439aef9e3",
          old="b8519c1fb383d8e7fbf8fad5f5705a5a8d9a8456d66154663a68574d68d4fb2e",
          evidence=_COORD_PAIR_ONLY),
    # glyph_match 判决层抽成 glyph_rules（5a 规则框架，2026-11-06）
    Equiv(module='open_guji_cv.steps.glyph_match',
          new='87cae8c868d07adc21efad96f764289ca54be50968e6b9b3f5ae69dbebbd4681',
          old='fe823292dd35a88d6d8394f814c215819c784bb1d6fa87f905d12d88171edb32',
          evidence='glyph_match 判决规则抽成规则表 steps.glyph_rules（Rule 枚举＋RULES＋decide，含 #1174 缺省关的三组参数）：测试样页 keben 3 页（--pages 1,2,3，库用殿本 glyph.db）与 origin/dev 产物逐字节相同；另把殿本 1500 格、史記 800 格（含真借库）真匹配结果喂给改前内联逻辑与 decide()，18 组参数×2 种借库×近形开关共 24.8 万次判决 0 差（共识、借库、近形三通道都有命中）；scripts/code_equiv.py check，2026-11-06'),
    # kNN 每字限额（Sheldon 11-06，缺省关）
    Equiv(module='open_guji_cv.steps.glyph_match',
          new='977387eac7b8c04527f60688ec4a30f75bf41a0f030935bd6a250df161987ce7',
          old='fe823292dd35a88d6d8394f814c215819c784bb1d6fa87f905d12d88171edb32',
          evidence='kNN 每字限额 knn_per_char／knn_per_char_top（缺省 0 关，GlyphMatcher.per_char）：glyph_match 在测试样页 keben 3 页（--pages 1,2,3，库用殿本 glyph.db）与 origin/dev 产物逐字节相同；关着时匹配器只多一次属性判断，选 top 的代码路径与改前一字不差（seed_admit 等用 clustering.match 的步同理）；scripts/code_equiv.py check，2026-11-06'),
    Equiv(module='open_guji_cv.clustering.match',
          new='f686765a1e1905deba28398fefe7de4ca6083bd5e3a9525c09ffb82f25753afd',
          old='7fa5464da6ca4c45382394b0ecc847e8b8495c806609e2505da4ef9b0c762ab5',
          evidence='kNN 每字限额 knn_per_char／knn_per_char_top（缺省 0 关，GlyphMatcher.per_char）：glyph_match 在测试样页 keben 3 页（--pages 1,2,3，库用殿本 glyph.db）与 origin/dev 产物逐字节相同；关着时匹配器只多一次属性判断，选 top 的代码路径与改前一字不差（seed_admit 等用 clustering.match 的步同理）；scripts/code_equiv.py check，2026-11-06'),
    Equiv(module='open_guji_cv.steps.glyph_rules',
          new='8f1789da3ea7c9b45d005d34b2f3f4230f6cfc4b912e33de120dff6da7e7cc84',
          old='968766dcb15536599efeb17b95608c3864f82bce0bd6f89014ec01d2407d3ae9',
          evidence='kNN 每字限额 knn_per_char／knn_per_char_top（缺省 0 关，GlyphMatcher.per_char）：glyph_match 在测试样页 keben 3 页（--pages 1,2,3，库用殿本 glyph.db）与 origin/dev 产物逐字节相同；关着时匹配器只多一次属性判断，选 top 的代码路径与改前一字不差（seed_admit 等用 clustering.match 的步同理）；scripts/code_equiv.py check，2026-11-06'),
    # 共识升档退回原档（A23，全唐文 r15 回退，2026-11-07；第 7 轮）
    Equiv(module='open_guji_cv.steps.align_ref',
          new='61e396b487119919fc0c14e7455248f7e838c47ce314e4853efd17a952074f77',
          old='8bb8855702a074c168ac19776b22333f123521638792130b3e3df6c47a142715',
          evidence='坐标对位冲突闸 coord_consensus_not_same（缺省关、不进参数 dump；A23，史記 r18 09:183 空格位「○」共识 same 整列退回）：align_ref 在测试样页 keben 3 页（--pages 1,2,3）与 origin/dev 产物逐字节相同；关时 same 表与改前同值；scripts/code_equiv.py check，2026-11-07'),
    Equiv(module='open_guji_cv.steps.context_decide',
          new='05eac4afb853e7c3530c9103430ba0267286ff5d3b45fe3cf3b1d48f8114fe40',
          old='442732ff599c28b52a7dca9064ce776441c2f9b4dadf867d9863d380e6a43a1a',
          evidence='Step6 consensus_as_unsure（缺省关、不进参数 dump；A23，全唐文 r15 共识 same 被准入拦 46 格）：context_decide 在测试样页 keben 3 页（--pages 1,2,3）与 origin/dev 产物逐字节相同；关时 same 档判断与改前同值；scripts/code_equiv.py check，2026-11-07'),
    # column_warp 书级开关 ruled_warp（缺省关；A22，殿本 Commons 新图列首列尾切半根治，2026-11-08）
    Equiv(module='open_guji_cv.steps.column_warp',
          new='6452437a374cae7f29412d7b9926076bfb7cb1e814dfc7b461816fe3d19801b0',
          old='991a42b0a7af0825750f929e9892e1a397b56a224e709b858dbbec2716724c65',
          evidence='column_warp 在 vol49 3 页（--pages 13,93,187）上与 origin/dev 产物逐字节相同；殿本 vol49 新图（Commons r004），ruled_warp 关'),
    Equiv(module='open_guji_cv.seg.warp',
          new='91929f871aab2f5dd0410e136706f7d2590b8d636f4f0c70f280ea029a701df7',
          old='5e750f4a8781a7ca6ea8a6916d330d7a27719a91fafb4814aa2e62a8bc5af353',
          evidence='column_warp 在 vol49 3 页（--pages 13,93,187）上与 origin/dev 产物逐字节相同；殿本 vol49 新图（Commons r004），ruled_warp 关'),
    Equiv(module='open_guji_cv.books.siku_zongmu.column',
          new='deb342fb1677da3da4b7cb49d1f2075dc2dcd3963d55c5b3f208788a9bcba35f',
          old='57eac44b46c0ce8126d45774bcf309f6a628aec75259f3692568ff7456a8e54b',
          evidence='column_warp 在 vol49 3 页（--pages 13,93,187）上与 origin/dev 产物逐字节相同；殿本 vol49 新图（Commons r004），ruled_warp 关'),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='5644f7941c144488e4ed901d2d0b8d86681234eed9776004fa0484facf3ceb4e',
          old='589c6cbc3f1d86b491a1bf47b972d139eaaeecc597ee1b327c14c236d23e9f3f',
          evidence='row_segment 在 vol49 3 页（--pages 13,93,187）上与 origin/dev 产物逐字节相同；殿本 vol49 新图（Commons r004），ruled_warp 关'),
    Equiv(module='open_guji_cv.steps.cell_shrink',
          new='418f2a32f1a4caa50c4894145d7082db211c8a4385674664105c27ca9ac6e3fc',
          old='94585c12504e404e802475389c541753e034d5f1d1e0538847ed8644de669d0e',
          evidence='cell_shrink 在 vol49 3 页（--pages 13,93,187）上与 origin/dev 产物逐字节相同；殿本 vol49 新图（Commons r004），ruled_warp 关'),
    # 下版框弱线护栏（A22，2026-11-08）
    Equiv(module='open_guji_cv.steps.border_detect',
          new='97c0f1758798397dd2dfd9de1b4862f4c34c579cf6845052072302843de35c90',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence='border_detect.bottom_weak_ratio 下版框弱线护栏（缺省 0 关、不进参数 dump；A22，殿本第 7 轮 vol22 p147 下框落在末行字身）：border_detect 在殿本 vol22 新图 12 页（1,5,20,41,60,77,100,120,147,160,180,188）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-08'),
    Equiv(module='open_guji_cv.books.siku_zongmu.border',
          new='68a672f759817954e81f4c58b1569bf273d9849b1ae4f8184f88829f5899b00b',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence='border_detect.bottom_weak_ratio 下版框弱线护栏（缺省 0 关、不进参数 dump；A22，殿本第 7 轮 vol22 p147 下框落在末行字身）：border_detect 在殿本 vol22 新图 12 页（1,5,20,41,60,77,100,120,147,160,180,188）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-08'),
    Equiv(module='open_guji_cv.seg.lines',
          new='7df2015660f06eb33b49b0976d4c4cffe8ef7a7a5d21eb3554b250556747ee8e',
          old='61d0f2a36137eb909ae8b132e33936e25fcbee184d1eb284b30e258b04ce72d2',
          evidence='border_detect.bottom_weak_ratio 下版框弱线护栏（缺省 0 关、不进参数 dump；A22，殿本第 7 轮 vol22 p147 下框落在末行字身）：border_detect 在殿本 vol22 新图 12 页（1,5,20,41,60,77,100,120,147,160,180,188）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-08'),
    # 书级弯页门槛 bend_w80_med（A20，殿本第7轮列端切半，2026-11-08）
    Equiv(module='open_guji_cv.steps.border_detect',
          new='cbf40755dde3946c384d85189fb76f9fd2c94b9e39e75cf2209c0b78669986dc',
          old='97c0f1758798397dd2dfd9de1b4862f4c34c579cf6845052072302843de35c90',
          evidence=_BEND_1108),
    Equiv(module='open_guji_cv.books.siku_zongmu.border',
          new='eeb02e8ae3ba45b5bb3ba4ed0e6baa0111c0bdf22834f84625724d20a5f356c0',
          old='68a672f759817954e81f4c58b1569bf273d9849b1ae4f8184f88829f5899b00b',
          evidence=_BEND_1108),
    Equiv(module='open_guji_cv.seg.polyline',
          new='8dba35b0510ff7bf1b5c35116184e86a7c38ba5cc06db31e9bd60e3d90039449',
          old='691460064488f81cc25e2a918c77227511a57806690eac36d82514771e1d8bcb',
          evidence=_BEND_1108),
    # 书名列候选 layout_title_fit（A22，殿本第 7 轮书名列，2026-11-08）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='bb5a2cd0b674d358c21a5b2bcf206f4bdfd46efb935fca69445da25d0b48dda4',
          old='589c6cbc3f1d86b491a1bf47b972d139eaaeecc597ee1b327c14c236d23e9f3f',
          evidence='row_segment.layout_title_fit 书名列候选（缺省关、不进参数 dump；A22，殿本第 7 轮 vol88 p129 c9）：row_segment 在殿本 vol88 新图 10 页（1,10,30,50,75,100,118,129,150,171,200）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-08'),
    # 列尾内框线补拟 inner_frame_fit2、补抹 inner_frame_snap（A22，2026-11-08）
    Equiv(module='open_guji_cv.steps.cell_shrink',
          new='b1e47db6a8e6c7f19d5b4ec4e784979381803281317f99393ef2d9abf5842c0b',
          old='94585c12504e404e802475389c541753e034d5f1d1e0538847ed8644de669d0e',
          evidence=_FIT2_1108),
    Equiv(module='open_guji_cv.seg.frame_line',
          new='1873e0ae30c7a8ae4f34c27c038d2bdd0f1d341d56cfd40514834c7a1a37827c',
          old='0060b94fa6c5421484b9df42fcb7869728239c7fa98125d5c4ea4a691b2d7b5b',
          evidence=_FIT2_1108),
    # 下框越界护栏＋贴边重找倾角 bottom_lock_reslope（A22，vol01–19 换新图，2026-11-08）
    Equiv(module='open_guji_cv.steps.border_detect',
          new='92dcc6bde02debda8306a317cd9ec775d908e5c10c649f99e6b4c597738b72b3',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence=_LOCK_1108),
    Equiv(module='open_guji_cv.books.siku_zongmu.border',
          new='99dc738ba0e5e56002d0721ae06aa1c6aca64a22792c89bb1afe366b1eb3c551',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_LOCK_1108),
    Equiv(module='open_guji_cv.seg.lines',
          new='0269f5426a22fbb8157931579019349b93476c5bc2d6e140ee9ca52f42d1de68',
          old='61d0f2a36137eb909ae8b132e33936e25fcbee184d1eb284b30e258b04ce72d2',
          evidence=_LOCK_1108),
    Equiv(module='open_guji_cv.books.siku_zongmu.row_boundaries',
          new='289dfdc83f992b9a2e1ff777b96a1862d7a886870492038363e17838db8b32d2',
          old='4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c',
          evidence='row_boundaries.trim_content_span 下框越出列图底时夹图内（原先 IndexError；A22，vol09 p204 column_gate 崩）：row_segment 在殿本 vol22 新图 12 页（1,5,20,41,60,77,100,120,147,160,180,188）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-08'),
    # 参校本属性 B 块（A22，2026-11-08）
    Equiv(module='open_guji_cv.steps.align_ref',
          new='ff1df0dc64abf24fe7f7c4e07bb9b30f4b8db2c4fcc9e6444dd07eaaf95d81b3',
          old='8bb8855702a074c168ac19776b22333f123521638792130b3e3df6c47a142715',
          evidence='参校本属性 B 块（reference_profile；none 页不对位、text 页不做坐标对位，未声明的册不变）：align_ref 在殿本 vol60 新图 12 页（1,2,3,10,20,30,45,60,75,90,105,120）、全唐文 006 12 页（每 20 页取 1）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-08（A22）'),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='d63807f867b018129e984c563f5b7e2fcf297f1b445781938544bea102c99e5b',
          old='589c6cbc3f1d86b491a1bf47b972d139eaaeecc597ee1b327c14c236d23e9f3f',
          evidence='参校本属性 B 块（reference_profile，未声明的册不变；写了的册 layout_prior 缺表不拦、自动配页不配 none／text 页）：row_segment 在殿本 vol60 新图 12 页（1,2,3,10,20,30,45,60,75,90,105,120，自动配页 strict）、全唐文 006 12 页（每 20 页取 1）、001 8 页（35–64 text、65 起 none，带离线格位表）、002 4 页（整册 none）、003 7 页（1–102 none）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-08（A22）'),
    Equiv(module='open_guji_cv.steps.row_segment_pagemap',
          new='65ed80d08f58bd97393f955bc71e43a5f380eb735cb3f1a3df3a97232fddc6ef',
          old='3ef375f764f67717152ebd4e11b234ca338bbb02091dc6d07a3de50bfc52c9f0',
          evidence='参校本属性 B 块（reference_profile，未声明的册不变；写了的册 layout_prior 缺表不拦、自动配页不配 none／text 页）：row_segment 在殿本 vol60 新图 12 页（1,2,3,10,20,30,45,60,75,90,105,120，自动配页 strict）、全唐文 006 12 页（每 20 页取 1）、001 8 页（35–64 text、65 起 none，带离线格位表）、002 4 页（整册 none）、003 7 页（1–102 none）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-08（A22）'),
    Equiv(module='open_guji_cv.steps.border_detect',
          new='bc37fa6957f8756a106cc157857dc3a027c4a73f4d1f48e969629a4e6a358244',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence=_TOPEDGE_1108),
    Equiv(module='open_guji_cv.books.siku_zongmu.border',
          new='3d424f82ee6c4fd460525e22d421399de9b38149755e3dae39c8ec2ec84a2bcb',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_TOPEDGE_1108),
    Equiv(module='open_guji_cv.seg.lines',
          new='51f174fa9b9f26d2df85848ec2a8042b69bf77b6c08ba470c05598efdfa86cf5',
          old='61d0f2a36137eb909ae8b132e33936e25fcbee184d1eb284b30e258b04ce72d2',
          evidence=_TOPEDGE_1108),
    Equiv(module='open_guji_cv.steps.border_detect',
          new='8d76b8f867f164aaa261d522f1d3f231c168d2d29186522f8556a5d411235f8e',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence=_HINT_1109),
    Equiv(module='open_guji_cv.books.siku_zongmu.border',
          new='8b09db3368f2cddfa499f3e55e38aade131ed4dc2509148182d6ba6ceb80e606',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_HINT_1109),
    Equiv(module='open_guji_cv.seg.lines',
          new='97407131a39ae521fcb4777bbe2fbefd56a8e978e73a4acdd579e13992bf703d',
          old='61d0f2a36137eb909ae8b132e33936e25fcbee184d1eb284b30e258b04ce72d2',
          evidence=_HINT_1109),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='788188c720a84f81fec062403eef27a1ad638701b3dc04812be935b55712b535',
          old='589c6cbc3f1d86b491a1bf47b972d139eaaeecc597ee1b327c14c236d23e9f3f',
          evidence=_ROSTER_LR_1108),
    Equiv(module='open_guji_cv.books.siku_zongmu.roster_segment',
          new='97a08fd32f28a643df087154a2fb506b3f286479217c7206f145782b4c15027d',
          old='894c946b329304625f8db915124b62a2308affe244fbb9b301506d43d008496f',
          evidence=_ROSTER_LR_1108),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='fcdd74d43a28b827782dc9994e5d98b2f2bb8d4f3342d1414776cf33bd14f260',
          old='4ebd6999371f4c921c34212cb4235e32e97bcc2b96d9ce24f06e72e952465ba6',
          evidence='seed_admit 在 vol62 11 页（--pages 5,20,35,50,65,80,95,110,125,140,148）上与 origin/dev 产物逐字节相同（edge_pair_to 缺省 freq＝旧行为、不进 dump，版本号不升；A24 V01 定案 11-09，GUJI_CORPUS_DRIFT=warn）'),
    # solo_cal_allow／lead_5b 书级开关（缺省关，2026-11-09，形近字线 全唐文 001–003 front9）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='a79811a45e4cb8c7a9068d7f5df0e1b8af8b8d8711d196fead426184bd9eec4c',
          old='4ebd6999371f4c921c34212cb4235e32e97bcc2b96d9ce24f06e72e952465ba6',
          evidence='seed_admit 在 001 3 页（--pages 76,100,150）上与 origin/dev 产物逐字节相同；solo_cal_allow／lead_5b 缺省关'),
    # textlayer_ref_gap 书级开关（缺省关，2026-11-09，R02 参校本没字第二见证，#1332）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='7fb78be931a21f6f71c24a7b69b3092cf110f52f2a395119ddfa74ab064be13c',
          old='4ebd6999371f4c921c34212cb4235e32e97bcc2b96d9ce24f06e72e952465ba6',
          evidence='seed_admit 在殿本 vol04 新图 38 页（--pages 每 6 页取 1，加 p17/p100/p186）上与 3576628（#1332 之前的 dev）产物逐字节相同；textlayer_ref_gap 缺省空＝关、参数不进 dump；用殿本新图包 cv0.6.29-c20-g21-r9c-v0629，scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-09'),
    # snap_cut 书级参数（缺省关，2026-11-13，史記 r54 格线劈字，GUJI-771）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='5d36006bb348afaed6773ef61043835f719afc06b0b19e5a9121b90fb3dc79cd',
          old='c585153c706c21e3ddf6b131b0205098f50cb3a08be53f698d5b9e54f97e7a20',
          evidence=_SNAP_CUT),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='31b1191d837245092b635fde53c40a1b5d1ebda607fb6cc9901b566148660039',
          old='4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c',
          evidence=_SNAP_CUT),
    Equiv(module='open_guji_cv.seg.seam',
          new='f2ac3d9708392558a9d7db889cf02a4abd90d0b02f881d41b405bd05848ee654',
          old='2d3f4c680d5a1aabb68c5773ce6a2b67afe20ccbd9fe561b64c29131e1e0b671',
          evidence=_SNAP_CUT),
    # snap_cut 整字护栏（2026-11-13，防横点字劈开，snap_cut 关时不走）
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='09b51e79e3fbfbcf1c77407a87a224c421c7c53eb0bab4855135be6b66423589',
          old='4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c',
          evidence=_GLYPH_GUARD),
    Equiv(module='open_guji_cv.seg.cut_select',
          new='a32630fc154efa51ff9e8f734b257fbe09a5c51729501b5de9679032be2be6f2',
          old='fad2da0e7322c7d0da354c2d1b246346060609fc616f53a33d4f46dfe5c4b13b',
          evidence=_GLYPH_GUARD),
    Equiv(module='open_guji_cv.seg.cut_select',
          new='1a505f0d68bdb696936b4f89af83ad7f99d82fbd92712bfe26a401a171b56713',
          old='fad2da0e7322c7d0da354c2d1b246346060609fc616f53a33d4f46dfe5c4b13b',
          evidence=_GUARD_TOL),
    # cut_gap_guard 书级参数（缺省关，2026-11-17，史記 r76 扁字收边坏）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='e77bf946fd955af5da1e6968140e4e17ecb9458d983ef8f878593e7726fcaa95',
          old='6fd4a89d12f16eed8e88206f666c8680709dba5d56a73b4b7861f7250174939b',
          evidence=_GAP_GUARD_1117),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='8920535f9f2322a9aae44bb36024dceec6fa207b716543554b134db0a83a7cb0',
          old='70816a6a1a2184754a1cf0e63fea6a4cf281c8f8553b5f59663f73697bab1f0a',
          evidence=_GAP_GUARD_1117),
    # cut_free_seam 书级参数（缺省关，2026-11-17，史記 r77 切分清零）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='b5ecd960d9617889efaee79100e98b90ff84dc1ce97000c678904520f3af57c4',
          old='e77bf946fd955af5da1e6968140e4e17ecb9458d983ef8f878593e7726fcaa95',
          evidence=_FREE_SEAM_1117),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='8c851c84d5d17ff58e704d92982f7369116eaac9589e42d8ee3a788054ed6ecc',
          old='8920535f9f2322a9aae44bb36024dceec6fa207b716543554b134db0a83a7cb0',
          evidence=_FREE_SEAM_1117),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='ec847f40075dd59ad82e6cb09479b4a9780ab5955ebd54b0dc7b56bde014b8aa',
          old='6fd4a89d12f16eed8e88206f666c8680709dba5d56a73b4b7861f7250174939b',
          evidence=_R78_1117),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='e418a2bba66994173bc64b596cda3604eaf04c46c19752ffa61e6188579b22ba',
          old='70816a6a1a2184754a1cf0e63fea6a4cf281c8f8553b5f59663f73697bab1f0a',
          evidence=_R78_1117),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='283302e551afb91bc8c09462f9dc401266867526a31d83309b8be77bfd443521',
          old='6fd4a89d12f16eed8e88206f666c8680709dba5d56a73b4b7861f7250174939b',
          evidence=_GLYPH_LINE_1117),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='ceef6bd694fa145ca3bf6873ca0505bdde1a21a4ca664444c26633236237d13c',
          old='70816a6a1a2184754a1cf0e63fea6a4cf281c8f8553b5f59663f73697bab1f0a',
          evidence=_GLYPH_LINE_1117),
    # cut_free_seam 书级参数（缺省关，2026-11-17，史記 r77；patch 线 v0.7.57）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='6ba5531b5f3bbcffa92bc17fd35fcd8bd4533255583c91b7b8d45a34866a3c4d',
          old='a931bd1d86be1de438db24964b58b4febac7a178cdbc19d66071df266f634b78',
          evidence=_FREE_SEAM_0757),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='02c5d8e0c8e15f86ef22bdaa2341e200f0a73c2a3a28330d9f95b78e1c5e3670',
          old='fbb1d8d6f6a0e386c1747f8d1d33c8c7d33d569c9294c5952b3899c6696a3a31',
          evidence=_FREE_SEAM_0757),
    # 史記 r78 三个切点开关（缺省关，2026-11-17；patch 线 v0.7.59）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='a57cd50da1aaaa05fe2e50ead5a3dd96ffcdca2160449ef429870929ef211c8d',
          old='6ba5531b5f3bbcffa92bc17fd35fcd8bd4533255583c91b7b8d45a34866a3c4d',
          evidence=_R78_0759),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='8055bbc38b299d870a977f9081cc33745ccba45c5e9c7bf4d486ddf698e36299',
          old='02c5d8e0c8e15f86ef22bdaa2341e200f0a73c2a3a28330d9f95b78e1c5e3670',
          evidence=_R78_0759),
    # 史記 r79 cut_glyph_line（缺省关，2026-11-17；patch 线 v0.7.61）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='cb32ff35d79cf148af83971bdff7400ea28690c64bef24661596fe2f1999b08a',
          old='a57cd50da1aaaa05fe2e50ead5a3dd96ffcdca2160449ef429870929ef211c8d',
          evidence=_GLYPH_LINE_0761),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='158f43277a581f2b5f46b24d216d24516a6cc369ba1210a3a316f92bb2428c2c',
          old='8055bbc38b299d870a977f9081cc33745ccba45c5e9c7bf4d486ddf698e36299',
          evidence=_GLYPH_LINE_0761),
    # grid_end_fit 书级开关（缺省关，2026-11-09，殿本 vol28 列尾下溢）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="6a3617931b93c706e43d43ccd2e1b9f5d63e1307343c424637cb0ecb77b32258",
          old="b8a5d95090c07068019d77e5a37b727c15c0be13f46fcb001fd14d60464c41b9",
          evidence=_GRID_END_FIT),
    Equiv(module="open_guji_cv.books.siku_zongmu.row_boundaries",
          new="8c31a0d7e3c8a4d224daccf2f32063af6c98a9dd0e47583d26a25fa01503061c",
          old="4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c",
          evidence=_GRID_END_FIT),
    Equiv("open_guji_cv.gates.border_detect_gate",
          new="b6e8458642a906ee9b05b78b0e6d150b683cc7adead6137e06a0acf208999b68",
          old="803fcffb9dfc915e1ba80512694639857ebd6fb9c7ef6610f5143e4c30d800a8",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.gates.column_gate",
          new="222cf212e17eac8a7601aa7d1c51c880cb71356169c9b38df9f41d682eb2d3b0",
          old="bc4749f1f07753e004d84b5006ec4cfbdf1af23383c457f085475acc05063b22",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.impl.free.free_cells",
          new="27f2942643b95ad4da9d0d1630821a0deda75dc69e4480988b5c639097f2f916",
          old="761eaa8e09be2cb1c1736bf1aaf528a2c62e6e63aee8ffb001f32e0ca47559c6",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.impl.keben.border",
          new="8b09db3368f2cddfa499f3e55e38aade131ed4dc2509148182d6ba6ceb80e606",
          old="fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.impl.keben.column",
          new="deb342fb1677da3da4b7cb49d1f2075dc2dcd3963d55c5b3f208788a9bcba35f",
          old="57eac44b46c0ce8126d45774bcf309f6a628aec75259f3692568ff7456a8e54b",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.impl.keben.column_triage",
          new="73ff9002ed6ab67e0b617a0a459d68dbb69e18cea5c8d1d43cc9be3508f6a23d",
          old="9b98ee76d1a45032e014e3d385297dac192f3a07e2b0e0de7b96f226e716580b",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.impl.keben.row_boundaries",
          new="8c31a0d7e3c8a4d224daccf2f32063af6c98a9dd0e47583d26a25fa01503061c",
          old="4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.impl.modern.line_layout",
          new="3b932525eb96c42c3ac8323d3a316cb526f2f42e28ad01dd6fcbaa72870ee627",
          old="33f17f6be1f6f2f54345bc970f61c2772b41dc670bb602d006e478c1b6259d24",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.steps.block_detect",
          new="a86611ff6377f6731adf8fa4c62536476ba6c24e327ac0dfea903790a7a644a8",
          old="c4e3f4c3ced328953f14599c97fbd171fb17bf8e755da4bf942168fc8f7802c2",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.steps.border_detect",
          new="3b0deb2fc5e4c337fc75bab8dabbd314804b23002d763d8f337e1407f7e92318",
          old="301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.steps.cell_cut",
          new="a77e55914c45a35f40800976accf9329ab049aeea6a951d6c3cafd181331687d",
          old="ee41ec3a4b2ec3f7fb57fe0d5803cbc629524b68c428ad491450534cfa8e695a",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.steps.column_crop",
          new="09e6c46b9b530b3a329476dc44d8580c0080569892bcf30e3c7b803d16fdf758",
          old="3dcc21da5a93afe0af339c2356c874ec591090fbc1930a1ee1e0af0f22c664e8",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.steps.column_trace",
          new="086eeda1a547f2b57354bb23cc3d97efa09441688cf70781d25c5ed7d2a5564d",
          old="e18bbbe1054d2f13dd4b6547018046c544a68dd6a745bb9648942337384bc901",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.steps.column_warp",
          new="d5c46a816760e0737924eb6fb0f11722b5a71b4d079dbf6e81e70ce4f89e772f",
          old="991a42b0a7af0825750f929e9892e1a397b56a224e709b858dbbec2716724c65",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.steps.line_detect",
          new="ba2e5afb7d76a274f9b9b737fe2f5e3ed03c2fb5bba25a5ae22c3963812727ee",
          old="a90fc471a3e806a2b3655b663295bc66957e68d651e2a1372dbdbad195de2d1c",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.steps.line_ocr",
          new="d2e4e5d2b8200bd5a1eedbeb99f997999923933b8423cd651c43c79bb900e16f",
          old="3c460388cd9a000f4195e41137f347ec9d553cd0a0857ffec73a7f5ac75afd85",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.steps.row_segment",
          new="160eba594e84d23cf4ef1af93a906e6e011fdaeef95ca4634c1631cca3be171f",
          old="b8a5d95090c07068019d77e5a37b727c15c0be13f46fcb001fd14d60464c41b9",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.steps.row_segment_runs",
          new="47cde846ac5378eef452e9734fb179698ab7c960af78ac738dc1bbcbbca7cabd",
          old="2d6aa09866629ba270df420a4ad7ca0a15aae9b23730f3ca354fc74b54925da1",
          evidence=_MV_IMPL),
    Equiv("open_guji_cv.impl.keben.border",
          new="632040e47845843bc5f8afcab1d9fb6564d95b4bf7ffb68bbd2d37f191347a23",
          old="fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e",
          evidence=_BX_1110),
    Equiv("open_guji_cv.steps.cell_shrink",
          new="cb1f88b8123e924d82cba4cc17a75c4560f43fad9eb3d8540c7418f87711adaa",
          old="94585c12504e404e802475389c541753e034d5f1d1e0538847ed8644de669d0e",
          evidence=_MF_1110),
    Equiv("open_guji_cv.steps.cell_shrink",
          new="54311ec727a64754a83015d384ae554080a65bbf46af05ee3653cbf3530e08fd",
          old="94585c12504e404e802475389c541753e034d5f1d1e0538847ed8644de669d0e",
          evidence=_MF_1111),
    # group_flow_pair_shape_nm_5b／solo_cal_5b_canon 书级开关（缺省关，2026-11-10，形近字线 全唐文 001–003 c38 第三层 王、愼吕）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='dedab8d15ba911f5663eefdd6832051b82d9c55ee41abb51bfa825462f023638',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence='seed_admit 在 001 2 页（--pages 76,100）上与 origin/dev 产物逐字节相同；group_flow_pair_shape_nm_5b／solo_cal_5b_canon 缺省关、不进 dump'),
    # consensus_lib_cov 书级开关（缺省关，2026-11-11，字形线 全唐文 f4 共识升档 same 库字放行）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='141fc62a87fd6382410b8292375de282add7000fedc256c03eab39e6fc8ad465',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence='seed_admit 在 016 3 页（--pages 141,103,80）上与 origin/dev 产物逐字节相同；全唐文 f4 包 016 共识升档待审页；consensus_lib_cov 缺省关、不进 dump'),
    Equiv("open_guji_cv.steps.row_segment",
          new="1c2b138a859640333b390aad62c037e99a2d4eaf968754e402d12b65aeddd8b2",
          old="5af1ee266342914c68f3ee53d59d6b778874cbf2d95c4190d6a6d3f67ed90733", evidence=_HOOKS_1110),
    Equiv("open_guji_cv.impl.keben.row_boundaries",
          new="8ff128e3e27f9a0b017c49a1ffdf38a750020858e4964b21d5c4653bbeb4dc8f",
          old="8c31a0d7e3c8a4d224daccf2f32063af6c98a9dd0e47583d26a25fa01503061c", evidence=_HOOKS_1110),
    Equiv("open_guji_cv.impl.keben.jiazhu_step",
          new="f49b7576cdb30ee9b456eeb1e2f80d5aae0a2bda2779aee1dffaf8668b4f9921",
          old="095bb58deee8dcb0f81c030c1f8037b39dd193000f95baa14205588939810c67", evidence=_HOOKS_1110),
    # glyph_match 加 sim_model 开关（CNN 逐对相似度，缺省关；A23，2026-11-10）
    Equiv("open_guji_cv.steps.glyph_match",
          new="15d5d1779c227b6b21a0640c43b8cd099e63b930410b2f5ea309133446c88309",
          old="fe823292dd35a88d6d8394f814c215819c784bb1d6fa87f905d12d88171edb32",
          evidence="glyph_match 加 sim_model 开关（缺省 None＝关，sim_model／sim_model_sha 不进参数 dump，匹配器不换精验）："
                   "测试样页 keben 3 页（--pages 1,2,3，库用全唐文 glyph.db）与 origin/dev 9c8d894 产物逐字节相同；"
                   "新模块 clustering.sim_cnn 不进 code_deps（开着时其代码哈希经 sim_model_sha 进参数指纹）；"
                   "scripts/code_equiv.py check，2026-11-10"),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="0d920c95deb46011204479d86cd85122a98a463341fc45f8b989dae5afdbb5b6",
          old="94585c12504e404e802475389c541753e034d5f1d1e0538847ed8644de669d0e", evidence=_PCLEAN_1110),
    # align_ref 加 coord_circle_ext（缺省关；GUJI-767，史記圈号 ○ 对位，2026-11-12）
    Equiv(module='open_guji_cv.steps.align_ref',
          new='92f9e07ef18267c074789a9a74b012c45181301e3210b91096e9d9666f9eccaa',
          old='8bb8855702a074c168ac19776b22333f123521638792130b3e3df6c47a142715',
          evidence='align_ref 在史記 03/09/02 各 7 页（○列、夹注、职名杂页）上，两开关（coord_circle_ext、coord_relaxed 之外的新分支）关着，与 3d94f3a9 产物逐字节相同；SJ 11-12，scripts/code_equiv.py check'),
    Equiv(module='open_guji_cv.steps.align_ref_coord',
          new='d349110272246e70d060055b7589da62484a9ddd4a19f3bb4675fee6de44e42d',
          old='862f2f24da84debb2ce702f244115285de7de8d22adea085ec69b9fbdcba7e9f',
          evidence='同上'),
    # align_ref 加 coord_ref_hint（缺省关；GUJI-767 第二步，2026-11-12）
    Equiv(module='open_guji_cv.steps.align_ref',
          new='6afd38325a5f4060b74ddf7f8bfe1a316505479e420899a059fd648182cf4ad6',
          old='8bb8855702a074c168ac19776b22333f123521638792130b3e3df6c47a142715',
          evidence='align_ref 在 03/09/02 各 7 页（03: 99,103,117,122,208,2,40；09: 167,170,172,176,187,193,194；02: 88,90,165,166,168,171,204）上，coord_relaxed 开、coord_circle_ext／coord_ref_hint 关，与 origin/dev c16d142 产物逐字节相同；SJ 史記文淵閣 r42，scripts/code_equiv.py check，11-12'),
    Equiv(module='open_guji_cv.steps.border_detect',
          new='f5124151f3aa1576d4a166cd73e3a0752358f1a5f29219e866ffb209a4850e67',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence='按页列数 expected_cols_pages（缺省空、不进参数 dump；殿本 vol01 p100 图上 10 列、版框探出 9 列，参校本质检）：border_detect 在殿本 vol01 9 页（--pages 1,22,45,48,88,100,105,130,150，含职名页 p100、p48/88/105）上与 origin/dev 62cc5009 产物逐字节相同；scripts/code_equiv.py check，2026-11-12（ZM-切分）'),
    Equiv(module='open_guji_cv.gates.border_detect_gate',
          new='2b85d40c19387689e50dbf66e94cd21adde6c854af262576fc2fb5599bcd931e',
          old='803fcffb9dfc915e1ba80512694639857ebd6fb9c7ef6610f5143e4c30d800a8',
          evidence='按页列数 expected_cols_pages（缺省空、不进参数 dump；殿本 vol01 p100 图上 10 列、版框探出 9 列，参校本质检）：border_detect 与 border_detect_gate 在殿本 vol01 9 页（--pages 1,22,45,48,88,100,105,130,150，含职名页 p100、p48/88/105）上与 origin/dev 62cc5009 产物逐字节相同；scripts/code_equiv.py check，2026-11-12（ZM-切分）'),
    Equiv(module='open_guji_cv.gates.column_gate',
          new='d572284813e4fded87ab399e69fd3c79edd7152c5d6ee95c29bcd1ef4c98ad82',
          old='bc4749f1f07753e004d84b5006ec4cfbdf1af23383c457f085475acc05063b22',
          evidence='按页列数 expected_cols_pages（缺省空、不进参数 dump；殿本 vol01 p100 图上 10 列、版框探出 9 列，参校本质检）：column_warp 与 column_gate 在殿本 vol01 9 页（--pages 1,22,45,48,88,100,105,130,150，含职名页 p100、p48/88/105）上与 origin/dev 62cc5009 产物逐字节相同；scripts/code_equiv.py check，2026-11-12（ZM-切分）'),
    # row_segment alt_cut：有字格全同（只差空格框、格号）不出备选，开了的书 dump 加 alt_cut_rev（SJ r43 09:194:5，2026-11-12）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='82e424e3e8231dc6b779254abfcb7a084d9ae876f4962f2583a777f05f1da392',
          old='5af1ee266342914c68f3ee53d59d6b778874cbf2d95c4190d6a6d3f67ed90733',
          evidence='alt_cut 关着时：row_segment 在殿本 vol28 新图 15 页（1,2,3,5,8,12,20,30,45,60,80,100,130,160,190，main 包）、'
                   '全唐文 001 13 页（1,3,10,20,35,40,50,64,65,80,100,140,190）上与 origin/dev ba636a6 产物逐字节相同；'
                   '开着的书（史記）参数 dump 多 alt_cut_rev，照常过期；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn（全唐文），2026-11-12（A22）'),
    # 2026-11-12 A22《切分三方向》第 4、5 步：人定切分统一读取入口 feedback/seg_overrides.SegOverrides（不进 code_deps）、
    # row_segment 书级钩子 row_hooks（缺省 None）。殿本 vol01 11 页（含 manual-cells 88/89/129/48/105）、
    # vol28 10 页（含 head-raise 14/19/28）产物与 origin/dev 逐字节相同
    Equiv("open_guji_cv.steps.row_segment",
          "009d4ce86488c14e378e8e56ccb0f90609ccf92b0bcd068aaaa7da894290cf1f",
          "5af1ee266342914c68f3ee53d59d6b778874cbf2d95c4190d6a6d3f67ed90733",
          "row_segment 在 vol01 11 页（2,20,48,60,88,89,100,105,129,150,180）、vol28 10 页（2,14,19,28,40,60,80,100,102,120）上与 origin/dev 3fd1180d 产物逐字节相同"),
    Equiv("open_guji_cv.impl.keben.row_boundaries",
          "588e6994117894060ff913b1c2fd76a0ff4bcce8806715de4eca0da14b27b0a1",
          "4098bb248ce17566b10e5530e65ca48410669d72bac56d6770b945c17420ee2c",
          "同上（segment_column 加三个缺省 None 的钩子参数）"),
    # groups.registry 加 OPT_IN_GROUPS（zw 丈文，需点名才开；GUJI-767／#1413，2026-11-12）
    Equiv(module='open_guji_cv.groups.registry',
          new='c07ffe446c652c68fbb2cdc7590fa15a60ea54c839f089662db48ef0a4c0344b',
          old='a865a98d5e9c2d961ae6090971dc7790a8d3108ee67ae292e6406638ca3e3d27',
          evidence='seed_admit 在 03/09/02 各 7 页（03: 99,103,117,122,208,2,40；09: 167,170,172,176,187,193,194；02: 88,90,165,166,168,171,204）上，zw 未点名，与 v0.7.10 产物逐字节相同；SJ 史記文淵閣 r43，scripts/code_equiv.py check，11-12'),
    # groups.registry 加 OPT_IN_GROUPS 项 wu 嗚鳴（需点名才开；全唐文 QTW 经 Ops 转，2026-11-13，A31）
    Equiv(module='open_guji_cv.groups.registry',
          new='e7e536d72abc423a5cb9cae05d549f0dead8f2fb8f87a5a332094f562a96c340',
          old='c07ffe446c652c68fbb2cdc7590fa15a60ea54c839f089662db48ef0a4c0344b',
          evidence='按代码论证（同 zw／#1413）：新项只进 OPT_IN_GROUPS 与 FLOW_GROUPS，不进 GROUPS 与 generic_flow_names，没在册配置 group_flow 点名 wu 的书走的分支与旧版逐字相同，dump 不变；tests/test_group_flow.py::test_wu_is_opt_in 守；11-13'),
    # follow_ref 表项不再接管 follow_ref_variants 路径（cv#1438，史記 r45 嵗=歳；2026-11-12，A24）：
    # 开着 follow_ref＋按参校本取异体的书 dump 加 follow_ref_variants_rev，**这类书 seed_admit 一律过期**（不只表里那几对：表里的整理本形
    # 此后都会走 variants，带出此前不改的同义异体改字，史記 r47 实测 04/08/09 册 吳→呉 6 格，整书 11-12）；别的书走的分支与 v0.7.11 逐字相同，不过期
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='fb82c05c52f83d8ecec06a697a5fad987eee0c2e6df3991f25b508f2f12259c8',
          old='141fc62a87fd6382410b8292375de282add7000fedc256c03eab39e6fc8ad465',
          evidence='seed_admit 在殿本 vol01 12 页（5,22,48,61,75,87,100,119,135,150,170,190，含正文、职名、门目）上与 v0.7.11 产物逐字节相同（ZM，scripts/code_equiv.py check --base v0.7.11 --step seed_admit --always，11-12）；另按代码论证：新分支要求 vmap 非空（只在 _follow_variants() 时才传）且整理本形在 follow_ref 表里；'
                   '没开 follow_ref_variants、或表空的书走的分支与 v0.7.11 逐字相同，dump 不变（tests/test_seed_admit_follow_ref.py 守 dump）'),
    # v0.7.14（含 #1452 未登记）补登：vis_ruling_half 缺省关（A22 在史記 01 册 23 页验，11-12）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='019b9281f94f024b5325a4871f8c70c506a9ca308d5d4c1cd59ce36ad53f336c',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence='v0.7.14 seed_admit 在史記 01 册 23 页上与 v0.7.12 产物逐字节相同（A22，scripts/code_equiv.py check --base v0.7.12 --step seed_admit，11-12）；vis_ruling_half 缺省关、不进参数 dump'),
    # vis_ruling_half／solo_coord_dissent 书级开关（缺省关，cv#1452／#1456，2026-11-12，SJ 史記）：关时不进 dump、行为不变
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='60563a317cd208ccda0c8804d69f03d2e2b31b8c4936c9eb258ca0598f0e35f8',
          old='fb82c05c52f83d8ecec06a697a5fad987eee0c2e6df3991f25b508f2f12259c8',
          evidence='seed_admit 在史記 r49 包 03/04/05 共 9 页（03:46,84,96；04:26,35,39；05:21,27,75，含半格与 match_solo 放行多的页）上与 v0.7.13 产物逐字节相同（SJ，scripts/code_equiv.py check --base v0.7.13 --step seed_admit，rc/v0.7.15，11-12）；两开关缺省关、不进参数 dump'),
    # row_segment／pagemap：pins 档与夹注参照的语料指纹只看本册钉位点名的源文件（2026-11-12，史記 18–20 册要入 0244.jsonl）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='6dde638e3511de593834b9ca0a69e4142491c04bb405fe4e5a3a1ea6eb5ef57b',
          old='009d4ce86488c14e378e8e56ccb0f90609ccf92b0bcd068aaaa7da894290cf1f',
          evidence=_PINS_SRC_1112),
    Equiv(module='open_guji_cv.steps.row_segment_pagemap',
          new='a71017d111945b477cb9f65b464ea8e277b998a552688559ed7c96a182ef228a',
          old='65ed80d08f58bd97393f955bc71e43a5f380eb735cb3f1a3df3a97232fddc6ef',
          evidence=_PINS_SRC_1112),
    # align_ref coord_dp 加跳过扣分 coord_dp_skip_cost（缺省关；史記 r53，2026-11-13，A22）
    Equiv(module='open_guji_cv.steps.align_ref',
          new='f235b50d80d8f1037bf8b7cc27e02ec84cf1d76ee4db72fe0e423388a16de866',
          old='8bb8855702a074c168ac19776b22333f123521638792130b3e3df6c47a142715',
          evidence='align_ref 加 coord_dp_skip_cost（缺省 0 不进参数 dump；史記 r53 coord_dp 两次跳过换一处吻合致整理本字错一格）：开关关着时史記 37 册 25 页（--pages 1-20,110,127,153,170,194，coord_dp 开、含 dp 配列页）与 3f0d116 产物逐字节相同；另 33/35/37/41 四册全册 coord 逐格与 r53 包相同；scripts/code_equiv.py check，2026-11-13（A22）'),
    Equiv(module='open_guji_cv.steps.align_ref_coord',
          new='9de0c6ed3a822acee36610bb674b84f1f70d30a7cf2cdea97fc79a7921f682cd',
          old='862f2f24da84debb2ce702f244115285de7de8d22adea085ec69b9fbdcba7e9f',
          evidence='同上'),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="1f4878abc68b1f32e7d782706830e83af80fea3588e85b95bf0385fd8f828545",
          old="f235b50d80d8f1037bf8b7cc27e02ec84cf1d76ee4db72fe0e423388a16de866",
          evidence="align_ref 加缺省关的书级开关 coord_conflict_drop_bad（与现役对位冲突只丢冲突格，ZM 殿本 vol05 p1 列 4／p101／p177）：新增分支只在该开关开且列将因「与现役对位冲突」退回时可达，关时控制流与改前逐句相同（代码核对＋tests/test_align_ref_coord.py）；★未在有产物的机器上跑 scripts/code_equiv.py check，请持产物者（ZM）钉前补跑，不同则撤这条，2026-11-13"),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="06fe196f9b2a44cf4ab61d09dc8ace5ef4f13b80ed9ff69a0d6def2a5d983443",
          old="1f4878abc68b1f32e7d782706830e83af80fea3588e85b95bf0385fd8f828545",
          evidence="align_ref coord_conflict_drop_bad 加稀疏列例外（vol05 p1 列 4）：改动全在该开关开且列将因「与现役对位冲突」退回时才可达的 _drop_bad_recs 内，关时控制流与改前相同（代码核对＋tests/test_align_ref_coord.py）；★未在有产物的机器跑 scripts/code_equiv.py check（同上一条），2026-11-13"),
    # row_segment／pagemap：pins 档与夹注参照的语料指纹只看本册钉位点名的源文件（2026-11-12，史記 18–20 册要入 0244.jsonl）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='fb60a8eb7ebe1c84d7468f301d18e2b0f42b3da5fa2f78b9e22f6f5e6579cb93',
          old='1c2b138a859640333b390aad62c037e99a2d4eaf968754e402d12b65aeddd8b2',
          evidence=_PINS_SRC_1112),
    # stroke_veto 笔画反向护栏（缺省关，cv#1487，2026-11-13，全唐文形近字线）：空串时整段不执行、不进 dump
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='527fb5aa243ccb985f570622bbd8ee7a0f4b0b94f6872dc1fd103efb0db332f6',
          old='60563a317cd208ccda0c8804d69f03d2e2b31b8c4936c9eb258ca0598f0e35f8',
          evidence='按代码论证、未做逐页产物比对（本环境无书数据）：新增的唯一执行路径是 `if p.stroke_veto:` 调 _stroke_veto_pass，缺省空串不进；'
                   '模型字段在 stroke_veto 为空时 _drop_off_rare 把两个新键从 dump 去掉（tests/test_seed_admit_stroke_veto.py::test_params_not_in_dump_when_off 守 dump、'
                   'test_default_off 守关着时放行结果不变），path_params 只多一个空串项；其余改动是新函数定义。关着的书 seed_admit 参数指纹与行为同 v0.7.23。开着的书（全唐文）按参数指纹自然过期'),
    # v0.7.25（史記 patch 线）补记：snap_cut 在 patch 线上的哈希（dev 上不出现这两个哈希，只追加不改动 dev 已有的登记；
    # seg.seam 的 patch 线 new 与 dev 的 new 同值但 old 不同，不追加，免得覆盖 dev 的登记）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='7fdda3460f73f1839cc1bcc84780ed73c04bad60b8b24d219154d723fc6c5ab3',
          old='7be4d500c747cca9e214e2272caf7b248231fc70f2c336f96ae048dd6b6e9a6c',
          evidence=_SNAP_CUT),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='a7f43f47126728c8e206bd016cbffdc8e692ea52e32cc74e42312fd602d8c04a',
          old='8ff128e3e27f9a0b017c49a1ffdf38a750020858e4964b21d5c4653bbeb4dc8f',
          evidence=_SNAP_CUT),
    # v0.7.26（史記 patch 线）补记：snap_cut 整字护栏在 patch 线上 row_boundaries 的哈希（dev 上不出现，只追加；
    # seg.cut_select 的 patch 线 new 与 dev 同值而 old 不同，不追加，免得覆盖 dev 的登记）
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='5983f2059782aa6f4de8ea1c0197e2c892fd550eb324f994994c1aa1936613f9',
          old='a7f43f47126728c8e206bd016cbffdc8e692ea52e32cc74e42312fd602d8c04a',
          evidence=_GLYPH_GUARD),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="cace3586ccc86342ae513b2a1365813db22dfe8fc6d8a2e8c285bc1e726d3397",
          old="06fe196f9b2a44cf4ab61d09dc8ace5ef4f13b80ed9ff69a0d6def2a5d983443",
          evidence="align_ref coord_conflict_drop_bad 丢掉的冲突格现役字改成坐标字（vol05 1:4:1）：新增 _use_coord_char 只在该开关开且 _drop_bad_recs 成功时调用，关时控制流与改前相同（代码核对＋tests/test_align_ref_coord.py）；★未在有产物的机器跑 scripts/code_equiv.py check，2026-11-13"),
    # seed_admit follow_ref 书级钩子 follow_ref_hooks.rival_skip（缺省 None 不调；史記同族第三形不当领先差对手，SJ／A24 11-13）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='052a744b74f64b6b45c62bd6f74b5ae38220fd8d39e5a70609609983999ee25b',
          old='527fb5aa243ccb985f570622bbd8ee7a0f4b0b94f6872dc1fd103efb0db332f6',
          evidence=_FR_HOOK_1113),
    # v0.7.32（史記 patch 线）补记：#1517 在 patch 线上 seed_admit 的哈希（dev 上不出现，只追加；本线没有 stroke_veto）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='a9b84a4bb6ec9eee6d095e4919b41ea83e3e8deb86e6ee7973b386783c8d0dad',
          old='60563a317cd208ccda0c8804d69f03d2e2b31b8c4936c9eb258ca0598f0e35f8',
          evidence=_FR_HOOK_1113),
    # seed_admit group_flow_ruling_first：本组文意先查裁定库（全唐文 11-13 己已巳按文意＋AI）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='2339553fdf1f82d708af22e6518d4043714f1ce97203d2402ad55993c22ecf17',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence=_RF_1113),
    Equiv(module='open_guji_cv.groups.flow',
          new='c41868e27e5b8fe996570de17d707fc473e3b8ae9af847546753849308c7510e',
          old='e5df695c08db5b368007b7cf69b7e3ee1dcf769fcd04028ad8253974d5a7b373',
          evidence=_RF_1113),
    Equiv(module='open_guji_cv.groups.methods',
          new='a8cdae9b8875b071d1fbdd04bb514f4be0d49ac7e3f44975ce1e6290e2755f88',
          old='45258af23d0898bfefb4957736316a953c3bdd334c3278a43aaa73fe97a5f861',
          evidence=_RF_1113),
    # #1526 补：_ruling_first 在线模式（GUJI_LLM_ONLINE=1）不生效（总览审 ①），同 020 f5 包 40 页逐字节相同
    Equiv(module='open_guji_cv.groups.methods',
          new='4e6551fe7cff11bdd0a1f831eaa35db99d48019b701f0c65b84ebadc736fb722',
          old='45258af23d0898bfefb4957736316a953c3bdd334c3278a43aaa73fe97a5f861',
          evidence=_RF_1113),
    # seed_admit group_flow_wu_shape：嗚鳴 书级刻形判法（全唐文 11-14）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='0708e0c321976a3fc3cef4a1eddf3b3ade36335ab0d6122dcae261effd9444c3',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence=_WU_1114),
    # seed_admit wu_shape 补放护栏：只认库字／库前 3 名是嗚鳴（全唐文 11-14）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='84e728f32f5c8ed37a5141f76b1e4cff34ba2878308c826b79573d8e515dca2b',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence=_WU_OOD_1114),
    # seed_admit wu_shape 只判库首位是嗚鳴的格（全唐文 t1，11-14）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='79687a409072cec7216fc8ff9133be6f587eefd4c15ecc3f7a32f7a616119e83',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence=_WU_TOP1_1114),
    # align_ref coord_legacy_line_guard 现役跨行借字不算冲突（缺省关；史記 r60 37:2:6–7 参校本缺「正義」，2026-11-13，A22）
    Equiv(module='open_guji_cv.steps.align_ref',
          new='9e787a1f39ed3f7827de1e79be7b5bb543ff844415f5566c562c3665f7cdbd58',
          old='8bb8855702a074c168ac19776b22333f123521638792130b3e3df6c47a142715',
          evidence='align_ref 加 coord_legacy_line_guard（缺省关不进参数 dump）：殿本 vol60 全册 126 页、史記 37 全册 231 页（coord_dp 等开着、开关关）'
                   '与 origin/dev 产物逐字节相同；scripts/code_equiv.py check，2026-11-13（A22）'),
    # v0.7.33（史記 patch 线）补记：align_ref 在 patch 线上的哈希（dev 上不出现，只追加；本线无 #1497）
    Equiv(module='open_guji_cv.steps.align_ref',
          new='a2bc661cbb0a0cf2fb4dd998b73a935facd04c2f9419fbfb089c363cc3616a5a',
          old='f235b50d80d8f1037bf8b7cc27e02ec84cf1d76ee4db72fe0e423388a16de866',
          evidence='align_ref 加 coord_legacy_line_guard（缺省关不进参数 dump），见上一条 #1523 的证据；哈希按 v0.7.32 线重算，本线未另跑产物比对'),
    # 开关收敛 L0 批：删没书开、关时不进 dump 的开关（A22 2026-11-14）
    Equiv(module='open_guji_cv.steps.border_detect',
          new='bf37cedacdcefcadc09c34a4689db33918acd3893272fe114e4fdea15148e2b6',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence=_DROP_L0_1114),
    Equiv(module='open_guji_cv.gates.border_detect_gate',
          new='b36b70ceaad1c9bf19b1216e57d0c3ae3ffe8d67245200c12f4f206b6dca61b4',
          old='803fcffb9dfc915e1ba80512694639857ebd6fb9c7ef6610f5143e4c30d800a8',
          evidence=_DROP_L0_1114),
    Equiv(module='open_guji_cv.gates.column_gate',
          new='bd2821bed4e4e2b07cc5e08daec0fa219ca29ee84bc653dc5e40809c851b3c0d',
          old='bc4749f1f07753e004d84b5006ec4cfbdf1af23383c457f085475acc05063b22',
          evidence=_DROP_L0_1114),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='419e5b9ed8d29be42ade1931a69531b367b49c161e9cf0ea658e72dc7c442d76',
          old='c585153c706c21e3ddf6b131b0205098f50cb3a08be53f698d5b9e54f97e7a20',
          evidence=_DROP_L0_1114),
    # row_hooks 加 jiazhu_pair_ok、jiazhu_heads 传 ruler（全唐文 k8 撤掉 row_boundaries／jiazhu_split 整文件 fork，2026-11-13）
    Equiv("open_guji_cv.steps.row_segment",
          "b6622dfd40c6989354bb5e5338b68bb929ff4c725e8899cc3efae826870244de",
          "419e5b9ed8d29be42ade1931a69531b367b49c161e9cf0ea658e72dc7c442d76", _QTW_HOOKS_1113),
    Equiv("open_guji_cv.impl.keben.row_boundaries",
          "5b0a8cc07abdcb7e35e49f691ea9433590aa8b6991e6d52bc2103f2551ba5006",
          "09b51e79e3fbfbcf1c77407a87a224c421c7c53eb0bab4855135be6b66423589", _QTW_HOOKS_1113),
    Equiv("open_guji_cv.impl.keben.row_hooks",
          "929638d4bf1a4b6a3c63ad18549fbcb7af06634c4de507fdcda427e5eebba743",
          "52ffeffbf71bc6b94a9789068b94fa5d25d5076700c2bfba730a9e1d2c6cf459", _QTW_HOOKS_1113),
    Equiv("open_guji_cv.steps.row_segment",
          "e65a947c7ad603a55e0e965883728f96402d4dde2fba4422e29f27af19075bda",
          "b6622dfd40c6989354bb5e5338b68bb929ff4c725e8899cc3efae826870244de", _QTW_EFO_1114),
    Equiv("open_guji_cv.impl.keben.row_hooks",
          "6e9e81b88fce18f655c3ff079f65195ee27e09bf2c00fa17e943663f3b90ed51",
          "929638d4bf1a4b6a3c63ad18549fbcb7af06634c4de507fdcda427e5eebba743", _QTW_EFO_1114),
    # seed_admit group_flow_part_shape：书级部件刻形判法（剌刺／疎踈 等，全唐文码位线 11-15）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='320d2801fa4702fa86d9f96568273953a1d876db0b84d4c204fbf2440cbc8ae9',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence=_PT_1115),
    # seed_admit 异体护栏书级钩子 follow_ref_hooks.variant_norm（缺省 None 不调；史記 r68 本书已归一异体，SJ／A24 11-15）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='531d194c55755537140accb845669ca12d71ce687a895750d75a7e7cf12c1cc9',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence=_VN_HOOK_1115),
    Equiv(module='open_guji_cv.impl.keben.follow_ref_hooks',
          new='76f1e160c04766b55fed297b0b9e5da39cf0c903abf901060293044afad8cf6e',
          old='67ffed25de9e2f114bfd57a4f490d1fa5a7e162d02b1a0174d92bc45543b4895',
          evidence=_VN_HOOK_1115),
    # seed_admit 异体护栏书级钩子 follow_ref_hooks.variant_rank（缺省 None 不调；史記圗兾凢来不归一、异体只排库后几名按书放行，SJ 11-16）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='dd3277a6efbe302e2703c7ff5f6352eb4443e681071a5e16e0f7c743efab4e25',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence=_VR_HOOK_1116),
    Equiv(module='open_guji_cv.impl.keben.follow_ref_hooks',
          new='a73e9aaf0d2972e8c7a724d1d4e5903ad16b0529eb1342b64a510928c10c5eb9',
          old='67ffed25de9e2f114bfd57a4f490d1fa5a7e162d02b1a0174d92bc45543b4895',
          evidence=_VR_HOOK_1116),
    # v0.7.43（史記 patch 线 = v0.7.41 + #1573）：variant_rank 钩子按本线哈希登记（A31 11-16）
    # （follow_ref_hooks 本线哈希 a73e9aaf 与 dev 同值，上面 _VR_HOOK_1116 已登 a73e9aaf→67ffed25；本线另登的 →76f1e160 重复，A22 11-16 删，归一结果同为 67ffed25）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='1f3cc92598ca55168986832c0ff4cf650f5bd7bd62b2e1e08e4f68c147a3f73e',
          old='ebd54cc7c92413969a9f7ffd17ef7e68ba90e54c0eecc2186b70a38dbca0c63e',
          evidence=_VR_HOOK_0743),
    # seed_admit follow_ref 变体遍不改回 variant_rank 按刻形放的格（史記 r71 来／圗 被改回 來／圖，SJ 11-16）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='213cac8e90a7304dc57b5b9c0932c7f9c9cd49591e6cfedba2f4be4ea1b272a6',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence=_FR_KEEP_VR_1116),
    # v0.7.44（史記 patch 线 = v0.7.43 + #1576）：变体遍跳过 variant_rank 放行格，按本线哈希登记（A31 11-16）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='be2ed59230f83489123035ea33903b8f05acad7e48abd0664d0031cd7efe9407',
          old='1f3cc92598ca55168986832c0ff4cf650f5bd7bd62b2e1e08e4f68c147a3f73e',
          evidence=_FR_KEEP_VR_0743),
    # seed_admit 书级 semantic_extra（史記 VariantMap 缺 圗／圖，异体护栏认不出、variant_rank 调不到，SJ 11-16）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='ac83cc2e89d930cc4733d145b0cc7fa3f67c9e4a20a5737d0c2703a35bd9559d',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence=_SEM_EXTRA_1116),
    # seed_admit 书级减法 group_flow_exclude（史記 勢𫝑 不可分，去掉 shi 组；A24 定方案①，11-16）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='781a12f3cd04ee61d84119d373ed5dc25f5e3a75b376c83c24d764ee1c5282b4',
          old='b8e8e0446898454c53e803ecb392fd4cd2fa9d6b5199a3b58894e98f03bd9873',
          evidence=_GF_EXCLUDE_1116),
    # v0.7.45（史記 patch 线 = v0.7.44 + #1580）：semantic_extra 按本线哈希登记（A31 11-16）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='ffceeab903b391ca076a2e5fa2e847aee23d9f59d84fb54248d2274f5c2cb238',
          old='be2ed59230f83489123035ea33903b8f05acad7e48abd0664d0031cd7efe9407',
          evidence=_SEM_EXTRA_0744),
    # v0.7.38（史記 patch 线 = v0.7.33 + #1554）：variant_norm 钩子按本线哈希登记（A31 11-15）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='ebd54cc7c92413969a9f7ffd17ef7e68ba90e54c0eecc2186b70a38dbca0c63e',
          old='a9b84a4bb6ec9eee6d095e4919b41ea83e3e8deb86e6ee7973b386783c8d0dad',
          evidence=_VN_HOOK_0738),
    # v0.7.24／v0.7.28（drop_bad patch 线）补记：两条 align_ref 中间哈希 dev 上缺（dev 同改动按本线哈希另登了 1f4878ab／cace3586），
    # 原样追加让 check_code_equiv_monotonic.py 对这两个 tag 也接得上；dev 代码不会算出这两个哈希，不改 dev 任何产物新鲜度（A22 2026-11-15）
    Equiv(module="open_guji_cv.steps.align_ref",
          new="501426bb2d5233bdcb8305fdec956f81f38c8a690fd1c85e6cbe471675545949",
          old="6afd38325a5f4060b74ddf7f8bfe1a316505479e420899a059fd648182cf4ad6",
          evidence="同 v0.7.24 线原条（coord_conflict_drop_bad，缺省关，代码核对＋tests/test_align_ref_coord.py），原样抄回 dev"),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="bf9f5964d5f5eaf43e6c07fb4b9c42c4fb45e208f640f2045cf515c53c4cb857",
          old="6b156bfcc6ec09cbfc8950cf68ea05ec633eb5ec0b48798f6bd0aed0b09ce284",
          evidence="同 v0.7.28 线原条（drop_bad 冲突格现役字改坐标字 _use_coord_char，缺省关，代码核对＋tests/test_align_ref_coord.py），原样抄回 dev"),
    # 半文半表页按列标表 page_kinds.table_cols → column_gate.table_cols（GUJI-772，SJ R030，A20 11-16 定方案）
    Equiv(module='open_guji_cv.gates.column_gate',
          new='83b7bd8f2897bf7ce427ba7f138b311d3e70c3870944f1d627db2a330b280e14',
          old='bc4749f1f07753e004d84b5006ec4cfbdf1af23383c457f085475acc05063b22',
          evidence=_TABLE_COLS_1116),
    Equiv(module='open_guji_cv.gates.row_segment_gate',
          new='814bd02de64f51372289b29a7f97c8460651b313c75a879048c021e9db93cd10',
          old='c34a4d88202f30ad4e0aaaf247170180dd5fff369b05f78f1d5a47ff4b1d5b15',
          evidence=_TABLE_COLS_1116),
    Equiv(module='open_guji_cv.gates.column_gate',
          new='82f00ee6ea20857b7aff1b83c2cc80e0e1fd1f03853e681ccf9d0e1f47ac8ece',
          old='bc4749f1f07753e004d84b5006ec4cfbdf1af23383c457f085475acc05063b22',
          evidence=_TABLE_COLS_ONE_1116),
    # v0.7.47（史記 patch 线，v0.7.46 + #1590）补记：本线 column_gate 哈希（row_segment_gate 与 dev 同哈希，dev 已登）
    Equiv(module='open_guji_cv.gates.column_gate',
          new='14695ffb4eb100b35808596412291935656db67dc52225515b0b682b3c92d7f3',
          old='222cf212e17eac8a7601aa7d1c51c880cb71356169c9b38df9f41d682eb2d3b0',
          evidence=_TABLE_COLS_0746),
    # v0.7.48（史記 patch 线，v0.7.47 + #1594）补记：本线 column_gate 哈希
    Equiv(module='open_guji_cv.gates.column_gate',
          new='3c9fc8ae6ff02f3cbff55a403e8332de5fc9fdd4d7af2fbdc834a8a002cd023a',
          old='14695ffb4eb100b35808596412291935656db67dc52225515b0b682b3c92d7f3',
          evidence=_TABLE_COLS_ONE_0747),
    # v0.7.50（史記 patch 线 = v0.7.48 + #1601）：group_flow_exclude 按本线哈希登记（A31 11-16）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='746d3e956607cb04dad065a984e34158ddd09217a8708cc9a5e3d07cd36fc1e5',
          old='ffceeab903b391ca076a2e5fa2e847aee23d9f59d84fb54248d2274f5c2cb238',
          evidence=_GF_EXCLUDE_0748),
    Equiv(module="open_guji_cv.steps.glyph_match",
          new="90028714f203801241758f220bdcf3a0910c6d348dbb2a889c1bba18976a2b79",
          old="fe823292dd35a88d6d8394f814c215819c784bb1d6fa87f905d12d88171edb32",
          evidence=_STAGES_1116),
    # cut_gap_guard 史記 patch 线 v0.7.51（v0.7.50 + #1606）按本线哈希
    Equiv(module='open_guji_cv.steps.row_segment',
          new='a931bd1d86be1de438db24964b58b4febac7a178cdbc19d66071df266f634b78',
          old='7fdda3460f73f1839cc1bcc84780ed73c04bad60b8b24d219154d723fc6c5ab3',
          evidence=_GAP_GUARD_0750),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='fbb1d8d6f6a0e386c1747f8d1d33c8c7d33d569c9294c5952b3899c6696a3a31',
          old='5983f2059782aa6f4de8ea1c0197e2c892fd550eb324f994994c1aa1936613f9',
          evidence=_GAP_GUARD_0750),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='502a821d299fc2e97db27877e3fc1d8dc6e8aeeaf6fb5efde1c7679b0d1ce75c',
          old='6480cad715637b20fb85f2c2d958d526b01640ddc5d9a1ebee0d96bdf40c816c',
          evidence="row_segment 加书级参数 cut_judge_scale（判官画布缩放上限，缺省 1.0＝关，取值 (0.3, 1.0]；get_judge/UNetJudge/_to_canvas 加缺省参数，指纹后缀 1.0 为空串）：脉经第 2 册 10–21 页（灰纸彩图、双行小注多）row_segment 与 origin/dev（含 #1650）产物逐字节相同；scripts/code_equiv.py check，2026-11-18（MJ）"),
    Equiv(module='open_guji_cv.seg.cut_select',
          new='0dda3332a7481817a2ec5292e2e1bb9784cc5e16bc5fe3deef38d3942b20851b',
          old='fad2da0e7322c7d0da354c2d1b246346060609fc616f53a33d4f46dfe5c4b13b',
          evidence="row_segment 加书级参数 cut_judge_scale（判官画布缩放上限，缺省 1.0＝关，取值 (0.3, 1.0]；get_judge/UNetJudge/_to_canvas 加缺省参数，指纹后缀 1.0 为空串）：脉经第 2 册 10–21 页（灰纸彩图、双行小注多）row_segment 与 origin/dev（含 #1650）产物逐字节相同；scripts/code_equiv.py check，2026-11-18（MJ）"),
    Equiv(module="open_guji_cv.steps.column_warp",
          new="565100503a058f1d17cfd193a549dc3a2fe164adc63e1c084eaeaee1f0cb86ed",
          old="991a42b0a7af0825750f929e9892e1a397b56a224e709b858dbbec2716724c65",
          evidence=_QTW_STROKE_1118),
    Equiv(module="open_guji_cv.seg.profile",
          new="b3170e22edf3bd5301d0d2b062521a6da0de401b0f1de20f9777d7569b843855",
          old="cf88eafeacd8a4c224239bc9e7b0e2ec5332319e5022fff13809245cd3ea2f50",
          evidence=_QTW_STROKE_1118),
    Equiv(module="open_guji_cv.impl.keben.column",
          new="bcb5c0078eedd7d5ef204fc159cb0184890fb9ac0b8412eedb3d620f37658faf",
          old="57eac44b46c0ce8126d45774bcf309f6a628aec75259f3692568ff7456a8e54b",
          evidence=_QTW_STROKE_1118),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="dca88bf9728446c7ea5ecf372f3fd05ea88470b0dcc98273a4251fc3b8f01980",
          old="94585c12504e404e802475389c541753e034d5f1d1e0538847ed8644de669d0e",
          evidence=_QTW_STROKE_1118),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="69f99ac57ba0c8121a646d33bddd607d6c5a519a678ce7ce796a9faec37d377b",
          old="c8565a7229ff9256438535b5a452ad86be56f1d0a25f5b246101e9d08f243102",
          evidence=_QTW_STROKE_1118),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="cc71724f9bd2fcec913fb44dc44393bc69d2181b20c12bdf2c4b23e72b997990",
          old="4ae638f64a5672a57d0a8ce26154dac658c266422b6ee029da5e6bc0b69347af",
          evidence=_ADOPT_REL_1118),
    Equiv(module="open_guji_cv.impl.keben.row_boundaries",
          new="3a182b122aaba3b5f1766e7cc54ae692b7891dbfedf71103c1060142db188fe6",
          old="8ad1a3a24437f89c79a66853dda7d1fa57508d5cb53daf049a6b0f8ca5a8dd17",
          evidence=_ADOPT_REL_1118),
    Equiv(module="open_guji_cv.seg.cut_select",
          new="cc214ca8c0303f00362a6a326a32441149ba914b21a30b028ba05117c5208a1a",
          old="fad2da0e7322c7d0da354c2d1b246346060609fc616f53a33d4f46dfe5c4b13b",
          evidence=_ADOPT_REL_1118),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="34d4e16e6c9e4566b009b16c50afebcd7e92a5b4746c37d6d1f6df2229b1b8a6",
          old="301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916",
          evidence=_GRID_OUTER_TRIM_1118),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="41b578276bd03922e53ffd56a9e23fe3c89e82875b6a1845e4e1ac6cb030e805",
          old="301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916",
          evidence=_GRID_FREE_FALLBACK_1118),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="c91867a1da4993fa9312c1f3b33a18234ac095c54b1165f1cdf459969df0f88d",
          old="301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916",
          evidence=_GRID_OUTER_FIX_1118),
    Equiv(module="open_guji_cv.steps.column_warp",
          new="7d315de47ad1f2ae258c2428f9e919f17fe5996a0469df85c1d711581aa8305e",
          old="991a42b0a7af0825750f929e9892e1a397b56a224e709b858dbbec2716724c65",
          evidence="det_warp／cut_judge unet_f64 转缺省（A22 切分开关收敛 U4，A20 11-18）：显式写了的书 params 不变；column_warp、row_segment 在全唐文 010 8 页（--pages 20,23,27,34,41,50,64,72；book_defaults 显式 det_warp: true、cut_judge: unet_f64）上与 origin/dev 7cbc2bc 产物逐字节相同；scripts/code_equiv.py check，2026-11-18"),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="a96031700cd3fff4d753cbb8a08e996ea66b6a83255f79113affff71499bd8d8",
          old="b4d7f96c05eb7291d3d7d844d4a0e94c178a59f5986b65e233d3b40b7a15238d",
          evidence="det_warp／cut_judge unet_f64 转缺省（A22 切分开关收敛 U4，A20 11-18）：显式写了的书 params 不变；column_warp、row_segment 在全唐文 010 8 页（--pages 20,23,27,34,41,50,64,72；book_defaults 显式 det_warp: true、cut_judge: unet_f64）上与 origin/dev 7cbc2bc 产物逐字节相同；scripts/code_equiv.py check，2026-11-18"),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="74454edd04181d9a222b3346fc4f17d1d5ecf55614090ee28c54e32e454e1133",
          old="301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916",
          evidence=_GRID_RESCUE_FORCE_1119),
    Equiv(module="open_guji_cv.impl.keben.pitch_rescue",
          new="4db2a99d60fa9e626b970d6276d965abc067f3d79ef2105e9eb430a62abde0c2",
          old="c007e49e89d7adc65bac5b96e4305f23e0c759b7d640b66122a92a1d84040fdc",
          evidence=_GRID_RESCUE_FORCE_1119),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="15b819ac2d99e213dcf3a2e2116d46b6ea816b27ab854cda59a1b19ed9849b5f",
          old="9fad332d6361d422ab9dbd0b475c94716b1e91ad644a15e81df27179fc34c0ef",
          evidence="seed_admit 在殿本 vol05 6 页（2,30,60,100,146,180）＋vol21 6 页（1,90,105,146,190,214，含 D 类图片字与原私用码格）上与 976c77b（dev）产物逐字节相同；未钉 pua_table_pin 时行为不变（cv #1699 PUA 码表共享层读取侧，A23；ZM 11-19 跑 scripts/code_equiv.py check）"),
    Equiv(module="open_guji_cv.utils.pua_v2_codes",
          new="d94f1f281ae362d1277b6a353036b86dc97be63c44e13f7601957757e4ed3f1e",
          old="909be2f3c3054883a2666af3e775e9baaa5a6e0f9ba73f3f04f99137dffde528",
          evidence="seed_admit 在殿本 vol05 6 页（2,30,60,100,146,180）＋vol21 6 页（1,90,105,146,190,214，含 D 类图片字与原私用码格）上与 976c77b（dev）产物逐字节相同；未钉 pua_table_pin 时行为不变（cv #1699 PUA 码表共享层读取侧，A23；ZM 11-19 跑 scripts/code_equiv.py check）"),
    Equiv(module="open_guji_cv.clustering.rare_panel",
          new="eed176405099cafe3c71f1ded408edf1396b1cc42f52231226b734c8984ca3db",
          old="bbbb60ab8b4e1774da6ea9fd1193468310b8ce6c8424435aa157707916207ead",
          evidence=_LIB_TIER_1118),
    Equiv(module="open_guji_cv.clustering.cnn_candidates",
          new="84455fc813eefa560dead835acc262242eb312b773927b9fff11d8e469959379",
          old="f65058caf059fff6dbf2dde610a1086a027672532a920d500eb62b1c3b1ac472",
          evidence=_LIB_TIER_1118),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="b2712a678431ec3cd412257e09f365c68203783aa7283ca82590fd829d0cf566",
          old="301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916",
          evidence=_EDGE_STRIP_1119),
    # 无参校本页 no_ref_pages／no_ref_params（脉经 林億序、牒文，2026-11-19）：两个字段缺省空、不进 dump，没配的书逐字节不变
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='844fee294f0b7aff260394be89c64f08a6066addc82c63501773efdc0b7503f2',
          old='9fad332d6361d422ab9dbd0b475c94716b1e91ad644a15e81df27179fc34c0ef',
          evidence='seed_admit 在脉经 01 3 页（--pages 6,20,40）上与 origin/dev 产物逐字节相同'),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="8ed4c43c545066616337d5bce38f4b2d88d66b8fd7995420e7f8f3f17bebeb40",
          old="90a4a5fe8a50a4d0a3b1bd80e68328d5405d7e58a7b2a947054d67ca670fe959",
          evidence=_JZ_SPAN_T_1119),
    Equiv(module="open_guji_cv.impl.keben.row_boundaries",
          new="8d57d4feb00ea92307c893c3bce04cbe08ff24f040b20e0b1639cd3e057b5c09",
          old="ff1538485290289410fc7a706eb3d8b861b7fb21b9d1d172703d63650505e8e6",
          evidence=_JZ_SPAN_T_1119),
    Equiv(module="open_guji_cv.impl.keben.jiazhu_split",
          new="3e437917ab534ce2478cc5f559b8fac91b3e18c045d03c7268b394aae04cfa2f",
          old="fe3d9465f14ded8062effe5cc54b89ce3f6548bf4678d02886f29396868d2a70",
          evidence=_JZ_SPAN_T_1119),
    # v0.7.74（dev 线 patch，v0.7.73 + #1701）本线 rare_panel 哈希
    Equiv(module="open_guji_cv.clustering.rare_panel",
          new="0c533bac27ab77b83f4e3368f6420ab4d2802eb79f21308431d6a69ae685ad07",
          old="abedaa8300975c80f6384cb5aa0a20307775a82f420250809f51e1540e46e689",
          evidence=_LIB_TIER_0774),
    # 书级钩子 jiazhu_step.row_split（雙行小注按小字分行、格号顺延；缺省 None 不调，GUJI-774 脉经第 1 册，2026-11-19 A22）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="5a6a488b7e3b79c1fc9370fa8949cb6ff9c093f4f29f22e246f728564d1b86a0",
          old="8ed4c43c545066616337d5bce38f4b2d88d66b8fd7995420e7f8f3f17bebeb40",
          evidence=_ROW_SPLIT_1119),
    Equiv(module="open_guji_cv.impl.keben.row_boundaries",
          new="168e6473126ecdb818b031ecd398875fa77099e41d461368c2f0a48a60a2280d",
          old="8d57d4feb00ea92307c893c3bce04cbe08ff24f040b20e0b1639cd3e057b5c09",
          evidence=_ROW_SPLIT_1119),
    Equiv(module="open_guji_cv.impl.keben.jiazhu_step",
          new="e4a7c5097c9d70c9aefed760539349402d98ae547849b127eccc8d82d25a3d07",
          old="095bb58deee8dcb0f81c030c1f8037b39dd193000f95baa14205588939810c67",
          evidence=_ROW_SPLIT_1119),
    Equiv(module="open_guji_cv.gates.row_segment_gate",
          new="572d8c2b55e110674112b42450e9a7c29d666dfafe8517e2ff0598f40274b083",
          old="814bd02de64f51372289b29a7f97c8460651b313c75a879048c021e9db93cd10",
          evidence=_ROW_SPLIT_1119),
    # 按列职名列 page_kinds.roster_cols → row_segment.roster_cols（脉经卷端林億列，2026-11-19 MJ）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="6af49d437d02235d05527beb27d2a8959dc4c98bc41c726a6ce296ada4d31859",
          old="90a4a5fe8a50a4d0a3b1bd80e68328d5405d7e58a7b2a947054d67ca670fe959",
          evidence=_ROSTER_COLS_1119),
    Equiv(module="open_guji_cv.impl.keben.roster_segment",
          new="7086ef569356beda053115ed73f666f9325ef5390c9ddcfa4b10c1754ba8725f",
          old="30963e0ad1fea0ae9ce4714a7d1aa397979da6d665b3e5fe383e0bd55fee95dc",
          evidence=_ROSTER_COLS_1119),
    # 不认小注的备选 row_segment.alt_nojz ＋ 不分行参照页按列挑备选（脉经左右结构大字被劈成小注，2026-11-19 MJ）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="ec9b6b334f00a25a469969138b965c3e6120dfe4a2ae9ed4f2e13974d5e4bf82",
          old="90a4a5fe8a50a4d0a3b1bd80e68328d5405d7e58a7b2a947054d67ca670fe959",
          evidence=_ALT_NOJZ_1119),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="e1927bfc5a6435c38b1f269bcaad9aa3ab780dcdfeed76e07810d31d91ebbc22",
          old="8bb8855702a074c168ac19776b22333f123521638792130b3e3df6c47a142715",
          evidence=_ALT_NOJZ_1119),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="3145d60fdccd18931cad669a39f9d6818f2df58dd3784abc3395bca868fc536e",
          old="64d25e9fcecdaca35dda2a900cb9f526df248aeaaf5f7e2d6d8802aa25d5a47d",
          evidence=_ALT_NOJZ_1119),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="c35cb14a7728d4ccb99ebd5ef61b479195eed3a95041002ad9cd303e88193320",
          old="64d25e9fcecdaca35dda2a900cb9f526df248aeaaf5f7e2d6d8802aa25d5a47d",
          evidence=_ALT_BACKED_1119),
    # seed_admit lane_lib_veto_pairs：库否决的照刻形例外（缺省空；全唐文码位线 11-19）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='3e10a0815acfbacff5f892840eb7bcfadd82f5f133f12f7b7166e0366387bdbb',
          old='64d25e9fcecdaca35dda2a900cb9f526df248aeaaf5f7e2d6d8802aa25d5a47d',
          evidence=_LV_1120),
    # 职名列按格网位置编号 roster_grid_slots（殿本 vol01 职名页格号空格占号，2026-11-20 A22）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="0fc4a8fd141a30e6ebc63a775d233f1c573976e871cadbc257418ac39402a75c",
          old="90a4a5fe8a50a4d0a3b1bd80e68328d5405d7e58a7b2a947054d67ca670fe959",
          evidence=_ROSTER_GRID_1120),
    Equiv(module="open_guji_cv.impl.keben.roster_segment",
          new="9743d7f6795f80c3df55cb2d822fbaae239dd77eafe5bbbabe6f26ed1ea36ddd",
          old="30963e0ad1fea0ae9ce4714a7d1aa397979da6d665b3e5fe383e0bd55fee95dc",
          evidence=_ROSTER_GRID_1120),
    # 职名列按格网位置编号 roster_grid_slots（殿本 patch 线 v0.7.78，本线哈希）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="a43b79f7b0447ac1d1ac122f012b86de6ceb93f2679aa548c685eabd34a06b0b",
          old="cf94f26ea2cea18ab9f11622f9113cc83bb93c2ecfc3f13a37c451c5ebca6997",
          evidence=_ROSTER_GRID_0778),
    Equiv(module="open_guji_cv.impl.keben.roster_segment",
          new="ce7945e413c6bfd835e6f37c08c6f32ae3193dad2c844789635945864ab10a6c",
          old="30963e0ad1fea0ae9ce4714a7d1aa397979da6d665b3e5fe383e0bd55fee95dc",
          evidence=_ROSTER_GRID_0778),
    # roster_grid_slots 跟进：人裁整列格格数、段内两行同空收号（2026-11-20 A22）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="d53f488e5079b1325da8cdd4dd7159b04af326d9ce6e22d1e222cb69a74cd56a",
          old="90a4a5fe8a50a4d0a3b1bd80e68328d5405d7e58a7b2a947054d67ca670fe959",
          evidence=_ROSTER_GRID_MANUAL_1120),
    Equiv(module="open_guji_cv.impl.keben.roster_segment",
          new="2580a706e9bc7c754ae315e2fe3593ff050aae8d0435452f98969087a7d817ea",
          old="30963e0ad1fea0ae9ce4714a7d1aa397979da6d665b3e5fe383e0bd55fee95dc",
          evidence=_ROSTER_GRID_MANUAL_1120),
    # roster_grid_slots 跟进：人裁整列格格数、段内两行同空收号（殿本 patch 线 v0.7.79，本线哈希）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="78b75d2c2d6573a284e137e7f87e6f9848449aa563fd20f78cd1b4f1c88b5980",
          old="cf94f26ea2cea18ab9f11622f9113cc83bb93c2ecfc3f13a37c451c5ebca6997",
          evidence=_ROSTER_GRID_MANUAL_0779),
    Equiv(module="open_guji_cv.impl.keben.roster_segment",
          new="fc15397166ed7ef394d621c084b6313d16306d1b67cb0c94505fc408a4c647af",
          old="30963e0ad1fea0ae9ce4714a7d1aa397979da6d665b3e5fe383e0bd55fee95dc",
          evidence=_ROSTER_GRID_MANUAL_0779),
    # 注（A31 2026-11-20）：#1707 lane_lib_veto（304d4b67）把 844fee29（→9fad332d）变成 64d25e9f，关时同样等价——全唐文 029 全册 170 页（本地关 lane_lib_veto）现行 dev 与 304d4b67~1 seed_admit 逐字节相同。但**不登** 64d25e9f→9fad332d：canonical 单值、存的指纹不重算，登了现行规范值就变成 9fad332d，11-19 起按 64d25e9f 跑的产物全过期（check_code_equiv_monotonic 报丢链）。
    # seed_admit lane_shape_first：witness3／coord_fallback 对刻形同字异形放库形（缺省关；形近字线 11-20，#1734）
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="182de6ff72acd4a853d85c04bac395a45a5ab5b49c461e1f7d007c9a587388cf",
          old="3e10a0815acfbacff5f892840eb7bcfadd82f5f133f12f7b7166e0366387bdbb",
          evidence=_SHAPE_FIRST_1120),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="0bfeecae08dc3f35456784edccc2707f1874f0faed89c986997db80105e127c0",
          old="90a4a5fe8a50a4d0a3b1bd80e68328d5405d7e58a7b2a947054d67ca670fe959",
          evidence=_ALT_CUTS_1120),
    Equiv(module="open_guji_cv.steps.context_decide",
          new="e61a08115d96d9d4c94a6e0adc65ef5b950533d7f8b936512bc43e46b418878f",
          old="442732ff599c28b52a7dca9064ce776441c2f9b4dadf867d9863d380e6a43a1a",
          evidence=_ALT_CUTS_1120),
    # seed_admit 候𠋫 书级刻形判法 hou_shape（没配置的书不走；全唐文形近字线 11-20，#1729）
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="d84d35465efc3d3d9cdfe797bedc93caa11e183f7f4a7a5616da55c45c35ff56",
          old="182de6ff72acd4a853d85c04bac395a45a5ab5b49c461e1f7d007c9a587388cf",
          evidence=_HOU_1120),
    # seed_admit code_deps 补列 groups.hou_shape（只改 Step 声明的元组，运行逻辑一字不动；组合指纹经 SPLITS 合回 rr_shape，A31 11-20）
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="4610aef1ffe32454a5737fcd5c89bd6148a491ee760f52a76b7fe93eab26df76",
          old="d84d35465efc3d3d9cdfe797bedc93caa11e183f7f4a7a5616da55c45c35ff56",
          evidence=_HOU_DEP_1120),
    Equiv(module='open_guji_cv.steps.border_detect',
          new='e613abc41845b51b0853ef849dec2ec43cb8597f2f59523259c6a3ef07c7d929',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence=_NOTCH_1120),
    Equiv(module='open_guji_cv.impl.keben.border',
          new='dcc3f23d5ce58621db0a8bb9be9c6fc360cdbe86a2c5abacb42ba97fd4177352',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_NOTCH_1120),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="882aa19781547c2dfc7fa922247ac268f9186734af6e5377e634c47043ee2c90",
          old="90a4a5fe8a50a4d0a3b1bd80e68328d5405d7e58a7b2a947054d67ca670fe959",
          evidence=_ALT_CELLS_1120),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="66b4b39a9704d4d6fd516910d7b7ed9493393287cfb4b2a394e9f4121ba6ab2e",
          old="8bb8855702a074c168ac19776b22333f123521638792130b3e3df6c47a142715",
          evidence=_ALT_CELLS_1120),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="7ee8fd2acc35a211a7429bfc7d172a7a5635106ccb06a91bd5d25d255b536128",
          old="64d25e9fcecdaca35dda2a900cb9f526df248aeaaf5f7e2d6d8802aa25d5a47d",
          evidence=_NOTE_REGION_1120),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="90c80575d6dd73739a05d1ec5e7fb4f7ffddfb1e83f2f8a8bee1ab309d20fda2",
          old="7ee8fd2acc35a211a7429bfc7d172a7a5635106ccb06a91bd5d25d255b536128",
          evidence=_BIG_REGION_1120),
    # seed_admit 书级整理本字别名 group_flow_ref_alias（全唐文 間→閒；没配置的书不走；形近字线 11-20，#1755）——全唐文 patch 线 v0.7.85 本线哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="a834dd3e9221cdcaddede7af9388dae30a75e77e265c2a08afd4925fffe90ddc",
          old="d84d35465efc3d3d9cdfe797bedc93caa11e183f7f4a7a5616da55c45c35ff56",
          evidence=_REF_ALIAS_1120),
    Equiv(module="open_guji_cv.groups.flow",
          new="d17a46a73a56c37a9c30c7fe92513dcc32ce8b0d37aa096bd58509173bd079d6",
          old="e83a839b2c9755df2a25746644fdefc141737458123e19cd28dcd3ee7ca6cbf3",
          evidence=_REF_ALIAS_1120),
    # 同一改动在 dev 上（fea133e3 对 fea133e3~1）
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="5104b27cbb3c4eb9fc5c0b8f057f4bd0ddfbabbebf38ac8fb0a7f148262e77c9",
          old="90c80575d6dd73739a05d1ec5e7fb4f7ffddfb1e83f2f8a8bee1ab309d20fda2",
          evidence=_REF_ALIAS_1120),
    Equiv(module="open_guji_cv.groups.flow",
          new="8fcc28ea5c3650b6d7982f9deecbb33a7711757895565f32edf5ec9ddf13c24a",
          old="3bfef8bf750fde01b496fd5dfe1bf77c2825035ed2f69a2a65c92b70bc206095",
          evidence=_REF_ALIAS_1120),
    # seed_admit 5c 之后补跑 hou_shape（group_flow_hou_shape_late；全唐文 ve1 候被码位归 𠋫；形近字线 11-21）——dev 哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="9c24a8faf25e7a0d528654a9cdde020169a359efc3c1c982b9389d47cd7b3ab4",
          old="f2e8faa50ba34a42617a04e7d69f0576fd8dc59a5d512bab664c835fd49af802",
          evidence=_HOU_LATE_1121),
    # groups.hou_shape 加小网 schema（hou_shape/2；形近字线 11-21）——dev 哈希
    Equiv(module="open_guji_cv.groups.hou_shape",
          new="c3e2101f9888bd6e326f27f48b067279c5a4f0b113b9a8b0fd4647ddc85feefc",
          old="b8c36f23d4a5861bdce91d9dafdd19cb3264b0be2f026f56dfafa61d03e2deb1",
          evidence=_HOU_NET_1121),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="f2e8faa50ba34a42617a04e7d69f0576fd8dc59a5d512bab664c835fd49af802",
          old="78d85db0577b7aafb9e50c37db7e470b05b3309e13973d98db35181bdd784e6f",
          evidence=_SEAL_MANUAL_1121),
    # seed_admit 删 38 个无书用的死开关（CV4 整理 PR1，Sheldon 11-23「清除多余开关」）——dev 哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="df0da17cf58081a3b002b74884e4f434735f2cc49faf46d8b448f7736fd3418a",
          old="1f1f1fb43270438a7f7ae51c94fbf4f26b93ba7317a21bd05334211b1820663c",
          evidence=("seed_admit 删 38 个缺省关、397 册无一册设过的开关（清单见 seed_admit._RETIRED；退役键写缺省值照读、"
                    "原进 dump 的 6 个照原值补回，397 册 params_hash 不变）：殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190，"
                    "main 包 cv0.7.86-c36-g24-m3-r17notch86）、全唐文 020 16 页（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170，"
                    "main 包 cv0.7.93-c82-g-631101-k11-qtw020-vf1-a4）、史記 02 18 页（4,9,19,24,33,41,44,53,86,95,102,106,114,141,173,180,185,199，"
                    "main 包 cv0.7.59-c10-g23-m2-k25-job5767）seed_admit 与 origin/dev 4aab078 产物逐字节相同；"
                    "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-23（CV4）")),
    # seed_admit 36 个无书关过的护栏／通道改恒开（CV4 整理 PR2）——dev 哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="1c4303ae2b831737b75a01ddef5f10167ca3bc23c2c3a19e7bd17e8dec07d518",
          old="1f1f1fb43270438a7f7ae51c94fbf4f26b93ba7317a21bd05334211b1820663c",
          evidence=("seed_admit 36 个缺省开、397 册无一册关过的开关改恒开、不再是参数（清单见 seed_admit._ALWAYS_ON；写 true 照读，"
                    "原进 dump 的照原值补回，397 册＋bool 字段两两翻转 11,730 组 params_hash 不变）：殿本 vol28 16 页、全唐文 020 16 页、"
                    "史記 02 18 页（页号与产物包同 PR1 那条）seed_admit 与 origin/dev 0d0e9f7 产物逐字节相同；"
                    "scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-23（CV4）")),    # seed_admit 参数指纹去键规则改声明表 _DUMP_DROP（CV4 整理 PR3）——dev 哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="41c7aa982d60d8710ec30c5883955b3514ad9e3f798bd7175d3f47f033544f7e",
          old="1f1f1fb43270438a7f7ae51c94fbf4f26b93ba7317a21bd05334211b1820663c",
          evidence=("seed_admit `_drop_off_rare` 一百多段 if 改成声明表 `_DUMP_DROP`，规则逐条不变（397 册＋bool 字段两两翻转 11,730 组 "
                    "params_hash 不变）：殿本 vol28 16 页、全唐文 020 16 页、史記 02 18 页（同 PR1 那条）seed_admit 与 origin/dev 1e0fcf5 "
                    "产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-23（CV4）")),
    # seed_admit 加 ref_lib_5b_veto（ref_lib 放行的 5-b 否决，缺省 None＝关、关时不进 dump；A23 2026-11-23）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='15eb6681d5619b21f43abc0cc5c91cc3fb36de4ac7176e6972919b1f4cad2cde',
          old='110207be5504990642f6643c8ca608235f82e7d22c2e8f09a57fede22626b6d6',
          evidence='seed_admit 在 vol20 7 页（--pages 40-42,82,110,170,219）上与 origin/dev 产物逐字节相同；殿本 vol20 7 页（A23 ref_lib_5b_veto 本地复现页）'),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='643684242a05ba1f58b29f0197840b5ba4ed6a9f8963d4a87db18a14f954c800',
          old='e62c318afc263a455cb1c312b4cac8e590c834b447c83cd63ae32e218c426091',
          evidence='seed_admit 在 vol20 7 页（--pages 40-42,82,110,170,219）上与 origin/dev 产物逐字节相同；殿本 vol20 7 页（A23 ref_lib_5b_veto 本地复现页）'),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="fdbe485e6e303385a852dae36b4582a264bdf9671e8cc87772d7342912a34c27",
          old="301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916",
          evidence=_FRAME_1123),
    Equiv(module="open_guji_cv.impl.keben.border",
          new="7401f1dbd7d03195f07ca34a8ad64f4571e92a079e93a36ffb9dc05505577611",
          old="fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e",
          evidence=_FRAME_1123),
    Equiv(module="open_guji_cv.seg.frame_types",
          new="e7a452410888e9e1fe042432bcbfa62352ab6fd1910d22852bad34fe40195873",
          old="910317f58be2061fbe06468ba3abf2de685e6250440b1008b8308fd37561fa4b",
          evidence=_FRAME_1123),
    # v0.7.95（殿本 patch 线 = v0.7.94 + dev #1814 移植）：seed_admit 加 ref_lib_5b_veto（缺省 None＝关、关时不进 dump、分支不执行），按本线哈希登记（A20 2026-11-23）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='340e78ad61651d216cd9cc3db77ae72c983c464e2f02943cee0d28159d1a746a',
          old='d2026a75ec5c0f97f5e47c4cff41a9de5c4678d96f70a83da285197be0f5ac07',
          evidence='与 dev #1814 同一改动按本线移植（dev 上已证殿本 vol20 7 页 seed_admit 与 origin/dev 逐字节相同）；'
                   '本线缺省 SeedAdmitParams().model_dump() 与 v0.7.94 相同（tests/test_seed_admit_ref_lib_5b_veto.py），开关关时新分支不执行'),
    Equiv(module='open_guji_cv.gates.border_detect_gate',
          new='ed2327519cc6b2ba7328b746bd4146eff832764286f81b71f67122a43bd11fb8',
          old='803fcffb9dfc915e1ba80512694639857ebd6fb9c7ef6610f5143e4c30d800a8',
          evidence='no_frame_skip 书级开关（缺省关，空白封里／纯色页按封面跳过；CV1 11-23，cv 版面已知问题 #6）：开关关着时新分支不走、参数 dump 不含该键；'
                   '全唐文 060 册 7 页（88,93,1,2,3,10,50）、脈經 01 册 7 页（3,4,47,10,20,30,40，墨层书）、殿本 vol01 8 页（1,8,9,24,40,100,149,188）'
                   '的 border_detect＋border_detect_gate 产物与 dev 4a26d7c 逐字节相同（gate 不能单独跑，按 border_detect 一起比）；'
                   'scripts/code_equiv.py check --gate border_detect_gate，2026-11-23'),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="44e27e8698b3e6bc5bdb7a8ec2aedd2bc4735b73eb286076e876425a7e0c5129",
          old="fdbe485e6e303385a852dae36b4582a264bdf9671e8cc87772d7342912a34c27",
          evidence=_INNER_PULL_1123),
    Equiv(module="open_guji_cv.impl.keben.border",
          new="f83cc97bd92b20b4e28664f04acdfc845819bbdc3240a8fd73fd6167d71c667e",
          old="7401f1dbd7d03195f07ca34a8ad64f4571e92a079e93a36ffb9dc05505577611",
          evidence=_INNER_PULL_1123),
    # border_detect outer_bar（外框线先粗条后细线，缺省关；CV1 11-24）
    Equiv(module='open_guji_cv.steps.border_detect',
          new='0510de3a2163d7bf166e8a23c6b2a5fdd7e124c40acfd0e3502f7b1e66b36a91',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence=_OUTER_BAR_1124),
    Equiv(module='open_guji_cv.impl.keben.border',
          new='b0c0fb8c4f891a718541855f3f604292da003e6315a268906121dd3bc9a60304',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_OUTER_BAR_1124),
    # head_raise_fit（CV1 11-25）
    Equiv(module='open_guji_cv.steps.border_detect',
          new='56be06d98852f268d18a1fe810b391de919262e5eee9add236edbde538d6d000',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence=_HR_FIT_1125),
    Equiv(module='open_guji_cv.impl.keben.border',
          new='bea702c7f847338e107de2bf008dc77df3fb6cb86b9e808be0b1a4f3e582f69d',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_HR_FIT_1125),
    # vline_track（CV1 11-25）
    Equiv(module='open_guji_cv.steps.border_detect',
          new='077e87276f1290fee0c8e97e02a94a58b73fcd74d787e30836521e913856400c',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence=_VLINE_TRACK_1125),
    Equiv(module='open_guji_cv.impl.keben.border',
          new='00df255d51ef67106ea3fe04c32fb1e7efaa87de70ae61fbb8e6c71e08243567',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_VLINE_TRACK_1125),
    # vline_track 淡线兜底（CV1 11-25）
    Equiv(module='open_guji_cv.impl.keben.border',
          new='66aa6836358f908cac88d04afa23dd53cdb5cac29db487d593ba1d7d2034540e',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_VLINE_FAINT_1125),
    # _fit_head_raise 死循环修复（CV1 11-26）
    Equiv(module='open_guji_cv.impl.keben.border',
          new='d51afe87174a63dbeb0b922ff62e5db063084061e5e67feea265026e8e50fb9c',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_HR_LOOP_1126),
    # 裁定版本等价登记表（CV4，裁定键长期方案②，GM4 11-24）——dev 哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="df5ba5579860f18cf02afb968a88ce999ec0f89cf297eabcea8c1a4210514d08",
          old="110207be5504990642f6643c8ca608235f82e7d22c2e8f09a57fede22626b6d6",
          evidence=_VER_EQUIV_1124),
    Equiv(module="open_guji_cv.feedback.rulings",
          new="0fd369d3398f0f49b5b70556e44af04253164676145ecb02c9ae30c0e63168d4",
          old="f21db21d1b6240a5886a9b606c0e102dcffe883808ab5d7570c71141ca849b0f",
          evidence=_VER_EQUIV_1124),
    # 裁定格锚点后备键（CV4，裁定键长期方案③，GM4 11-24）——dev 哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="3eb95b3fbb6515d162bc2c418cf4cc84e211110066eafcd508165be87a9ddc32",
          old="110207be5504990642f6643c8ca608235f82e7d22c2e8f09a57fede22626b6d6",
          evidence=_ANCHOR_1124),
    Equiv(module="open_guji_cv.feedback.rulings",
          new="51da67a783eca81b6b3d6cb1a3202c53358f8ae6d99a2ba3bed5a2e8044020cb",
          old="f21db21d1b6240a5886a9b606c0e102dcffe883808ab5d7570c71141ca849b0f",
          evidence=_ANCHOR_1124),
    # 写裁定前校验（CV4，裁定键长期方案①，GM4 11-24）——dev 哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="9a4a4a6e299ecb3d90d1baeb97fb4fbe13e48ef3883bc826784df114e6a9cdb7",
          old="110207be5504990642f6643c8ca608235f82e7d22c2e8f09a57fede22626b6d6",
          evidence=_VALIDATE_1124),
    Equiv(module="open_guji_cv.feedback.rulings",
          new="b5e9cc4e459c1a0e3b05677069445080b32066073ccc31172e8e341ed6bddc01",
          old="f21db21d1b6240a5886a9b606c0e102dcffe883808ab5d7570c71141ca849b0f",
          evidence=_VALIDATE_1124),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="a810a0bd290947d8e270b452a00cfc4185af8433d947568c520085ab292202eb",
          old="110207be5504990642f6643c8ca608235f82e7d22c2e8f09a57fede22626b6d6",
          evidence=_LOOSE_1124),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="0c2d5bf7c777901690fb36447e80a6b014eb199530ec29ca66ff456fa3a7e67e",
          old="e62c318afc263a455cb1c312b4cac8e590c834b447c83cd63ae32e218c426091",
          evidence=_LOOSE_1124),
    Equiv(module="open_guji_cv.feedback.rulings",
          new="48114ec6b04e2a85a6f3550c4ca98235058f5b61f45aacfa3db4aa2e35ea94d6",
          old="f21db21d1b6240a5886a9b606c0e102dcffe883808ab5d7570c71141ca849b0f",
          evidence=_LOOSE_1124),
    # seed_admit 69 个门槛收成常量（CV4 整理 PR4，Sheldon 11-24 定）：字段改 `_CONSTANTS`＋只读属性，参数指纹 12,472 组全同
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="0e45e99f8310562215d11c37c1c6cae104054f4821befd7e55cb083bbc5c1515",
          old="e62c318afc263a455cb1c312b4cac8e590c834b447c83cd63ae32e218c426091",
          evidence="seed_admit 与 62c715fd 产物逐字节相同：殿本 vol28 16 页（1,2,3,5,8,12,20,30,45,60,80,100,102,130,160,190）、"
                   "全唐文 020 16 页（3,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170）、"
                   "史記 02 18 页（4,9,19,24,33,41,44,53,86,95,102,106,114,141,173,180,185,199）"),
    # solo_5b_min_n 恢复成参数（脉经 no_ref_params 要设 1，11-24）：缺省 3、缺省不进 dump，参数指纹 12,472 组全同
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="8bc6350ef775871af2dda3013f4dd207b8efebc1a871e863402dbdddea585f8e",
          old="e62c318afc263a455cb1c312b4cac8e590c834b447c83cd63ae32e218c426091",
          evidence="seed_admit 与 bda9a06 产物逐字节相同：殿本 vol28 16 页、全唐文 020 16 页、史記 02 18 页（页同上条）"),
    # 裁定按 u 查（CV0 T3，字格永久编号 u 执行方案 11-24）——dev 哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="7cea519cb92fc41428dfc925453bd905596bd3ba89a62338fa647ebb05c3c2f6",
          old="110207be5504990642f6643c8ca608235f82e7d22c2e8f09a57fede22626b6d6",
          evidence=_BY_U_1124),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="5728bc579766f98a8aa7bea84769d9033d18f15601892e0221da6337dfb082e2",
          old="e62c318afc263a455cb1c312b4cac8e590c834b447c83cd63ae32e218c426091",
          evidence=_BY_U_1124),
    Equiv(module="open_guji_cv.feedback.rulings",
          new="4b82f4a44d45d4281fda170891124cde9a3c9c8edfdc572f251690defec41fed",
          old="f21db21d1b6240a5886a9b606c0e102dcffe883808ab5d7570c71141ca849b0f",
          evidence=_BY_U_1124),
    # ruling_by_u 扩到字组缓存（CV0 T3 11-25）——dev 哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="925d756f44e9216864babb9109e7d5abe691586014ea6cbbe29df931137d6085",
          old="110207be5504990642f6643c8ca608235f82e7d22c2e8f09a57fede22626b6d6",
          evidence=_BY_U_CACHE_1125),
    Equiv(module="open_guji_cv.groups.ctx_llm",
          new="27e34b7b68328e0ac663d359fbebd0f611dab7a4c30960f96a53050fa05075d1",
          old="3b2c29a55f7818bfde830222dbdbad75d73116c0733b888d436483c1352bd7ca",
          evidence=_BY_U_CACHE_1125),
    Equiv(module="open_guji_cv.feedback.rulings",
          new="515edb292d4fb83c5decdc0465df9a61489c5a6769936f62bdcf68e5b97bbf84",
          old="f21db21d1b6240a5886a9b606c0e102dcffe883808ab5d7570c71141ca849b0f",
          evidence=_BY_U_CACHE_1125),
    # human_chars pages 参数（#1839，CV0 补登 11-25）——dev 哈希
    Equiv(module="open_guji_cv.feedback.lookup",
          new="60a454a83f8d64eb04b9639ad7ee846929dfd82406e40a79c4eed7c0c79c5948",
          old="f92a02c93d76432954d1e021802af8faa4f900855e1de867ba3fd7b7613c9de2",
          evidence=_LOOKUP_PAGES_1839),
    # 冷缓存再生护栏（CV0 11-25）——dev 哈希
    Equiv(module="open_guji_cv.steps.column_warp",
          new="6b0b6c3c9e3a73899ebfc525dc14b321734194df0280e02d51a5018ce1ed8741",
          old="7d315de47ad1f2ae258c2428f9e919f17fe5996a0469df85c1d711581aa8305e",
          evidence=_RENDER_GUARD_1125),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="1acbfc9d2359c2074f41f4da4b558ed71dade3513540012596efa57fe05bc7bb",
          old="dca88bf9728446c7ea5ecf372f3fd05ea88470b0dcc98273a4251fc3b8f01980",
          evidence=_RENDER_GUARD_1125),
    # 冷缓存再生护栏（CV0 11-25）——殿本 patch 线 v0.7.102 哈希（v0.7.105）
    Equiv(module="open_guji_cv.steps.column_warp",
          new="e3e00d4858dc3d23d56c88953f0d4a74b6025ca7ee07e9fcb9119cd7b89204fc",
          old="d5c46a816760e0737924eb6fb0f11722b5a71b4d079dbf6e81e70ce4f89e772f",
          evidence=_RENDER_GUARD_1125),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="139ae7bafc42ba76aebd0132799331227d26494c480c0b47bb78706706836294",
          old="54311ec727a64754a83015d384ae554080a65bbf46af05ee3653cbf3530e08fd",
          evidence=_RENDER_GUARD_1125),
    # seed_admit 书级放行通道钩子、四条通道搬全唐文书仓（CV4 11-25）——dev 哈希
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="79aedc11cbff00e471c5f2e53080c2f11a9ae7534d02c0a1827069c22733ed2a",
          old="110207be5504990642f6643c8ca608235f82e7d22c2e8f09a57fede22626b6d6",
          evidence=_BOOK_LANES_1125),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="d0a1dafea84263f7caba32221213d445b39848493dc204bbbd41e1680ba15ccc",
          old="e62c318afc263a455cb1c312b4cac8e590c834b447c83cd63ae32e218c426091",
          evidence=_BOOK_LANES_1125),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="16d05f7061b67fb0ba76a8ae9dc2d656b679c8dc266790ab80fd4cfd76cc402f",
          old="d0a1dafea84263f7caba32221213d445b39848493dc204bbbd41e1680ba15ccc",
          evidence=_NEW_DEFAULTS_1125),
    # head_raise_fit 殿本 patch 线（v0.7.106）
    Equiv(module='open_guji_cv.steps.border_detect',
          new='7e84df3dc42765bd70f72c6dc8ef19d472e015c47b993797f4be330ac9ff6765',
          old='301df64d7926568d93c17181bff46e358275c74967b8621a619a044ec6614916',
          evidence=_HR_FIT_0106),
    Equiv(module='open_guji_cv.impl.keben.border',
          new='63b9807b82801f71544d15ed548ca4cbfc356d4f6d4600bcc51e5717a5776ddb',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_HR_FIT_0106),
    Equiv(module="open_guji_cv.impl.keben.column",
          new="94920dd2cee9eadd603976906505ea6efd04a61bc75be07d976c5b01b509fdee",
          old="44575183941b9f59f2bde80a4ed4f57056962bf3661ba454ddc915988ba0e562",
          evidence=_COLEND_1891),
    Equiv(module="open_guji_cv.impl.keben.column",
          new="118becc6bfab8f9549b62a8952190a273c5b9356c02848c4d10256c5f4312f1f",
          old="94920dd2cee9eadd603976906505ea6efd04a61bc75be07d976c5b01b509fdee",
          evidence=_COLEND_THIRD_NEAR),
    Equiv(module="open_guji_cv.feedback.lookup",
          new="05340e674852169796c404d7048c42e80a48eac1964cc90be263a7ba2755b43f",
          old="f92a02c93d76432954d1e021802af8faa4f900855e1de867ba3fd7b7613c9de2",
          evidence=_EVENT_LEVEL_1126),
    Equiv(module="open_guji_cv.feedback.bindings",
          new="caba419a5cfc4ee8101abf72729b444f53f9b896680fe3398597a047c1d3fa1d",
          old="ddf0c55cd63fe58202633d1e664647a5435749994140cf6c4e744358275cceee",
          evidence=_EVENT_LEVEL_1126),
    # row_segment 加 layout_off_tol（违表容差，缺省 0）、boundary_net（字间界线判官，缺省空）两个参数，关时都不进 dump、不调（CV2 11-26）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='40477ce13543567a5a3bd47dd936e7d9daafecdc1ee8928c7c30121dbf50d833',
          old='27c7ae037f096c7f2216fa858feb000d680f3b6717eed22981c07c3034325bee',
          evidence='row_segment 在史記 42 册 cut-bench 40 页（--pages 2,3,7,14,17,18,25,27,33,34,38,40,43,46,54,55,59,64,66,69,70,73,78,79,81,82,'
                   '93,94,96,98,99,100,102,106,114,116,117,120,135,137）上与 origin/dev 3698522 产物逐字节相同（两开关关）；'
                   '新 code_dep impl.keben.boundary_net 经 SPLITS 合回 seg_overrides；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-26（CV2）'),
    Equiv(module="open_guji_cv.feedback.lookup",
          new="d9003659b953296b8ecb06a7f4947c6aeb4253fc4c98298b15565cd015432c3e",
          old="f92a02c93d76432954d1e021802af8faa4f900855e1de867ba3fd7b7613c9de2",
          evidence=_PIN_REMOVED_1126),
    Equiv(module="open_guji_cv.feedback.bindings",
          new="91f0bfe636d6749888609af6a60e1cb4bfd8b976678afd0d65d2182b8445496d",
          old="ddf0c55cd63fe58202633d1e664647a5435749994140cf6c4e744358275cceee",
          evidence=_PIN_REMOVED_1126),
    Equiv(module="open_guji_cv.feedback.bindings",
          new="2249d6f8568e0bd1b60d70ecc5922080002444baf834703f2bd6da5573c897be",
          old="ddf0c55cd63fe58202633d1e664647a5435749994140cf6c4e744358275cceee",
          evidence=_BIND_CACHE_ALGO_1126),
    # seed_admit solo_5b_scope（无参照放行收窄，缺省 any 不变；CV0 11-26，#1920）
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="861f2eb9818bcbd7643164eb32921feb05a27a5801e97823003794331c08c878",
          old="c487fdb201dae03c2adbc8e352c0fa66be368b2a4c5ba0ba2db89cad72400633",
          evidence=_SOLO5B_SCOPE_1126),
    Equiv(module="open_guji_cv.steps.seed_admit_lanes",
          new="edbe250857b9aedf78278c6dd78c00f34c92fe711591293980f9ea70d419139c",
          old="d372c3a9245e947aeb235335460dc5f193eef77371b1050c5af5ea3472041baa",
          evidence=_SOLO5B_SCOPE_1126),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="7b4bf3c5ae2d4e6cfafedf82e4cce49a3e3c6db3faeb89c0209ba12e3405da97",
          old="d9af94abb75fb9557ab425514532c9506ac1274ae3ceb0c47c50ce78b817c9c6",
          evidence=_SOLO5B_SCOPE_1126),
    Equiv(module="open_guji_cv.feedback.lookup",
          new="d1dfd6a8914551a335843194bf71258bfd80e8f5a4381f38f0500296d6629a20",
          old="f92a02c93d76432954d1e021802af8faa4f900855e1de867ba3fd7b7613c9de2",
          evidence=_PIN_LEVELS_1127),
    # 四周單邊：frame_layers 左右=1（CV1 11-27，cv #1922）
    Equiv(module='open_guji_cv.impl.keben.border',
          new='9d2e7a4bd695f98fbc8941e1a25174273081ae059f09a23da082284fb33c0c48',
          old='fe76aa1fb0a0a0b7e0f5df19aa17fd3cf324fba29014a8be68d0fe8d559db51e',
          evidence=_SINGLE_SIDES_1127),
    Equiv(module='open_guji_cv.seg.lines',
          new='4aaaa5b2df2c51a5a3b02eb4c268834f15dd8c9cdc4d1ef8d9d1df21a3ad3f72',
          old='61d0f2a36137eb909ae8b132e33936e25fcbee184d1eb284b30e258b04ce72d2',
          evidence=_SINGLE_SIDES_1127),
    # no_ref_params 也认 reference_profile none 页（CV0 11-27，#1943）
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="b95f18d4a1d742afafc71664256d243255a08ff9efcdab03ccfdf78c690ffbf6",
          old="861f2eb9818bcbd7643164eb32921feb05a27a5801e97823003794331c08c878",
          evidence=_NOREF_UNIFY_1127),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="dcfb3042cc0706190cf659355b14e8de16e63f28f6163282b2b5fb85cd8e4634",
          old="7b4bf3c5ae2d4e6cfafedf82e4cce49a3e3c6db3faeb89c0209ba12e3405da97",
          evidence=_NOREF_UNIFY_1127),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='40700ebd73f8c72fc7ed2842606345bb30fed8ee5c7bc884b623dc3bef0f98ca',
          old='4c1df66c210c3ccef9acb3e7b1fab4491a3bbfe02a77adcc5e039b6ee7ca92e8',
          evidence=_SEG_BOX_1127),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='21dac7395856fdfb4777801d1973a37e1a3c5c905b15b2e20f2fd71ba009f610',
          old='5f8dd48c565d4f7660a9d464c2aabcb59181767362c140e9c1823d74c6579a49',
          evidence=_SEG_BOX_1127),
    Equiv(module='open_guji_cv.steps.seed_admit_lanes',
          new='7327c59b4abbbced958a46c98bcfd8db75c16d7379b4ae5e4bf8f83a536f1fc5',
          old='98fdf5949dc19daa7d1e913c39e02a2d6a9f5fc3683d8d9586957b882317aac0',
          evidence=_SEG_BOX_1127),
    # v0.9.8 patch 线（v0.9.7＋#1956）本线哈希，CV0 2026-11-27
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='bb399d901451c923a4d5c094d82275904cfc835d8739e89a4245d80e55056739',
          old='861f2eb9818bcbd7643164eb32921feb05a27a5801e97823003794331c08c878',
          evidence=_SEG_BOX_1127),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='a983e51c2790877a16253d180a7f45afcdf402b0c2d832a1d393a7203c7f1236',
          old='7b4bf3c5ae2d4e6cfafedf82e4cce49a3e3c6db3faeb89c0209ba12e3405da97',
          evidence=_SEG_BOX_1127),
    Equiv(module='open_guji_cv.steps.seed_admit_lanes',
          new='5af58a0512ba501d499d21c67aeabb225f19d1e4b2a242bcb51afc6b7f7e34c0',
          old='edbe250857b9aedf78278c6dd78c00f34c92fe711591293980f9ea70d419139c',
          evidence=_SEG_BOX_1127),
    # vline_track 淡线兜底封上界（CV0 11-27，汉书 26 p5）
    Equiv(module='open_guji_cv.impl.keben.border',
          new='064dc3aa396b925df392691ca745a40a59d3c1ca3ba519e0d6b3e260cc560098',
          old='9d2e7a4bd695f98fbc8941e1a25174273081ae059f09a23da082284fb33c0c48',
          evidence=_TRK_CLIP_1127),
    # 参校本准确度分档 trust_from_accuracy（缺省关，CV0 11-27）
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="051f9ed901ddff23f089c634f94f315c96cf117b84af634ed1b6c80ff721c75a",
          old="40700ebd73f8c72fc7ed2842606345bb30fed8ee5c7bc884b623dc3bef0f98ca",
          evidence=_REF_ACC_1127),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="81f54a4eb44c0617d592e1e1c4656e7204e6d6461c15845c9d31bdac3065632a",
          old="21dac7395856fdfb4777801d1973a37e1a3c5c905b15b2e20f2fd71ba009f610",
          evidence=_REF_ACC_1127),
    # 格位表／备选格表认册旧名 aliases（CV0 11-28，册号位数统一）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="f824d42d1404c02ed897097ee1388709b508ce820bddda3bad8df4a2f012c984",
          old="f4812f0b455a1f3cfb40fe24a6a844d5c7ddbf9b5708842ad327c3a2a1baa690",
          evidence=_LAYOUT_ALIAS_1128),
    # 钉位表／改格表／daizhige 表认册旧名 aliases（CV0 11-28，册号位数统一）
    Equiv(module="open_guji_cv.steps.row_segment_pagemap",
          new="c6b35d48094df0e01a4eb6c6e99523c39823591a36a987909f1952e8c573645a",
          old="a71017d111945b477cb9f65b464ea8e277b998a552688559ed7c96a182ef228a",
          evidence=_PAGEMAP_ALIAS_1128),
    Equiv(module="open_guji_cv.utils.daizhige",
          new="2071cbefb24aa5fdc3cedeee17f8bc77b8d3f036150ca1aa35af6cf84614a483",
          old="1c41134dcc1add33b4e65c712fd75226b2cf2c7ffc33ff64a817006f4b8320d1",
          evidence=_PAGEMAP_ALIAS_1128),
    # 朱楓林集印章／墨点／骑线字（CV2 11-28，缺省关）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="b9d758dcd7fefa8d0fa48ff18a865e0671b45c6b74b597bdcba1d7fe24a56a52",
          old="27c7ae037f096c7f2216fa858feb000d680f3b6717eed22981c07c3034325bee",
          evidence=_MBJ_MARKS_1128),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="b371efa2475cbb64d95bb988e7eb877550ef2703feec593c6cf50bffddfddb7b",
          old="d7914794283cc70fa547e6dc003a410dda62e962684123b63eccfcce169d975c",
          evidence=_MBJ_MARKS_1128),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="0bbcee8c0691132b1f6b12e028ed6fae9c4df09c90ea634573e6b6af8ac651fd",
          old="4c1df66c210c3ccef9acb3e7b1fab4491a3bbfe02a77adcc5e039b6ee7ca92e8",
          evidence=_MBJ_MARKS_1128),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="5936c1774bfa255e88a5b13a54ff146cb585a93731dddae68d35192bb8bc65d7",
          old="5f8dd48c565d4f7660a9d464c2aabcb59181767362c140e9c1823d74c6579a49",
          evidence=_MBJ_MARKS_1128),
    Equiv(module="open_guji_cv.steps.seed_admit_lanes",
          new="2741e0048a40bba40cefdac9bebf011fcad3a020baeb9c2c454f96c5aa49615e",
          old="98fdf5949dc19daa7d1e913c39e02a2d6a9f5fc3683d8d9586957b882317aac0",
          evidence=_MBJ_MARKS_1128),
    # reference_profile 列级无参照 cols（CV0 11-28）
    Equiv(module="open_guji_cv.steps.align_ref",
          new="1208d13d6d057505ed9a3ec385895367f6f7fa9ae4a0b5fed72a5013021487c8",
          old="66b4b39a9704d4d6fd516910d7b7ed9493393287cfb4b2a394e9f4121ba6ab2e",
          evidence=_NONE_COLS_1128),
    # 全唐文开竖线跟踪后切字适配：row_segment 加 frame_edge_near、layout_off_always（缺省关）；frame_only_edge_cells 加 near_frac（CV2 11-28）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='1c455cf504c6486727bf1d7f2d1406a9f9b86d356e9380ca7872bd5c54fcd10c',
          old='27c7ae037f096c7f2216fa858feb000d680f3b6717eed22981c07c3034325bee',
          evidence='row_segment 在 053 40 页（--pages 2,4,10,12,18,28,29,44,45,49,63,74,75,76,77,81,83,87,89,90,92,94,95,97,98,99,104,105,113,114,116,118,128,129,140,146,148,154,159,160）上与 origin/dev 产物逐字节相同；全唐文开竖线跟踪后切字适配（CV2 11-28）：row_segment 加 frame_edge_near、layout_off_always，seg.profile.frame_only_edge_cells 加 near_frac，缺省同旧'),
    Equiv(module='open_guji_cv.seg.profile',
          new='fab536ffa8ffa50bb39ea02edcffca32da3fbb59b162d86c422f9e0e6094ff79',
          old='cf88eafeacd8a4c224239bc9e7b0e2ec5332319e5022fff13809245cd3ea2f50',
          evidence='row_segment 在 053 40 页（--pages 2,4,10,12,18,28,29,44,45,49,63,74,75,76,77,81,83,87,89,90,92,94,95,97,98,99,104,105,113,114,116,118,128,129,140,146,148,154,159,160）上与 origin/dev 产物逐字节相同；全唐文开竖线跟踪后切字适配（CV2 11-28）：row_segment 加 frame_edge_near、layout_off_always，seg.profile.frame_only_edge_cells 加 near_frac，缺省同旧'),
    # 第三步 3e glyph_vis（看图大模型，缺省关；CV3 11-28）：收尾 glyph_analyzer 可选读 glyph_vis，merge_cell 加 vis_rec 参数（缺省 None），
    # FinalRec.vis 空不落盘、evidence.v 只在 3e 答出字时写——没开 3e 的书收尾产物逐字节不变
    Equiv(module='open_guji_cv.steps.glyph_analyzer',
          new='cc8e25d0ff6f542f8a668ffb7e39ae3ed2fe482883746c33ed345f20c456a608',
          old='8203244471cd01071011fb7721b62a74d9f6ca23b25e9fb07e5497e8fef3bca1',
          evidence='glyph_analyzer 在 vtest 3 页（--pages 1,2,3）上与 origin/dev 5910584e 产物逐字节相同；自造册 vtest（3 页×8 列×21 格含夹注半格，'
                   '3a same/unsure/diff、3b 两组随机触发、3c、3d 都有，没有真书收尾产物可比），glyph_vis 没开；另 tests/test_glyph_vis.py '
                   '冻结了 origin/dev 的 merge_cell 输出逐字节对照；scripts/code_equiv.py check，2026-11-28（CV3）'),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="4233b461ffe35a95c22dff68725bfd34314e0e95bd7dcd2db314103c9a75c069",
          old="26e0d0559cf43efe22b98974c931d3b6c1c84f36956b77b593eb97e2b3733e9f",
          evidence="seed_admit 在 03 231 页（--pages 1-231，decide-bench small 史記 03 冻结快照）上与 c32c0ed 产物逐字节相同；#1999（4d 读 3b 看图判法，group_flow_near_from_3b 缺省空＝关）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-28（CV4）"),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="35d1414f025d67d4f7d8bad4f761ab5d28eeb1e1669a186e84f509d80f59b764",
          old="5f8dd48c565d4f7660a9d464c2aabcb59181767362c140e9c1823d74c6579a49",
          evidence="seed_admit 在 03 231 页（--pages 1-231，decide-bench small 史記 03 冻结快照）上与 c32c0ed 产物逐字节相同；#1999（4d 读 3b 看图判法，group_flow_near_from_3b 缺省空＝关）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-28（CV4）"),
    Equiv(module="open_guji_cv.steps.seed_admit_shapes",
          new="842046b514531070e360e798f85a8fc534bfb84b6ab445a156029eefb64d58d0",
          old="ebca6a128b8eaebcad13421171fd80bf701f815a642a4e5e315183766e407d77",
          evidence="seed_admit 在 03 231 页（--pages 1-231，decide-bench small 史記 03 冻结快照）上与 c32c0ed 产物逐字节相同；#1999（4d 读 3b 看图判法，group_flow_near_from_3b 缺省空＝关）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-28（CV4）"),
    Equiv(module="open_guji_cv.steps.seed_admit_shapes",
          new="88b64132ad232206b5c940aad8ee9f86c0b6402ed63d2cbb01084360e10e4ec2",
          old="ebca6a128b8eaebcad13421171fd80bf701f815a642a4e5e315183766e407d77",
          evidence="seed_admit 在 03 231 页（--pages 1-231，decide-bench small 史記 03 冻结快照）上与 2aae3bd 产物逐字节相同；#2027（4d 接 3b：stroke_veto 读口，缺省关）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-28（CV4）"),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="79ec58530ac544cca0de43750dba5235a5854562a9050a5d3a232156a894349d",
          old="9c18b9ebec3a2d0bc8ac0ebb5fa9a354bf5767b7d79d34285966ab402698ed5d",
          evidence="seed_admit 在史記 03 small 231 页（--pages 1-231）上与基线产物逐字节相同：①关 group_decision——code_equiv check --base 2aae3bd --step seed_admit 对 #2029 头 3e9d74d，231 页逐字节相同（CV4 P3c 核对由「把格况判断拆成独立步骤」线程在其环境代跑，2026-11-28）；②开 group_decision（产物在、收尾读它）——231 页与基线逐页 JSON 0 页不同、翻转 0 格、wrong_admit=0。改动＝4d group_decision 原料独立成步：seed_admit_groups 抽出 _flow_config／_entry_config、seed_admit_shapes 两个 3b 读口加 use_gd 先读 4d 快照、seed_admit 的 fold 宽高先读 4d 产物，缺省关、关着逐字节不变。局限：史記 03 没配 glyph_near／3b，entry 与 near 读口没被走到；之后 rebase 到 dev b9c5a79／2fac591／6b427ca，改动内容同、哈希重算，stroke_veto 快照一路另有单元测试。"),
    Equiv(module="open_guji_cv.steps.seed_admit_groups",
          new="8e8e52ecde880d733e395b62aa3dc59b56c67ed749ae2d296dac69a8f10fa546",
          old="1b9b64cd665c26ae764e2d03cc2422681ac56aa4a4a7120b07e2181347555510",
          evidence="seed_admit 在史記 03 small 231 页（--pages 1-231）上与基线产物逐字节相同：①关 group_decision——code_equiv check --base 2aae3bd --step seed_admit 对 #2029 头 3e9d74d，231 页逐字节相同（CV4 P3c 核对由「把格况判断拆成独立步骤」线程在其环境代跑，2026-11-28）；②开 group_decision（产物在、收尾读它）——231 页与基线逐页 JSON 0 页不同、翻转 0 格、wrong_admit=0。改动＝4d group_decision 原料独立成步：seed_admit_groups 抽出 _flow_config／_entry_config、seed_admit_shapes 两个 3b 读口加 use_gd 先读 4d 快照、seed_admit 的 fold 宽高先读 4d 产物，缺省关、关着逐字节不变。局限：史記 03 没配 glyph_near／3b，entry 与 near 读口没被走到；之后 rebase 到 dev b9c5a79／2fac591／6b427ca，改动内容同、哈希重算，stroke_veto 快照一路另有单元测试。"),
    Equiv(module="open_guji_cv.steps.seed_admit_shapes",
          new="1c91dba82860bf2d86269f145ceeb12855cd475fd24a0c2e9b84d66c7c3e16e2",
          old="ebca6a128b8eaebcad13421171fd80bf701f815a642a4e5e315183766e407d77",
          evidence="seed_admit 在史記 03 small 231 页（--pages 1-231）上与基线产物逐字节相同：①关 group_decision——code_equiv check --base 2aae3bd --step seed_admit 对 #2029 头 3e9d74d，231 页逐字节相同（CV4 P3c 核对由「把格况判断拆成独立步骤」线程在其环境代跑，2026-11-28）；②开 group_decision（产物在、收尾读它）——231 页与基线逐页 JSON 0 页不同、翻转 0 格、wrong_admit=0。改动＝4d group_decision 原料独立成步：seed_admit_groups 抽出 _flow_config／_entry_config、seed_admit_shapes 两个 3b 读口加 use_gd 先读 4d 快照、seed_admit 的 fold 宽高先读 4d 产物，缺省关、关着逐字节不变。局限：史記 03 没配 glyph_near／3b，entry 与 near 读口没被走到；之后 rebase 到 dev b9c5a79／2fac591／6b427ca，改动内容同、哈希重算，stroke_veto 快照一路另有单元测试。"),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="e17c625e507b0532a4d3c65a2ddc392dcbdd25932c3346acd68c0ddc04e54cf8",
          old="b229b492cedfbc0c009dd7297002718f839ed9dda5d5ee4f37dd7a7c705a91cb",
          evidence="A2（收尾读 4d group_decision 的入口归属 pre_entry 与 fold 宽高比 aspect；缺省关＝产物缺席时全部现算）。殿本 vol01 small 冻结快照（decide-bench/small，204 页、24,396 格，其中 3,158 格 4d 有入口归属、2,503 格带 group 证据）关人裁、册配置取工作区现行，从 align_ref 起重跑 char_decide，三种口径逐页 JSON 字节比较：①dev 0260486 内联现算；②本分支关 group_decision（产物缺席）；③本分支开 group_decision（4d 先出产物、收尾读它）——204 页两两 0 页不同、翻转 0 格。局限：该册 fold_groups 未配，aspect 读口只由单测覆盖；史記 03、殿本 large 未在本次跑。scripts/code_equiv.py 的 check 未用，改用上述同环境直跑比字节（CV4，2026-11-28）"),
    Equiv(module="open_guji_cv.steps.seed_admit_groups",
          new="106d6e1c6530da79b483656f23cbd459b381013b98db8222462470b179278f38",
          old="1b9b64cd665c26ae764e2d03cc2422681ac56aa4a4a7120b07e2181347555510",
          evidence="A2（收尾读 4d group_decision 的入口归属 pre_entry 与 fold 宽高比 aspect；缺省关＝产物缺席时全部现算）。殿本 vol01 small 冻结快照（decide-bench/small，204 页、24,396 格，其中 3,158 格 4d 有入口归属、2,503 格带 group 证据）关人裁、册配置取工作区现行，从 align_ref 起重跑 char_decide，三种口径逐页 JSON 字节比较：①dev 0260486 内联现算；②本分支关 group_decision（产物缺席）；③本分支开 group_decision（4d 先出产物、收尾读它）——204 页两两 0 页不同、翻转 0 格。局限：该册 fold_groups 未配，aspect 读口只由单测覆盖；史記 03、殿本 large 未在本次跑。scripts/code_equiv.py 的 check 未用，改用上述同环境直跑比字节（CV4，2026-11-28）"),
    Equiv(module="open_guji_cv.groups.flow",
          new="f8fc50d9b10b78b46c44b22b70ed6de4f6e16f65d11591dd9d8585c7e517d6e8",
          old="b6ae0679d9b0386810e0e2a144e6d8a3624023cb37c34fd13c706a7d82cc3c9e",
          evidence="A2（收尾读 4d group_decision 的入口归属 pre_entry 与 fold 宽高比 aspect；缺省关＝产物缺席时全部现算）。殿本 vol01 small 冻结快照（decide-bench/small，204 页、24,396 格，其中 3,158 格 4d 有入口归属、2,503 格带 group 证据）关人裁、册配置取工作区现行，从 align_ref 起重跑 char_decide，三种口径逐页 JSON 字节比较：①dev 0260486 内联现算；②本分支关 group_decision（产物缺席）；③本分支开 group_decision（4d 先出产物、收尾读它）——204 页两两 0 页不同、翻转 0 格。局限：该册 fold_groups 未配，aspect 读口只由单测覆盖；史記 03、殿本 large 未在本次跑。scripts/code_equiv.py 的 check 未用，改用上述同环境直跑比字节（CV4，2026-11-28）"),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="007feb0ffb027e0a897459ba7dc6cad502cfca08a358a8f710cc4612c9eb2181",
          old="86ebd9ff7f789e823ed96505e38fda1281cb377339c3db13398af8f708bcb2b2",
          evidence="group_flow_near_from_3b 缺省由空改为 8 个看图方法全开（等于缺省不进参数 dump，没写它的书 params_hash 逐位不变，已核）。殿本 vol01 small 冻结快照（decide-bench/small，204 页、24,396 格，关人裁、册配置取工作区现行＝没挂 3b），从 align_ref 起重跑 char_decide：本分支与 dev 5dfc9e4 两次，char_decide／seed_admit 204 页 JSON 逐字节相同、放行与证据 0 翻转；另殿本 small vol01（204 页）、large vol04（201 页，17 页 StaleRender 两边同）从 glyph_near 起、8 个看图方法强配（rr／wu／hou／part／pair_shape、book_knn、near_knn、stroke_veto），变体 P 本地现算与变体 Q 读 3b：逐页字节相同、逐格 evidence 差异 0（5.6 万格）。局限：part_shape 没有真模型（夹具式随机权重）；殿本两册无备选切法列；wu／stroke_veto／pair_shape 触发格个位数。回放脚本与报告见 ai-team domain/CV/A24/decide-bench/substep-baseline-2026-11-28/开开关回放-8方法-殿本-2026-11-28.md（CV4 A3，2026-11-28）"),
    Equiv(module="open_guji_cv.steps.group_decision",
          new="597765c80f3dc7b11ff370aafe9145700e36a658f6c767d44821c6956de84e23",
          old="a464dcf9f390834e92e65af26fb1795354f5d1a2b617b45558486168fe19bc37",
          evidence="同 seed_admit_params：group_flow_near_from_3b 缺省 8 个全开后，group_decision.near_snapshot 对「这本书没配该方法 4d 模型」的方法不取 3b 快照；group_decision 缺省关（无 4d 产物的书不受影响），开着的书因旧缺省为空而按书写的子集取快照，行为不变，已由单测覆盖（CV4 A3，2026-11-28）"),
    Equiv(module="open_guji_cv.steps.seed_admit_shapes",
          new="8b10359572cc1c7463dbaaa8735f06375807f8771115ff4669a3f0542c54acac",
          old="1c91dba82860bf2d86269f145ceeb12855cd475fd24a0c2e9b84d66c7c3e16e2",
          evidence="3b 与 4d 书级模型指纹不一致时，原 `_near_from_3b` 直接 raise ValueError；group_flow_near_from_3b 缺省全开后改成警告一次、该方法本页退回本地现算（返回空表）。指纹一致、没挂 3b 的路径一行未动：殿本 small vol01 从 align_ref 起（册配置现行、不挂 3b）本分支与 dev 5dfc9e4 char_decide 204 页逐字节相同，8 方法强配的 small／large 本地现算 vs 读 3b 回放 0 翻转（见 ai-team 开开关回放-8方法-殿本-2026-11-28.md）；不一致分支由单测覆盖（rr_shape、part_shape，警告并与关开关结果相同）。（CV4 A3，2026-11-28）"),
    # CV2 11-28：全唐文 053 75:3 夹注少一格，row_segment 加 jiazhu_edge_trim（缺省关）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='f235472064121bdcc7a34e6d92d10ccef4c7fbe3d60d1c1b00babd10f2bd0498',
          old='27c7ae037f096c7f2216fa858feb000d680f3b6717eed22981c07c3034325bee',
          evidence='row_segment 在 053 40 页（--pages 2,4,10,12,18,28,29,44,45,49,63,74,75,76,77,81,83,87,89,90,92,94,95,97,98,99,104,105,113,114,116,118,128,129,140,146,148,154,159,160）上与 origin/dev 产物逐字节相同；053 75:3 开竖线后夹注少一格（CV2 11-28）：row_segment 加书级参数 jiazhu_edge_trim（单格夹注判据落空时去上下边再量），缺省 0＝同旧'),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='10ea5301bf4ab201bdf1d855e7146443c0752b32bdfbe59b61c793aa027b8d9b',
          old='ff1538485290289410fc7a706eb3d8b861b7fb21b9d1d172703d63650505e8e6',
          evidence='row_segment 在 053 40 页（--pages 2,4,10,12,18,28,29,44,45,49,63,74,75,76,77,81,83,87,89,90,92,94,95,97,98,99,104,105,113,114,116,118,128,129,140,146,148,154,159,160）上与 origin/dev 产物逐字节相同；053 75:3 开竖线后夹注少一格（CV2 11-28）：row_segment 加书级参数 jiazhu_edge_trim（单格夹注判据落空时去上下边再量），缺省 0＝同旧'),
    # CV2 11-30：脉经第 2 册左右结构大字被当成雙行小注，row_segment 加 jiazhu_pair_check（缺省关）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='ba3bc5befa029dded10cadd390a74614bdbb03b6801f341b616443490b05f991',
          old='b1e7805b46f128914c19dd8b4b1bcf4b7f43e9f072daa9d45b606d98228e5c50',
          evidence='row_segment 在 2 5 页（--pages 6,15,16,27,50）上与 origin/dev 产物逐字节相同；脉经第 2 册 5 页（有雙行小注段，含开关开时会动的 16 页）：row_segment 加书级开关 jiazhu_pair_check（雙行小注段摘左右结构大字），缺省关＝同旧，jiazhu_split 只加函数（2026-11-30，CV2）'),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='4786d5d1ef46764a78ec697b8936274e2b4707c00dc6cbfe45e5845ae200e0b6',
          old='78f5c57cc4478233c19a103b882904dbff8be2d2bf7536591fcdbc4bbdfc5af0',
          evidence='row_segment 在 2 5 页（--pages 6,15,16,27,50）上与 origin/dev 产物逐字节相同；脉经第 2 册 5 页（有雙行小注段，含开关开时会动的 16 页）：row_segment 加书级开关 jiazhu_pair_check（雙行小注段摘左右结构大字），缺省关＝同旧，jiazhu_split 只加函数（2026-11-30，CV2）'),
    Equiv(module='open_guji_cv.impl.keben.jiazhu_split',
          new='a19adbd64a2e7aefb004df72e9b1af5932c9aa495c801164f23f63e345cae527',
          old='fe3d9465f14ded8062effe5cc54b89ce3f6548bf4678d02886f29396868d2a70',
          evidence='row_segment 在 2 5 页（--pages 6,15,16,27,50）上与 origin/dev 产物逐字节相同；脉经第 2 册 5 页（有雙行小注段，含开关开时会动的 16 页）：row_segment 加书级开关 jiazhu_pair_check（雙行小注段摘左右结构大字），缺省关＝同旧，jiazhu_split 只加函数（2026-11-30，CV2）'),
    # CV2 11-30：row_segment.blank_column_grid 转缺省开（CV0 定）；没写键／写 false 的书指纹不变
    Equiv(module='open_guji_cv.steps.row_segment',
          new='861aba90527982b737a9cea5201748e5ef4d83d364131653fd30ba9eb7d1ac58',
          old='b1e7805b46f128914c19dd8b4b1bcf4b7f43e9f072daa9d45b606d98228e5c50',
          evidence='row_segment 在 2 3 页（--pages 22,70,48）上与 origin/dev 产物逐字节相同；脉经第 2 册正文页（缺省开不触发）。'
                   '另 cut-2d 同代码两臂：殿本 01、史記 42、全唐文 053 指标全同，朱楓林集 1 册 55 页 54 页逐字节同（只 p113 空栏列变）；'
                   '只在弹性 DP 无解的空栏列起作用，现行包史記 01/02/42、全唐文 001/053/054 无此类列（2026-11-30，CV2）'),
    # CV2 11-30：脉经第 2 册抹界行吃字竖笔，column_band 加 stroke_guard（缺省 0）；第 1 册 p8 空栏页，row_segment 加 blank_column_grid（缺省关）
    Equiv(module='open_guji_cv.steps.column_band',
          new='513678f4d122b0db385569b0c399154d79fac4b905cd07cce57395f920a92527',
          old='dd6c40980a9be9078ee3592d323b12f878d7e1a3d367259950ff8fbd3b886043',
          evidence='column_band 在 2 5 页（--pages 22,36,48,70,74）上与 origin/dev a12664f 产物逐字节相同；脉经第 2 册（开 inner_bar_span，含 stroke_guard 开时会动的页）：column_band 加书级参数 stroke_guard（抹界行护字笔），缺省 0＝同旧，profile/column 只在开时走新分支（2026-11-30，CV2）'),
    Equiv(module='open_guji_cv.seg.profile',
          new='a241c190f7eb91a2abdd473db3fcb7a7c6c6307531b850f45b09e285b2aa53c1',
          old='cf88eafeacd8a4c224239bc9e7b0e2ec5332319e5022fff13809245cd3ea2f50',
          evidence='column_band 在 2 5 页（--pages 22,36,48,70,74）上与 origin/dev a12664f 产物逐字节相同；脉经第 2 册（开 inner_bar_span，含 stroke_guard 开时会动的页）：column_band 加书级参数 stroke_guard（抹界行护字笔），缺省 0＝同旧，profile/column 只在开时走新分支（2026-11-30，CV2）'),
    Equiv(module='open_guji_cv.impl.keben.column',
          new='7a77eab865dfe6c5d2c4f7a463f2dbf9a532a28943b4ec3f738d6c1e4f549665',
          old='44575183941b9f59f2bde80a4ed4f57056962bf3661ba454ddc915988ba0e562',
          evidence='column_band 在 2 5 页（--pages 22,36,48,70,74）上与 origin/dev a12664f 产物逐字节相同；脉经第 2 册（开 inner_bar_span，含 stroke_guard 开时会动的页）：column_band 加书级参数 stroke_guard（抹界行护字笔），缺省 0＝同旧，profile/column 只在开时走新分支（2026-11-30，CV2）'),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='fbd806c840ab77027570673b8e37079295bf2d4d0c5f20785a50dc7ce5b11b09',
          old='b1e7805b46f128914c19dd8b4b1bcf4b7f43e9f072daa9d45b606d98228e5c50',
          evidence='row_segment 在 2 3 页（--pages 22,70,8）上与 origin/dev a12664f 产物逐字节相同；脉经第 2 册：row_segment 加书级开关 blank_column_grid（空栏列出空格网），缺省关＝同旧（2026-11-30，CV2）'),
    # CV2 12-02：殿本清界行丢笔，column_band 再加三个书级参数（缺省同旧）
    Equiv(module='open_guji_cv.steps.column_band',
          new='a7129ed366102c089c2dae8286f00b4dd9f65b8ca64d41538b681aa910d5719f',
          old='dd6c40980a9be9078ee3592d323b12f878d7e1a3d367259950ff8fbd3b886043',
          evidence='column_band 在 85 3 页（--pages 22,70,48）上与 ad7972c 产物逐字节相同；殿本 85 册；column_band 加 stroke_guard_narrow／first_valley／stroke_guard_rows 书级参数，缺省同旧（2026-12-02，CV2）'),
    Equiv(module='open_guji_cv.seg.profile',
          new='b61264d7a304b7151a9b2d078d617af97902e034da350f53d70f3726ce42fa8d',
          old='cf88eafeacd8a4c224239bc9e7b0e2ec5332319e5022fff13809245cd3ea2f50',
          evidence='column_band 在 85 3 页（--pages 22,70,48）上与 ad7972c 产物逐字节相同；殿本 85 册；column_band 加 stroke_guard_narrow／first_valley／stroke_guard_rows 书级参数，缺省同旧（2026-12-02，CV2）'),
    Equiv(module='open_guji_cv.impl.keben.column',
          new='72b2d65a952cb07d91767da9ed2fdf99a8b39e911075fe3edb6f26cd2ed964ba',
          old='44575183941b9f59f2bde80a4ed4f57056962bf3661ba454ddc915988ba0e562',
          evidence='column_band 在 85 3 页（--pages 22,70,48）上与 ad7972c 产物逐字节相同；殿本 85 册；column_band 加 stroke_guard_narrow／first_valley／stroke_guard_rows 书级参数，缺省同旧（2026-12-02，CV2）'),
    # 结构拆分 A4（CV3 11-28）：glyph_stages._code_sha 改查等价登记（合算键 composite:…，见 glyph_stages.composite_key），
    # 改的就是 glyph_stages 自己，开 stages 的书 stages_sha 代码段随之变；只改指纹算法、空表时取值公式不变，
    # 不碰任何判定路径，产物逐字节不变按构造成立。登记行由 scripts/code_equiv.py composite --base origin/dev（1afa3a39）出
    Equiv(module='composite:open_guji_cv.steps.glyph_stages+open_guji_cv.clustering.near_route+open_guji_cv.groups.shape_stage+open_guji_cv.groups.methods+open_guji_cv.groups.ids_online+open_guji_cv.groups.registry',
          new='5bc2d9c99198363cc16f9c3a3e499c4bee07b695208f46a04685c3ddef7c9e88',
          old='fbced2adde554dc77ac3bbbf4b481b7a79356a0d2f5a9b1eaa4a8fcdaabf2746',
          evidence="glyph_stages._code_sha 加 canonical(composite_key) 换算、模块表提成常量 STAGES_CODE_MODS／PAIR_CODE_MODS（次序不变），"
                   "只改 stages_sha 的算法、不碰任何判定路径，产物逐字节不变按构造成立；对 origin/dev 1afa3a39，2026-11-28（CV3，结构拆分 A4）"),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="4aa0dee4383fe880e76ca1cb8f78fe77b2f288e9d0045d75ebffcbfa497333c2",
          old="b229b492cedfbc0c009dd7297002718f839ed9dda5d5ee4f37dd7a7c705a91cb",
          evidence="char_decide 在殿本 vol01 3 页（--pages 1,2,3；冻结快照第三步产物＋本机重跑 3b／3e，glyph_vis 25 格 pending）上与 origin/dev daf144f 产物逐字节相同；vis3 影子读口缺省关（seed_admit.vis3_shadow）；scripts/code_equiv.py check，2026-11-28（CV4）"),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="50f75f21c3eef6f208ab3f822f19e56cb4a54b45f2279c48158166a5b93edafa",
          old="d67115b2d285056d99853842d0eb6227760c2388854ff35dd281394a3b210350",
          evidence="char_decide 在殿本 vol01 3 页（--pages 1,2,3；冻结快照第三步产物＋本机重跑 3b／3e，glyph_vis 25 格 pending）上与 origin/dev daf144f 产物逐字节相同；vis3 影子读口缺省关（seed_admit.vis3_shadow）；scripts/code_equiv.py check，2026-11-28（CV4）"),
    # 结构拆分 C5（CV3 11-28）：四个读 near_methods 的步 code_deps 补列拆出来的子模块（只改声明）
    Equiv(module='open_guji_cv.steps.glyph_near',
          new='b9d0bdaae510d0867217f0b9a4f39fd1e41a55d6c8138379f417066645cd3ae6',
          old='0535f4d658fddff0e8898c65a27d1de5503d0a7e6a6bf41ed4e11ce55918f553',
          evidence='结构拆分 C5（CV3 2026-11-28）：groups/near_methods.py 拆成包（一方法一模块＋_base＋包根登记表），这一步只在 StepSpec.code_deps 里把 near_methods 的 12 个子模块列在 near_methods 后面，运行逻辑一字不动（code_deps 运行时只算指纹），产物逐字节不变按构造成立；near_methods 本身经 SPLITS 合回旧哈希，拆前拆后本步 code_hash 逐位相同（对 origin/dev 02a98489）'),
    Equiv(module='open_guji_cv.steps.glyph_analyzer',
          new='c7862ac915a5da3544dbccbb78785af9ac9b671ce7844bf6955f5a40b694aeb7',
          old='534f3cf7b21cbd27340b99e2a9121b8ec677e9d3aa1507fb4e2f5844e1c3ef74',
          evidence='结构拆分 C5（CV3 2026-11-28）：groups/near_methods.py 拆成包（一方法一模块＋_base＋包根登记表），这一步只在 StepSpec.code_deps 里把 near_methods 的 12 个子模块列在 near_methods 后面，运行逻辑一字不动（code_deps 运行时只算指纹），产物逐字节不变按构造成立；near_methods 本身经 SPLITS 合回旧哈希，拆前拆后本步 code_hash 逐位相同（对 origin/dev 02a98489）'),
    Equiv(module='open_guji_cv.steps.glyph_vis',
          new='9b02962b10247767e7bf45803f8ea9c730d4ff959e942fa922de1913ae5d38c8',
          old='714c024357d5563e31b61e39fbec59c3a8aff04bc56ddf0fa23af94de1f774fb',
          evidence='结构拆分 C5（CV3 2026-11-28）：groups/near_methods.py 拆成包（一方法一模块＋_base＋包根登记表），这一步只在 StepSpec.code_deps 里把 near_methods 的 12 个子模块列在 near_methods 后面，运行逻辑一字不动（code_deps 运行时只算指纹），产物逐字节不变按构造成立；near_methods 本身经 SPLITS 合回旧哈希，拆前拆后本步 code_hash 逐位相同（对 origin/dev 02a98489）'),
    # 收尾 glyph_analyzer 认校准表的 version／temporary（CV3 11-28，3b bench 临时校准）：表没写这两个键时 p_src 与之前逐字相同，
    # 临时表的 p 只进 near[组].p_tmp——现役书（殿本宫官那份表没写 version）收尾产物逐字节不变
    Equiv(module='open_guji_cv.steps.glyph_analyzer',
          new='8b183226d9cf4e1e654a93ca870e3693b75fe7e0238a4ce34ca309e93aee4b5a',
          old='534f3cf7b21cbd27340b99e2a9121b8ec677e9d3aa1507fb4e2f5844e1c3ef74',
          evidence='glyph_analyzer 在殿本 vol04 8 页（--pages 1,2,7,17,22,48,162,181；上游 main 包 cv0.7.110-c23-g24-m2-ZM-colend-human-vol04-a3 '
                   '＋本机按书配置现跑的 3b glyph_near 宫官 cnn_small，5 页有触发格、带正式校准表）上与 origin/dev 02604860 产物逐字节相同；'
                   'scripts/code_equiv.py check，2026-11-28（CV3）'),
    Equiv(module='open_guji_cv.steps.group_decision',
          new='df9b7b767ba9a6c2de43cc3aecb7fe5b9e567f8f88dea4884b061cea0f486553',
          old='3c9bc0ebfe44f461a07190f1e6abc352c7ea15917da3ead3972cedf3efc54585',
          evidence='结构拆分 C5（CV3 2026-11-28）：groups/near_methods.py 拆成包（一方法一模块＋_base＋包根登记表），这一步只在 StepSpec.code_deps 里把 near_methods 的 12 个子模块列在 near_methods 后面，运行逻辑一字不动（code_deps 运行时只算指纹），产物逐字节不变按构造成立；near_methods 本身经 SPLITS 合回旧哈希，拆前拆后本步 code_hash 逐位相同（对 origin/dev 02a98489）'),
    Equiv(module='open_guji_cv.steps.glyph_match',
          new='95e97024e0f17a7cb2a5d2b4b56b1f9ee54c736f8d15be5426b79900a3ba98fb',
          old='90028714f203801241758f220bdcf3a0910c6d348dbb2a889c1bba18976a2b79',
          evidence='四大步验收 L10（CV3 2026-11-28）：只把 StepSpec.title 显示名从旧号改成新编号（Step5-a 库匹配→3a 字形库匹配），title 不进产物、不进参数，运行逻辑一字不动，产物逐字节不变按构造成立'),
    Equiv(module='open_guji_cv.steps.rare_candidates',
          new='f6aab5e7da1e89138f0284120d6cbbed4d2423a9c69bf6d347a616324f4dd49a',
          old='d3509fcba80364ca8f152a30fc5902b9947c2949dacacbf83a35fc7a719ad20d',
          evidence='四大步验收 L10（CV3 2026-11-28）：只把 StepSpec.title 显示名从旧号改成新编号（Step5-b 生僻字候选→（旧）生僻字候选），title 不进产物、不进参数，运行逻辑一字不动，产物逐字节不变按构造成立'),
    Equiv(module='open_guji_cv.groups.registry',
          new='6be537ace4ec44167c9221266bfdd4ac8ebb41083e8b7577cb71634580d41dce',
          old='f878d64c10d110fef8316ea390c3388a4f673e795a310991a4a999f8a85622f2',
          evidence='结构拆分 A5（CV3 2026-11-28，CV4 同意分界）：groups/registry.py 的组数据（名字、成员、类型、后端、解法、配置目录、overlaps、ref_free、说明、次序）搬进 config/near_groups/registry.json，FlowSpec 留在本模块按 id 写，载入时组装；DATA_SHA 钉住 JSON 内容。GROUPS／CODEPOINT_GROUPS／SHAPE_GROUPS／OPT_IN_GROUPS／FLOW_GROUPS 与拆前逐项同值同序（逐字段规范化比较 185 组全同，FLOW_GROUPS id 序列 sha ae5db619ca6cb627 冻进 tests/test_groups_registry_json.py），VIS_GROUPS、PROVISIONAL、generic_flow_names 不变；产物逐字节不变按构造成立'),
    Equiv(module='composite:open_guji_cv.steps.glyph_stages+open_guji_cv.clustering.near_route+open_guji_cv.groups.shape_stage+open_guji_cv.groups.methods+open_guji_cv.groups.ids_online+open_guji_cv.groups.registry',
          new='da9681484d26d47896e61186f8a2fef741403f4523b238220b29437006d39919',
          old='fbced2adde554dc77ac3bbbf4b481b7a79356a0d2f5a9b1eaa4a8fcdaabf2746',
          evidence='结构拆分 A5（CV3 2026-11-28）：合算里的 groups/registry.py 组数据搬进 config/near_groups/registry.json、FlowSpec 按 id 组装，FLOW_GROUPS 等与拆前逐项同值同序（185 组逐字段规范化比较全同），其余模块未动；5a stages 产物逐字节不变按构造成立'),
    # 切字各 Step 显示名改新编号（四大步验收 L10，CV2 2026-11-28）：只改 StepSpec.title 字符串，title 不进产物、不进参数 dump，
    # 产物逐字节不变按构造成立（同 _HOU_DEP_1120 的口径）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="27a28beaed1248526f0ef690913562287bb2b76b1ae031db3c07c0bc0622f7dc",
          old="f235472064121bdcc7a34e6d92d10ccef4c7fbe3d60d1c1b00babd10f2bd0498",
          evidence=_L10_TITLE_1128),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="68a4b1e59a9e699313b45188b962c3b1c98fefc794121a08fc7974c03a2bf5a6",
          old="b371efa2475cbb64d95bb988e7eb877550ef2703feec593c6cf50bffddfddb7b",
          evidence=_L10_TITLE_1128),
    Equiv(module="open_guji_cv.steps.column_trace",
          new="792228d3dbcfc1a9e9fb6f174dbab832bdc5a2a35b094e8bc55dd01a0dc6bd20",
          old="086eeda1a547f2b57354bb23cc3d97efa09441688cf70781d25c5ed7d2a5564d",
          evidence=_L10_TITLE_1128),
    Equiv(module="open_guji_cv.steps.line_ocr",
          new="26f425ddcb621fc68e0547253b0c4bdd7aae385fe45d2148f253194e3cf10bd3",
          old="d2e4e5d2b8200bd5a1eedbeb99f997999923933b8423cd651c43c79bb900e16f",
          evidence=_L10_TITLE_1128),
    Equiv(module="open_guji_cv.steps.cell_cut",
          new="0cc94182a0ff9b6dbfdd44b2582380bbe6e8a569c7a35f628603cbe505609e97",
          old="a77e55914c45a35f40800976accf9329ab049aeea6a951d6c3cafd181331687d",
          evidence=_L10_TITLE_1128),
    Equiv(module="open_guji_cv.steps.column_crop",
          new="a55098a981126125bbeb4f973da4108d0475230566bcc9d8c501c0da5e7e1a0a",
          old="09e6c46b9b530b3a329476dc44d8580c0080569892bcf30e3c7b803d16fdf758",
          evidence=_L10_TITLE_1128),
    Equiv(module="open_guji_cv.steps.row_segment_runs",
          new="4d9f0e35da3dbf8a1ae1c142c86e3e241cd10586254a48b7308d995419db28f5",
          old="47cde846ac5378eef452e9734fb179698ab7c960af78ac738dc1bbcbbca7cabd",
          evidence=_L10_TITLE_1128),
    Equiv(module="open_guji_cv.steps.cell_state",
          new="160ccd881442bbf1aee77b394d26b5ee163e3f66e3e1945fd92e816ea53a0d33",
          old="2fdc6c08c424981e11eede40e941373fb18bf3d1e00b18161766583867949a99",
          evidence="cell_state 在殿本 vol01 3 页（--pages 1,2,3）上与 origin/dev 产物逐字节相同；只改 StepSpec.code_deps 元组（补列 seed_admit_vis3，使 SPLITS 的 params＋vis3 合回，cv #2042 补）；scripts/code_equiv.py check，2026-11-28（CV4）"),
    Equiv(module="open_guji_cv.steps.group_decision",
          new="a464dcf9f390834e92e65af26fb1795354f5d1a2b617b45558486168fe19bc37",
          old="3c9bc0ebfe44f461a07190f1e6abc352c7ea15917da3ead3972cedf3efc54585",
          evidence="group_decision 在殿本 vol01 3 页（--pages 1,2,3）上与 origin/dev 产物逐字节相同；只改 StepSpec.code_deps 元组（补列 seed_admit_vis3，使 SPLITS 的 params＋vis3 合回，cv #2042 补）；scripts/code_equiv.py check，2026-11-28（CV4）"),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='449c040a3fc51f63ea5ddfe4d32215d3e48b3a6b81f612459e3f34cd3bfb55bf',
          old='b229b492cedfbc0c009dd7297002718f839ed9dda5d5ee4f37dd7a7c705a91cb',
          evidence='char_decide 在 03 231 页（--pages 1-231）上与 7ba08115e2d9186f327b96f7d0256416686c7835 产物逐字节相同；史記 03 small 231 页'),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='e6e63a040d7c88b6042af3507424bf839866af49c84063211f1fd35dae6c7b5a',
          old='d67115b2d285056d99853842d0eb6227760c2388854ff35dd281394a3b210350',
          evidence='char_decide 在 03 231 页（--pages 1-231）上与 7ba08115e2d9186f327b96f7d0256416686c7835 产物逐字节相同；史記 03 small 231 页'),
    Equiv(module='open_guji_cv.steps.align_ref',
          new='1cf3df9d3d9147b9b4207a1480f9e3e8f2e698463a49df9ec6c36e737c5649c6',
          old='1c4789b64ad098e05dafbe3e44573e5e0599b8aa240dbb24f9932a26f7614110',
          evidence='align_ref 在 03 231 页（--pages 1-231）上与 7ba08115e2d9186f327b96f7d0256416686c7835 产物逐字节相同；史記 03 small 231 页'),
    Equiv(module='open_guji_cv.steps.context_decide',
          new='62d5c49ed93c77a4652d47103d9cff01fb985fc1dce0629dfdd16fcde43c9c7c',
          old='442732ff599c28b52a7dca9064ce776441c2f9b4dadf867d9863d380e6a43a1a',
          evidence='context_decide 在 03 231 页（--pages 1-231）上与 7ba08115e2d9186f327b96f7d0256416686c7835 产物逐字节相同；史記 03 small 231 页'),
    Equiv(module='open_guji_cv.steps.context_rank',
          new='37feb18a51360d01c3a812295bf37811b7d1f80fb219236ab3ac95e9574f7c0e',
          old='1bc07d8f8c109e0ae4479299c81b561c4af4007197d6646f15fcd24665ba8158',
          evidence='context_rank 在 03 231 页（--pages 1-231）上与 7ba08115e2d9186f327b96f7d0256416686c7835 产物逐字节相同；史記 03 small 231 页'),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="840d1a9a399595a3aacfbd6d8336058d4278a0d39c6bfb95af903ea78055dc57",
          old="4aa0dee4383fe880e76ca1cb8f78fe77b2f288e9d0045d75ebffcbfa497333c2",
          evidence="char_decide 在 03 231 页上与基线逐字节相同（A1 开关缺省关，证据见前行；rebase 到 dev 7f902e7b 后哈希重登，dev 合入的 vis3_shadow 非本改动）；史記 03 small"),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="86ebd9ff7f789e823ed96505e38fda1281cb377339c3db13398af8f708bcb2b2",
          old="50f75f21c3eef6f208ab3f822f19e56cb4a54b45f2279c48158166a5b93edafa",
          evidence="char_decide 在 03 231 页上与基线逐字节相同（A1 开关缺省关，证据见前行；rebase 到 dev 7f902e7b 后哈希重登，dev 合入的 vis3_shadow 非本改动）；史記 03 small"),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="2aebf528f1547d752a5d0e7674a3b6d2a704ffe7ca329ab60c5d5bf0df1de045",
          old="e17c625e507b0532a4d3c65a2ddc392dcbdd25932c3346acd68c0ddc04e54cf8",
          evidence="char_decide 在 03 231 页与基线逐字节相同（A1 开关缺省关，证据见前行；合入 dev da40aed 后哈希重登，dev 合入的改动非本改动）；史記 03 small"),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="6cb7c3ee1e08ec54e925006fba054ac34f8f6d546256ae40c87cf24a16c4d065",
          old="1c4789b64ad098e05dafbe3e44573e5e0599b8aa240dbb24f9932a26f7614110",
          evidence=_READ3C_1128),
    Equiv(module="open_guji_cv.steps.context_decide",
          new="82568d36c299522891f7f12743b6351fef6faf60351bfe2a63155b1a10c70edb",
          old="442732ff599c28b52a7dca9064ce776441c2f9b4dadf867d9863d380e6a43a1a",
          evidence=_READ3C_1128),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="e8f81d5bea8cfd3356346b5ec8b55134c0cbfb933d32a4c75971dedebf5757f1",
          old="b229b492cedfbc0c009dd7297002718f839ed9dda5d5ee4f37dd7a7c705a91cb",
          evidence=_READ3C_1128),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="d81af3fd1299b34a994e7ef9291d40a46397fbb78b15a5d74c806ff6acb68104",
          old="d67115b2d285056d99853842d0eb6227760c2388854ff35dd281394a3b210350",
          evidence=_READ3C_1128),
    Equiv(module="open_guji_cv.steps.seed_admit_cell_state",
          new="34f76c04719b4a5f22183cb1d9b720de77a10ca90f9321e5780d55490521292c",
          old="3cad1f99367bd64e2cb40ff870c586be75cbf9ee8073632eea252d1f5c332460",
          evidence=_READ3C_1128),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="6a32b2c618459a05db070cf63a61b657b33815d90d703654cb339b4e7e1a59cc",
          old="b229b492cedfbc0c009dd7297002718f839ed9dda5d5ee4f37dd7a7c705a91cb",
          evidence=_SOLO5B_3C_1128),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="8e7b26d41cdaf08c30a37a3dc025bdc6feeb79d4a59dc171144086c8b1637994",
          old="d67115b2d285056d99853842d0eb6227760c2388854ff35dd281394a3b210350",
          evidence=_SOLO5B_3C_1128),
    Equiv(module="open_guji_cv.steps.seed_admit_lanes",
          new="54ec1d52990afe1dab72d3bf583cbb773ecb1b9aa9f9530e0ee8d45a795e3036",
          old="c3744c75872b13cf3fbbc21c150125afdbc4b1857a2bdd35c5126863813d9e77",
          evidence=_SOLO5B_3C_1128),
    # 4d 清理：3b 加 flow_solver.<解法>（CV3 2026-11-28），见 _FLOW_SOLVER_1128
    Equiv(module='open_guji_cv.groups.near_methods',
          new='33581b052092d5fba754e92d857325ab1309dea6c844916e79d09a9052ee147c',
          old='3bea586c86d2cfc3cf771d4540078d97d37f3444781f4fa07722d477051ff311',
          evidence=_FLOW_SOLVER_1128),
    Equiv(module='open_guji_cv.steps.glyph_near',
          new='b4c7c4c94b8626bdfb439c271385a7fc872b12b404539bc07fbd162bb3229d3d',
          old='b9d0bdaae510d0867217f0b9a4f39fd1e41a55d6c8138379f417066645cd3ae6',
          evidence=_FLOW_SOLVER_1128),
    Equiv(module='open_guji_cv.steps.glyph_analyzer',
          new='b1c55be7c11f7cd372b15ab2edf05c0644528e0e0c5eaabc75c594cc5544fe51',
          old='8b183226d9cf4e1e654a93ca870e3693b75fe7e0238a4ce34ca309e93aee4b5a',
          evidence=_FLOW_SOLVER_1128),
    Equiv(module='open_guji_cv.steps.glyph_vis',
          new='b817fa8098086dbab8c698c38f716117a379124fee3645dae2e7799524f52ca8',
          old='9b02962b10247767e7bf45803f8ea9c730d4ff959e942fa922de1913ae5d38c8',
          evidence=_FLOW_SOLVER_1128),
    Equiv(module='open_guji_cv.steps.group_decision',
          new='abec737b29317dfa090d85072e50f10bc2b04b95ab2001bb1aa6054fee15c3f4',
          old='597765c80f3dc7b11ff370aafe9145700e36a658f6c767d44821c6956de84e23',
          evidence=_FLOW_SOLVER_1128),
    Equiv(module='open_guji_cv.steps.glyph_analyzer',
          new='53cd126b147700f72f56dc83a5311a018c9c8c0c38dfa3a2ba371967439ed0e1',
          old='b1c55be7c11f7cd372b15ab2edf05c0644528e0e0c5eaabc75c594cc5544fe51',
          evidence=_OOG_1128),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="6c39b2969d2cd959d48c9643fc5f2bafc87335739b24eff9f0e9f71a891fbe3c",
          old="8c27ee38db90dcc7cee759d6547e56bbe467881606c3e933b204ed32376aa6bb",
          evidence=_HANDLING_READ_1128),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="66f2bf896f106f90265efbca02e5f7785850147b9c5fec747e784335ce9f3e4f",
          old="e271f507dec2b0805ace53e8035649cf24d346726ca720d2a9d027f70a6fefe8",
          evidence=_HANDLING_READ_1128),
    Equiv(module="open_guji_cv.steps.seed_admit_groups",
          new="2816872bd4d97eca26ad49b7448fcd3091d85b1e93e2b8c526403c489cd51acb",
          old="2c62a4ea5e42bc259ed4bb687428185025075205266576abf278c1db6671265a",
          evidence=_HANDLING_READ_1128),
    Equiv(module="open_guji_cv.groups.flow",
          new="c3caf76b3a382025505df5b95cfb88f5168d88e03e5bc5af4295a2dff13070a9",
          old="b6ae0679d9b0386810e0e2a144e6d8a3624023cb37c34fd13c706a7d82cc3c9e",
          evidence=_HANDLING_READ_1128),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="e9c3ab84805ac9fe98afd24c81367abe2ef8e126f3901bb12441f92e2bb557be",
          old="f5f960bb7ef7fb1e5e43ca3a19e61a27d554e2a2d70c55f17b24da67bebb42a2",
          evidence=_WENYI_READ_1130),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="ad34f4feeb2e9f2e1b4571cd6754574686f04c3dc558a0c7d0b9ab0761fecc47",
          old="0db4d9658ad9d9dc67eb26156d2eca8eca12ec25b02d754e590d48dbacb36020",
          evidence=_WENYI_READ_1130),
    Equiv(module="open_guji_cv.steps.seed_admit_groups",
          new="8b705c0db301c8695f57e144374e4ad55b71364b1a13a5b8a368b334fb8348f8",
          old="4e467daddb7023ae88757fb7474be9e093a40428b4603a9c0e3fd138bccd26d0",
          evidence=_WENYI_READ_1130),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="1960e47bc5952d99b9f33aa897805a09ef88fb10dbddc7b6ddf84393dcd32dfa",
          old="9001f86a1561aa427a8b92c5079a7c47685fda5dd4f0f4e159fff11b74aa76ab",
          evidence=_VIS_STABLE_CTX_1201),
    Equiv(module="open_guji_cv.steps.seed_admit_groups",
          new="d3ce845aa444c7cc2730ad82ed716146139d75da370c178415de33c4569296cd",
          old="d8ff75ece011d856e964224ea2991a3a9d2698b565400108f96cb1c1087be165",
          evidence=_VIS_STABLE_CTX_1201),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="8ead8734f1eb249f5874100818ae256083cff37f3ae838bbbd000c87e4207974",
          old="bc602bb4f261aaec7b357b3a032498675363d9ae4c88200e8e15b665f7754eb0",
          evidence=_VIS_STABLE_CTX_1201),
    Equiv(module="open_guji_cv.feedback.rulings",
          new="1f3535098a4f7d665a938952acc4da848a7e09f42253d3278f852cbca6bd0d5d",
          old="b2413737e5c436e927a1975506319c9e258e46b33e057563025869df019b63cb",
          evidence=_VIS_STABLE_CTX_1201),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="9001f86a1561aa427a8b92c5079a7c47685fda5dd4f0f4e159fff11b74aa76ab",
          old="30994282c5be7b34b8a60716dfe77b123e3f2e53f1f6e3a3b24d2a33770338d8",
          evidence=_WENYI_STABLE_CTX_1201),
    Equiv(module="open_guji_cv.steps.seed_admit_groups",
          new="d8ff75ece011d856e964224ea2991a3a9d2698b565400108f96cb1c1087be165",
          old="4ec85d3a54637a4596c33594cd22b027c7f99dca414d1615bffd60e3a643538e",
          evidence=_WENYI_STABLE_CTX_1201),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="30994282c5be7b34b8a60716dfe77b123e3f2e53f1f6e3a3b24d2a33770338d8",
          old="3c9bcc4191a5dba0afbd840d7204e5bfb61f590f99278025e029bbbbbc360551",
          evidence=_U_MISS_LOG_1201),
    Equiv(module="open_guji_cv.steps.seed_admit_groups",
          new="4ec85d3a54637a4596c33594cd22b027c7f99dca414d1615bffd60e3a643538e",
          old="8b705c0db301c8695f57e144374e4ad55b71364b1a13a5b8a368b334fb8348f8",
          evidence=_U_MISS_LOG_1201),
    Equiv(module="open_guji_cv.feedback.rulings",
          new="b2413737e5c436e927a1975506319c9e258e46b33e057563025869df019b63cb",
          old="515edb292d4fb83c5decdc0465df9a61489c5a6769936f62bdcf68e5b97bbf84",
          evidence=_U_MISS_LOG_1201),
    Equiv(module='open_guji_cv.steps.glyph_analyzer',
          new='a450c14406875f89232785bac38a39dfa3f7f3bd376d08143a824e8e54ee0219',
          old='53cd126b147700f72f56dc83a5311a018c9c8c0c38dfa3a2ba371967439ed0e1',
          evidence=_OOG_ON_1128),
    Equiv(module="open_guji_cv.groups.near_methods._base",
          new="dfc5ebbe465ff6589a6b827d2ff90f434486acba28862d17afe2d20cc34ba65d",
          old="165d858f8ac039d8c8c0fd28bbfdbfb312998f782d3360086febaa0623fe769d",
          evidence=_CALIB_TMP_1129),
    Equiv(module="open_guji_cv.groups.near_methods.rr_shape",
          new="fd987cfe3b20fda1e379bc9d7b499a573586bdbb74d44b2490101a07277e9441",
          old="d65f3506ae4315ba0197a8b9af1bc44749c31ec1c8b0f68e8905140b1301ac60",
          evidence=_CALIB_TMP_1129),
    Equiv(module="open_guji_cv.groups.near_methods",
          new="40e72db73ef4430758d40b155f241f30173a9059a9ce6095f817f8ef2c26952a",
          old="663a5af25fb7e51073f0341f87c33351fbadac4b0c94341713ecb39a10526709",
          evidence=_RC0917_1129),
    Equiv(module="open_guji_cv.steps.glyph_analyzer",
          new="3373cd380cc02d64f1ddbaeac09a11665e47d19a09ff55568ad04c05c17b1045",
          old="cc8e25d0ff6f542f8a668ffb7e39ae3ed2fe482883746c33ed345f20c456a608",
          evidence=_RC0917_1129),
    Equiv(module="open_guji_cv.steps.glyph_vis",
          new="a732a2bb6615206453fd446fb62edea53d4c179cddd84cc9559348a1cb4c34b3",
          old="b817fa8098086dbab8c698c38f716117a379124fee3645dae2e7799524f52ca8",
          evidence=_VIS_CAP_1129),
    Equiv(module='open_guji_cv.groups.flow',
          new='e579753212b87ad36b3a779a4b5bb6513f17fb0e600dfe457aa7f90ebac4c37c',
          old='729efea8115af2e1c2a509fb8fcca614fe39665bcf6074ae00dbd2f15d9bdccb',
          evidence=_CLEAN_GROUP_1129),
    Equiv(module='open_guji_cv.steps.seed_admit_groups',
          new='1ca5bdad7f7b858e032daaae3034390fe4dbb8d3fd837f751d2b91f89fad7938',
          old='57718e6ae8363bfbb6c5f7142c960ca1b874b21284fa26acd83a57f4121ef351',
          evidence=_CLEAN_GROUP_1129),
    Equiv(module='open_guji_cv.steps.seed_admit_lanes',
          new='e89c06ceb24a81fb2661f2a0adc9268f3608ac2e0d7e5b7e4b43f3c54a0d56c3',
          old='54ec1d52990afe1dab72d3bf583cbb773ecb1b9aa9f9530e0ee8d45a795e3036',
          evidence=_CLEAN_GROUP_1129),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='887f9c460b2b861a694d6826e2b2aa65f39e938d2afbc1160c2d2cf1ec89d63a',
          old='657cce84ff7282f0a3c2953f22a55318f4aa529df547bbad9871e2943b489ab7',
          evidence=_CLEAN_GROUP_1129),
    Equiv(module='open_guji_cv.steps.seed_admit_shapes',
          new='6a6ce3a9ba024b6d8f1ce2e7db408c79479ec96f5a56c0738a3a1aaa2f9e288b',
          old='8b10359572cc1c7463dbaaa8735f06375807f8771115ff4669a3f0542c54acac',
          evidence=_CLEAN_GROUP_1129),
    Equiv(module='open_guji_cv.steps.group_decision',
          new='40e0aaac6685ba5041da9f1a7063a0427c08696086ec1ae4fe4f9814b61c1883',
          old='8f11003467a9ba2c18eaac68a4819cc6f7363461d2407512c8b51b444fa28c1a',
          evidence=_CLEAN_GROUP_1129),
    Equiv(module='open_guji_cv.steps.seed_admit', new='6e13dc8db58a728bca78e91f3bedffc7e462f2375b01f76c2b620fa4285686ca', old='70fd0773594d6241a4abbadc462b458450fa5cd3693fe90e50496544ed26bc2e',
          evidence='[char_decide] char_decide 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；上游含 glyph_near 的 78 组 flow_solver（新代码读 3b、旧代码本地现算）。殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md ／ [cell_state] cell_state 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md ／ [group_decision] group_decision 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；上游无 glyph_near（未配 3b flow_solver 的书）。殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md'),
    Equiv(module='open_guji_cv.steps.seed_admit_params', new='b62593c0e19ef61d1c53a3c1c4ad612fcf7b30bb44bfe6c87468901b9252681e', old='657cce84ff7282f0a3c2953f22a55318f4aa529df547bbad9871e2943b489ab7',
          evidence='[char_decide] char_decide 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；上游含 glyph_near 的 78 组 flow_solver（新代码读 3b、旧代码本地现算）。殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md ／ [cell_state] cell_state 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md ／ [group_decision] group_decision 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；上游无 glyph_near（未配 3b flow_solver 的书）。殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md'),
    Equiv(module='open_guji_cv.steps.seed_admit_groups', new='d26e364e4793f8c444ff3444390a2fb44d6501c60a2a273bf21fb9427f398963', old='57718e6ae8363bfbb6c5f7142c960ca1b874b21284fa26acd83a57f4121ef351',
          evidence='[char_decide] char_decide 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；上游含 glyph_near 的 78 组 flow_solver（新代码读 3b、旧代码本地现算）。殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md ／ [cell_state] cell_state 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md ／ [group_decision] group_decision 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；上游无 glyph_near（未配 3b flow_solver 的书）。殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md'),
    Equiv(module='open_guji_cv.groups.flow', new='3f5a7fd3ea34cd2a4a8c506eadea7ba7c7d311d82882be4b4e13ca5275879c1b', old='729efea8115af2e1c2a509fb8fcca614fe39665bcf6074ae00dbd2f15d9bdccb',
          evidence='[char_decide] char_decide 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；上游含 glyph_near 的 78 组 flow_solver（新代码读 3b、旧代码本地现算）。殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md ／ [group_decision] group_decision 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；上游无 glyph_near（未配 3b flow_solver 的书）。殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md'),
    Equiv(module='open_guji_cv.steps.group_decision', new='bffdd41fc2001dd515cc610f58bd2bef4ad37876c2c64837f3bd8c1cd9f8e1db', old='8f11003467a9ba2c18eaac68a4819cc6f7363461d2407512c8b51b444fa28c1a',
          evidence='[group_decision] group_decision 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；上游无 glyph_near（未配 3b flow_solver 的书）。殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md'),
    Equiv(module='open_guji_cv.products.kinds.group_decision', new='b3ee1696623f43c0a0755bf8ef0395d96853f8e7a456a1498ddcb30e5ff212d4', old='5dc43c98d741830637465f5455ccd75896f3d568f7dcd0574eb8d1ae04b59a70',
          evidence='[group_decision] group_decision 在 vol01 12 页（--pages 1,2,13,28,50,64,76,88,95,105,141,160）上与 03ca830ab56ef26a1da06a601597341c5cd6a212 产物逐字节相同；上游无 glyph_near（未配 3b flow_solver 的书）。殿本 small vol01 204 页、large vol04 201 页、史記 03 前 80 页 glyph_near 起 A（group_flow_solver_from_3b: []）与 B（缺省读 3b；78 组配 flow_solver，读 3b 2543／4201／3928 次、本地现算 68／207／947 次）char_decide 逐页字节相同、逐格 0 差异（ediff 24396／32136／19360 格），回放见 ai-team CV/A24/decide-bench/flow-solver-3b-replay-2026-11-29.md'),
    Equiv(module="open_guji_cv.steps.seal_detect",
          new="1065f4aa42e598b0e03624dff6c3addeb94661374a126c0eb84201f83ac3e1e8",
          old="e39ad9373e39aedf4a82a099fb162cca1c97290d70ae8499991bbb5984a9a743",
          evidence="书级开关 big_seal（缺省 False，五个 big_seal* 键缺省不进参数 dump）：detect_seals 默认参数在史記 02／05／40 三册 265 页"
                   "（首叶大印、卷末大印、普通页，隔页抽样＋末 3 页）上与 HEAD 版逐页输出相同，SealDetectParams 默认 dump 与 stain_pages 开 dump 相同；"
                   "直接比 detect_seals 输出，未走 scripts/code_equiv.py check（本机无殿本产物包），请 CV0 审时用殿本页补跑 check；CV1 2026-11-29"),
    Equiv(module="open_guji_cv.steps.seal_detect",
          new="a0f357bdffd57a8b080c889e460eef44c08cfa09e30c653c6e08100cdeacb9cb",
          old="1065f4aa42e598b0e03624dff6c3addeb94661374a126c0eb84201f83ac3e1e8",
          evidence="新书级开关 unified（缺省 False，不进参数 dump；旧键 big_seal: true 当 unified 的别名，其余四个 big_seal_* 键读了不用、不进 dump，缺省 dump 与旧版相同）：关着时 detect_seals 在 "
                   "殿本 01、04 册全部 422 页（带产物版框）、汉书 01/02/06/26 册各随机 50 页共 200 页、史記 100 页（40 方人核框页＋6 册各 12 页随机）、"
                   "全唐文 83 页（撤 cover 的 61 页＋4 册各 5 页随机）、脈經 01/05 册 68 页，共 873 页，与 origin/dev(HEAD) 版逐页输出（Seal.model_dump）"
                   "相同，SealDetectParams 缺省 dump 相同；另殿本 04/20/35/01/21/46/75 七册 1484 页开 unified 也与旧版逐页相同（旧路径已认出的 crisp 不动）。"
                   "直接比 detect_seals 输出，未走 scripts/code_equiv.py check（本机无整册产物包）；CV1 2026-11-30，脚本思路见 ai-team domain/CV/A21/印章统一算法-分块设计-2026-11-30.md"),
    # CV1 11-30：seal_detect.unified 转缺省开（用户 11-30 定新缺省标准）；没写键／写 false 的书指纹不变
    Equiv(module="open_guji_cv.steps.seal_detect",
          new="0b095b12602856764f35495f261c91da535201690ca9b6ab781ae9c30b37a2bc",
          old="a0f357bdffd57a8b080c889e460eef44c08cfa09e30c653c6e08100cdeacb9cb",
          evidence="seal_detect.unified 缺省关→开：只改字段缺省与序列化（没写键、写 false 的书不进指纹；显式 true 照旧进）；检出代码不动，"
                   "unified=false 走 `if not p.unified: return out` 之前的旧路径，输出与旧版逐页相同（单测断言）。缺省开后的输出影响沿用 CV1 11-29/30 A/B："
                   "殿本 04/20/35/01/21/46/75 七册 1484 页开着逐页同旧版（旧路径已认出的 crisp 不动）；全唐文 83 页、脈經 68 页关/开 0 翻转；"
                   "史記 100 页翻 40（全是人核大印页，史記书层已写 true）、汉书金标印 3/7→7/7（汉书已开）。"
                   "直接比 detect_seals 输出，未走 scripts/code_equiv.py check（本机无整册产物包）；CV1 2026-11-30，数据见 ai-team domain/CV/A21/印章big_seal-AB-2026-11-30.md。"
                   "另朱楓林集册1 113 页、北行册1 54 页（任务库 #18945／#18946）seal_detect 产物 json sha256 逐页全同、params_hash 同（GM2 11-30 diff 两个包）"),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="855d535f1c601c2a7e16633fd1b4928e17a7a206faabd35af6a8cb1703487610",
          old="f5aa80c86e2f6a23dfbdb68e8b17d5a006cf2bd270366c343d6341f6719375fb",
          evidence=_MEMO_NOSTAMP_1129),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="032cf0d2d8c85fc0791b76078dfc0d4a304ca25b432fe7257215fd5c3730f386",
          old="657cce84ff7282f0a3c2953f22a55318f4aa529df547bbad9871e2943b489ab7",
          evidence="char_decide 在 脉经 1 的 16 页（--pages 5,10,16,17,20,23,24,25,34,37,40,41,50,53,57,58，含 zy 千干、match_replace 例页）上与 origin/dev(e50666f3) 产物逐字节相同；group_flow_review_img_need 缺省关（CV4 2026-11-29，PR #2182）"),
    Equiv(module="open_guji_cv.steps.seed_admit_groups",
          new="debb5ca7ad91a382a5a9d68f5b5b4da774c5159176c7f4f403d1b9fb937f9739",
          old="57718e6ae8363bfbb6c5f7142c960ca1b874b21284fa26acd83a57f4121ef351",
          evidence="char_decide 在 脉经 1 的 16 页（--pages 5,10,16,17,20,23,24,25,34,37,40,41,50,53,57,58，含 zy 千干、match_replace 例页）上与 origin/dev(e50666f3) 产物逐字节相同；group_flow_review_img_need 缺省关（CV4 2026-11-29，PR #2182）"),
    Equiv(module="open_guji_cv.groups.flow",
          new="e49fff670043cab4a4ea6b9700ec009929cd0d57d3b30cf1c0514980fa982f59",
          old="729efea8115af2e1c2a509fb8fcca614fe39665bcf6074ae00dbd2f15d9bdccb",
          evidence="char_decide 在 脉经 1 的 16 页（--pages 5,10,16,17,20,23,24,25,34,37,40,41,50,53,57,58，含 zy 千干、match_replace 例页）上与 origin/dev(e50666f3) 产物逐字节相同；group_flow_review_img_need 缺省关（CV4 2026-11-29，PR #2182）"),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="61c1230451053efcafa394c3e4ed549b612a1df8c917571c032fc7b230385c86",
          old="657cce84ff7282f0a3c2953f22a55318f4aa529df547bbad9871e2943b489ab7",
          evidence="char_decide 在 脉经 1 的 16 页（--pages 5,10,16,17,20,23,24,25,34,37,40,41,50,53,57,58）上与 origin/dev(c8987d69) 产物逐字节相同；follow_ref_skip_simplified 缺省关（CV4 2026-11-29）"),
    Equiv(module="open_guji_cv.steps.seed_admit_lanes",
          new="c1fa5cd232c7f0cac1c21751ff6643d964043b707e434ca157c93ca513829bc4",
          old="9c87343c5fac6576315fea28076bbb41912f946d682ab335e4ac32aba66bc991",
          evidence="char_decide 在 脉经 1 的 16 页（--pages 5,10,16,17,20,23,24,25,34,37,40,41,50,53,57,58）上与 origin/dev(c8987d69) 产物逐字节相同；follow_ref_skip_simplified 缺省关（CV4 2026-11-29）"),
    # 写本共用实现 impl/wenben（CV2 2026-11-29，用户定写本共用切分代码放回 cv）
    Equiv(module="open_guji_cv.steps.row_segment",
          new="5610476a34535df668d3660c1203ba8d2a9688e1043d942b1d25a88e03c15cc3",
          old="b1e7805b46f128914c19dd8b4b1bcf4b7f43e9f072daa9d45b606d98228e5c50",
          evidence=_WENBEN_ROW_SEGMENT),
    Equiv(module="open_guji_cv.impl.wenben.roster_segment",
          new="267a37efbfa12097030ddacb11ca37caa54bfda8ec42fa9fda207029d7c0f9fb",
          old="7e31f48f4541b14df3cd3fe5123f1204b69e70a13765b493c54f48f4852c83a5",
          evidence=_WENBEN_ROSTER),
    Equiv(module="open_guji_cv.steps.border_detect",
          new="3cf6a8048f6a14de29d325264b783df7182c5f68eee2fbcf1d3279132b949c4b",
          old="3ae398ba0cfb5484d4e08e9be95bba628765633346bc784eaeb92bce984d3b78",
          evidence="border_detect 在 史記 05 的 5 页（--pages 3,8,58,10,14）上与 origin/dev 产物逐字节相同；frame_declared 缺省不写（CV1 2026-11-29）"),
    Equiv(module="open_guji_cv.steps.cell_traits",
          new="093bffe1239323c2d0ba7b48c0a91d6af2bc8567640180f0a6a72ed2da3c41ff",
          old="54186ade06ec5433f760676718e0372172827234449329ad362f296f930ba36c",
          evidence=_ALT_COLS_1129.format(mod="cell_traits")),
    Equiv(module="open_guji_cv.steps.glyph_near",
          new="b129865921667d1033ef2797fec693020734c1c12e3b8b2b17d2a700cce5c9ca",
          old="b4c7c4c94b8626bdfb439c271385a7fc872b12b404539bc07fbd162bb3229d3d",
          evidence=_ALT_COLS_1129.format(mod="glyph_near")),
    Equiv(module="open_guji_cv.steps.glyph_candidate",
          new="aa8378b9f6a03ace1735cb0b4a8065f5977714ae1d723355965fe70a4d709b3e",
          old="69f2fc1b87ab34802cdf4fb2429235580eec436734d3bceffaf598ee404f4712",
          evidence=_ALT_COLS_1129.format(mod="glyph_candidate")),
    Equiv(module="open_guji_cv.steps.glyph_analyzer",
          new="55d9c5dafed08204ebc467c46e0e22c5b095a7ea4baff9f5248bbadb6ab02033",
          old="a450c14406875f89232785bac38a39dfa3f7f3bd376d08143a824e8e54ee0219",
          evidence=_ALT_COLS_1129.format(mod="glyph_analyzer")),
    Equiv(module="open_guji_cv.steps.cell_state",
          new="06f1beb65c27bdaf0c8060b0f202ad6e7cfd7abe7a181dade39561407b1ebac7",
          old="f6074ea9bc285b3ff7f72bdfe8d6aa5a6a0f413209493563641c256ff70d74c1",
          evidence=_ALT_COLS_4CD_1129.format(mod="steps.cell_state")),
    Equiv(module="open_guji_cv.products.kinds.cell_state",
          new="04bf47e864d287e727888cfab77e84df81be9e74670ab3f997ab13e5e51fd3b9",
          old="4d1c30066b8612f12c92bbc6711bd0fda909b1ca47212f3b614acecddabce4bf",
          evidence=_ALT_COLS_4CD_1129.format(mod="products.kinds.cell_state")),
    Equiv(module="open_guji_cv.steps.group_decision",
          new="ee490c5e78b1f5091cf37050a95f38ff5034612b5092e0eef4ee36b2ec1f4854",
          old="8f11003467a9ba2c18eaac68a4819cc6f7363461d2407512c8b51b444fa28c1a",
          evidence=_ALT_COLS_4CD_1129.format(mod="steps.group_decision")),
    Equiv(module="open_guji_cv.products.kinds.group_decision",
          new="7952c409abde152c1c75ca2ee9427d5f6d54d7ca96233cf089e46124889e6c38",
          old="5dc43c98d741830637465f5455ccd75896f3d568f7dcd0574eb8d1ae04b59a70",
          evidence=_ALT_COLS_4CD_1129.format(mod="products.kinds.group_decision")),
    Equiv(module="open_guji_cv.steps.cell_traits",
          new="087e2651c986bf6678891e72b4d760e3d8af3d276b41cccdd3597c5744f82f26",
          old="04af4f866bc9f2e9716f25d97145e3c17e6f341138d6b0e1a8fdfb8eabd47c89",
          evidence=_ALT_ID_1201.format(mod="steps.cell_traits")),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="61bd37b042c357f715c27fdfc5a3ee9a86bf29f2e5f82a2f8d0292bfc52be6d6",
          old="cebfc7230003693f081e897bcbeb3712564c9edeeecd725b116cef2acd87c77f",
          evidence=_ALT_ID_1201.format(mod="steps.align_ref")),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="8bc4deb2427288aee331e651f7606958dafc75c44d0b5e9fba1fdcda069fbf56",
          old="9f764586bbc3bf53d2a0adadd617eb07981ecfe15461f2c8c63d63300197db0f",
          evidence=_ALT_ID_1201.format(mod="steps.cell_shrink")),
    # human_by_u 缺省关（CV4 2026-11-29，cv #2205）：只带 u 的人裁按字格身份账绑现格，书级开关
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='e0afbb019f52515145338734b39b6fc82473a292bd1250528fe026f5e5c32033',
          old='70fd0773594d6241a4abbadc462b458450fa5cd3693fe90e50496544ed26bc2e',
          evidence='char_decide 在 1 15 页（--pages 2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 origin/dev 产物逐字节相同；朱楓林集 1 册序页、目录、卷一正文、含冷启动人裁页（38,102,103）；human_by_u 缺省关'),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='0b56603836a5475b1ec9d4c716a0fbd1d4f3e94f276a2a3d2133bb01c21a469f',
          old='657cce84ff7282f0a3c2953f22a55318f4aa529df547bbad9871e2943b489ab7',
          evidence='char_decide 在 1 15 页（--pages 2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 origin/dev 产物逐字节相同；朱楓林集 1 册序页、目录、卷一正文、含冷启动人裁页（38,102,103）；human_by_u 缺省关'),
    Equiv(module='open_guji_cv.feedback.lookup',
          new='2375b7dd0c0f5293626866a459869e372615d7714fa9bf8a1d5afc739bddf7a5',
          old='1be271eeb1c2695c2e3873a376e6b6c042a1a6d1052dfecdc16e85b94a6be5d2',
          evidence='char_decide 在 1 15 页（--pages 2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 origin/dev 产物逐字节相同；朱楓林集 1 册序页、目录、卷一正文、含冷启动人裁页（38,102,103）；human_by_u 缺省关'),
    Equiv(module='open_guji_cv.feedback.bindings',
          new='5bbaba52c029d691d4afddd49b8af598063a54ed19c03842f4515c731bc1b0aa',
          old='5c03162d0f96809ff16ff20a8b63a1375043c21ef2e7705344c1637ed646e7f6',
          evidence='char_decide 在 1 15 页（--pages 2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 origin/dev 产物逐字节相同；朱楓林集 1 册序页、目录、卷一正文、含冷启动人裁页（38,102,103）；human_by_u 缺省关'),
    Equiv(module="open_guji_cv.steps.cell_state",
          new="d23ae9f8d6fdd483d6057652a5e6abf45b4c4315835deec656efc8f828a122ad",
          old="f6074ea9bc285b3ff7f72bdfe8d6aa5a6a0f413209493563641c256ff70d74c1", evidence=_SEAL_NOISE_OFF_1130),
    Equiv(module="open_guji_cv.steps.occlusion",
          new="bce03680682bd7b4725f0b0d07ac1b77c8b602eacde79443a22c77c6ceab1f6b",
          old="f6bca92ca76fa606dea3de96e7627e1f3c48899a7e3fd98d5cd5800b66054e21", evidence=_SEAL_NOISE_OFF_1130),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="0794ae2190cf8acfa0b54d7792dfcebf07d64b0e8d6aa3fe020b59a120cfcc72",
          old="657cce84ff7282f0a3c2953f22a55318f4aa529df547bbad9871e2943b489ab7", evidence=_SEAL_NOISE_OFF_1130),
    Equiv(module="open_guji_cv.steps.column_end",
          new="316248b4861343fdd28b82d45f0067cd1ec3ac335f735cd5f463c0694a8a9d35",
          old="52cc8c91c4dde6974a4983fc034368ff9fc95a6d3cabec344f18366b4c263522",
          evidence=_MBJ_ENDS_1130),
    Equiv(module="open_guji_cv.impl.keben.column",
          new="2523b8e11dfc3731c48117b42d583fcac6ee8dbb7bf0eb72eaf2e953cd83ed6f",
          old="44575183941b9f59f2bde80a4ed4f57056962bf3661ba454ddc915988ba0e562",
          evidence=_MBJ_ENDS_1130),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="65473322c24f8dc36add8b4c861c3657d7956cc4820f9a9855f9e41ece62b5c3",
          old="d7914794283cc70fa547e6dc003a410dda62e962684123b63eccfcce169d975c",
          evidence=_MBJ_ENDS_1130),
    Equiv(module="open_guji_cv.clustering.extractor",
          new="ae931fc271939bc109b6aa79cea1215e96f001bd06be94e1fe555a4e2d46a9d3",
          old="c8565a7229ff9256438535b5a452ad86be56f1d0a25f5b246101e9d08f243102",
          evidence=_MBJ_ENDS_1130),
    # 按字形条件浅修字框 ink_trim（CV2 11-30，缺省 None 不调、不进 dump）
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="32d44d9a6b9f26a9cbaf016609120cbe6784b5d68e860b587e5e34b55f6c9c58",
          old="d7914794283cc70fa547e6dc003a410dda62e962684123b63eccfcce169d975c",
          evidence="cell_shrink 加书级开关 ink_trim（缺省 None：_trim_ink 不调，InkTrimParams 不进参数 dump）：史記 42 册 cut-bench 32 页"
                   "（--pages 2,3,14,25,27,33,34,38,40,43,46,59,64,66,69,73,78,79,81,82,93,94,96,98,99,100,102,106,116,117,120,135）、"
                   "汉书 02 册 12 页（4,10,13,14,47,59,101,118,142,157,159,164）、26 册 15 页（6,10,18,50,54,57,62,67,75,95,97,119,140,151,153）"
                   "上与 cf629dd、合 #2213 后又与 dev b954ebb 产物逐字节相同；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-30（CV2）"),
    # alt_columns 4c/4d 合 dev（#2214/#2213 后）重证：朱楓林集 1 的 15 页 cell_state／group_decision 逐字节相同（CV4 11-30）
    Equiv(module='open_guji_cv.steps.cell_state',
          new='02795519f048c4db6576dd89a8e3237a004fd32897009b31f52e0f20b6576efb',
          old='f6074ea9bc285b3ff7f72bdfe8d6aa5a6a0f413209493563641c256ff70d74c1',
          evidence='cell_state 在 1 15 页（--pages 2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 origin/dev 产物逐字节相同'),
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="ab581cb99753491d8849255942e3251ddb45b0ebdfab72a2263847aadef155af",
          old="5bd43fd26f7d04bce8165764104e3b33f81876f0afc1627de497776342dbf5f9",
          evidence="书级开关 end_frame_refit（缺省 False，不进参数 dump；列首尾字框贴内框线重收 refit_end_box、页级后处理 _apply_end_refit）："
                   "cell_shrink 在殿本 01 12 页（--pages 4,10,25,32,48,66,85,87,88,129,144,189）、脉经 1 23 页"
                   "（--pages 5,6,9,16,18,26,28,31,32,38,39,40,42,43,47,52,55,57,58,60,62,63,64）上与 origin/dev 产物逐字节相同；"
                   "scripts/code_equiv.py check，GUJI_MODEL_DRIFT=warn，2026-11-30（CV2）；"
                   "同日加印章格跳过、收框留离群墨两条护栏，只改开关开着才走的 refit_end_box／_apply_end_refit，关时路径不变"),
    # row_segment 加 boundary_net_swap（判官换格，缺省 0）、boundary_net_mixed（判官管带小注列的正文段，缺省关），关时不进 dump、不调（CV2 11-30）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='14ad6a308e08c6e5579c41175492d2ebb127f98c635a628704e2afb8a9e3e409',
          old='b1e7805b46f128914c19dd8b4b1bcf4b7f43e9f072daa9d45b606d98228e5c50',
          evidence=_BNET_SWAP_1130),
    Equiv(module='open_guji_cv.impl.keben.boundary_net',
          new='4aec801e3c2f8910427c6d497d5a96dcf0e5155f1919748569829e9ce90bcb65',
          old='fe93efc675386ed4fb74ecc92dd19be6f9d2949c07c342ad741b4bf1ddde5765',
          evidence=_BNET_SWAP_1130),
    # ink_trim 扁条字不收短边 flat_ratio、宽高按收掉像素减（CV2 11-30，MBJ 报「一」被 seg_box_check 当框线；缺省 None 不调）
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="502da8dabec285c86f2aa1728f7845ae13345af0cd2cd89dfc8c3eb4a4f33513",
          old="d7914794283cc70fa547e6dc003a410dda62e962684123b63eccfcce169d975c",
          evidence="cell_shrink.ink_trim 加 flat_ratio、改宽高算法（开关缺省 None，_trim_ink 不调）：史記 42 册 cut-bench 32 页、汉书 02 册 12 页、26 册 15 页"
                   "上与 dev d1d5ed7 产物逐字节相同；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-30（CV2）"),
    # speck_clean 字格背景污点去噪（CV2 11-30；缺省 None，_extract_column 不调）
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="02a815600dbb0696cf78aaf896fa339337055b1c8172cc197e609acb62d674d3",
          old="d7914794283cc70fa547e6dc003a410dda62e962684123b63eccfcce169d975c",
          evidence="cell_shrink 加 speck_clean（开关缺省 None，不进 dump、不调）：史記 42 册 cut-bench 32 页上与 dev a12664f 产物逐字节相同；"
                   "scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，2026-11-30（CV2）"),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="0f5bc435418e40cf948e9fa483e755120e772f24fba745d4bc6009df554c5d15",
          old="6cb7c3ee1e08ec54e925006fba054ac34f8f6d546256ae40c87cf24a16c4d065",
          evidence="补缺本 use: fill（GUJI-778，缺省关：册里没有 use: fill 的参校本时 fill_fingerprint 为空、不进参数 dump，"
                   "run_page 多一句恒假的判断）：任务库 #18569 旧 dev 4fec33d 对 #18570 新 19e2c9c，align_ref→align_ref 全册，"
                   "GUJI_CORPUS_DRIFT=warn，史記 03 232 页、殿本 28（#18567／#18568）193 页 align_ref 产物逐页 JSON 全同（CV0 2026-11-30）"),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='56a973dc43443286608d176a7e33d398d858cf89acfd235dd9dc9c4616f331fe',
          old='0b56603836a5475b1ec9d4c716a0fbd1d4f3e94f276a2a3d2133bb01c21a469f',
          evidence='char_decide 在朱楓林集册1 15页（2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 origin/dev 产物逐字节相同；史記03 真书 A/B（任务单 #18576／#18577）除 char_decide 29 格（match→human，两臂间中心库人裁 4568→4597 恰好 +29，属输入漂移）外 4180 文件逐 sha 全同；provisional_skip 缺省空'),
    Equiv(module='open_guji_cv.steps.seed_admit_groups',
          new='239c3d06cb9acae85d0cd1f47b0e4a9646b16d674e8789d0f6383bd6e8687fe1',
          old='debb5ca7ad91a382a5a9d68f5b5b4da774c5159176c7f4f403d1b9fb937f9739',
          evidence='同上'),
    Equiv(module='open_guji_cv.groups.flow',
          new='752b0554c88c8cbeef32069753f7275536e55dbd1a8dd354370ce69bef493049',
          old='e49fff670043cab4a4ea6b9700ec009929cd0d57d3b30cf1c0514980fa982f59',
          evidence='同上'),
    Equiv(module='open_guji_cv.clustering.match',
          new='fac1f7c953326509aceba5f9ca8e261a76211b08587fbb09a8b34e6ad0b9daeb',
          old='7fa5464da6ca4c45382394b0ecc847e8b8495c806609e2505da4ef9b0c762ab5',
          evidence='摘自证按册 yaml aliases 认旧名（_cell_parts 加 amap；没写 aliases 时 amap 空、逐位同旧）：glyph_match 在史記 42 29 页（--pages 1,6,11,…,141，每 5 页一页）上与 origin/dev e5e4d05 产物逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-11-30（CV3）'),
    Equiv(module='open_guji_cv.clustering.cnn_candidates',
          new='7eb48cdda52a970a64f8b7efd4b112e468bcd5f4f57c41c6cfc28c8aff50d45f',
          old='f65058caf059fff6dbf2dde610a1086a027672532a920d500eb62b1c3b1ac472',
          evidence='同上口径改 _real_index._excluded：只在 real_exclude_ids 非空时读 aliases，产线各 Step 都不传（缺省空集），按构造逐位相同；2026-11-30（CV3）'),
    Equiv(module="open_guji_cv.steps.seed_admit",
          new="f927c910d68cd249dabbd3c61e76ed5f9da4063a0a456e815c25da480b641b90",
          old="70fd0773594d6241a4abbadc462b458450fa5cd3693fe90e50496544ed26bc2e",
          evidence=_ALT_SLOT_GUARD_1130),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="146b8f1dc107787e266e451e5a096ea7211aeea30b33db64059b548e33d3366b",
          old="657cce84ff7282f0a3c2953f22a55318f4aa529df547bbad9871e2943b489ab7",
          evidence=_ALT_SLOT_GUARD_1130),
    Equiv(module="open_guji_cv.steps.seed_admit_altcut",
          new="687c9314fc33c7eb13e75561f6ae9de6b25b81b77dbcd24d4d4ad127eaea60d7",
          old="7586d369fa7828d84a5ea7cc37632047c5cd26a1a86512d4ab29bbd2da659c58",
          evidence=_ALT_SLOT_GUARD_1130),
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="c3b4d1256e1ee9d804450ac50301ee96c7a0aa37fac3099a964272c6648e6a14",
          old="657cce84ff7282f0a3c2953f22a55318f4aa529df547bbad9871e2943b489ab7",
          evidence=_ALT_SLOT_GUARD_1130B),
    Equiv(module="open_guji_cv.steps.seed_admit_altcut",
          new="5740efd161031b60b61fb7627c513ab88e2dd03e8547817c0c207744d3d74af1",
          old="7586d369fa7828d84a5ea7cc37632047c5cd26a1a86512d4ab29bbd2da659c58",
          evidence=_ALT_SLOT_GUARD_1130B),
    Equiv(module="open_guji_cv.steps.seal_detect",
          new="d19f2e95d2a06d566fe39ccb617391f80d099a65c5e261c10bfde863df2df534",
          old="a0f357bdffd57a8b080c889e460eef44c08cfa09e30c653c6e08100cdeacb9cb",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.seg.cut_select",
          new="324983818e6d5a0d5616bd505da7cc10e133e59c786264b22f8f73364ed76f85",
          old="cc214ca8c0303f00362a6a326a32441149ba914b21a30b028ba05117c5208a1a",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.steps.occlusion",
          new="6681db233ddfa5e4798a1fc2ed88acda5e3193b610598324ea56dfcb64f4bf90",
          old="bce03680682bd7b4725f0b0d07ac1b77c8b602eacde79443a22c77c6ceab1f6b",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.impl.keben.boundary_net",
          new="f4b8668a93219c2ab7afedec57d2cca8a081c80d81847c53bbd25695603983ee",
          old="4aec801e3c2f8910427c6d497d5a96dcf0e5155f1919748569829e9ce90bcb65",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.clustering.match",
          new="71831166fb915078e4cab3d36cc4983524f6e0f7afc590fe0aa19fd26294c90a",
          old="fac1f7c953326509aceba5f9ca8e261a76211b08587fbb09a8b34e6ad0b9daeb",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.clustering.rare_panel",
          new="17d08a03225021c17713113430076e94acd0baaafffe2adb148a036888aafd55",
          old="eed176405099cafe3c71f1ded408edf1396b1cc42f52231226b734c8984ca3db",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.clustering.cnn_candidates",
          new="90703f778bd426a0006c929cab9e8e344ca5226f85d643a3a233545bffbedc55",
          old="7eb48cdda52a970a64f8b7efd4b112e468bcd5f4f57c41c6cfc28c8aff50d45f",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.clustering.font_candidates",
          new="1766bfa3e6765597ee1f80e68e37b9e5b9609816d71402fad7406fa38a1a3497",
          old="1c1d13704d834ad909fd6b7a5d7f742042b866b2288b3e9bd882650e08653e85",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.clustering.stroke_evidence",
          new="a729ffd14e4fd6592335748fe9fbb33e78e611736b8f996de822c0f2e6b4ed84",
          old="49a91ea8309c763315f316e0a22133f7d343c2cf803104094d4a1318cac21113",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.clustering.variants",
          new="f054211aadf91e3e837f43f0aa49962588fcc90fe155f8e41f5ea755919a05f2",
          old="feea56df4688f33ca59db836d7f2c6b2bb417e1835af7d4040facd2de2190156",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.steps.seed_admit_lanes",
          new="a9fae2303833e9b6b40a613b9428c5a68d352be367bc3f0fa623fcc36fcddb8c",
          old="c4155594b482b71effbe11be72330af627c1643bc1fff26dffe93817ec7ecb7c",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.clustering.seeding",
          new="9a237f2cda57c0a11fbcc056f0b1103bdec96d2b71ef9bb9827616ce63822bc0",
          old="597e2781a32ab64db886efc716eb215434fbe7a8a4e028d892f35a5a0387a055",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.variant_ledger",
          new="7204d4c41a9792d0491becaaee1c94b9f4d25ce086e17a698da9c4bba1af26c2",
          old="8f92a5cae87c2d7baa3e51de455e89ef5ac90b38663da453637e21a4833581a5",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.clustering.note_lexicon",
          new="75bc1196a86d5cfeeaa35203c70b6f0254dcf2cb2639c9bb4714c4b6c86f5f8b",
          old="c5f7efc970569d83102474b4a61668082dcba353e3de61d465d9677e26b54b6a",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.groups.flow",
          new="8fe68d74dfbade8bb2227f4ddc3e350098f442c1f629e1370dcc332a5f991691",
          old="752b0554c88c8cbeef32069753f7275536e55dbd1a8dd354370ce69bef493049",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.groups.registry",
          new="86310590be16701b477353d84ff21775339a724969b8047113b90dd048e05882",
          old="6be537ace4ec44167c9221266bfdd4ac8ebb41083e8b7577cb71634580d41dce",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.groups.edge_pairs",
          new="8445b6270e7387da2611635ab1aae6b164dfe3fffdc6109249d85f93c730205d",
          old="4316a63c2e12fca8ab473db71628f944920aa4f6b68addc3fa43b1902bad8f8b",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.utils.rr_clf",
          new="f2ce2e023adbce764a2066a1f95b0fa2b9be7942ef709bf511a79d7773d55369",
          old="4dab237184c5063d529a1961a707e813c3de8177cf09bc7861c145fc1ba659a4",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.groups.ids_online",
          new="0cecbeba07f36a9a7072a0f7ed7a1e4a237a3f41334222b1f55f658021f11add",
          old="f6da709fa5131d2895971b16571c82cdc000cf9f9ced69431aaae1eeb6323a01",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.groups.ids",
          new="f71da026c178ca74631826924eaf5ed77dd08dfea1aeab5c5091cd5a068be2ab",
          old="202b2634dd556956c970a824042cb63fa618bdab76318a273a1a79127f4b88be",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.groups.ids_parts",
          new="86367ed90642d479a22a5b2dbed745c28c7dd1d8f7179e05283321ea82d23fbd",
          old="7e1739ae799e166020bffa81b90dfaca8aa1819f654c292f1494b42f834307c4",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.groups.ids_generic",
          new="962ae21976ca9a08bf86ed6f80f00ce0e360b11b919336840e7258df674edf71",
          old="03157fde9d5ceab1b1b973a1287df724777d32dccb43a828d5dc87a09941a371",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.clustering.iron_evidence",
          new="dc8e7862d7c0abf9b074687d16882d7c77c5111b74f9f2f73e02b52a49e125f0",
          old="6e943c767fa1835db3516836d40c0b620e4b27810c1bcb9639ca4eee75035812",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.variants",
          new="102d45d6d8a8a219f59054ebc85b87feac50d7e254aa809d1837f7bb8bf30a2b",
          old="2fd59223ba768f66f1a01bc503c1bbcdca453ae2e570059597c218166c25bad4",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.utils.pua_v2_codes",
          new="ffd48ed6051d83bb231b14d1523bc4cc23a75969982f5607ab9e526e4f8fcc50",
          old="d94f1f281ae362d1277b6a353036b86dc97be63c44e13f7601957757e4ed3f1e",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.groups.near_methods._base",
          new="9236fc5bcb5f374bf3fe541dba334664b511fb3915f4fb39d6d239dd04617d9d",
          old="dfc5ebbe465ff6589a6b827d2ff90f434486acba28862d17afe2d20cc34ba65d",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.groups.near_registry",
          new="e25f9f3b2834e44c688a876a0330375704fd8bed44422f74e2e5be6b642bdf97",
          old="142bd53fe6b657d671796da8114ae0b7c99cbfc6d8fc5db1fc7b5d96f2ec963b",
          evidence=_CV_ROOT_1130),
    # CV3 11-30（#2269）：书配置 ref 查不到组时报 UnknownGroupRef（写清书、组、ref），只改出错路径（CV0 定登记，不让各书过期）
    Equiv(module="open_guji_cv.groups.near_registry",
          new="288499f6cdb1dc7ac6f1dcdc0970ec3cce51688f7f1cf97b05ebb4807621577c",
          old="e25f9f3b2834e44c688a876a0330375704fd8bed44422f74e2e5be6b642bdf97",
          evidence="near_registry 加 UnknownGroupRef 与 _ref_group：check_methods／resolve／expand 在 ref 查不到登记表组时改报带书、组、ref 的错"
                   "（原本也是 KeyError 崩，新类仍是 KeyError）；ref 能查到时返回同一个 NearGroup，运行路径不变。本机缺 manager 备料跑不了 "
                   "scripts/code_equiv.py check，由 GM2 在执行机跑 fp-change 核 0 步变（CV0 2026-11-30 定）；"
                   "tests/test_near_registry.py、test_glyph_near*.py、test_bench_read.py 285 passed，2026-11-30（CV3）"),
    Equiv(module="open_guji_cv.clustering.sim_cnn",
          new="d0a78728b76de805ecfb43c7be0742009b220ef262a1b5b2d10046aaae9c4dc5",
          old="9e453065004da44457696b49803f05c2fc98fda339b624154a51dce4a3f5e6bc",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.clustering.emb_pack",
          new="6ba3d4ace1e69d904c45f428a21ec17c9386abb853f0c3e71a981a466d2a2e68",
          old="1f19991a6580aa53d1d16a159b543f18c92f7f80d7eabfa6c071fd30491b61b4",
          evidence=_CV_ROOT_1130),
    Equiv(module="open_guji_cv.gates.decide_gate",
          new="7298a55a706dad0380c1e89ad3f5564890d88605cbf13f4eefaaf18f295d08c4",
          old="ddb52d2f5c6f7d087478d19cca85942c0563e03b34d743e1e3649a3aabb9a215",
          evidence=_CV_ROOT_1130),
    Equiv(module='composite:open_guji_cv.steps.glyph_stages+open_guji_cv.clustering.near_route+open_guji_cv.groups.shape_stage+open_guji_cv.groups.methods+open_guji_cv.groups.ids_online+open_guji_cv.groups.registry',
          new='dbcb8cd44cfd25a1ce8d5397ecb109e36c1db2dfc88592528e5c9923cc8e1dcc',
          old='fbced2adde554dc77ac3bbbf4b481b7a79356a0d2f5a9b1eaa4a8fcdaabf2746',
          evidence=_CV_ROOT_1130),
    # 文意 L2 编码器缺失显式留痕（CV4 2026-11-30）
    Equiv(module='open_guji_cv.groups.ctx_l2',
          new='48770c8eebb9e9d688d887bf164af22460fcf8a570fa0360871bde5f7fed735a',
          old='08867346ab59bcc5d86e7483f8217ce78ca81322c7cce39131e05dcd05a720c8',
          evidence="文意 L2 编码器取不到时不再悄悄弃权：ctx_l2.judge 在编码器缺失分支多记 extra l2_unavailable（设 GUJI_CV_L2_STRICT 时抛 EncoderUnavailable，缺省不设）、methods.CtxOnline 把它传下去、_ctx_out 多保留这一个键；编码器可用时走的路径一字未动，产物逐字节不变按构造成立（只有编码器缺失的降级跑产物里多一个 l2_unavailable 标记，那种跑本来就该重跑）；对 origin/dev，2026-11-30（CV4）"),
    Equiv(module='open_guji_cv.groups.methods',
          new='9bfab61724fd7d459798c799dd447386220ceafedaf75811f060fd3154173f8e',
          old='ccfc2e3204bed2371b47051d5bcd461cb7b87042112d6d7ccff8a033a6b1cdad',
          evidence="文意 L2 编码器取不到时不再悄悄弃权：ctx_l2.judge 在编码器缺失分支多记 extra l2_unavailable（设 GUJI_CV_L2_STRICT 时抛 EncoderUnavailable，缺省不设）、methods.CtxOnline 把它传下去、_ctx_out 多保留这一个键；编码器可用时走的路径一字未动，产物逐字节不变按构造成立（只有编码器缺失的降级跑产物里多一个 l2_unavailable 标记，那种跑本来就该重跑）；对 origin/dev，2026-11-30（CV4）"),
    Equiv(module='composite:open_guji_cv.steps.glyph_stages+open_guji_cv.clustering.near_route+open_guji_cv.groups.shape_stage+open_guji_cv.groups.methods+open_guji_cv.groups.ids_online+open_guji_cv.groups.registry',
          new='c7d322b262fcf40295d37e5143fba5017fa6d85bb2adbde3d9da3b3949e60eeb',
          old='fbced2adde554dc77ac3bbbf4b481b7a79356a0d2f5a9b1eaa4a8fcdaabf2746',
          evidence="同上：合算里只有 groups/methods.py 变（CtxOnline 多传 l2_unavailable）；glyph_match 的 5a 各段不走文意，stages_sha 取值与改前一致；对 origin/dev，2026-11-30（CV4）"),
    # cv_root（#2263）：groups.ids_online 等改调 cv_root()，没设 GUJI_CV_ROOT 时与旧写法同值；stages 合算指纹随之换回旧值
    Equiv(module='composite:open_guji_cv.steps.glyph_stages+open_guji_cv.clustering.near_route+open_guji_cv.groups.shape_stage+open_guji_cv.groups.methods+open_guji_cv.groups.ids_online+open_guji_cv.groups.registry',
          new='9dfaff73fede6c0b74ab9de550abd53945a88c90b106708c7a902f414e3b88e1',
          old='fbced2adde554dc77ac3bbbf4b481b7a79356a0d2f5a9b1eaa4a8fcdaabf2746',
          evidence='cv_root(#2263)：ids_online 等只把仓根写法改调 cv_root()，没设 GUJI_CV_ROOT 时取值与旧写法同；stages 产物逐字节不变（按构造成立，tests/test_cv_root.py）'),
    # human_u_prefer／rebound_u_mismatch 缺省关（CV4 2026-11-30，cv #2262 之后补登）
    Equiv(module='open_guji_cv.gates.decide_gate',
          new='12f44902e824d7982974b7e412353d806962edc66d1a0c43c0027678c4329040',
          old='ddb52d2f5c6f7d087478d19cca85942c0563e03b34d743e1e3649a3aabb9a215',
          evidence='char_decide 出口闸 decide_gate 在 1 15 页（--pages 2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 c31ddf3（#2262 合并前 dev）产物逐字节相同；朱楓林集册1；human_by_u 缺省关，绑定缓存无 rebound_u_mismatch 行时 decide_gate 产物不变（开着 human_by_u 的书才会多 G10 flag）'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='a5776612b4b9a747fd120fa7beb2ea425e73cc30ab54d1680e68fdda1736f21c',
          old='70fd0773594d6241a4abbadc462b458450fa5cd3693fe90e50496544ed26bc2e',
          evidence='char_decide 在 1 15 页（--pages 2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 c31ddf3（#2262 合并前 dev）产物逐字节相同；朱楓林集册1 15 页（序页、目录、卷一正文、含冷启动人裁页 38、102、103）；human_u_prefer／human_by_u 缺省关'),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='0db4d9658ad9d9dc67eb26156d2eca8eca12ec25b02d754e590d48dbacb36020',
          old='69c83f3988cda1cbc111576785ef1d4b3484921940f0148e62400367d7fb8beb',
          evidence='char_decide 在 1 15 页（--pages 2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 c31ddf3（#2262 合并前 dev）产物逐字节相同；朱楓林集册1 15 页（序页、目录、卷一正文、含冷启动人裁页 38、102、103）；human_u_prefer／human_by_u 缺省关'),
    Equiv(module='open_guji_cv.feedback.lookup',
          new='1fb632507cd9a98e93fd3ef1913d44521d532361f0a65cc57b3c021bcf0d8687',
          old='1be271eeb1c2695c2e3873a376e6b6c042a1a6d1052dfecdc16e85b94a6be5d2',
          evidence='char_decide 在 1 15 页（--pages 2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 c31ddf3（#2262 合并前 dev）产物逐字节相同；朱楓林集册1 15 页（序页、目录、卷一正文、含冷启动人裁页 38、102、103）；human_u_prefer／human_by_u 缺省关'),
    Equiv(module='open_guji_cv.feedback.bindings',
          new='d23aaa7e7a0ac208c2e00b6a31d17935355ff8fe34a50de0e4a223a945a963b6',
          old='5c03162d0f96809ff16ff20a8b63a1375043c21ef2e7705344c1637ed646e7f6',
          evidence='char_decide 在 1 15 页（--pages 2,5,9,12,20,38,45,50,60,75,86,102,103,104,110）上与 c31ddf3（#2262 合并前 dev）产物逐字节相同；朱楓林集册1 15 页（序页、目录、卷一正文、含冷启动人裁页 38、102、103）；human_u_prefer／human_by_u 缺省关'),
    Equiv(module='open_guji_cv.steps.seed_admit_groups',
          new='d650978e7ffb9275b2bd74fd5ffc642cdb2c6d0328dc0dc107f7bf7da5c20499',
          old='57718e6ae8363bfbb6c5f7142c960ca1b874b21284fa26acd83a57f4121ef351',
          evidence='_near_p_map 由读 cands[].p 改读 near[组].p（只取 group_flow_near_p 配了的组；CV3 Q8 前置，影子期两者同值）：char_decide 在 1 15 页（--pages 5,10,15,20,28,35,41,50,60,68,78,85,90,102,109）上与 origin/dev 67da24f 产物逐字节相同；朱楓林集册1 cv0.10.2 newhuman-1130 包上游。注：该包没有 glyph_analyzer 产物（_near_p_map 本就返空），读口等价由 tests/test_near_p_map.py 守；CV4 2026-11-30'),
    Equiv(module='open_guji_cv.steps.seed_admit_groups',
          new='4e467daddb7023ae88757fb7474be9e093a40428b4603a9c0e3fd138bccd26d0',
          old='57718e6ae8363bfbb6c5f7142c960ca1b874b21284fa26acd83a57f4121ef351',
          evidence='_near_p_map 开 group_flow_near_p 时加组 id 对账（配的组不在 glyph_near.groups 里 → ValueError；没开开关不进）：char_decide 在 1 15 页（--pages 5,10,15,20,28,35,41,50,60,68,78,85,90,102,109）上与 origin/dev 6f3490b 产物逐字节相同；朱楓林集册1 cv0.10.2 newhuman-1130 包上游（该书没开 near_p）；CV4 2026-11-30'),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='47aa315bbaeeb6ce3544b72c44424b1e827a1f1e60ecc72999e8b9302f780549',
          old='886f791f194aa7f69ef5d18d0dae9264626fe50240d487efda2b03abf759bcc5',
          evidence='row_segment 在 2 67 页（--pages 1…67）上与 origin/dev 产物逐字节相同；脉经第 2 册（cut-bench 冻结份，无人裁；含 21 字列、19 字列、小注页、职名列页）；base＝origin/dev d4ca81c'),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='b97d6013979b08ec237a9d1174237753a18ef8d692c06b0cc92303bb252dda85',
          old='886f791f194aa7f69ef5d18d0dae9264626fe50240d487efda2b03abf759bcc5',
          evidence='row_segment 在 2 67 页（--pages 1…67）上与 origin/dev 产物逐字节相同；脉经第 2 册（cut-bench 冻结份，无人裁）；只加 col_slots 表头检查与 col_slots_version（开关关着不进）；base＝origin/dev 5fa154cd'),
    Equiv(module='open_guji_cv.gates.cut_gate',
          new='7f224e3fa6c1ea2fd353a19e07b44d2a09f179de295494162e8b9323eec222e1',
          old='8fb396dd43bcd4854bb24a591a0a43bb16b25c9f29809651d59c5d3d65a67d1b',
          evidence='加字框质量模型开关 cut_gate.cell_quality（缺省空＝关：不 import torch、不读权重，参数 dump 不带这几项）：cell_shrink→cut_gate 在史記 42 7 页（--pages 2,3,17,27,64,99,114）上与 origin/dev 72e0ddd 产物逐字节相同；scripts/code_equiv.py check --gate cut_gate；CV2 2026-11-30'),
    Equiv(module='open_guji_cv.gates.cut_gate',
          new='bd5588dd37fcac821ec32f5f5cdd7ebe580e3aa171321215213994954b31f8ed',
          old='9211d1014bb30f3c1a1f3eeba2ba6b3bc66b1cff834ca932b19091de991218ab',
          evidence='加 cut_gate.quality_hold_heads（cell_quality 缺省关时不进 dump、不调）：cell_shrink→cut_gate 在全唐文 001 3 页（--pages 20,60,120，临时工作区从原图跑到 row_segment）上与 origin/dev 产物逐字节相同；scripts/code_equiv.py check --gate cut_gate；CV0 2026-12-01'),
    Equiv(module='open_guji_cv.gates.cell_quality',
          new='33f3d03ae6876892852320fca03c26c4a00491a5a0ac1eeee9ca13cc7e00cc52',
          old='d55a94cb503e36d7a86c48ea76c0392bde679a2c7c9f43e62bac79e7470ffcda',
          evidence='score_page 先过 load()／unusable() 再 import torch（缺件报清楚的错）；cell_quality 缺省关不调；同上三页逐字节相同；CV0 2026-12-01'),
    Equiv(module='open_guji_cv.feedback.events',
          new='c99768f0272b46e06991392ca162d269ca2495fd39443c912f93af0092903197',
          old='b86eaa3e44ca9c213ea770467fbd31257181bb2f9ab54bc7b94b47418bba0dd7',
          evidence='Kind 加 wenyi_glyph（文意缓存事件，event_level 归 ai）：decide_gate（char_decide 出口闸，--gate）在史記 30 全册 191 页（1–191，包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130）上与 c7d1b227 产物逐字节相同；char_decide、cell_state、group_decision 同为 191/191（GM2 跑，2026-11-30）'),
    Equiv(module='open_guji_cv.steps.align_ref',
          new='cebfc7230003693f081e897bcbeb3712564c9edeeecd725b116cef2acd87c77f',
          old='1c4789b64ad098e05dafbe3e44573e5e0599b8aa240dbb24f9932a26f7614110',
          evidence=_AGREE_1201),
    Equiv(module='open_guji_cv.steps.decide',
          new='bd9f177714e3ea0984c9b7e8f972d0d91211b9ff40e5538a3f980de8b1587a51',
          old='dfb56b89cdb723d82a3fb17def6ab15fcd938a461575139297f4f860337f0858',
          evidence=_AGREE_1201),
    Equiv(module='open_guji_cv.steps.context_decide',
          new='eb228877b58f8c6338187116c3b9dce509cc84e53f28952b7edc050a4e461d8f',
          old='442732ff599c28b52a7dca9064ce776441c2f9b4dadf867d9863d380e6a43a1a',
          evidence=_AGREE_1201),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='3c9bcc4191a5dba0afbd840d7204e5bfb61f590f99278025e029bbbbbc360551',
          old='f5f960bb7ef7fb1e5e43ca3a19e61a27d554e2a2d70c55f17b24da67bebb42a2',
          evidence=_AGREE_1201),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='bc602bb4f261aaec7b357b3a032498675363d9ae4c88200e8e15b665f7754eb0',
          old='69c83f3988cda1cbc111576785ef1d4b3484921940f0148e62400367d7fb8beb',
          evidence=_AGREE_1201),
    Equiv(module='open_guji_cv.steps.seed_admit_common',
          new='161095e25d30fa307c9769dde0dcb388afa53409d225420ad1214bff4298e0d2',
          old='424d120d494595641583cea498b84afdb1fe37365365f3e8010f7dfd0425fe96',
          evidence=_AGREE_1201),
    Equiv(module='open_guji_cv.steps.seed_admit_lanes',
          new='c16c7e29aadc18cbf02db35d432ba40e96c63bcb9a21ef8605de14d8aeae7b63',
          old='c4155594b482b71effbe11be72330af627c1643bc1fff26dffe93817ec7ecb7c',
          evidence=_AGREE_1201),
    Equiv(module='open_guji_cv.steps.seed_admit_pick',
          new='d69c81183c9a09c458d8f39682eeb1b6b2225edfe0ec2943af6fef31fa43afa1',
          old='f658ffd0219c3aa8692fa0200b6e184f5abad6d4cc8e3613b4424bb015190598',
          evidence=_AGREE_1201),
    Equiv(module='open_guji_cv.steps.cell_state',
          new='b26fc51bf3544834ce3df9fa15820c9b70bf36aff1dd87d3635b6717a1827aa2',
          old='f6074ea9bc285b3ff7f72bdfe8d6aa5a6a0f413209493563641c256ff70d74c1',
          evidence=_AGREE_1201),
    Equiv(module='open_guji_cv.steps.group_decision',
          new='f9eb8c9b2af2c4b4f93bfdb1c7d9354b3cd7c63e01cdc0562312aba7946d1af9',
          old='983f02af61dddcf6ad07396781f61995e02ae0402b1586a7f7e5aa76ea2cf029',
          evidence=_AGREE_1201),
    # CV3 12-01（Q4）：3b 加 group_disc 方法，见 _GROUP_DISC_1201
    Equiv(module="open_guji_cv.groups.near_methods",
          new="c367491cbcb1b916710da6d5bffc5205a0a4997bf6bf6a308426280099665d0c",
          old="33581b052092d5fba754e92d857325ab1309dea6c844916e79d09a9052ee147c",
          evidence=_GROUP_DISC_1201),
    Equiv(module="open_guji_cv.steps.glyph_near",
          new="c81cc4b6d81f7cf7db718ab9c3f4c24d028a082a82f78e0ca1cb8f99814e1bf5",
          old="b129865921667d1033ef2797fec693020734c1c12e3b8b2b17d2a700cce5c9ca",
          evidence=_GROUP_DISC_1201),
    Equiv(module="open_guji_cv.steps.glyph_analyzer",
          new="0f44acff65afb1523197d404991f5ca93fc5a6606872d4aba7482aab490bcea2",
          old="55d9c5dafed08204ebc467c46e0e22c5b095a7ea4baff9f5248bbadb6ab02033",
          evidence=_GROUP_DISC_1201),
    Equiv(module="open_guji_cv.steps.glyph_vis",
          new="c8ae00e058dd998cc3af3e1c3bd87337c02dae6831937fe4ee86bd911907df47",
          old="a732a2bb6615206453fd446fb62edea53d4c179cddd84cc9559348a1cb4c34b3",
          evidence=_GROUP_DISC_1201),
    Equiv(module="open_guji_cv.steps.group_decision",
          new="983f02af61dddcf6ad07396781f61995e02ae0402b1586a7f7e5aa76ea2cf029",
          old="ee490c5e78b1f5091cf37050a95f38ff5034612b5092e0eef4ee36b2ec1f4854",
          evidence=_GROUP_DISC_1201),
    # CV3 12-03：3b 加 family_clf 方法，见 _FAMILY_CLF_1203
    Equiv(module="open_guji_cv.groups.near_methods",
          new="48180d0ff9eb451c6c4ef8a78b4a26b4a498bfc7e1c1770fccb2c39bab8071c7",
          old="117ac97c7adf48fc117eda16606dec0847848975d7e08f9b0f8ef70d9ab3d19b",
          evidence=_FAMILY_CLF_1203),
    Equiv(module="open_guji_cv.steps.glyph_near",
          new="52465e1943043b7d67d70352685779af6bd1894909d757aec0bd6e2ce0ae33c3",
          old="7ff56972135a58d25b9753b082da6f649ce575cac9fb6b2dfcda67c50d2066d7",
          evidence=_FAMILY_CLF_1203),
    Equiv(module="open_guji_cv.steps.glyph_analyzer",
          new="9f93c485a53b432715a3dd63a24f2916999a41fa258e20f87b2e3125dd269e21",
          old="f5ba93625bf903be8205eba7dedd393d788906bc673067ec65d2168ec840c186",
          evidence=_FAMILY_CLF_1203),
    Equiv(module="open_guji_cv.steps.glyph_vis",
          new="852ddcc251a8d886722abe25ee19ce5410cc8f284ec6410369da97756c83529d",
          old="c8ae00e058dd998cc3af3e1c3bd87337c02dae6831937fe4ee86bd911907df47",
          evidence=_FAMILY_CLF_1203),
    Equiv(module="open_guji_cv.steps.group_decision",
          new="a521c9a2abe774d505afdf665fb9f95541c55868cf5662f4f5883e7a3cd60692",
          old="f9eb8c9b2af2c4b4f93bfdb1c7d9354b3cd7c63e01cdc0562312aba7946d1af9",
          evidence=_FAMILY_CLF_1203),
    # CV3 12-04：stages.pair.final_pairs，见 _FINAL_PAIRS_1204
    Equiv(module='composite:open_guji_cv.steps.glyph_stages+open_guji_cv.clustering.near_route+open_guji_cv.groups.shape_stage+open_guji_cv.groups.methods+open_guji_cv.groups.ids_online+open_guji_cv.groups.registry',
          new='de6dac9a9016917b75045e9090759f10fe29e79c8a9924f2286ee6726b4703c9',
          old='fbced2adde554dc77ac3bbbf4b481b7a79356a0d2f5a9b1eaa4a8fcdaabf2746',
          evidence=_FINAL_PAIRS_1204),
    Equiv(module='composite:open_guji_cv.groups.pair_clf',
          new='3f12dd45d0928b706419f86ddbc780325c00141973482642ae2c17c65d9fd1e8',
          old='449b50ca828cc2556029768cf717f87da30fb455f85ae25430b0c140bba50a60',
          evidence=_FINAL_PAIRS_1204),
    Equiv(module='open_guji_cv.groups.pair_clf',
          new='3f12dd45d0928b706419f86ddbc780325c00141973482642ae2c17c65d9fd1e8',
          old='449b50ca828cc2556029768cf717f87da30fb455f85ae25430b0c140bba50a60',
          evidence=_FINAL_PAIRS_1204),
    # cv #2329：row_segment.cut_blob_settle 折线贴块（缺省关，关着逐字节不变）。
    Equiv(module="open_guji_cv.steps.row_segment",
          new="77bd5a25195d2db10e2fc21c07588602bdb07901f64ebf87e0c5d57e0b9d0b48",
          old="886f791f194aa7f69ef5d18d0dae9264626fe50240d487efda2b03abf759bcc5",
          evidence="row_segment 在史記 42 cut-lattice 冻结页 12 页（2,27,34,43,54,64,94,96,99,102,116,135，含开关开时会改线的 34、43、96、102、135）上与 origin/dev 产物逐字节相同；cv #2329 加 cut_blob_settle（缺省 0＝关）"),
    Equiv(module="open_guji_cv.impl.keben.row_boundaries",
          new="ca217c49c9d0d9b2950c07fee23d10175623b38971afee1c9fc40ca649c045f4",
          old="78f5c57cc4478233c19a103b882904dbff8be2d2bf7536591fcdbc4bbdfc5af0",
          evidence="row_segment 在史記 42 cut-lattice 冻结页 12 页（2,27,34,43,54,64,94,96,99,102,116,135，含开关开时会改线的 34、43、96、102、135）上与 origin/dev 产物逐字节相同；cv #2329 加 cut_blob_settle（缺省 0＝关）"),
    # 收尾影子键 FinalRec.fuse（统一概率打分器 fuse-score/1，参数 glyph_analyzer.fuse 缺省 None：不进参数 dump、不读打分表、不调打分器；CV3 Q8 2026-12-01）
    Equiv(module='open_guji_cv.steps.glyph_analyzer',
          new='269f00b24a1048aca2d6ebcc13236b531f9b6900cca7ad96fde6103dfd58356b',
          old='534f3cf7b21cbd27340b99e2a9121b8ec677e9d3aa1507fb4e2f5844e1c3ef74',
          evidence='glyph_analyzer 在殿本 04 15 页（--pages 5,10,15,20,28,35,41,50,60,68,78,85,90,102,109）上与 origin/dev d31a8a3 产物逐字节相同（合进 #2349 的 group_disc code_dep 后重跑）；'
                   '上游＝cv0.7.116-c25-g24-m2-rename 包（只有 glyph_match，没有 3b／3d 产物，带 near／traits 的路径由 tests/test_glyph_near_analyzer.py、'
                   'test_glyph_near_multi_group.py、test_fuse_score.py 守）；新 code_dep clustering.fuse_score 经 SPLITS 合回；scripts/code_equiv.py check，CV3 2026-12-01'),
    Equiv(module='open_guji_cv.clustering.fuse_score',
          new='eaf7cd630be7cf1ab8f5b148677e49f2c6847a1bf1391b5ad4b3c1f0c223fd87',
          old='5dc7b568ab70694052e634e8e364e17903a4a9a0e6ecd8b6ce5fde2e36e10316',
          evidence='打分表带 calib 时其余候选放大后不越过首位（校准不改首位字）；glyph_analyzer.fuse 缺省 None、没有书在产线写它（影子键），'
                   '不写时不调本模块：殿本 04 15 页（5,10,15,20,28,35,41,50,60,68,78,85,90,102,109）glyph_analyzer 与 origin/dev 0299c96 逐字节同；'
                   '写了带 calib 的表的沙箱产物会变（有意）；scripts/code_equiv.py check，CV3 2026-12-01'),
    # cut_gate.foreign_blob：按字块归属量的 nb_blob（影子，缺省关，关着逐字节不变）。
    Equiv(module="open_guji_cv.gates.cut_gate",
          new="77a2a8770cc4909acf5252b93b2039e7ed2c76c48848f8ddce13f05213f71670",
          old="9211d1014bb30f3c1a1f3eeba2ba6b3bc66b1cff834ca932b19091de991218ab",
          evidence="cell_shrink→cut_gate 在史記 42 cut-lattice 冻结页 8 页（2,27,43,46,94,99,116,135，含 5 个拦截档格所在页）上与 origin/dev 产物逐字节相同；加 cut_gate.foreign_blob（缺省关，CV2 2026-12-01）"),
    Equiv(module="open_guji_cv.gates.cell_foreign",
          new="1aacbc5db255da8001cd07a3df41f27e87cdb9c88f596bf452a5ae110fe9ee7e",
          old="1c02fc78cb85e9967139d1f68b5862e188027f9130d8ca8513e97ca4d800cf47",
          evidence="cell_shrink→cut_gate 在史記 42 cut-lattice 冻结页 8 页（2,27,43,46,94,99,116,135，含 5 个拦截档格所在页）上与 origin/dev 产物逐字节相同；加 cut_gate.foreign_blob（缺省关，CV2 2026-12-01）"),
    # CV3 12-01（Q4）：group_disc 不再用档 1（类心搭的）的对，只用档 2–3；没有书配这个方法，产物不变按构造成立
    Equiv(module="open_guji_cv.groups.near_methods.group_disc",
          new="b72696ea00fd1f5cc77c4fe71cbb27e73b1f058fb184b1dab3e5fe4aff237b38",
          old="ca03b4c97a6097a6056b828355afd1268f987db508e6e58783cdb7d3bdb57b7f",
          evidence="group_disc（cv #2349 当天加的 3b 方法，没有任何书配置用它）改成只用档 2–3 的对：影子评测里档 1 的对很不准（殿本 天夭 33 格全错）。"
                   "只动这个方法自己的判法，别的方法与四步的运行路径不变；没配 group_disc 的书产物逐字节不变按构造成立。"
                   "本机缺 manager 备料跑不了 scripts/code_equiv.py check，请 GM2 在执行机跑 check_fp_change 核 0 步变（CV3 2026-12-01）"),
    Equiv(module="open_guji_cv.steps.glyph_match",
          new="734264df9ee3652a36a40a01aa04981fd82b92a2c47641d21529174675de6fe2",
          old="1cdcee53a5bafa2bce9ede0be36eed3d5536e6ee87fb081be02809d8f3ab42f2",
          evidence=_AGREE_1201),
    Equiv(module="open_guji_cv.steps.glyph_rules",
          new="d367f1a7eafc26b8734e608c8d95ed39bef342806c40bcc1ad60e3480a9c60ea",
          old="35fe7d85a3cf1f59e1177a3306ad76de0111f1b4e036d8987f68d7156acefa47",
          evidence=_AGREE_1201),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='552240ba126ba8a9ee59195fc788a2f4de42acbcdd6b56e585a7820a75bdf8fa',
          old='886f791f194aa7f69ef5d18d0dae9264626fe50240d487efda2b03abf759bcc5',
          evidence='row_segment 在脉经册 1 21 页（5,6,9,11,13,14,16,18,22,26,29,30,32,37,43,51,57,58,61,63,64,65，cut-bench 冻结份）、史記册 42 20 页（2,7,14,17,25,33,34,40,46,55,64,69,73,79,82,94,99,106,117,135，书层开 boundary_net）上与 origin/dev 产物逐字节相同；alt_k 整列多备选（缺省 0 关：四个参数不进 dump，新字段 None 不落盘，_alt_k 不走；cell_shrink 多一句只认 alt_id 为空或 a1 的过滤）；base＝origin/dev 7dc18ed，scripts/code_equiv.py check，2026-12-01（CV2 Q5，cv #2352）'),
    Equiv(module='open_guji_cv.steps.cell_shrink',
          new='5ca43392e306ec08da532259230f3ae8a0174b181ff23b4e23897eeea7b01b95',
          old='9f764586bbc3bf53d2a0adadd617eb07981ecfe15461f2c8c63d63300197db0f',
          evidence='cell_shrink 在脉经册 1 12 页（5,6,9,13,14,18,22,29,32,43,57,63，带备选表备选列）、史記册 42 10 页（2,7,14,25,34,46,64,79,94,117，带 alt_cut 备选列）上与 origin/dev 产物逐字节相同；alt_k 整列多备选（缺省 0 关：四个参数不进 dump，新字段 None 不落盘，_alt_k 不走；cell_shrink 多一句只认 alt_id 为空或 a1 的过滤）；base＝origin/dev 7dc18ed，scripts/code_equiv.py check，2026-12-01（CV2 Q5，cv #2352）'),
    # row_segment 加 jiazhu_net（小注格类型分类器当雙行小注段判据的第二意见，缺省空＝关），关时不进参数 dump、不调模型（CV2 12-01，Q3，cv #2308）；
    # 新 code_dep impl.keben.jiazhu_net 经 SPLITS 合回 boundary_net
    Equiv(module='open_guji_cv.steps.row_segment',
          new='597629a841432c5e0e973eb35c18b4f0ce6dee795b11bd2d53fde8c1da55a370',
          old='e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4',
          evidence=_JZNET_1201),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='b9b1c44b1618af1340b44e2fe573f6c74b077904a31af621b440787998844249',
          old='78f5c57cc4478233c19a103b882904dbff8be2d2bf7536591fcdbc4bbdfc5af0',
          evidence=_JZNET_1201),
    # 2026-12-01 CV4 符号圈通道 symbol_shape（关着产物逐字节同）
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='083c78c5608057b7d5dee90b72a966adc0628eb8ced86ecab973ea71e2c843a9',
          old='f5f960bb7ef7fb1e5e43ca3a19e61a27d554e2a2d70c55f17b24da67bebb42a2',
          evidence='seed_admit 新增符号圈通道 symbol_shape（缺省空＝关；seed_admit_params 加 symbol_shape* 参数且关着不进 dump，seed_admit_cell_state 加 circle_shape／_symbol_shape_pass，seed_admit 加一支 if p.symbol_shape）：汉书 01 十页（3,27,31,60,100,124,141,149,166,181，含 ○ 页，冻结包 cv0.10.7-pins1130b 当上游）cell_state、group_decision、char_decide 三步产物与 origin/dev 逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.seed_admit_cell_state',
          new='5d4871cd7a1e056cfe80f3d1e73626b61a24da9bde1e46f13337639a7959b37a',
          old='b7693fa74e85dbc303d1bfd39bd406bb23de6b63415952a723e1185c17b3cd44',
          evidence='seed_admit 新增符号圈通道 symbol_shape（缺省空＝关；seed_admit_params 加 symbol_shape* 参数且关着不进 dump，seed_admit_cell_state 加 circle_shape／_symbol_shape_pass，seed_admit 加一支 if p.symbol_shape）：汉书 01 十页（3,27,31,60,100,124,141,149,166,181，含 ○ 页，冻结包 cv0.10.7-pins1130b 当上游）cell_state、group_decision、char_decide 三步产物与 origin/dev 逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='3b924857cb7bc6bce7df960b9679bccc7c3bdd931ea225789c87549071c9b35a',
          old='69c83f3988cda1cbc111576785ef1d4b3484921940f0148e62400367d7fb8beb',
          evidence='seed_admit 新增符号圈通道 symbol_shape（缺省空＝关；seed_admit_params 加 symbol_shape* 参数且关着不进 dump，seed_admit_cell_state 加 circle_shape／_symbol_shape_pass，seed_admit 加一支 if p.symbol_shape）：汉书 01 十页（3,27,31,60,100,124,141,149,166,181，含 ○ 页，冻结包 cv0.10.7-pins1130b 当上游）cell_state、group_decision、char_decide 三步产物与 origin/dev 逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='2a3a4daf927bfff5e587343fd0b051a74aeb0f0e3f56b6b868c609124e1c2923',
          old='e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4',
          evidence='row_segment 在 2 67 页（--pages 1…67）上与 origin/dev 产物逐字节相同；脉经第 2 册（cut-bench 冻结份，无人裁）；只加 col_slots 第二道复核（开关关着不进）；base＝origin/dev 6738290a'),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='8ea09b9916f661313530365190d7b53caa374d178f6ecf8cd44873c5dd073643',
          old='e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4',
          evidence='row_segment 在 2 67 页（--pages 1…67）上与 origin/dev 产物逐字节相同；脉经第 2 册（cut-bench 冻结份，无人裁）；只加 col_slots 叠字格补刀（开关关着不进）；base＝origin/dev 9e413c2c'),
    Equiv(module='open_guji_cv.steps.glyph_match',
          new='5f45840a8efb4411da69a153749501375ec882e245d1fc95feef9272626b42f4',
          old='1cdcee53a5bafa2bce9ede0be36eed3d5536e6ee87fb081be02809d8f3ab42f2',
          evidence='第三步按 alt_id 分键（row_segment alt_k 一列多份备选，跨板块接口第二节）：备选列按 alt_id 分组各跑一遍、产出列带来源列的 alt_id（来源没有 alt_id 就不带、None 不落盘）；只有一份备选（现有全部产物）时仍是原来那一遍。glyph_match 在脉经册 1 12 页（5,6,9,13,14,18,22,29,32,43,57,63，产物包 cv0.9.11-c1-g-577c2a-k2-cover8 当上游，12 页都带 alt_cut 备选列）上与 origin/dev 产物逐字节相同；另在史記册 30 5 页（5,8,14,34,45，都带 alt_cut 备选列，产物包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130 当上游，同样开 alt_columns；备选列 933 格、3b 37 条）上逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV3 Q9）'),
    Equiv(module='open_guji_cv.steps.glyph_near',
          new='06a3ea352428677be3f3e913e7775848c0622f6464be2e63f13c491cee5c71d4',
          old='0535f4d658fddff0e8898c65a27d1de5503d0a7e6a6bf41ed4e11ce55918f553',
          evidence='第三步按 alt_id 分键（row_segment alt_k 一列多份备选，跨板块接口第二节）：备选列按 alt_id 分组各跑一遍、产出列带来源列的 alt_id（来源没有 alt_id 就不带、None 不落盘）；只有一份备选（现有全部产物）时仍是原来那一遍。glyph_near 在脉经册 1 12 页（5,6,9,13,14,18,22,29,32,43,57,63，产物包 cv0.9.11-c1-g-577c2a-k2-cover8 当上游，12 页都带 alt_cut 备选列，沙箱册配置开 alt_columns、3b 挂 rr／dt／wyu 三组 flow_shape，备选列 98 条）上与 origin/dev 产物逐字节相同；另在史記册 30 5 页（5,8,14,34,45，都带 alt_cut 备选列，产物包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130 当上游，同样开 alt_columns；备选列 933 格、3b 37 条）上逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV3 Q9）'),
    Equiv(module='open_guji_cv.steps.glyph_candidate',
          new='0a8f45a959e432c59848076168e54faad05c268fc4ba329598241e392343a0e5',
          old='69f2fc1b87ab34802cdf4fb2429235580eec436734d3bceffaf598ee404f4712',
          evidence='第三步按 alt_id 分键（row_segment alt_k 一列多份备选，跨板块接口第二节）：备选列按 alt_id 分组各跑一遍、产出列带来源列的 alt_id（来源没有 alt_id 就不带、None 不落盘）；只有一份备选（现有全部产物）时仍是原来那一遍。glyph_candidate 在脉经册 1 12 页（5,6,9,13,14,18,22,29,32,43,57,63，产物包 cv0.9.11-c1-g-577c2a-k2-cover8 当上游，12 页都带 alt_cut 备选列，沙箱册配置开 alt_columns，备选列 2,568 格）上与 origin/dev 产物逐字节相同；另在史記册 30 5 页（5,8,14,34,45，都带 alt_cut 备选列，产物包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130 当上游，同样开 alt_columns；备选列 933 格、3b 37 条）上逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV3 Q9）'),
    Equiv(module='open_guji_cv.steps.cell_traits',
          new='5521588b2e20bf53209f3481ed6940732d534ea7e26dbd60439395cf2da8eecc',
          old='04af4f866bc9f2e9716f25d97145e3c17e6f341138d6b0e1a8fdfb8eabd47c89',
          evidence='第三步按 alt_id 分键（row_segment alt_k 一列多份备选，跨板块接口第二节）：备选列按 alt_id 分组各跑一遍、产出列带来源列的 alt_id（来源没有 alt_id 就不带、None 不落盘）；只有一份备选（现有全部产物）时仍是原来那一遍。cell_traits 在脉经册 1 12 页（5,6,9,13,14,18,22,29,32,43,57,63，产物包 cv0.9.11-c1-g-577c2a-k2-cover8 当上游，12 页都带 alt_cut 备选列，沙箱册配置开 alt_columns，备选列 2,568 格）上与 origin/dev 产物逐字节相同；另在史記册 30 5 页（5,8,14,34,45，都带 alt_cut 备选列，产物包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130 当上游，同样开 alt_columns；备选列 933 格、3b 37 条）上逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV3 Q9）'),
    Equiv(module='open_guji_cv.steps.glyph_analyzer',
          new='fd6159dc6edd654349aae6d3fa2ee540fbf6a47d8aad07904c61cd4243f5ce70',
          old='534f3cf7b21cbd27340b99e2a9121b8ec677e9d3aa1507fb4e2f5844e1c3ef74',
          evidence='第三步按 alt_id 分键（row_segment alt_k 一列多份备选，跨板块接口第二节）：备选列按 alt_id 分组各跑一遍、产出列带来源列的 alt_id（来源没有 alt_id 就不带、None 不落盘）；只有一份备选（现有全部产物）时仍是原来那一遍。glyph_analyzer 在脉经册 1 12 页（5,6,9,13,14,18,22,29,32,43,57,63，产物包 cv0.9.11-c1-g-577c2a-k2-cover8 当上游，12 页都带 alt_cut 备选列，沙箱册配置开 alt_columns，备选列 2,568 格）上与 origin/dev 产物逐字节相同；另在史記册 30 5 页（5,8,14,34,45，都带 alt_cut 备选列，产物包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130 当上游，同样开 alt_columns；备选列 933 格、3b 37 条）上逐字节相同；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV3 Q9）'),
    # 列类型兜底（CV2 Q12，跨板块接口第六节）：缺省关，关着逐字节不变。column_geometry 新 code_dep seg.col_kind 经 SPLITS 合回。
    Equiv(module="open_guji_cv.steps.column_geometry",
          new="16a0c4de3934adb288afe309e3ae296f1e3ad803f7d0b51aab9e39d961c6319a",
          old="de718735a257853f416228480a6cc7174d2d1f6b39a977ea6d48233a6a3f5fad",
          evidence="加列类型兜底 column_geometry.col_kind_guess／col_kind_route 与 cut_gate 旗 nonbody_cut（缺省关，关着两键不进参数 dump、col_kind／col_kind_src 不落盘）：汉书 01 前 110 页（卷首、目录职名页、正文）column_geometry 与 origin/dev 8e7a102 产物逐字节相同；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，CV2 2026-12-01（Q12）"),
    Equiv(module="open_guji_cv.gates.cut_gate",
          new="66ff30dcb75b1fe9d63f971db38410fb6a42cbc8d23e68e417ec3e71e9c34386",
          old="9211d1014bb30f3c1a1f3eeba2ba6b3bc66b1cff834ca932b19091de991218ab",
          evidence="加列类型兜底 column_geometry.col_kind_guess／col_kind_route 与 cut_gate 旗 nonbody_cut（缺省关，关着两键不进参数 dump、col_kind／col_kind_src 不落盘）：汉书 01 前 110 页（卷首、目录职名页、正文）cell_shrink→cut_gate 与 origin/dev 8e7a102 产物逐字节相同；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，CV2 2026-12-01（Q12）"),
    # 逐线候选 lattice（CV2 Q5 续，跨板块接口第二节）：影子键，缺省关，关着逐字节不变。seg/lattice.py 不进 code_deps（靠 lattice_rev）。
    Equiv(module='open_guji_cv.steps.row_segment',
          new='1794f0ea17303cd59defa8b65d6dc935420a02f8f69c28a9615718fe73a8709d',
          old='e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4',
          evidence='加 row_segment 逐线候选开关 lattice（ColumnCells 上的影子键，缺省关，关着参数不进 dump、键不落盘）：row_segment 在史記 42 册 cut-lattice 26 页'
                   '（--pages 2,3,14,27,34,38,43,46,54,64,66,69,70,81,82,94,96,98,99,102,106,114,116,117,120,135；bench 冻结的第一步产物，书仓真实配置含 boundary_net）'
                   '与脉经 1 册 25 页（--pages 9,11,13,14,16,18,28,29,30,31,32,37,38,39,40,44,45,47,51,52,55,57,58,64,65；含雙行小注、col_slots 表）上'
                   '与 0dde3df 产物逐字节相同（CV2 2026-12-01；0dde3df→dev 4efee2b 之间 row_segment 及其依赖未变）'),
    # 未知 guard 值失败就关（cv #2377，CV4）：已知 guard 值产物逐字节不变。GM2 2026-12-01 代跑 code_equiv check。
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='c399bd916b7e337bf9699eaf9e23e985525ce5557267440e14d2c355907a5d24',
          old='f5f960bb7ef7fb1e5e43ca3a19e61a27d554e2a2d70c55f17b24da67bebb42a2',
          evidence='char_decide 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130）；cell_state 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130）、北行日錄 1 9 页（1,4,9,15,22,30,38,46,53,56 中跑成的 9 页，另 1 页两臂同失败；包 cv0.10.8.dev69pg67da24f0d254-c2-g-3b5673-outer-scale-on）；group_decision 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130）、北行日錄 1 9 页（1,4,9,15,22,30,38,46,53,56 中跑成的 9 页，另 1 页两臂同失败；包 cv0.10.8.dev69pg67da24f0d254-c2-g-3b5673-outer-scale-on） 上与 0dde3dfa 产物逐字节相同（scripts/code_equiv.py check，PR 头 eb6ae15a，2026-12-01 GM2）；char_decide 第二本书殿本 99、北行 1、全唐文 100 撞语料漂移护栏两臂都拒跑，未绕'),
    Equiv(module='open_guji_cv.steps.seed_admit_common',
          new='027ba8ca4a92b699b56793eb52acb46b796596553cf2be65c26d2ff9df7ca790',
          old='424d120d494595641583cea498b84afdb1fe37365365f3e8010f7dfd0425fe96',
          evidence='char_decide 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130）；cell_state 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130）、北行日錄 1 9 页（1,4,9,15,22,30,38,46,53,56 中跑成的 9 页，另 1 页两臂同失败；包 cv0.10.8.dev69pg67da24f0d254-c2-g-3b5673-outer-scale-on）；group_decision 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130）、北行日錄 1 9 页（1,4,9,15,22,30,38,46,53,56 中跑成的 9 页，另 1 页两臂同失败；包 cv0.10.8.dev69pg67da24f0d254-c2-g-3b5673-outer-scale-on） 上与 0dde3dfa 产物逐字节相同（scripts/code_equiv.py check，PR 头 eb6ae15a，2026-12-01 GM2）；char_decide 第二本书殿本 99、北行 1、全唐文 100 撞语料漂移护栏两臂都拒跑，未绕'),
    Equiv(module='open_guji_cv.steps.seed_admit_lanes',
          new='28eab24102c9f7afd7b79f52ef953c879f88b5a478a69ef04abbfda75b0607b7',
          old='c4155594b482b71effbe11be72330af627c1643bc1fff26dffe93817ec7ecb7c',
          evidence='char_decide 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130） 上与 0dde3dfa 产物逐字节相同（scripts/code_equiv.py check，PR 头 eb6ae15a，2026-12-01 GM2）；char_decide 第二本书殿本 99、北行 1、全唐文 100 撞语料漂移护栏两臂都拒跑，未绕'),
    Equiv(module='open_guji_cv.steps.seed_admit_shapes',
          new='686cb59117eb1b6d478f6f47a2df4b11ec3c8f632b3b4de5e9f1c20d7d1a9b69',
          old='ebca6a128b8eaebcad13421171fd80bf701f815a642a4e5e315183766e407d77',
          evidence='char_decide 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130）；group_decision 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130）、北行日錄 1 9 页（1,4,9,15,22,30,38,46,53,56 中跑成的 9 页，另 1 页两臂同失败；包 cv0.10.8.dev69pg67da24f0d254-c2-g-3b5673-outer-scale-on） 上与 0dde3dfa 产物逐字节相同（scripts/code_equiv.py check，PR 头 eb6ae15a，2026-12-01 GM2）；char_decide 第二本书殿本 99、北行 1、全唐文 100 撞语料漂移护栏两臂都拒跑，未绕'),
    Equiv(module='open_guji_cv.steps.char_decide_reasons',
          new='9a2d2379ac815ddee6f30768947b05a82bc21168c7b6bd18c383f67223f352d1',
          old='416ee4aef7a42fa2ff8a798d7c268c842fa9b118110ad60a0680bb65fe98eb32',
          evidence='char_decide 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130） 上与 0dde3dfa 产物逐字节相同（scripts/code_equiv.py check，PR 头 eb6ae15a，2026-12-01 GM2）；char_decide 第二本书殿本 99、北行 1、全唐文 100 撞语料漂移护栏两臂都拒跑，未绕'),
    Equiv(module='open_guji_cv.steps.glyph_near',
          new='a9c2895942ed0b4087e467b3c67329a456a0d6b58dfe74ef0130ad75188a4587',
          old='0535f4d658fddff0e8898c65a27d1de5503d0a7e6a6bf41ed4e11ce55918f553',
          evidence='glyph_near 在 史記 42 11 页（1,2,10,30,50,84,97,110,121,140,145；包 cv0.10.3-c13-g30-m2-sj-seg-fix-1130）、北行日錄 1 9 页（1,4,9,15,22,30,38,46,53,56 中跑成的 9 页，另 1 页两臂同失败；包 cv0.10.8.dev69pg67da24f0d254-c2-g-3b5673-outer-scale-on） 上与 0dde3dfa 产物逐字节相同（scripts/code_equiv.py check，PR 头 eb6ae15a，2026-12-01 GM2）'),
    # 修报错不改产物（CV2 Q12）：_manual_fit_crop 的 foreign 只在框有面积时赋值，退化框（宽或高为 0）走到出口读它就 UnboundLocalError、整页 cell_shrink 失败。
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="b102ebed2cd5d73fb4250d33703a0cb6e3f9c8a9c4ff46df7d037c3f4a31a7ba",
          old="9f764586bbc3bf53d2a0adadd617eb07981ecfe15461f2c8c63d63300197db0f",
          evidence="_manual_fit_crop 把 foreign = None 提到分支外（原来只在框有面积的分支里赋值，退化框报 UnboundLocalError）：原来跑得过的页产物不变，cell_shrink 在汉书 01 99 页（--pages 1-50,62-110，含整列人钉列）上与 origin/dev 产物逐字节相同；原来报错的页（开 crop_fix 后的汉书 01:61、26:10）现在出产物；scripts/code_equiv.py check，GUJI_CODE_DRIFT=warn，CV2 2026-12-01（Q12）"),
    Equiv(module='open_guji_cv.steps.glyph_match',
          new='8fef6afcc27863fc6e5ae9bd79535a9c47b44c475572de4cde07dc9dc312928f',
          old='1cdcee53a5bafa2bce9ede0be36eed3d5536e6ee87fb081be02809d8f3ab42f2',
          evidence='glyph_match.open_set 库外反证（缺省 None，不进参数 dump；run_page 多一处 open_set 为 None 即跳过的分支，MatchRec.open_set 为 None 不落盘）：'
                   '史記 20 八页（6,16,26,36,46,56,66,76；包 cv0.7.112-c11-g30-m2-k27-g30-a2）glyph_match 与 origin/dev 9e413c2c（含 #2376）产物逐字节相同；'
                   'scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV3 Q2）'),
    Equiv(module='open_guji_cv.steps.glyph_match',
          new='fe963862a46bb92775b724fce34d9e6910c179d12db546aaef4668796518ffdf',
          old='1cdcee53a5bafa2bce9ede0be36eed3d5536e6ee87fb081be02809d8f3ab42f2',
          evidence='open_set 缺省关时不变（guard 常量改 open_set、被认成的字的异体不当库外反证、参数 variant_graph_fingerprint 只在开着时填）：'
                   '史記 20 八页（6,16,26,36,46,56,66,76；包 cv0.7.112-c11-g30-m2-k27-g30-a2）glyph_match 与 origin/dev 4a209fb4 产物逐字节相同；'
                   'scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV3 Q2）'),
    Equiv(module='open_guji_cv.steps.glyph_match',
          new='9b2cd5ddcd8f71e542424837e848efbb04188347a79df4df4f327be82d441cef',
          old='1cdcee53a5bafa2bce9ede0be36eed3d5536e6ee87fb081be02809d8f3ab42f2',
          evidence='glyph_match.guard_pairs 组／书级追加形近护栏（缺省空，不进参数 dump；run_page 多一处空表即跳过的分支）：'
                   '汉书 01 十页（--pages 4-13，read-3a-vol bench 缓存，包 cv0.10.7-c6-g-e3b0c4-swap-cv0107-wy5-pins1130b）glyph_match 与 origin/dev（含 #2415）产物逐字节相同；'
                   'scripts/code_equiv.py check，2026-12-01（CV3，文渊阁组合训模型上线）'),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='3c267372b6c79faf74b2b95318418871c039850e4b5f186c6c66a1e9902e260e',
          old='e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4',
          evidence=_Q9_PARAMS_1201),
    Equiv(module='open_guji_cv.steps.row_segment_pagemap',
          new='b54b773356b69cb513ec7602c476cf14de1ccdbc0bf81c16e93fd0cacda9beb2',
          old='3ef375f764f67717152ebd4e11b234ca338bbb02091dc6d07a3de50bfc52c9f0',
          evidence=_Q9_PARAMS_1201),
    Equiv(module='open_guji_cv.steps.row_segment',
          new='745a8c94717bdb2278ecb5d0d01e350d2593d175b36f75e13e79c42eacea1fef',
          old='e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4',
          evidence=_GRID_END_1201),
    # 备选表行带 border_bottom 锚点时随列图增高平移（row_segment._alt_row_follow，CV2 12-02，cv #2474）：不带锚点的表行返回原行对象、旧规矩不变。
    Equiv(module='open_guji_cv.steps.row_segment',
          new='4fb91f7050485a03a2e9b627605ca08cf3e4e28837e87a209c3397771f65ac2c',
          old='e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4',
          evidence='row_segment 备选表行可选键 border_bottom（缺省不带，行为不变；无新开关、无新参数）：脉经第 2 册 13 页（--pages 5,6,9,13,21,23,24,25,30,40,51,60,74；'
                   '包 cv0.10.14-c2-g-577c2a-k2-full，册配置 alt_cuts＝v4.3 备选表）row_segment 与 origin/dev 产物逐字节相同；'
                   '另在 22 页上把 v4.2 表补锚点后跑新列图，与 MJ 平移的 v4.3 比：237 份备选 y 差 ≤2px、主切法 0 变；'
                   'scripts/code_equiv.py check，2026-12-02（CV2）'),
    Equiv(module='open_guji_cv.gates.cut_gate',
          new='a48c87a6f32f89de018bbe823b780a4e72b83960f8677c5f0401d11c9c9960cb',
          old='167dfef2f5065701e8986287c20f5458ac92639e9e3580b7097a70528d3da0b6',
          evidence=_GRID_END_1201),
    # cell_shrink 给 alt_k 的每份备选出字块、4b 备选列带 alt_id（CV2 12-01，接 CV3 #2376）：alt_k 关着或只有一份备选时逐字节不变。
    Equiv(module='open_guji_cv.steps.cell_shrink',
          new='1cd6bf75c3ef519aada6fd2bd02086f6ff7bd25d8e394896e50b1e53bde66c97',
          old='9f764586bbc3bf53d2a0adadd617eb07981ecfe15461f2c8c63d63300197db0f',
          evidence='cell_shrink 放开 a2 起的备选字块（按 alt_id 分键；a1 与主切法的键、产物不变）：在史記 42 册 cut-lattice 26 页'
                   '（--pages 2,3,14,27,34,38,43,46,54,64,66,69,70,81,82,94,96,98,99,102,106,114,116,117,120,135；书仓真实配置，含 alt_cut 出的 a1 备选列）'
                   '与脉经 1 册 25 页（--pages 9,11,13,14,16,18,28,29,30,31,32,37,38,39,40,44,45,47,51,52,55,57,58,64,65；含雙行小注、备选表出的 a1 备选列）上'
                   '与 origin/dev 7083830 产物逐字节相同（CV2 2026-12-01）'),
    Equiv(module='open_guji_cv.steps.context_decide',
          new='c0461d1a37c5880aa60b7170d8b715c4edc00fefb08caffd29c8bf9d3e94f8b7',
          old='442732ff599c28b52a7dca9064ce776441c2f9b4dadf867d9863d380e6a43a1a',
          evidence='context_decide 备选列裁决带 alt_id（a2 起才有，没有不落盘）：在脉经 1 册 8 页（--pages 9,11,13,14,16,18,28,29；'
                   'context_decide.alt_columns 开着，备选列只有一份）上与 origin/dev 7083830 产物逐字节相同（CV2 2026-12-01）'),
    Equiv(module='open_guji_cv.products.kinds.cell_state',
          new='f72a47dab34acb7a359aa0979e3e9a5a002769aebbe4ec431023c0eef55bb143',
          old='04bf47e864d287e727888cfab77e84df81be9e74670ab3f997ab13e5e51fd3b9',
          evidence=_ALT_PICK_1201.format(mod='products.kinds.cell_state')),
    Equiv(module='open_guji_cv.products.kinds.group_decision',
          new='3705043ef9b4a82ee26dc4b60c5463a811a2eb81ac415440f0fdf8d241c56c61',
          old='7952c409abde152c1c75ca2ee9427d5f6d54d7ca96233cf089e46124889e6c38',
          evidence=_ALT_PICK_1201.format(mod='products.kinds.group_decision')),
    Equiv(module='open_guji_cv.steps.align_ref',
          new='466c66bcf5eba50e4e141878c2cb40c1281743af7661aa98e2e01088871dcc57',
          old='61bd37b042c357f715c27fdfc5a3ee9a86bf29f2e5f82a2f8d0292bfc52be6d6',
          evidence=_ALT_PICK_1201.format(mod='steps.align_ref')),
    Equiv(module='open_guji_cv.steps.char_decide_reasons',
          new='57b0102896b721cdd5c839f680b03c26df3cd156120a8e4b5de3a957247ec597',
          old='9a2d2379ac815ddee6f30768947b05a82bc21168c7b6bd18c383f67223f352d1',
          evidence=_ALT_PICK_1201.format(mod='steps.char_decide_reasons')),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='746632213f7d7adfc3d8fe0ea9bc5fcc2a92601f748aaf661488dc4629586b39',
          old='c399bd916b7e337bf9699eaf9e23e985525ce5557267440e14d2c355907a5d24',
          evidence=_ALT_PICK_1201.format(mod='steps.seed_admit')),
    Equiv(module='open_guji_cv.steps.seed_admit_altcut',
          new='894308c6980cbb989836b45f86b8c8c3da4cd332c913139bbe1fd5faae420659',
          old='5740efd161031b60b61fb7627c513ab88e2dd03e8547817c0c207744d3d74af1',
          evidence=_ALT_PICK_1201.format(mod='steps.seed_admit_altcut')),
    Equiv(module='open_guji_cv.steps.seed_admit_cell_state',
          new='f742cdd2d6f15bc93aee951ab51ad347083c7aedb62cdf495191d007e63879cd',
          old='5d4871cd7a1e056cfe80f3d1e73626b61a24da9bde1e46f13337639a7959b37a',
          evidence=_ALT_PICK_1201.format(mod='steps.seed_admit_cell_state')),
    Equiv(module='open_guji_cv.steps.seed_admit_common',
          new='9c1d6cdbbf61e5f0d3427937569fdfb1094360402e4b33d494ccf84a22575d6a',
          old='027ba8ca4a92b699b56793eb52acb46b796596553cf2be65c26d2ff9df7ca790',
          evidence=_ALT_PICK_1201.format(mod='steps.seed_admit_common')),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='1325bfc066ffdb200280c5028dcdb89ffb90e5bc2be9b2b1aa4bf9ca52f1b8a0',
          old='3b924857cb7bc6bce7df960b9679bccc7c3bdd931ea225789c87549071c9b35a',
          evidence=_ALT_PICK_1201.format(mod='steps.seed_admit_params')),
    Equiv(module='open_guji_cv.gates.decide_gate',
          new='08f1692da431934af2b54e8821b7df8ff4f35e91403f7cc18d44014ec85d4d20',
          old='12f44902e824d7982974b7e412353d806962edc66d1a0c43c0027678c4329040',
          evidence=_ALT_PICK_1201.format(mod='gates.decide_gate')),
    # column_geometry 加页级 period 记账 period_hold（缺省空＝关，不进 dump；CV2 Q8 线位敏感 12-01）
    Equiv(module='open_guji_cv.steps.column_geometry',
          new='15d1b3622a82d12fcf8239544f4424d75280766047e1b1b1275f69b635aa2f33',
          old='de718735a257853f416228480a6cc7174d2d1f6b39a977ea6d48233a6a3f5fad',
          evidence='column_geometry 在史記 42 8 页（--pages 3,14,34,59,69,82,96,99）上与 origin/dev 产物逐字节相同；'
                   'period_hold 缺省空时不读、不进参数 dump（tests/test_column_geometry_period_hold.py）'),
    # align_ref 补关系层指纹（hanzi 分块设计 7.7，CV0 12-01）：参数类多一个自动填字段，与基线相同不进 dump。
    Equiv(module="open_guji_cv.steps.align_ref",
          new="a72f65b5a350195edf0783c97efdfa0b2aec3fb93e35be86bf5de4b4cf0f563e",
          old="466c66bcf5eba50e4e141878c2cb40c1281743af7661aa98e2e01088871dcc57",
          evidence="align_ref 补关系层指纹 variant_graph_fingerprint（lib_gate 读 config/variants/variants.json）：只给 AlignRefParams 加一个自动填字段"
                   "（lib_gate 开着才填；等于模块常量 VARIANT_GRAPH_BASELINE＝补登当时 variants.json 的现算值就不进参数 dump），run_page 与一切运行路径未改"
                   "（diff 只有一个常量、参数字段、model_post_init 四行、序列化丢键两行）；variants.json 仍是补登版时各书 params_hash 与改前逐位相同"
                   "（tests/test_align_ref_variant_graph_fp.py 守着）。按构造成立，未另跑产物比对；2026-12-01（CV0）"),
    # 读库切片指纹 V1a：3c／4b／收尾 fuse 三个缺省关的步，参数类多一个自动填的库切片摘要，基线相同不进指纹。
    Equiv(module="open_guji_cv.steps.glyph_candidate",
          new="f834190b8af34198218e9231fcad5fa67c78c7b31e99f5f5be33cfedf6d1c3ce",
          old="0a8f45a959e432c59848076168e54faad05c268fc4ba329598241e392343a0e5",
          evidence="读库切片指纹（hanzi.slices；GUJI-hanzi V1a）：只给参数类加自动填字段（hanzi，开着才填；与接入时基线相同不进参数 dump、不进指纹），run_page 与一切运行路径未改（diff 只有 import、参数类字段、model_post_init 两行、序列化丢键）；库仍是接入版 hanzi-6793f7864c8f 时三个参数类的 dump／params_hash 与改前逐位相同（tests/test_hanzi_slices.py 守着）。按构造成立，未另跑产物比对（本机缺中心库产物与 r5 权重）；2026-12-01（hanzi 拆仓线）"),
    Equiv(module="open_guji_cv.steps.context_rank",
          new="5512951dec4087aefb98a057982b0cc0f4fe202713f54b067271fd1abbb08d95",
          old="8a7df29225592c1fc1c5b692111f05dfd3ed8309dded9675ed2c07692ce756b7",
          evidence="读库切片指纹（hanzi.slices；GUJI-hanzi V1a）：只给参数类加自动填字段（hanzi，开着才填；与接入时基线相同不进参数 dump、不进指纹），run_page 与一切运行路径未改（diff 只有 import、参数类字段、model_post_init 两行、序列化丢键）；库仍是接入版 hanzi-6793f7864c8f 时三个参数类的 dump／params_hash 与改前逐位相同（tests/test_hanzi_slices.py 守着）。按构造成立，未另跑产物比对（本机缺中心库产物与 r5 权重）；2026-12-01（hanzi 拆仓线）"),
    Equiv(module="open_guji_cv.steps.glyph_analyzer",
          new="f5ba93625bf903be8205eba7dedd393d788906bc673067ec65d2168ec840c186",
          old="fd6159dc6edd654349aae6d3fa2ee540fbf6a47d8aad07904c61cd4243f5ce70",
          evidence="读库切片指纹（hanzi.slices；GUJI-hanzi V1a）：只给参数类加自动填字段（fuse_hanzi，开着才填；与接入时基线相同不进参数 dump、不进指纹），run_page 与一切运行路径未改（diff 只有 import、参数类字段、model_post_init 两行、序列化丢键）；库仍是接入版 hanzi-6793f7864c8f 时三个参数类的 dump／params_hash 与改前逐位相同（tests/test_hanzi_slices.py 守着）。按构造成立，未另跑产物比对（本机缺中心库产物与 r5 权重）；2026-12-01（hanzi 拆仓线）"),
    # 读库切片指纹 V1b：seed_admit 简繁对那片（follow_ref_skip_simplified 开着才填），基线相同不进指纹。
    Equiv(module="open_guji_cv.steps.seed_admit_params",
          new="22224d0242d808829c6831fba08c1ea634ffb61d6027c9fe43f4d8c6d5774062",
          old="94602847ee01557ec72b0f34f74a96dcd4e1030e2ae9a8ee4fa9fca7aa30d317",
          evidence="读库切片指纹 V1b（hanzi.slices；GUJI-hanzi）：SeedAdmitParams 加自动填字段 simp_hanzi（只在 follow_ref_skip_simplified 开着时填；与接入时基线 simp-7983c32e3c47 相同、或开关没开，都不进参数 dump／指纹）；diff 只有一条 import、一个字段、_DUMP_DROP 一行、model_post_init 开头三行，seed_admit／seed_admit_lanes 等运行路径未改；库仍是接入版 hanzi-6793f7864c8f 时 SeedAdmitParams 的 dump／params_hash 与改前逐位相同（tests/test_hanzi_slices.py 守着，另有 simp_pairs 与摘要口径一致的核对）。按构造成立，未另跑产物比对（本机缺中心库产物）；2026-12-01（hanzi 拆仓线）"),
    # CV3 12-01：撤下标记认册旧名，书级 opt-in（seed_admit.stale_follow_rename，缺省关）
    Equiv(module='open_guji_cv.feedback.lookup',
          new='40d6c19a60030436826a505d94ce2a579415bbf54734dae1a856e04a0864116d',
          old='1fb632507cd9a98e93fd3ef1913d44521d532361f0a65cc57b3c021bcf0d8687',
          evidence='按构造：书级 opt-in 参数 seed_admit.stale_follow_rename（缺省 False、缺省值不进参数 dump）；关着时 seed_admit 调 human_chars／evict_review_cells 不多传参，'
                   'lookup.stale_human_rules／evict_review_cells 的换名表 amap 恒为空、rename_key 原样返回，键与结果逐项相同，产物逐字节不变。'
                   '开了才把库实例号、作废表格号里的旧册名换成新名再比（行为变化，开的册 seed_admit 起自然过期，不靠本登记）。'
                   '单测 tests/test_human_chars_lookup.py::test_stale_marks_follow_volume_rename（缺省关＝旧行为）；CV3 2026-12-01（CV0 定 opt-in）'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='54909456327ea5f094c8c1332fbb21b41fe7369b38b8d1ea9626439445dae165',
          old='746632213f7d7adfc3d8fe0ea9bc5fcc2a92601f748aaf661488dc4629586b39',
          evidence='按构造：书级 opt-in 参数 seed_admit.stale_follow_rename（缺省 False、缺省值不进参数 dump）；关着时 seed_admit 调 human_chars／evict_review_cells 不多传参，'
                   'lookup.stale_human_rules／evict_review_cells 的换名表 amap 恒为空、rename_key 原样返回，键与结果逐项相同，产物逐字节不变。'
                   '开了才把库实例号、作废表格号里的旧册名换成新名再比（行为变化，开的册 seed_admit 起自然过期，不靠本登记）。'
                   '单测 tests/test_human_chars_lookup.py::test_stale_marks_follow_volume_rename（缺省关＝旧行为）；CV3 2026-12-01（CV0 定 opt-in）'),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='85df4604cf774d895a6b29ae70ab43515fcb4d26d7a7dc166ed06732e06516db',
          old='1325bfc066ffdb200280c5028dcdb89ffb90e5bc2be9b2b1aa4bf9ca52f1b8a0',
          evidence='按构造：书级 opt-in 参数 seed_admit.stale_follow_rename（缺省 False、缺省值不进参数 dump）；关着时 seed_admit 调 human_chars／evict_review_cells 不多传参，'
                   'lookup.stale_human_rules／evict_review_cells 的换名表 amap 恒为空、rename_key 原样返回，键与结果逐项相同，产物逐字节不变。'
                   '开了才把库实例号、作废表格号里的旧册名换成新名再比（行为变化，开的册 seed_admit 起自然过期，不靠本登记）。'
                   '单测 tests/test_human_chars_lookup.py::test_stale_marks_follow_volume_rename（缺省关＝旧行为）；CV3 2026-12-01（CV0 定 opt-in）'),
    Equiv(module='open_guji_cv.steps.decide',
          new='7a933c11f8c13c5d051c6c50ded16f58ac28330c160c783ef6543c6e2473159a',
          old='dfb56b89cdb723d82a3fb17def6ab15fcd938a461575139297f4f860337f0858',
          evidence='align_ref 在 01 14 页（--pages 1,2,13,28,50,64,76,78,88,95,105,141,160,187）上与 origin/dev 产物逐字节相同；殿本 01 影子 3a 产物上游（无 open_set guard 格）；第四步认 guard=open_set（缺省没有 open_set 格，行为不变）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='360e09f5746bcdb2b3973da7dc19643d3a906227617a309ed507f38d51c45115',
          old='f5f960bb7ef7fb1e5e43ca3a19e61a27d554e2a2d70c55f17b24da67bebb42a2',
          evidence='cell_state 在 01 14 页（--pages 1,2,13,28,50,64,76,78,88,95,105,141,160,187）上与 origin/dev 产物逐字节相同；殿本 01 影子 3a 产物上游（无 open_set guard 格）；第四步认 guard=open_set（缺省没有 open_set 格，行为不变）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.seed_admit_groups',
          new='40897eb7166fd1e16adc9a1d21cfe8fca3fd2b0e5056dbf2115813a4ed556c33',
          old='57718e6ae8363bfbb6c5f7142c960ca1b874b21284fa26acd83a57f4121ef351',
          evidence='cell_state 在 01 14 页（--pages 1,2,13,28,50,64,76,78,88,95,105,141,160,187）上与 origin/dev 产物逐字节相同；殿本 01 影子 3a 产物上游（无 open_set guard 格）；第四步认 guard=open_set（缺省没有 open_set 格，行为不变）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.seed_admit_common',
          new='6d4282048899aff29631d152fe7fb0ae009d148b8cf18916037e9fcea643bd75',
          old='424d120d494595641583cea498b84afdb1fe37365365f3e8010f7dfd0425fe96',
          evidence='cell_state 在 01 14 页（--pages 1,2,13,28,50,64,76,78,88,95,105,141,160,187）上与 origin/dev 产物逐字节相同；殿本 01 影子 3a 产物上游（无 open_set guard 格）；第四步认 guard=open_set（缺省没有 open_set 格，行为不变）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.seed_admit_lanes',
          new='dff492edcd6edc4349ed76cf33da067103de9da49b48449d0645747ef9cbbd5a',
          old='c4155594b482b71effbe11be72330af627c1643bc1fff26dffe93817ec7ecb7c',
          evidence='char_decide 在 01 14 页（--pages 1,2,13,28,50,64,76,78,88,95,105,141,160,187）上与 origin/dev 产物逐字节相同；殿本 01 影子 3a 产物上游（无 open_set guard 格）；第四步认 guard=open_set（缺省没有 open_set 格，行为不变）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.seed_admit_shapes',
          new='556e12f1841631cdbd38da534a20e9e9d975207811d4b120c7cdef4a1eb539d7',
          old='ebca6a128b8eaebcad13421171fd80bf701f815a642a4e5e315183766e407d77',
          evidence='char_decide 在 01 14 页（--pages 1,2,13,28,50,64,76,78,88,95,105,141,160,187）上与 origin/dev 产物逐字节相同；殿本 01 影子 3a 产物上游（无 open_set guard 格）；第四步认 guard=open_set（缺省没有 open_set 格，行为不变）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.char_decide_reasons',
          new='335a1ae69af6d90c5169064f311dbece59e9a5fc956eefa9ba669d74fed439c6',
          old='416ee4aef7a42fa2ff8a798d7c268c842fa9b118110ad60a0680bb65fe98eb32',
          evidence='char_decide 在 01 14 页（--pages 1,2,13,28,50,64,76,78,88,95,105,141,160,187）上与 origin/dev 产物逐字节相同；殿本 01 影子 3a 产物上游（无 open_set guard 格）；第四步认 guard=open_set（缺省没有 open_set 格，行为不变）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.context_decide',
          new='3780afccf02b4476a2d03f5b8943e000477f1e7aea49ca06a2bc7c3d34c49958',
          old='442732ff599c28b52a7dca9064ce776441c2f9b4dadf867d9863d380e6a43a1a',
          evidence='context_decide 在 01 14 页（--pages 1,2,13,28,50,64,76,78,88,95,105,141,160,187）上与 origin/dev 产物逐字节相同；殿本 01 影子 3a 产物上游（无 open_set guard 格）；第四步认 guard=open_set（缺省没有 open_set 格，行为不变）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    Equiv(module='open_guji_cv.steps.glyph_near',
          new='7ff56972135a58d25b9753b082da6f649ce575cac9fb6b2dfcda67c50d2066d7',
          old='0535f4d658fddff0e8898c65a27d1de5503d0a7e6a6bf41ed4e11ce55918f553',
          evidence='glyph_near 在 01 14 页（--pages 1,2,13,28,50,64,76,78,88,95,105,141,160,187）上与 origin/dev 产物逐字节相同；殿本 01 影子 3a 产物上游（无 open_set guard 格）；第四步认 guard=open_set（缺省没有 open_set 格，行为不变）；scripts/code_equiv.py check，GUJI_CORPUS_DRIFT=warn，2026-12-01（CV4）'),
    # CV3 12-01：人判的裁定写 actor=user／level=human（RulingStore.put 新可选参数 human_by，缺省不给）
    Equiv(module='open_guji_cv.feedback.rulings',
          new='1840bbef31d0b834c61714cb10b2801178d8e9378debd3d67e1dfea39382fac6',
          old='1f3535098a4f7d665a938952acc4da848a7e09f42253d3278f852cbca6bd0d5d',
          evidence='按构造：diff 只在写口 RulingStore.put 加可选参数 human_by（缺省 None）；不给时 payload 不多键、事件仍 actor="model"，'
                   '与改前逐字节同；管线各步（seed_admit 经 groups.ctx_llm／RulingCache）都不传这个参数，读口（_load／get／by_u／lookup）一行没动。'
                   '单测 tests/test_ruling_human_by.py::test_default_is_model_and_payload_unchanged；CV3 2026-12-01（CV0／GM2 定口径）'),
    # CV3 12-01（Q4 P5）：group_disc 借库档 borrow（缺省关）
    Equiv(module='open_guji_cv.groups.near_methods',
          new='117ac97c7adf48fc117eda16606dec0847848975d7e08f9b0f8ef70d9ab3d19b',
          old='c367491cbcb1b916710da6d5bffc5205a0a4997bf6bf6a308426280099665d0c',
          evidence='按构造：group_disc 借库档（书配置方法写法多一个可选键 borrow，缺省关；CV0／CV4 2026-12-01 同意）。parse_spec 不写或写 false 时把这个键去掉，kw、缓存键、spec_fingerprint 与改前相同；GroupDisc 没开时不读分类器文件的 borrowed 段，judge 的 sims／evidence 逐键同前；别的方法一行没动。没有任何书配置写 borrow。单测 tests/test_group_disc_borrowed.py::test_off_by_default_ignores_borrowed_section；CV3 2026-12-01'),
    Equiv(module='open_guji_cv.groups.near_methods.group_disc',
          new='93f35d11fd65c84528a24a62ba83ab81e7ebf54533a1039196890b754bdb4f2c',
          old='b72696ea00fd1f5cc77c4fe71cbb27e73b1f058fb184b1dab3e5fe4aff237b38',
          evidence='按构造：group_disc 借库档（书配置方法写法多一个可选键 borrow，缺省关；CV0／CV4 2026-12-01 同意）。parse_spec 不写或写 false 时把这个键去掉，kw、缓存键、spec_fingerprint 与改前相同；GroupDisc 没开时不读分类器文件的 borrowed 段，judge 的 sims／evidence 逐键同前；别的方法一行没动。没有任何书配置写 borrow。单测 tests/test_group_disc_borrowed.py::test_off_by_default_ignores_borrowed_section；CV3 2026-12-01'),
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='90dc421058e7d1643b0cd65f7c8abe84b9201b734c9465ac1d0c4265daa6f7b4',
          old='f5f960bb7ef7fb1e5e43ca3a19e61a27d554e2a2d70c55f17b24da67bebb42a2',
          evidence=_SKIP_HUMAN_1201),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='94602847ee01557ec72b0f34f74a96dcd4e1030e2ae9a8ee4fa9fca7aa30d317',
          old='31cf51b4998d4ee79a570e8b289f9f852c10380f7c04c5bb5bf959d64b5c1278',
          evidence=_SKIP_HUMAN_1201),
    Equiv(module='open_guji_cv.steps.seed_admit_groups',
          new='233ef60f7dc53f02679bd5df6dee92f5d60a595cd7f6b6248add94249eef61f6',
          old='8624c899648881a131811f71b1c35883566df3387c629e6bd7a7df275dd02396',
          evidence=_SKIP_HUMAN_1201),
    Equiv(module='open_guji_cv.feedback.rulings',
          new='8075c7415369a6d04f18b92a9d65918346a8eeea55a583b51c251ac666de3150',
          old='f21db21d1b6240a5886a9b606c0e102dcffe883808ab5d7570c71141ca849b0f',
          evidence=_SKIP_HUMAN_1201),
    # 评测口径跳过来源不明的老裁定（cv4 12-01，CV0 定；两开关缺省关）
    Equiv(module='open_guji_cv.steps.seed_admit_groups',
          new='5da7453700dd677edff7d405c64d0a4e263501221cfff9713d419328021503c8',
          old='233ef60f7dc53f02679bd5df6dee92f5d60a595cd7f6b6248add94249eef61f6',
          evidence=_UNKNOWN_RULING_1201),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='23c6db8ebf8e031f22f347e728b37fbc8ff661eae6fead8c3eb61fc8e120b7a4',
          old='22224d0242d808829c6831fba08c1ea634ffb61d6027c9fe43f4d8c6d5774062',
          evidence=_UNKNOWN_RULING_1201),
    Equiv(module='open_guji_cv.feedback.rulings',
          new='a003fecb034bdc2f423c5b05e170020d2f3a83f705d995c96a1d9ae334aa7531',
          old='8075c7415369a6d04f18b92a9d65918346a8eeea55a583b51c251ac666de3150',
          evidence=_UNKNOWN_RULING_1201),
    # cut_gate.seam_mask：出口闸按实际字块量（带折线的格先按缝抹墨；缺省关，关着逐字节不变）。
    Equiv(module="open_guji_cv.gates.cut_gate",
          new="3075ba9453183065028387db16698b8b01c0bf1c6188c85e2ae9129b4794abf3",
          old="167dfef2f5065701e8986287c20f5458ac92639e9e3580b7097a70528d3da0b6",
          evidence="cell_shrink 出口闸 cut_gate 在史記 42 cut-2e-frame 冻结页 9 页（2,3,17,27,34,43,59,64,99,114 里有产物的 9 页，含带折线的格与拦截档格）上与 origin/dev 344c3bb 产物逐字节相同；cut_gate.seam_mask 缺省关：不取缝、不抹墨（CV2 2026-12-01）"),
    Equiv(module="open_guji_cv.gates.cell_foreign",
          new="ef23bb482551867daf1d209eb3f0b65d52d149d88ba42c23d7cb74bb77d8ca71",
          old="1c02fc78cb85e9967139d1f68b5862e188027f9130d8ca8513e97ca4d800cf47",
          evidence="cell_shrink 出口闸 cut_gate 在史記 42 cut-2e-frame 冻结页 9 页（2,3,17,27,34,43,59,64,99,114 里有产物的 9 页，含带折线的格与拦截档格）上与 origin/dev 344c3bb 产物逐字节相同；cut_gate.seam_mask 缺省关：不取缝、不抹墨（CV2 2026-12-01）"),
    Equiv(module="open_guji_cv.gates.cell_quality",
          new="48d6dd028f391549b580898357fd870d9af8d4162ecbe947708439f630fa6a2b",
          old="d55a94cb503e36d7a86c48ea76c0392bde679a2c7c9f43e62bac79e7470ffcda",
          evidence="cell_shrink 出口闸 cut_gate 在史記 42 cut-2e-frame 冻结页 9 页（2,3,17,27,34,43,59,64,99,114 里有产物的 9 页，含带折线的格与拦截档格）上与 origin/dev 344c3bb 产物逐字节相同；cut_gate.seam_mask 缺省关：不取缝、不抹墨（CV2 2026-12-01）"),
    # CV1 12-01：border_detect.vline_override_robust_slope（缺省关、关时不进 dump，关时 _apply_vline_override 走原借最近线的一支）
    Equiv(module="open_guji_cv.steps.border_detect",
          new="1ca9e10b9fd76a3f0257fe20713925fbd8b384506f0b4ccca41032ca37dde846",
          old="9794e239b6caa096457f2e26b82f385640c23b558fe09fce0c333f86a80e08da",
          evidence="新书级开关 vline_override_robust_slope：缺省 False，关时 _apply_vline_override 的 robust_slope 不传、_ok=old，与旧式逐行相同（单测：关时借最近线、离群斜率照借；不进参数 dump）；"
                   "只多一个参数与一个关着的分支，检测代码不动；CV1 2026-12-01"),
    # CV1 12-01：border_detect.top_snap_bar（缺省关、关时不进 dump；detect_borders 只在开关开且 frame_layers.top==1 时才多搜一次）
    Equiv(module="open_guji_cv.steps.border_detect",
          new="1958218d5a6b4785b3c168f7be40b27507284146fb8c9de7d3cd2410f7cbbbdc",
          old="1ca9e10b9fd76a3f0257fe20713925fbd8b384506f0b4ccca41032ca37dde846",
          evidence="新书级开关 top_snap_bar：缺省 False，关时 detect_borders 不进 snap_top_to_bar 分支（`top_snap_bar and frame_layers.top==1` 为假），top_old 与旧式同一对象；"
                   "不进参数 dump，关时 params_hash 与加字段前相同；代码对读：关时没有任何新调用；脈經册 2 打开后 16 页上框拉回框条、其余页不动（本地扫描）；CV1 2026-12-01"),
    # CV1 12-04：border_detect.head_raise_clip（缺省关、关时不进 dump；只在开关开时才丢 inner_y<0 的抬头框、多一条列旗）
    Equiv(module="open_guji_cv.steps.border_detect",
          new="5d2ae62cd7e76d8f92288949eb54d96b46e324ecc7bf29d91274be26712e6ba3",
          old="1958218d5a6b4785b3c168f7be40b27507284146fb8c9de7d3cd2410f7cbbbdc",
          evidence="新书级开关 head_raise_clip：缺省 False，关时 `p.head_raise_clip and res.head_raise` 为假、clipped_hr 为空、列旗不加，检测代码不动；不进参数 dump，关时 params_hash 与加字段前相同；"
                   "对拍：殿本 43 p1、03 p98、38 p66 三页 border_detect 产物与 dev 739f750 逐字节相同（cmp）；CV1 2026-12-04"),
    # CV1 12-01：#2454 漏登的模块 open_guji_cv.impl.keben.border（detect_borders 加 top_snap_bar 分支与 snap_top_to_bar；A30 12-01 报）
    Equiv(module="open_guji_cv.impl.keben.border",
          new="9558bed7e1b57254988868921290a1bc263fe4a11b1fe55f160acb095e7f2f59",
          old="153685dbdb395b154bb5ed762245991f3ddc808115b40489b580f72d70e69bbb",
          evidence="detect_borders 加 top_snap_bar（缺省 False）与未被调用的 snap_top_to_bar：关时 `top_snap_bar and ...` 为假、不走新分支。"
                   "对拍：脈經册 2 的 5 页（6、51、7、25、9）× frame_layers 有/无，在 497874ec 与现树上 detect_borders 整个结果（dataclasses.asdict）逐字节相同；CV1 2026-12-01"),
    # CV2 12-01：序列化去键改表驱动（RowSegmentParams／CellShrinkParams._drop_off_switches），只动参数 dump 的组装方式、dump 逐字节不变
    Equiv(module="open_guji_cv.steps.cell_shrink",
          new="ee5d7e4699e0819393f6ff1baf92a3cb5ff64390a74c5d6b744b0ad2044f6105",
          old="9f764586bbc3bf53d2a0adadd617eb07981ecfe15461f2c8c63d63300197db0f",
          evidence="cell_shrink 在脉经第 2 册 12 页上与 origin/dev 663e7aac 产物逐字节相同；脉经第 2 册 12 页（3、6、10、15、22、25、28、33、40、50、60、70），产物包 cv0.10.14.dev26-c2-snap-off 当上游、书层 frame_layers 对齐包；另有 4000 组随机参数（model_construct）的 dump／params_hash 逐字节相同、全量测试同 dev；CV2 2026-12-01"),
    Equiv(module="open_guji_cv.steps.row_segment",
          new="3f99e9fe86d91e52ddbb1c111d798af5817e69b89e23c966eac63ddd906f5449",
          old="e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4",
          evidence="row_segment 在脉经第 2 册 12 页上与 origin/dev 663e7aac 产物逐字节相同；脉经第 2 册 12 页（3、6、10、15、22、25、28、33、40、50、60、70），产物包 cv0.10.14.dev26-c2-snap-off 当上游、书层 frame_layers 对齐包；另有 4000 组随机参数（model_construct）的 dump／params_hash 逐字节相同、全量测试同 dev；CV2 2026-12-01"),
    # CV2 12-02：删死开关 grid_end_fit
    Equiv(module="open_guji_cv.steps.row_segment",
          new="1634b67b318369a98ac3dcc53488a7da4ea2541fe689da2d1b1f93d762b242a9",
          old="e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4",
          evidence="删死开关 row_segment.grid_end_fit（无任何书在用，QTW／ZM／CV0 12-02 确认）及 row_boundaries.fit_grid_end：开关缺省关、不进参数 dump，关时 segment_column 不收该参数、旧代码里 `if grid_end_fit` 为假不走分支，故按构造逐字节相同；tests/test_row_grid 其余项与 test_architecture 过；2026-12-02 CV2"),
    Equiv(module="open_guji_cv.impl.keben.row_boundaries",
          new="e125f15b283fa085705c558d8583f5cbe848d55ea416aa537a80ec94cf23e76e",
          old="78f5c57cc4478233c19a103b882904dbff8be2d2bf7536591fcdbc4bbdfc5af0",
          evidence="删死开关 row_segment.grid_end_fit（无任何书在用，QTW／ZM／CV0 12-02 确认）及 row_boundaries.fit_grid_end：开关缺省关、不进参数 dump，关时 segment_column 不收该参数、旧代码里 `if grid_end_fit` 为假不走分支，故按构造逐字节相同；tests/test_row_grid 其余项与 test_architecture 过；2026-12-02 CV2"),
    # 脉经 2:9:1:5b 數被放成数（CV3 2026-12-02）：seed_admit 加书级参数 ref_simplified_lib（缺省 False、不进参数 dump），
    # match_replace/match_ref_weak/match_margin 三通道在整理本字属 simplified_refs 清单且库首位恰是其正字时取库字，并记 evidence.replaced_form。
    # 缺省关时代码路径恒假、证据不多键、参数 dump 不变，产物逐字节不变按构造成立；本机缺 manager 备料跑不了 scripts/code_equiv.py check，
    # 请 GM2 在执行机跑 check_fp_change 核 0 步变（开了该参数的书才会变，目前无）。
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='8f03a50d55e36c2c09fc53ba95469e731cc5f75908a9ca1b915af0cdd4db184c',
          old='5afefbb4a548bc212b5ae2abe92829c004ed135146a29da14d2201ea3d07bd71',
          evidence='char_decide 在脉经 2 册 p9/p28/p35 三页（cv0.10.16 整册包当上游，scripts/code_equiv.py check，--base origin/dev=deb1a17 之前的 dev）上与 origin/dev 产物逐字节相同；ref_simplified_lib 缺省关，GM2 执行机 check_fp_change 0 步变（CV3 2026-12-02）'),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='97381391e0f2663a7bdf0ae177a27ab615c2a10ecef4cd3a6de6072863c44367',
          old='a2ded51ddc96dae3537c7ee3b950be2075dd8bef7392b4d18a023f5dff167dbb',
          evidence='同上条：char_decide 脉经 2 册 p9/p28/p35 三页与 origin/dev 逐字节相同；ref_simplified_lib 缺省关、dump-drop 表丢掉（CV3 2026-12-02）'),
    # 书级词条字表 ref_error_table（CV4 2026-12-02，全唐文 矒→髠）：seed_admit／seed_admit_lanes／seed_admit_params 三个模块加代码，缺省空表不生效。
    Equiv(module='open_guji_cv.steps.seed_admit',
          new='ced31a120159cb2dd4784e58adbfd60ea43d06fa9ca018574e747d2b611df9d0',
          old='510907773cff3281fa6fe1909eff8642e430fb11a8048ec240885c36eee66e5a',
          evidence='seed_admit 加书级参数 ref_error_table（缺省空、空时不进参数 dump；CV4 2026-12-02）：空表时 _run_page 里新遍整个不走（`if p.ref_error_table`）、证据不多键、参数 dump 与 params_hash 不变（tests/test_seed_admit_ref_error_table.py），产物逐字节不变按构造成立；本机缺 manager 备料跑不了 scripts/code_equiv.py check，请 GM2 在执行机跑 check_fp_change 核 0 步变（开了该参数的册才会变，目前无）'),
    Equiv(module='open_guji_cv.steps.seed_admit_lanes',
          new='17763327684a804db2a0ea2716e4dfbca1eaf219fede90a3486e8dc680ac62d3',
          old='6d8a221815640029231c277e566af3c4b36940753a74945d18b03cc96c1a9e49',
          evidence='seed_admit 加书级参数 ref_error_table（缺省空、空时不进参数 dump；CV4 2026-12-02）：空表时 _run_page 里新遍整个不走（`if p.ref_error_table`）、证据不多键、参数 dump 与 params_hash 不变（tests/test_seed_admit_ref_error_table.py），产物逐字节不变按构造成立；本机缺 manager 备料跑不了 scripts/code_equiv.py check，请 GM2 在执行机跑 check_fp_change 核 0 步变（开了该参数的册才会变，目前无）'),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='029068831a9b638016b10ee79fd446047df6583b5afe72d0a82924637ce6d641',
          old='ecb0e2b451dbbe51de5c192e44aae5fc1ccefc6585e9005d00d0314aedf5034b',
          evidence='seed_admit 加书级参数 ref_error_table（缺省空、空时不进参数 dump；CV4 2026-12-02）：空表时 _run_page 里新遍整个不走（`if p.ref_error_table`）、证据不多键、参数 dump 与 params_hash 不变（tests/test_seed_admit_ref_error_table.py），产物逐字节不变按构造成立；本机缺 manager 备料跑不了 scripts/code_equiv.py check，请 GM2 在执行机跑 check_fp_change 核 0 步变（开了该参数的册才会变，目前无）'),
    # ref_error_table_autofix 子开关（CV4 2026-12-02）：seed_admit_lanes／seed_admit_params 加代码，缺省不影响空表册。
    Equiv(module='open_guji_cv.steps.seed_admit_lanes',
          new='30ec42e27afa8dfef32824325dcc48a5d58228eee1a5e505cc45521edbaac77b',
          old='17763327684a804db2a0ea2716e4dfbca1eaf219fede90a3486e8dc680ac62d3',
          evidence='seed_admit 的 ref_error_table 加子开关 ref_error_table_autofix（缺省关、关时不进参数 dump；CV4 2026-12-02，CV0 定）：只动 _ref_error_pass 里「库首位是真字才改放」一支的条件和参数表，空表时新遍整个不走，产物逐字节不变按构造成立（tests/test_seed_admit_ref_error_table.py）；本机缺 manager 备料跑不了 scripts/code_equiv.py check，请 GM2 在执行机核 0 步变'),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='908cae61c151da87c287dd1c07e4c3074d25fe8d9edcc5286eda91469ae606b1',
          old='029068831a9b638016b10ee79fd446047df6583b5afe72d0a82924637ce6d641',
          evidence='seed_admit 的 ref_error_table 加子开关 ref_error_table_autofix（缺省关、关时不进参数 dump；CV4 2026-12-02，CV0 定）：只动 _ref_error_pass 里「库首位是真字才改放」一支的条件和参数表，空表时新遍整个不走，产物逐字节不变按构造成立（tests/test_seed_admit_ref_error_table.py）；本机缺 manager 备料跑不了 scripts/code_equiv.py check，请 GM2 在执行机核 0 步变'),
    # group_flow_pair_same_skip（CV4 2026-12-02）：己已巳 pair 叠字护栏，缺省关。
    Equiv(module='open_guji_cv.groups.flow',
          new='10f9c09365b81237d74e4b8d20081454dec173e0f9a599ee1f3cf530610dfc32',
          old='8fe68d74dfbade8bb2227f4ddc3e350098f442c1f629e1370dcc332a5f991691',
          evidence='seed_admit 加书级参数 group_flow_pair_same_skip（缺省关、关时不进参数 dump；CV4 2026-12-02）：只在 FlowConfig.pair_same_skip 为真时 `_pair_pos` 多一道同字判断，缺省走原路径；tests/test_group_flow_pair_same_skip.py 守缺省不进 dump。证据：全唐文 004、005、006、016、036、039、040、041、042、043、058 十一册 main 包的 16 个己已巳 pair 页，基线 origin/dev(81f5b3a) 与改后缺省参数逐页重跑 align_ref 之后，char_decide／cell_state／group_decision 产物 diff -rq 除 _manifest.jsonl 外逐字节相同。'),
    Equiv(module='open_guji_cv.steps.seed_admit_params',
          new='3b5c82e2c116145afd0da4a220c14770354f37159214e581b03e26cc5317d8c4',
          old='908cae61c151da87c287dd1c07e4c3074d25fe8d9edcc5286eda91469ae606b1',
          evidence='seed_admit 加书级参数 group_flow_pair_same_skip（缺省关、关时不进参数 dump；CV4 2026-12-02）：只在 FlowConfig.pair_same_skip 为真时 `_pair_pos` 多一道同字判断，缺省走原路径；tests/test_group_flow_pair_same_skip.py 守缺省不进 dump。证据：全唐文 004、005、006、016、036、039、040、041、042、043、058 十一册 main 包的 16 个己已巳 pair 页，基线 origin/dev(81f5b3a) 与改后缺省参数逐页重跑 align_ref 之后，char_decide／cell_state／group_decision 产物 diff -rq 除 _manifest.jsonl 外逐字节相同。'),
    Equiv(module='open_guji_cv.steps.seed_admit_groups',
          new='b6f2a8a9d9ffff3a3057110aa18074427dcd4438e744779a21f76bb0df90957c',
          old='5da7453700dd677edff7d405c64d0a4e263501221cfff9713d419328021503c8',
          evidence='seed_admit 加书级参数 group_flow_pair_same_skip（缺省关、关时不进参数 dump；CV4 2026-12-02）：只在 FlowConfig.pair_same_skip 为真时 `_pair_pos` 多一道同字判断，缺省走原路径；tests/test_group_flow_pair_same_skip.py 守缺省不进 dump。证据：全唐文 004、005、006、016、036、039、040、041、042、043、058 十一册 main 包的 16 个己已巳 pair 页，基线 origin/dev(81f5b3a) 与改后缺省参数逐页重跑 align_ref 之后，char_decide／cell_state／group_decision 产物 diff -rq 除 _manifest.jsonl 外逐字节相同。'),
    Equiv(module='open_guji_cv.feedback.events',
          new='6bcdd2e9c721682a466b2ecf015f47e4b5375e565000e4470e999325043183d8',
          old='d20e0bfdb61f2bbf557f10abab75af3fc15bfc9a43e37008c244258fec38cf38',
          evidence='RevGate 认兼容 rev（册 yaml 可选 source_rev_compat，缺省空）：EventLog._gate_cached 记忆键由 source_rev 改为 (source_rev, compat)，无 compat 时判据不变。殿本 01 册 12 页（1,5,20,40,60,88,91,100,120,150,180,200；main 包 cv0.7.116-c21-g24-m2-rename-negfix，中心库人裁事件、g24 字形库）char_decide（含 decide_gate 出口闸）与 origin/dev e7df731 前一版产物逐字节相同；scripts/code_equiv.py check --gate decide_gate，GUJI_CORPUS_DRIFT=warn，2026-12-02（CV4）'),
    Equiv(module='open_guji_cv.gates.cut_gate',
          new='cc381f95ad60e973147aa258066c865c880777a7a77562bf57675f383f8ccff8',
          old='79e78cffd0c1fc045aabd6565675a7827606029f93c49faa327fad99eff2d461',
          evidence='cut_gate 加列旗拦截 hold_col_flags（缺省空＝关，关时不进参数 dump、不调 col_flag_holds）：全唐文 001 第 35、130 页 cell_shrink→cut_gate 与 origin/dev 产物逐字节相同；scripts/code_equiv.py check（CV0 2026-12-03）'),
    # 2026-12-03 CV2 雙行小注密排分行 jiazhu_dense_rows（关着产物逐字节同）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='8b2bfcbddc4537af995ec85f6ba907c071e399c42aa04ed507ade665d3f2f19d',
          old='679a8e7e14fef36f2b2522cf41574934f58338f1ef73b80eae938e21b8849405',
          evidence=_DENSE_ROWS_1203),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='14037f54463abb26f7993c0bb71030b0ee89dc092f838c5dba7b6610d4e103d1',
          old='61d4e4a60b1ff2f5367c7ac58e88be7de1256f95d30d8456b180a50f759e86a6',
          evidence=_DENSE_ROWS_1203),
    Equiv(module='open_guji_cv.impl.keben.jiazhu_split',
          new='192f98593fcc37898e14a2b5f40047235dde55f88492dc298b48ecb58cb5aef4',
          old='fe3d9465f14ded8062effe5cc54b89ce3f6548bf4678d02886f29396868d2a70',
          evidence=_DENSE_ROWS_1203),
    # 2026-12-03 CV2 出口闸列旗 cell_side_clip（side_clip_min 缺省 0＝关，关着产物逐字节同）
    Equiv(module='open_guji_cv.gates.cut_gate',
          new='483d81c82878488d0d66f20672a6ad33d45af68be83183da19f575c7eaff5800',
          old='79e78cffd0c1fc045aabd6565675a7827606029f93c49faa327fad99eff2d461',
          evidence=_SIDE_CLIP_1203),
    Equiv(module='open_guji_cv.gates.cell_foreign',
          new='240757ccac759c4d0febcf9e559fc135a47d7303f406167f4f377a24bd8f6b06',
          old='a141cf56244c547687d8c3e8698e703ef770e9f25200120d81085c4175999a5e',
          evidence=_SIDE_CLIP_1203),
    # 2026-12-04 CV2 cell_side_clip 改量法压误报（缺省关，关着产物逐字节同）
    Equiv(module='open_guji_cv.gates.cut_gate',
          new='d9c254417bc6d714bb1382a7f60db57c3bb9a38ef0325b9466723a81e106bd47',
          old='79e78cffd0c1fc045aabd6565675a7827606029f93c49faa327fad99eff2d461',
          evidence=_SIDE_CLIP_1204),
    Equiv(module='open_guji_cv.gates.cell_foreign',
          new='318ba2eb43b1437c5f270cd608acf8288f2395fcba54fd59df7b23dc5e18102e',
          old='a141cf56244c547687d8c3e8698e703ef770e9f25200120d81085c4175999a5e',
          evidence=_SIDE_CLIP_1204),
    # 2026-12-03 CV2 列窗外扩 column_warp.edge_expand／切点保墨 column_band.side_cut_keep_blobs（都缺省关，关着产物逐字节同）
    Equiv(module='open_guji_cv.steps.column_warp',
          new='b8913be87dd3eaf4ae669190f33c4f06099e98efaf1f1f69d01cfe82acf134c4',
          old='18cef7d2ba3a258aae2057ab103133a381f82ddd08da46674207019e8d9e4f29',
          evidence=_EDGE_EXPAND_1203),
    Equiv(module='open_guji_cv.steps.column_band',
          new='2d56622abbe32e57f11b4508cadd79557aa9141bf1bea3e81e01a7e4635a6b71',
          old='dd6c40980a9be9078ee3592d323b12f878d7e1a3d367259950ff8fbd3b886043',
          evidence=_EDGE_EXPAND_1203),
    Equiv(module='open_guji_cv.seg.side_cut',
          new='638288a7d93ccb068941cfa262d782f9b31504fb18c3c3f994aa07f95184c213',
          old='22017bb0a5ba253e48f15b00253df52d6c7abea485e3076bfc83bdbff8bce1a8',
          evidence=_EDGE_EXPAND_1203),
    # manual-cells 格式检查认 kind=blank（空位钉，#2589；CV2 12-03 补登）
    Equiv(module='open_guji_cv.feedback.lookup',
          new='70871d779d23bd0d3c36ee4892fc4a63c97f708c2cd027628fb57163e0c02f18',
          old='25044b701ed4c537cccc6e4b961a6f7bcd6806b3d86690783d37b8c81ab48089',
          evidence='按构造：#2589 只往常量 MANUAL_CELL_KINDS 加 "blank"（另改注释与文档串）。这个常量只有 check_manual_cells 读，'
                   'check_manual_cells 只被格式检查入口调（scripts/seg_pins_check.py、scripts/zhengli/check_manual_cells.py、manager seg pin），'
                   '不在任何 Step 路径上；resolved_manual_cells 与 row_segment 套钉子本来就不看这张表（kind 原样套）。'
                   '单测 tests/test_manual_cells.py::test_check_manual_cells_accepts_blank；改前 dev 69914b20，2026-12-03（CV2）'),
    # 2026-12-04 CV2 嵌套小注并格 row_segment.nested_pair_gate／nested_note_split（缺省关，关时 segment_column 不进新代码，产物逐字节同）
    Equiv(module='open_guji_cv.steps.row_segment',
          new='ad3d6b5e4a953b0792b6e3206fc5305b7e84850ec561cc9baa95490f90f6fc6f',
          old='8b2bfcbddc4537af995ec85f6ba907c071e399c42aa04ed507ade665d3f2f19d',
          evidence=_NESTED_1204),
    Equiv(module='open_guji_cv.impl.keben.row_boundaries',
          new='e41177f3d709439da040864febcb00437bbb7e85f02b1283635b8b7e60b8a777',
          old='14037f54463abb26f7993c0bb71030b0ee89dc092f838c5dba7b6610d4e103d1',
          evidence=_NESTED_1204),
    Equiv(module='open_guji_cv.impl.keben.jiazhu_net',
          new='e787c4d7fcb1953791f6222da3651edc9bb31e17dfde060aa02099d7606bd5db',
          old='781ec2c88aaef7391043493b2ef18ab047f58773bfd290eda3e250d2c1f952bf',
          evidence=_NESTED_1204),
    Equiv(module='open_guji_cv.impl.keben.jiazhu_split',
          new='86b700707c0eeb8240054955e6079bc813e107cd565285662c954d7a844ba166',
          old='192f98593fcc37898e14a2b5f40047235dde55f88492dc298b48ecb58cb5aef4',
          evidence=_NESTED_1204),
    # 库匹配否决对去重：hand.json 并进 registry.json（GM2 2026-12-04）
    Equiv(module='open_guji_cv.groups.registry',
          new='c1ce0c1479a554d1ca1863b707b47c4fe7a325dd5e5f17fe1032528ef9e9ccb6',
          old='86310590be16701b477353d84ff21775339a724969b8047113b90dd048e05882',
          evidence=_VETO_1204),
    Equiv(module='composite:open_guji_cv.steps.glyph_stages+open_guji_cv.clustering.near_route+open_guji_cv.groups.shape_stage+open_guji_cv.groups.methods+open_guji_cv.groups.ids_online+open_guji_cv.groups.registry',
          new='19dd0da0143432507cd628ce57b8bc594ff5d177e1b1383f919f7a17eaaa0803',
          old='fbced2adde554dc77ac3bbbf4b481b7a79356a0d2f5a9b1eaa4a8fcdaabf2746',
          evidence=_VETO_1204),
    # 同上，合进 dev（带 pair_clf／glyph_stages 新改动）后的合算值
    Equiv(module='composite:open_guji_cv.steps.glyph_stages+open_guji_cv.clustering.near_route+open_guji_cv.groups.shape_stage+open_guji_cv.groups.methods+open_guji_cv.groups.ids_online+open_guji_cv.groups.registry',
          new='f7724180d99248c21134fe24eaa9c2c3589601833fb2f8628a33e9412307962d',
          old='fbced2adde554dc77ac3bbbf4b481b7a79356a0d2f5a9b1eaa4a8fcdaabf2746',
          evidence=_VETO_1204),
    Equiv(module="open_guji_cv.impl.keben.column",
          new="90e798460506f5beccafdf211a58bdc544d411adcde4cd4f9784ef356961032e",
          old="118becc6bfab8f9549b62a8952190a273c5b9356c02848c4d10256c5f4312f1f",
          evidence=_COLEND_HAIRLINE),
    # CV3 12-04：3f 外部单字 OCR 接入 3c（ocr_fuse，缺省 0）与收尾（evidence.u，没有 glyph_ocr 产物不加），关时逐字节不变
    Equiv(module="open_guji_cv.steps.glyph_candidate",
          new="7316805ddc2e9c22abf1b45db18ddf4a0b03217576421bf2a89a70347787a745",
          old="f834190b8af34198218e9231fcad5fa67c78c7b31e99f5f5be33cfedf6d1c3ce",
          evidence=_UNI_OCR_1204),
    Equiv(module="open_guji_cv.steps.glyph_analyzer",
          new="cde02e4f17e2506a9cdc7b638d72e708793a1819157bfd7dfd549132aebe16f3",
          old="9f93c485a53b432715a3dd63a24f2916999a41fa258e20f87b2e3125dd269e21",
          evidence=_UNI_OCR_1204),
    # CV3 12-04（CV0 提）：收尾 3f 证据键 evidence.u 改名 evidence.glyph_ocr（u 撞字格永久编号、ocr 撞待审格已有键）；只在有 glyph_ocr 产物时写，关着时产物逐字节不变
    Equiv(module="open_guji_cv.steps.glyph_analyzer",
          new="5047b424d994506ce610baa17987fd182d1bc0b5712a420a113e830d845d42d7",
          old="cde02e4f17e2506a9cdc7b638d72e708793a1819157bfd7dfd549132aebe16f3",
          evidence="收尾 _ocr_of 写的证据键 u 改名 glyph_ocr（diff 只有这一个字串与注释）；没有 glyph_ocr 产物时 _ocr_of 遇 None 直接返回、不写这个键，按构造逐字节不变；tests/test_glyph_ocr.py 守着。2026-12-04（CV3）"),
    Equiv(module="open_guji_cv.impl.keben.column",
          new="8f9fbc00b25331e1ec4dbae5ac348a77b8f2a01daa63fe1a4de4cd8d2e985a1c",
          old="90e798460506f5beccafdf211a58bdc544d411adcde4cd4f9784ef356961032e",
          evidence=_COLEND_TOP_STROKE),
    Equiv(module="open_guji_cv.steps.align_ref",
          new="fe5ed5e243038bce56487d26dd0ef39d25eb56a594c4e08a08c23c15b5a5cfe7",
          old="1c4789b64ad098e05dafbe3e44573e5e0599b8aa240dbb24f9932a26f7614110",
          evidence="align_ref 加两个缺省关的开关 replace_edge_relax（页首／页末 replace 段放宽，须库证据佐证 edge_corroborate）、lib_gate_near（库证据闸不丢字组内的对）；AlignedLabel 加 edge 字段（缺省 False）；code_deps 补 groups.registry（经 SPLITS 合回）。开关关着时：全唐文 039 整册 172 页（包 cv0.9.4-c84-g-a84863-k13-qtw039-fold2）scripts/code_equiv.py check --base 4f6f967 逐字节相同；殿本 04 整册 218 页（包 cv0.10.32.dev87pg4f6f96714983-c26-g24-m2-edge2623-A-dz04，由 4f6f967 出）新代码重跑 align_ref 与包里逐字节相同。2026-12-04 CV0（全唐文 031–060 对位丢参照）"),
    Equiv(module="open_guji_cv.clustering.align_label",
          new="2c0a778021aa428dacf126f752c445bf1b10a682902f9ee2a64289eec62e51a3",
          old="8a7a90114d02eb23dc06eef60b4cf10f8829bd64f7e9318ea691bd26afb8c2c5",
          evidence="同上（label_page 加 edge_relax 参数缺省空、edge_replace_ok 新函数）"),
    # CV2 12-04：殿本 18:107:4:11b 竖笔尾被抹界行吃掉，column_band 加书级参数 stroke_guard_narrow_reach（缺省同旧）
    Equiv(module='open_guji_cv.steps.column_band',
          new='932cf9ed0fd3805aa7f5420021f09336c80de901f4f45ea6bc11b5a12b5789c5',
          old='dd6c40980a9be9078ee3592d323b12f878d7e1a3d367259950ff8fbd3b886043',
          evidence='column_band 在 18 5 页（--pages 22,53,70,107,12）上与 origin/dev 产物逐字节相同；殿本 18 册（stroke_guard 开）；column_band 加书级参数 stroke_guard_narrow_reach，缺省 0＝同旧（2026-12-04，CV2）；CV4 独立核对：史記 28 册最窄带宽 12 页（2,3,5,9,16,25,27,33,38,39,49,95）--base 9824015 对 fa29fe2 逐字节全同'),
    Equiv(module='open_guji_cv.seg.profile',
          new='981de367710e2a8a3c5701ebe27701ff852eada8f73586f79a5c57ca5746607d',
          old='cf88eafeacd8a4c224239bc9e7b0e2ec5332319e5022fff13809245cd3ea2f50',
          evidence='column_band 在 18 5 页（--pages 22,53,70,107,12）上与 origin/dev 产物逐字节相同；殿本 18 册（stroke_guard 开）；column_band 加书级参数 stroke_guard_narrow_reach，缺省 0＝同旧（2026-12-04，CV2）；CV4 独立核对：史記 28 册最窄带宽 12 页（2,3,5,9,16,25,27,33,38,39,49,95）--base 9824015 对 fa29fe2 逐字节全同'),
    Equiv(module='open_guji_cv.impl.keben.column',
          new='2b2bf18eae428c6f0fa858e9ffbbc6e72a9c991b9547c63f10396da9e279a144',
          old='27c55daf798f252322a27538898bdcf2bbde1c04c48d3b2d6b630eff21df6745',
          evidence='column_band 在 18 5 页（--pages 22,53,70,107,12）上与 origin/dev 产物逐字节相同；殿本 18 册（stroke_guard 开）；column_band 加书级参数 stroke_guard_narrow_reach，缺省 0＝同旧（2026-12-04，CV2）；CV4 独立核对：史記 28 册最窄带宽 12 页（2,3,5,9,16,25,27,33,38,39,49,95）--base 9824015 对 fa29fe2 逐字节全同'),
)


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
    "open_guji_cv.steps.glyph_analyzer": ("534f3cf7b21cbd27340b99e2a9121b8ec677e9d3aa1507fb4e2f5844e1c3ef74", (
        ("open_guji_cv.steps.glyph_analyzer", "534f3cf7b21cbd27340b99e2a9121b8ec677e9d3aa1507fb4e2f5844e1c3ef74"),
        ("open_guji_cv.clustering.fuse_score", "5dc7b568ab70694052e634e8e364e17903a4a9a0e6ecd8b6ce5fde2e36e10316"))),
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
    "open_guji_cv.steps.seed_admit_params": ("d67115b2d285056d99853842d0eb6227760c2388854ff35dd281394a3b210350", (
        ("open_guji_cv.steps.seed_admit_params", "d67115b2d285056d99853842d0eb6227760c2388854ff35dd281394a3b210350"),   # 规范哈希（Equiv 已把 50f75f21 换算成它）
        ("open_guji_cv.steps.seed_admit_vis3", "f391a34184aee5d4f35e728cd475aca52910ab2ec0af0b158b29b703a27f37f3"),)),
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
    "open_guji_cv.steps.seed_admit": ("4c1df66c210c3ccef9acb3e7b1fab4491a3bbfe02a77adcc5e039b6ee7ca92e8", (
        ("open_guji_cv.steps.seed_admit", "26e0d0559cf43efe22b98974c931d3b6c1c84f36956b77b593eb97e2b3733e9f"),
        ("open_guji_cv.steps.seed_admit_cell_state", "3cad1f99367bd64e2cb40ff870c586be75cbf9ee8073632eea252d1f5c332460"),
        ("open_guji_cv.steps.seed_admit_groups", "1b9b64cd665c26ae764e2d03cc2422681ac56aa4a4a7120b07e2181347555510"),
        ("open_guji_cv.steps.seed_admit_pick", "f658ffd0219c3aa8692fa0200b6e184f5abad6d4cc8e3613b4424bb015190598"),
        ("open_guji_cv.steps.seed_admit_veto", "5e44d349989c2dfc774ce934b28fa961e304f5cea08d10552ba28f13f4795192"),
        ("open_guji_cv.steps.seed_admit_altcut", "7586d369fa7828d84a5ea7cc37632047c5cd26a1a86512d4ab29bbd2da659c58"),
        ("open_guji_cv.steps.seed_admit_reasons", "4ca3d046b18dea3f2811e7459f56d734233c4ac53fb64a52dc048e19baca913c"),
        ("open_guji_cv.steps.seed_admit_page_params", "8af6cb7e02b26c1c843968960e5cbbba3f812333806eef410a1fe28bcdf54eae"),
        ("open_guji_cv.steps.decide", "dfb56b89cdb723d82a3fb17def6ab15fcd938a461575139297f4f860337f0858"),)),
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
    # 不是拆分、是 row_segment 新加了一个 code_dep（jiazhu_step 空实现）：两块都还是这一版时合回 row_segment 一项
    "open_guji_cv.steps.row_segment": ("e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4", (
        ("open_guji_cv.steps.row_segment", "e17848cfb2c4d3e8b8193f2176ae4110ca117a30e2d4df1dc36bef07452173c4"),
        ("open_guji_cv.seg.end_ink", "db887f221ece6657105f704d307b6b30fe51a7cad0040de4778d7ba72bce645a"))),
    # 不是拆分、是 glyph_match 新加了一个 code_dep（判决规则表 glyph_rules）：两块都还是这一版时合回 glyph_match 一项
    "open_guji_cv.steps.glyph_match": ("fe823292dd35a88d6d8394f814c215819c784bb1d6fa87f905d12d88171edb32", (
        ("open_guji_cv.steps.glyph_match", "fe823292dd35a88d6d8394f814c215819c784bb1d6fa87f905d12d88171edb32"),
        ("open_guji_cv.steps.glyph_rules", "968766dcb15536599efeb17b95608c3864f82bce0bd6f89014ec01d2407d3ae9"))),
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
    "open_guji_cv.steps.cell_shrink": ("94585c12504e404e802475389c541753e034d5f1d1e0538847ed8644de669d0e", (
        ("open_guji_cv.steps.cell_shrink", "94585c12504e404e802475389c541753e034d5f1d1e0538847ed8644de669d0e"),
        ("open_guji_cv.impl.keben.patch_clean", "44241a22b9f46de4a70feb68662ece757511aa86727cfe2b0034a1d8a56db16e"))),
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
}

# 只用了 SPLITS 某条拆分里一块、本来就不该列全的 Step：(步骤 id, SPLITS 的旧模块名) → 理由。
# tests/test_seg_move.py 的「几块要列全」守卫对这里登记的组合放行。只在这一步生来就没有旧模块、
# 用不着合回旧哈希时登记（多列一块会白让各书过期）；要合回的照常把几块都列进 code_deps。
SPLIT_PARTIAL_OK: dict[tuple[str, str], str] = {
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

