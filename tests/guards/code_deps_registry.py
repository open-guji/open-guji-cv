# -*- coding: utf-8 -*-
"""Step 指纹覆盖守卫的登记表（数据）。检查逻辑在同目录 `test_code_deps_coverage.py`。

**唯一一份**：登记表跟 cv 代码放一起（2026-12-21，CV2 根治）。改 Step 里的 import（含函数里的惰性 import）的人，
推 dev 前跑 `pytest tests/guards/test_code_deps_coverage.py`，红了就在这里登记（不影响产物、不进指纹）或把模块列进 `code_deps`。
guji-manager 的 `tests/from_cv/test_code_deps_coverage.py` 只是读这份表再跑一遍，不再另存一份。
"""
from __future__ import annotations

KEBEN = "open_guji_cv.impl.keben"   # 刻本缺省实现的包名（cv 0.7.0 起）

#: 从 Step 模块纯搬家拆出去的同步零件：(Step 模块 → 零件)。零件里的 import 当作 Step 自己的 import 一起查，
#: 不然一搬家守卫就看不见了（零件本身必须在该步 `code_deps` 里）。
SPLIT_PARTS: dict[str, tuple[str, ...]] = {
    "open_guji_cv.steps.glyph_match": ("open_guji_cv.steps.glyph_lib_fp", "open_guji_cv.steps.glyph_matchers"),
}

#: 不影响产物、不进指纹的 import：(Step 模块, 被 import 模块) → 理由
NOT_IN_FP: dict[tuple[str, str], str] = {
    ("open_guji_cv.gates.border_detect_gate", "open_guji_cv.impl.table.grid"):
        "表格页格窗口线检（CV1 2026-12-22，doc/formats/table_grid.md）：`border_detect_gate.table_grid` 缺省关，关时本函数不走、参数不进 dump、"
        "manifest 无 table_grid 键，产物逐字节不变；打开时只对 `page_kinds.table` 点名页出 `table_grid`。线检算法以后改动由该页显式重跑生效"
        "（表页至今整页跳过、无下游产物），补进 code_deps 会让各册 border_detect_gate 整体过期。",
    ("open_guji_cv.steps.cell_shrink", "open_guji_cv.feedback.free_pins"):
        "只问「这一列有没有按列钉子」，钉了的列不按框条记空（2026-12-29）。钉子是数据、不进指纹，同 cell_cut 靠该页显式重跑生效。",
    ("open_guji_cv.steps.cell_cut", "open_guji_cv.feedback.free_pins"):
        "读 free 版式按列钉子（裁决分片 manual-cells 里 expected.layout=free，cell_cut.col_pins 缺省关）：钉子是人裁数据、同 row_segment 的 manual-cells 不进指纹，"
        "靠该页显式重跑生效；格式检查在 impl.free.free_pin（进 code_deps）。读口模块只做取数（CV2 2026-12-22）。",
    ("open_guji_cv.gates.row_segment_gate", "open_guji_cv.impl.keben.row_boundaries"):
        "只取 row_split_extra 读 cells 列旗 jiazhu_row_split+N（cv 45d548e5，GUJI-774 书级钩子 jiazhu_step.row_split，缺省 None 不出旗）；"
        "旗由 row_segment 写进 cells，row_boundaries 已在 row_segment 指纹里，逻辑一变 cells 跟变、本闸按输入过期。"
        "补进本闸 code_deps 会让各册 row_segment_gate 整体过期（A31 11-19）",
    ("open_guji_cv.steps.seal_detect", "open_guji_cv.utils.image_io"): "只读图",
    ("open_guji_cv.gates.border_detect_gate", "open_guji_cv.utils.image_io"):
        "只读图：no_frame_skip 开且册配 ink（墨层书 raw 是二值图）时另读原图灰度判纯色页（cv#1821，缺省关，参数缺省不进 dump）；"
        "判纯色的阈值与 _no_frame 在本闸模块里，已进指纹",
    ("open_guji_cv.steps.seed_admit", "open_guji_cv.utils.image_io"): "只读图",
    ("open_guji_cv.steps.glyph_match", "open_guji_cv.clustering.sim_cnn"):
        "只在 sim_model 开时换精验（cv#1394，缺省 None＝关，参数缺省不进 dump，故关时产物逐字节不变，code_equiv 已证）；"
        "开着时权重 sha256＋sim_cnn 代码哈希经 sim_model_sha 进参数指纹，改 sim_cnn 照样判过期",
    ("open_guji_cv.steps.glyph_match", "open_guji_cv.clustering.lib_emb_cache"):
        "只缓存 sim_model 开时的整库嵌入到盘（cv#2764，CV3 冷启动提速）：命中读回的就是上次整库现算的那张表，逐位相同，故产物不变（走 code_equiv 登记 glyph_match 模块）；"
        "键含权重 sha、torch 版本与全部归一图字节，库或权重变了就现算；不进 code_deps，缓存代码改动不让各书判过期（sim_cnn 才进 sim_fingerprint，该模块不动）",
    ("open_guji_cv.steps.glyph_match", "open_guji_cv.steps.glyph_stages"):
        "只在 stages 开时跑库匹配之后的分段判定（cv#1589，缺省 None＝关，参数缺省不进 dump，故关时产物逐字节不变，code_equiv 已证）；"
        "开着时 glyph_stages、near_route、shape_stage、groups.methods、ids_online、registry 的代码哈希＋形近字组表＋终判组模板库"
        "经 stages_sha 进参数指纹，改这些模块照样判过期",
    ("open_guji_cv.steps.glyph_match", "open_guji_cv.steps.glyph_agree"):
        "只在 agree 开时算近邻一致度、按条件升档（cv#2359，CV3 Q1 第三期，缺省 None＝关，参数缺省不进 dump，故关时产物逐字节不变，"
        "已登 code_equiv）；开着时 glyph_agree 的代码哈希（＋skip_groups 时形近字组登记表哈希）经 agree_sha 进参数指纹，改它照样判过期",
    ("open_guji_cv.steps.glyph_match", "open_guji_cv.steps.glyph_openset"):
        "只在 open_set 开时跑 3a 库外反证（cv#2381，CV3 Q2，缺省 None＝关，参数缺省不进 dump，故关时产物逐字节不变，"
        "已登 code_equiv）；开着时 glyph_openset 的代码哈希＋r5 与向量包版本经 openset_sha 进参数指纹，改它照样判过期",
    ("open_guji_cv.steps.glyph_candidate", "open_guji_cv.hanzi.slices"):
        "只取库切片摘要（cv#2392，hanzi 拆仓线 V1a；缺省关的步，开着才填）：摘要的值经参数 `hanzi` 进指纹——读的那一片库内容一变摘要跟着变、这一步判过期；与接入版基线相同时不进参数 dump，故产物逐字节不变，已登 code_equiv（GM2 在脉经 1 的 12 页核过）。摘要算法定死、基线由 cv 测试 `test_hanzi_slices` 守着；补进 code_deps 会让组合代码指纹变（要走 SPLITS），不如不列",
    ("open_guji_cv.steps.context_rank", "open_guji_cv.hanzi.slices"):
        "只取库切片摘要（cv#2392，hanzi 拆仓线 V1a；缺省关的步，开着才填）：摘要的值经参数 `hanzi` 进指纹——读的那一片库内容一变摘要跟着变、这一步判过期；与接入版基线相同时不进参数 dump，故产物逐字节不变，已登 code_equiv（GM2 在脉经 1 的 12 页核过）。摘要算法定死、基线由 cv 测试 `test_hanzi_slices` 守着；补进 code_deps 会让组合代码指纹变（要走 SPLITS），不如不列",
    ("open_guji_cv.steps.glyph_analyzer", "open_guji_cv.hanzi.slices"):
        "只取库切片摘要（cv#2392，hanzi 拆仓线 V1a；缺省关的步，开着才填）：摘要的值经参数 `fuse_hanzi` 进指纹——读的那一片库内容一变摘要跟着变、这一步判过期；与接入版基线相同时不进参数 dump，故产物逐字节不变，已登 code_equiv（GM2 在脉经 1 的 12 页核过）。摘要算法定死、基线由 cv 测试 `test_hanzi_slices` 守着；补进 code_deps 会让组合代码指纹变（要走 SPLITS），不如不列（写了 fuse 才填；各书都没写 fuse，那条路径只靠构造与单测）",
    ("open_guji_cv.steps.row_segment", "open_guji_cv.seg.big_head"):
        "只在 big_head 开时把字典字头大字的相邻两格并成一格（cv#2726，GM1，缺省 False＝关，参数不进 dump，故关时产物逐字节不变，已登 code_equiv）；"
        "开着时参数 dump 带 big_head_rev（seg.big_head.BIG_HEAD_REV），改并格判据须升这个号才让开了的书判过期",
    ("open_guji_cv.steps.row_segment", "open_guji_cv.seg.arbiter"):
        "arbiter 开时（2027-01-01 起缺省开）用一个代价替现行改判挑格网，或设了 GUJI_ROW_TRACE 时把它会选哪套记到旁车；"
        "开着时参数 dump 带 arbiter_rev（seg.arbiter.ARBITER_REV），改判据或权重须升这个号才让开了的书判过期",
    ("open_guji_cv.steps.row_segment", "open_guji_cv.seg.judge_grid"):
        "只在 arbiter 开时（或设了 GUJI_ROW_TRACE 记影子时）为统一裁判生成「判官排线」候选，题署列重排也只在 arbiter 开时调；"
        "两种都不开时不调，产物逐字节不变；改这里的排法或常数须升 seg.arbiter.ARBITER_REV 才让开了的书判过期",
    ("open_guji_cv.steps.row_segment", "open_guji_cv.seg.seal_fit"):
        "只在 arbiter 开时给大印压着、整理本字数已知的题署列摆字框；不开时不调，产物逐字节不变；"
        "改这里的取墨、摆法或常数须升 seg.arbiter.ARBITER_REV 才让开了的书判过期",
    ("open_guji_cv.steps.column_warp", "open_guji_cv.seg.seal_clean"):
        "只在页上有压着字的大印时调（没有的页逐字节不变，已登 code_equiv）；做过的页在产物 column_windows.seal_cleaned 记模型名，"
        "列图再生按产物记的来。改算法或换权重要换模型目录名（seal_clean.MODEL），老产物不判过期、重跑才换",
    ("open_guji_cv.steps.row_segment", "open_guji_cv.seg.varpitch"):
        "只在 col_varpitch 开时为候选池生成列内变距格网候选（缺省 False＝关，参数不进 dump，故关时产物逐字节不变，已登 code_equiv）；"
        "开着时参数 dump 带 varpitch_rev（seg.varpitch.VARPITCH_REV），改判据须升这个号才让开了的书判过期",
    ("open_guji_cv.steps.border_detect", "open_guji_cv.seg.rule_cover"):
        "核人钉界行过没过期（2027-01-01）：只在这一页写了 vline_overrides 时调，没写的书产物逐字节不变，已登 code_equiv；"
        "写了的书参数 dump 带 vline_override_rev（seg.rule_cover.VLINE_OVERRIDE_REV），改判据须升这个号",
    ("open_guji_cv.steps.row_segment", "open_guji_cv.seg.tail_frame"):
        "末格框线列重排（tail_frame_regrid，2026-12-29，缺省开）：只在末格只剩版框线、其余全满而格位表说末格有字的列起作用；没写键的书不进参数 dump、"
        "不判过期（同 blank_column_grid）；显式写 true 的书 dump 带 tail_frame_rev（seg.tail_frame.TAIL_FRAME_REV），改判据须升这个号",
    ("open_guji_cv.steps.row_segment", "open_guji_cv.seg.col_shift"):
        "整页错一列时格位表挪回来（layout_col_check，2027-01-01，缺省开）：只在挪一列明显更对得上图的页起作用（三史 8896 页里要挪的 5 页）；没写键的书不进参数 dump、不判过期；"
        "显式写 true 的书 dump 带 layout_col_check_rev（seg.col_shift.COL_SHIFT_REV），改判据须升这个号",
    ("open_guji_cv.steps.row_segment", "open_guji_cv.seg.ruled_blank"):
        "空表格页记空（ruled_blank，2026-12-31，缺省开）：只在同页 ≥3 列墨占比都极低、整列只有横格线时起作用；没写键的书不进参数 dump、不判过期；"
        "显式写 true 的书 dump 带 ruled_blank_rev（seg.ruled_blank.RULED_BLANK_REV），改判据须升这个号",
    ("open_guji_cv.steps.column_warp", "open_guji_cv.seg.head_extend"):
        "只在 head_extend>0 时把抬头列窗口上界再上提（cv ae3122a，WYG 汉书02线 P0-B，缺省 0＝关，参数缺省被 pop 出 dump，故关时产物逐字节不变，已登 code_equiv）；"
        "开着时参数 dump 带 head_extend_rev（seg.head_extend.HEAD_EXTEND_REV，cv d114f75），改上提判据须升这个号才让开了的书判过期",
    ("open_guji_cv.steps.border_detect", "open_guji_cv.seg.ink_center"):
        "col_ink_recenter（网格模式淡界行页按字墨重定界行，cv 8139204f，CV1，SGW 023 列窗偏移）缺省 0.07＝开（12-22 CV0 定缺省开）；显式写 0 关，关时该键被 pop 出 dump；"
        "开着时参数 dump 带 col_ink_recenter_rev（seg.ink_center.INK_CENTER_REV），改重定判据须升这个号才让开着的书判过期",
    ("open_guji_cv.steps.seed_admit_shapes", "open_guji_cv.groups.stroke_veto"):   # cv #1911 起判官各遍搬进 seed_admit_shapes
        "只在 stroke_veto 开时跑笔画反向护栏（cv#1487，缺省空串＝关，参数缺省不进 dump，故关时产物逐字节不变，code_equiv 已证）；"
        "册开 stroke_veto 之前要把本模块并入该册指纹（随启用的 PR 补）",
    ("open_guji_cv.steps.seed_admit_shapes", "open_guji_cv.groups.wu_shape"):
        "只在 group_flow_wu_shape 开时跑嗚鳴刻形判法（cv#1509，缺省空串＝关，旧指纹不变）；开着时模型文件 sha256 经 \"ws\" 段进参数指纹。"
        "但 wu_shape 模块代码本身不进指纹（同类 rr_shape 在 code_deps 里）——开它的书（全唐文）改了这个模块要手动判过期，"
        "或随下次本来就要变 seed_admit code_hash 的 PR 把它补进 code_deps（A31 11-14 登记，已告知 A20）",
    ("open_guji_cv.steps.seed_admit_shapes", "open_guji_cv.groups.part_shape"):
        "只在 group_flow_part_shape 开时跑部件刻形判法（cv#1553，缺省空＝关，旧指纹不变）；开着时模型文件经 \"pt\" 段进参数指纹。"
        "模块代码本身不进指纹（同 wu_shape）——开它的书改了这个模块要手动判过期，或随下次本来就要变 seed_admit code_hash 的 PR 补进 code_deps（A31 11-15 登记）",
    ("open_guji_cv.steps.invert_detect", "open_guji_cv.utils.preclean"): "只解析预处理后的原图路径",
    ("open_guji_cv.steps.border_detect", "open_guji_cv.feedback.lookup"):
        "只读人裁逐列抬头（head-raise-columns）；裁决不进指纹、靠该页显式重跑生效，同 row_segment 读 manual-cells（#706）",
    ("open_guji_cv.gates.cut_gate", "open_guji_cv.gates.column_gate"):
        "只借 COLUMN_GATE_SPEC 的闸层次描述（GateSpec.levels），判据代码在 cut_gate 自己（cv #1872）",
    ("open_guji_cv.gates.cut_gate", "open_guji_cv.steps.column_geometry"):
        "只借拒收原因名常量 TABLE_COLUMN_REJECT；几何量经 column_geometry 产物读入，产物 sha 进上游指纹",
    ("open_guji_cv.steps.row_segment", "open_guji_cv.steps.context_decide"):
        "只借 corpus_fingerprint 算整理本文件指纹（roster_ref_fingerprint 进参数指纹），不影响切分",
    ("open_guji_cv.steps.align_ref", "open_guji_cv.utils.ref_script"):
        "只决定读哪份整理本文件：简体占比≥2.5% 的整理本转繁后读临时副本，否则原路径原样返回（cv b4c5c261，CV4 12-21，用户令各书统一转繁）。"
        "转繁的结果经语料指纹进指纹（params_hooks._with_witness_fingerprint／_refs_key 取的就是 reference_path 解出的文件内容 sha），"
        "改映射表、阈值、保留字都会让转出的副本内容变、超阈的册判过期；繁体本路径与内容不变，指纹不动。"
        "补进 code_deps 会让各书 align_ref 整体过期（新模块要走 SPLITS 合回），而代码本身不决定产物、产物只随读到的文本变，不列",
}

#: 存量缺口（2026-10-23 普查）：搭车补，只减不加。
EXISTING_GAPS: dict[str, set[str]] = {
    "open_guji_cv.gates.column_gate": {
        f"{KEBEN}.jiazhu_split",
    },
    "open_guji_cv.steps.align_ref": {
        "open_guji_cv.clustering.align_eval",
        "open_guji_cv.steps.context_decide",
        "open_guji_cv.utils.cjk_compat",
        "open_guji_cv.variants",
    },
    "open_guji_cv.steps.cell_shrink": {
        "open_guji_cv.steps._warpmap",
        "open_guji_cv.steps.seed_admit",
    },
    "open_guji_cv.steps.column_crop": {
        "open_guji_cv.steps.column_warp",
    },
    "open_guji_cv.steps.context_decide": {
        "open_guji_cv.clustering.llm_context",
        "open_guji_cv.clustering.seeding",
        "open_guji_cv.clustering.variants",
        "open_guji_cv.steps.align_ref",
    },
    "open_guji_cv.steps.glyph_match": {
        "open_guji_cv.clustering.glyph_db",
        "open_guji_cv.clustering.near_shape",
        "open_guji_cv.clustering.seeding",
    },
    "open_guji_cv.steps.rare_candidates": {
        "open_guji_cv.clustering.glyph_fp",
        "open_guji_cv.steps.align_ref",
    },
    "open_guji_cv.steps.row_segment": {
        "open_guji_cv.feedback.lookup",
        "open_guji_cv.steps._warpmap",
    },
    "open_guji_cv.steps.row_segment_runs": {
        "open_guji_cv.steps._warpmap",
    },
    "open_guji_cv.steps.seed_admit": {
        "open_guji_cv.utils.ji_yi_si",
    },
}



#: 先登记、cv 那边还没合的条目：cv 未合前不查「还 import 着」，合进 cv dev 后从这里删掉（删了就照常查）
PENDING_CV: dict[tuple[str, str], str] = {
}
