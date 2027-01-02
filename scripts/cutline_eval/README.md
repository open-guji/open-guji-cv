# cutline_eval:A 批 200 张切线金标 × 现行 Step3(row_segment)评测(#554,Esme,10-11)

> **2027-01-01 清理**：做完的探针 `valley_probe.py`、`tail_cross_probe.py`、`runt_review_pack.py` 已删，用 `git show 8dd53b92:scripts/cutline_eval/<名字>` 找回。
>
> **2026-12-07 清理**：本目录只留脚本；下文提到的评测输出（`*_report.json`、`old_vol02_valley.json`、`overlays/*.png`、`runt_review_10.*`、`runt10_exclusion_proposal.*`、`tail_runt_scan_all.json`、`tail_scan_result.md` 等）已 git mv 到 [`research/cutline_eval/out/`](../../research/cutline_eval/out/)，相对路径不变（如 `overlays/a_batch_nonok.png` → `research/cutline_eval/out/overlays/a_batch_nonok.png`）。`tail_cross_probe.py` 已改为从那里读 `tail_runt_scan_all.json`。

**只评测+提案,没改 `open_guji_cv/steps/*`。** 数据:dataset 分支 `claude/A-cutline-vol02-1011-harvest` `5de7ff2`(`char-segmentation/touching-cuts`,`source=L3-batch` 200 条:196 active+4 uncertain);产物 snap `snap/96mid1ogzk/vol02/20261009T2340`(cv `2356bec`,与金标出卡指纹一致,`fp_match` 全真)。

## 复现
```
GUJI_WORKSPACE=… GUJI_PRODUCTS_DIR=… python3 -I scripts/cutline_eval/eval_cutlines.py <items.jsonl> --source L3-batch --book vol02 --out a_batch_report.json
python3 -I scripts/cutline_eval/valley_probe.py old_vol02_report.json old_vol02_valley.json    # 旧金标不一致条的"零墨走廊"探针
```

## 口径
- 现役切点 = `row_segment` 该列 `boundaries[slot_above]`(槽下标;含 raised/夹注的列槽下标会错一格,脚本按"离金标出卡时引擎切点 y_old 最近的现役边界"自动校正,4 条被校正:186:9:9、157:2:3、3:2:11、3:2:2)。金标 `y`、现役切点都在**现役列图行坐标**(核了 `col_h`)。
- A 批是**分层超采样**(层=上下文×难度,`stratum_weight`=层总体/抽样数,Σw=27,691≈vol02 全部切线数);**比例不是全书率**,以下"加权"仅作量级。

## 结果(A 批)
| | 条数 | 加权 |
|---|---|---|
| ok(|dy|≤3px;其中 193 条 `verdict=ok` 即用户认定现役切点就是理想位置) | 194 | 27,682 |
| 不一致 | 2 | 4.4 |
| uncertain(印章污点无字,不进指标) | 4 | 4.6 |
可比 196 条:|dy| 中位 0.0px、p90 0.0px。**按层**:body|easy 80/80、tail|easy 24/24、body|mid 45/45、seal|easy 10/10、jiazhu|easy 7/7 全 ok;tail|mid 14/15、body|hard 7/8、seal|mid 7/10(3 条 uncertain)。
两条不一致(图 `overlays/a_batch_nonok.png`,红=引擎,绿=金标):
1. `vol02:113:1:4`(老|莊,verdict=cand,金标 360 vs 引擎 400,差 40px):引擎在「莊」字上部切过去,把「莊」的顶部切进上格;**同时该列第 4 格只有 41px 高(period 113 的 0.36 倍),flags 为空——"矮格未报"**。
2. `vol02:129:8:20`(大|畜,moved,+4px):两条线都落在字缝里,几乎无影响。

## 成因分类与"批量改"结论
**A 批里没有可批量改的成因类**:196 条里只有 1 条真错(0.5%,上述矮格切进字)。为了不只看这一小批,我另用旧金标(vol02 老 touching-cuts 479 条,可比 305 条;按 `col_h` 剔除 112 条旧坐标)做了三个探针:
- **旧金标不一致条的"零墨走廊"探针**(`valley_probe.py`,101 条 |dy|>3):其中 **89 条金标与引擎都不在零墨走廊里**(真粘连,无谷可依,"理想位置"本身是判断,3–25px 的差多属人眼难分);同一走廊内仅 6 条。→ 不是"切在走廊边上"的系统问题。
- **朴素改法 1 失败**:把切点改到 ±8/15/25px 窗内行墨最小处——不一致条数 101→122/126/133(变好 11、变差 29–47)。
- **朴素改法 2 失败**:整体下移 δ 像素(旧金标 cand 类金标偏下 47 对偏上 16,看起来有系统偏)——δ=2 合计 200/305(基线 204),δ≥4 骤降;**没有常数偏移**。
- **全书矮格扫描**:vol02 29,916 个字格里,高<0.6×period 且 flags 为空、非 raised/sub 的只有 **3 个**(15:9 slot20 37px、113:1 slot4 41px、188:4 slot20 39px)——113:1:4 正是 A 批那条真错。

## 提案(不实现)
| # | 修什么 | 预计改善 | 风险/爆炸半径 |
|---|---|---|---|
| 1 | **不改 Step3 切线算法**:A 批 194/196 与金标一致,朴素改法都变差。 | — | — |
| 2 | **矮格预警(只在评测/gate 外挂)**:字格高<0.6×period 且无 flag 的 → 送审/记数。vol02 仅 3 格,含 A 批唯一真错。 | vol02 圈出 3 格(1 个已确认伤字);成本≈0 | 若进 `row_segment`/gate 的 triage 会让 row_segment 起产物过期;先放评测脚本,等下个有改动的窗口并入 |
| 3 | **Step3 回归 fixture**:把 A 批 196 条+旧金标可比条冻结(列图+现役切点+金标),仿 `tests/fixtures/colend`,之后改 `row_segment`/U-Net judge 阈值有尺子。 | 之后才敢改 Step3 | 零引擎风险(只加 fixture/测试) |
| 4 | 现役 U-Net judge(`cut_select.py`)在"cand 多候选、无谷"线上与人眼差 3–25px:**需要更多"该切哪"的金标**(含"人眼难分"标记)才能谈学习排序;A 批的 `ok` 太多(分层是按引擎难度抽的,仍 97% ok),说明难例在 A 批没抽够。建议下一批只抽 `cand`+无零墨走廊的线。 | 才有可批量改的类 | 只花人审(约 15 分钟/批) |

## 矮格预警 + 送审清单(Mila 10-11 17:05,放评测外挂,不碰 row_segment/triage)
`runt_cells.py <row_segment 目录>…`:字格(kind=char)高 <0.6×period、无 flag、非 raised/sub。只读产物。
- **vol02**(188 页/29,916 格):**3 格,叠图 `overlays/runt_cells_vol02.png` 目视全是切进字中间/多切一格**:`15:9 slot20`(高 37px,线从「元」下半穿过)、`113:1 slot4`(41px,A 批已确认伤字,「老|莊」)、`188:4 slot20`(39px,线从「足」下半穿过)。→ 送审清单。
- **vol04**(221 页/34,152 格):9 格——`127:7`(slot2/11/12/13/17/20,高 6–9px,period 89)是整列黑边的非文字列(书口/订口)被当文字列切成碎格,不是字格切错;`14:5 slot21` 空列末格(ink 0.02)、`196:2/196:8 slot21` 66px(末格)。
- **vol05**(188 页/28,212 格):4 格,全是 slot21 末格 49–67px;**vol07**(135 页/21,048 格):1 格(87:8 slot21,65px)。
- **末格(slot21)矮 0.43–0.6×period 共 8 例(vol04×3〔含空列末格 14:5〕、vol05×4、vol07×1)**,有墨(ink 0.07–0.27)、列里字格数 21–22;叠图 `overlays/runt_tail_slot21.png` 4 例看,削线似落在末字下部笔画附近,**需逐格人眼确认**才能判是否切错——vol02 无此类。**只记观察,不下结论。**

## 矮格复核包(10 格,Mila 10-11 17:20):`runt_review_10.md` / `.json`、`overlays/runt_review/*.png`
vol02 的 3 格 + 末格矮 7 格(8 例去掉空列末格 `vol04:14:5:21`)。cell_id 口径 `册:页:列:slot`;每格一张原图叠图(绿=被复核格上下沿,红=本列各格上沿)。**叠图上 vol04 196:2、196:8 的末格像是把末字(「三」「字」)的最下一笔单独切成了一格**(末字被分成两格),待人眼确认。生成:`runt_review_pack.py`。
**更正**:上文先前写的"末格矮共 7 例"是数错了,实为 8 例(含空列末格 14:5);进复核包的是 7 例。

## vol04 p127 c7 观察(Mila 17:20 问:有没有被排除)
**没有被排除**:`border_detect` line_index 里 p127 九列全是 `body`;`column_gate`/`row_segment_gate` 对 col7 都是 `admitted=True`(reject 为空),`row_segment` 切出 23 格(7 个 char、16 个 blank,其中 6 个 char 格高 6–9px)。该页(vol04 p127)是**盖着乾隆御览之宝印章的半页**(右 3 列有字,印章压在 5–8 列),5/6/8/9 列 `弹性 DP 无解`、4/7 列产出碎格——与 #318「切分链不认印章遮挡」同源,**不是书口/订口列**(我之前"书口/订口"的猜测不对,已改)。不改引擎。
