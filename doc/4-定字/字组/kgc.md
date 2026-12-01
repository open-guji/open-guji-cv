# kgc 冠寇冦宼㓂（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 㓂冠冦宼寇；类型 **不同义**（`near`）；归 `SHAPE_GROUPS`；共用成员 cp_kou4。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 开、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`ctx`（combine=agree）。
<!-- /登记表块 -->

## 字形差别
冠 与 寇 是两个字：冠＝冖＋元＋寸；寇＝宀＋元＋攴（异体 冦、宼、㓂）。殿本里两字上半同形、差在右下 寸／攴，二值图里肉眼勉强可分；
字形库把 寇 形常排成 冠（cov 0.95 一档）。sheldon 10-28：冦 → 寇，要和冠军的冠区分开；形分不开就靠文意。

## 怎么判
方法数组：`[ctx_rule → llm → model → llm_online]`（注册在 `groups/registry.py` 的 `SHAPE_GROUPS`，只在册 `group_flow` 点名时生效）。
- 两段判：文意定 冠／寇族（冠＝衣冠、弱冠、冠服；寇＝盜寇、流寇、入寇、寇準），寇族里 冦宼㓂 按书级 `codepoints` 归一，归一不到同一个字就取库形最近。
- 补放须与整理本（缺位用坐标对位字）同字（`lift_ref_agree`）；库首位与整理本同在组里就进（`ref_top_enter`），组外字紧咬不拦。
- 只补放，不复核（冠 的放行格不动）。与 cp_kou4 共用 宼寇冦：分差内有 冠 的格归本组，只有寇族字的格仍归 cp_kou4。
- 配置：`config/groups/kgc/` 下 prompt.md rules.yaml（L1 只收词组唯一的）；L3 在线缺省开（`group_flow_llm_groups`）。

## 试过的和负结果
—（字形第二路〔右下 寸／攴 整字 HOG〕没建：整理本作寇族的放行格只约 30，文意已覆盖 34/39，剩 5 格 L3 只给 low/mid。）

## 人工数据
—（不训练）

## 现状与待办
- 2026-10-28 第 2 轮：整理本作 冦宼寇㓂、库首位 冠 的送审格 42（22 冦/冠＋冦/㓂 8＋㓂/冠 6＋寇宼 6）。离线回放见线程报告。
- sheldon 10-28 定寇族归 寇（冦宼㓂 → 寇）；codepoints.yaml 的行（冦 宼 㓂 → 寇）待码位线程登记、推库等「推」。填→塡 仍待定。
- 上线：各册 `group_flow` 加 kgc（排在 cp_kou4 之后）。

## 2026-11-04 第 4 轮：整理本罕用写法定族（A24）
r3 待审 kgc 28 格，26 格整理本（或坐标对位）作 冦 宼 㓂，全因 L3 在线没额度（`abstain:llm_api_credit`）弃权。冦宼㓂 只会是 寇 的写法，不会是 冠，
整理本这一位本身就定了族：`methods.RefRare` 放在 kgc 文意子数组 L1 规则之后、L3 之前（`KGC_CTX`），整理本作罕用寇族字就给该字，族内按书级码位归一成 寇；
现役对位缺位时用坐标对位字（夹注半格不用）。L1 规则命中冠就先于它。证据：vol20–99 main 包整理本作 冦宼 的已放行格 94 格全是 寇 族，0 例冠。
回放 14 格（5＋4＋2＋3 页）全放 寇，其余 12 格逐格读上下文（倭寇、海寇、寇準、司寇…）都是 寇；vol79:195:6:7 原放行不变。

## 2026-11-04 终审取上下文
`utils/final_ctx.py`：`flatten`／`window` 复用 `jiazhu_order.sort_by_reading`（夹注双行读序、跨列、跨页），终审脚本、审查页直接用，不另写读序。
