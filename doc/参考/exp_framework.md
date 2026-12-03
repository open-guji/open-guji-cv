# A/B 实验框架（`guji exp`）

overview#457（E1）。回答「这个开关开不开、对哪本书有效、会不会让别处回归」：两份（或几份）配置各跑各的输出目录，再统一比较，出一份能据以决定开关的报告。决定记进 [开关登记表.md](../开关登记表.md)。

代码在 `open_guji_cv/exp/`，命令在 guji-manager 的 `guji_manager/cli_exp.py`（2026-11-04 搬走）。框架是**外挂**，只用 `Engine(params=…)` 的调用方覆盖层和可改指的产物根，**不动任何 Step 模块和它的 `code_deps`**，不会让各书产物判过期。

## 一、怎么跑

```bash
guji exp run doc/exp/shadow_veto-vol05.yaml -w $WS --snapshot <快照产物根>
# 短写法（issue 原定）：每份 yaml 是一个变体，变体名取文件名
guji exp run --base A.yaml --var B.yaml --books vol02,vol04,vol05 --from seed_admit --snapshot … -w $WS
guji exp report <实验名> -w $WS          # 改了标签或判准后重出报告（只读产物）
guji exp list -w $WS
```

1. **准备上游**：快照（`guji snapshot` 出来的目录，或任何含 `<book>/<step>/` 的产物根）里 `from` 之前的各步**硬链接**到 `<exp>/_upstream/<book>/`（跨盘退回复制；`_manifest.jsonl` 一律复制），各变体共用一份。上游不跑，快照不写。
2. **每个变体**：`<exp>/<变体>/<book>/` 再从 `_upstream` 硬链接，然后 `Engine(params=评测口径∪变体覆盖)` 只跑 `from…to`。指纹照常判，同一实验再跑一次已新鲜的不重算（要重算加 `--force`）。
3. **护栏**：实验目录落在工作区 `products/`、仓内 `products/` 或快照之内，直接拒跑。

**并行**：seed_admit 没标页级并行，单进程每页十来秒。变体之间互不相干，可以各开一个进程（`--only <变体> --no-report`），都跑完再不带 `--only` 跑一次（全部新鲜、直接跳过）补齐 `exp.yaml` 并出报告。

**依赖**：变体开 `shadow_veto` 要装 `.[shadow]`（scikit-learn 版本须与模型训练时一致，见 `models/shadow_admit/*.json`）；seed_admit 要原图（切字块）和 `glyph.db`（`guji-cv glyph-db rebuild -w $WS`）。

## 二、目录

```
<工作区>/experiments/<实验名>/      # --root 可改
  exp.yaml            合并后的配置 + 代码版本 + 快照戳（各步 manifest 的哈希）+ 各变体跑批计数
  _upstream/<book>/   上游，只读
  A/<book>/<step>/    基线产物；B/…、C/… 同理
  labels.jsonl        本次用到的标签（合并后，一格一行，带 source/selection）
  labels_extra.jsonl  翻转格审查页收回的裁决
  report.json / report.md / charts/*.svg
  （上一级）mlflow.db、mlartifacts/  MLflow 账本与附件（装了 .[exp] 才有）
  flips/cards.jsonl, flips/review.html
```

## 三、实验 yaml

```yaml
name: shadow_veto-vol05
books: [vol05]
snapshot: /path/to/products        # 也可命令行 --snapshot
from: seed_admit                   # 第一个受影响的步
to: seed_admit                     # 报告目前只比 seed_admit 产物
pages: all                         # all（快照里有上游的页）| body | 页号表达式；报告总是正文/非正文分开
base: {}                           # 变体 A；省略 = 当前代码的默认参数
variants:
  B:
    params:
      seed_admit: {shadow_veto: true, shadow_conf: 0.8}
eval:
  use_human_verdicts: false        # 缺省就是 false
labels:
  - {source: human_events}                                          # <feedback>/events
  - {source: vision, path: reports/vol05/看图结论.jsonl}             # 缺省 picked
  - {source: gold, path: /path/to/char-recognition/xxx/items.jsonl}  # 缺省 random（带 stratum 的 picked）
guardrails:
  - {metric: admit_err_rate, scope: body, op: "<=", ref: base}
  - {metric: review_rate, scope: body, op: "<=", ref: base, delta: 0.005}
  - {metric: flips.right_to_wrong, op: "==", value: 0}
bootstrap: 2000
seed: 0
```

- **参数名逐个对 Step 的 Params 校验**。pydantic 缺省会静默吞掉多余字段，开关名写错（或开关还在别的分支上，如 `juan_rule`）两边就跑成一样，这里直接报错。
- **`book_params`**：`keep`（缺省）时基线 = 书 yaml 现行的 `params:`，变体在它上面再覆盖；`ignore` 时基线 = 代码默认值。框架自己把「书 ∪ 评测口径 ∪ 变体」合好再交给引擎，并清空书级参数：引擎的书级覆盖只替换「仍是默认值」的字段，变体显式写回默认值（如 `shadow_veto: false`）会被书 yaml 改回去。实际参数逐变体逐册记在 `exp.yaml` 的 `effective_params` 和报告开头。
- **评测口径 `eval`** 对所有变体一样。`use_human_verdicts: false` 是为了去循环：Step7 会把人裁直接抄进产物，再拿同一批人裁考它没有意义（[step7_replay_eval.md](../4-定字/step7_replay_eval.md) §2）。它只在实验里关，不改 Step 的默认值。
- 判准里的 `metric`：`admit_rate`、`review_rate`、`excluded_rate`、`admit_err_rate`、`flips.<键>[.<子键>]`；`scope`：`body`（缺省）、`nonbody`、`all`；`ref: base` 加可选 `delta`，或 `value: 常数`。

## 四、标签与偏差

| `source` | 读哪里 | 缺省 `selection` |
|---|---|---|
| `human_events` | `<feedback>/events/*.jsonl` 里 `target.book` 是本册的（H 道批名不带册前缀），`actor=user` 的 seed_admit 格级 confirm/verdict，每格取最新 | 批名带抽检标记（`audit` 等，同 `eval_step7_replay.py`）→ `random`，其余 `picked` |
| `vision` | `看图结论.jsonl`（`feedback/vision.py` 的格式）| `picked` |
| `gold` | 金标分片 `items.jsonl`（`anchor` 定格，`expected.char`）| 带 `stratum` → `picked`，否则 `random` |

- 每个来源都可在 yaml 里写 `selection:` 覆盖。
- **错误率与它的区间只用 `random` 标签。** `picked` 是被挑过的样本（审查队列、请审单、vol04 那 163 个 wrong），只进翻转表和 McNemar 的「全部」档计数，报告里标 ⚠，不得当错率。
- 某层「放行且有 random 标签」的分母为 0 时，报告写「无检验力」，判准记「判不了」，不输出 0% 或 100%。
- 人裁通道（`provenance=human`）的格不进任何错率（循环）。
- 同一格多来源：human > gold > vision；真值不一致的列在报告的「来源冲突」里。
- 字对不对由 `match:` 定。缺省 `exact`：码位相同才算对，这是口径 A（忠于刻本原形，用户 10-07 定；同日用户再明确「异体码位放行算错」），刻本是「窺」而放行了异体码位「𥨖」就算错。`semantic`：异体等价（`VariantMap.semantic`）也算对，是 `eval_step7_replay.py` 的老口径。vol05 实测两种口径结论相反（overview#457）。

## 五、报告

`report.md` 每个变体对基线一节：

- **总体**：分正文、非正文（页型取 `border_detect_gate` 产物的 `page_type`；缺了记「页型未知」）、全部三档，各给放行率、送审率、排除率、放行错误率（random 标签，附 Wilson 区间）。差值的 95% CI 用**以页为簇的配对自助法**：两边用同一组重抽页，格在页内相关，按格重抽会把区间算窄。区间跨 0 标「与噪声不可分」。
- **分层**：按书（正文）、按通道（放行格数与 random 标签上的放行错）、按成因（送审格的 doubts 码）。
- **逐格翻转**：

  | 类型 | 含义 |
  |---|---|
  | 放行→送审 | 有标签的分「拦对」（基线那格是错的）和「误拦」 |
  | 送审→放行 | 有标签的分「放对」和「放错」 |
  | 两边放行、字不同 | 分 A对B错、A错B对、都错 |
  | A 对 B 错 | 有标签、基线不是放行错、变体是（新增放行错）|
  | A 错 B 对 | 有标签、基线是放行错、变体不是（含被拦回送审）|

  `report.json` 里有全部格号，md 只列前 20 格。
- **McNemar 精确检验**：对逐格的「放行错」指示做检验，分 random 和全部标签两档。
- **判准**：逐条给达标、不达标或判不了，末尾一句「判准 k/n 达标，开不开由人定」。
- **图**：`charts/<变体>-forest.svg`（各指标差值与 95% CI）、`charts/<变体>-channels.svg`（按通道放行格数），纯 SVG、零依赖，亮暗两套颜色，嵌在 report.md 里。

## 五·一、跨实验看板（MLflow）

用户 10-07 定：跨实验的记录与图表用 MLflow（完整版）。可选依赖：`uv pip install -e ".[exp]"`。不装照常出 `report.md`，只是不记账。

```bash
guji exp report <实验名> -w $WS          # 出报告时顺手记一份（--no-mlflow 不记）
guji exp ui -w $WS [--port 5000]         # 本地看板 http://127.0.0.1:5000
```

- **存储**：纯本地文件，不要服务器。`<实验根>/mlflow.db`（sqlite）加 `<实验根>/mlartifacts/`；设了 `MLFLOW_TRACKING_URI` 就用它。
- **MLflow 实验 = 我们的实验名**。每出一次报告记一个父 run（`<实验名> @ <code_rev>`），附件是 report.md/json、charts/、翻转审查页、exp.yaml、labels.jsonl。每个变体（基线也算）记一个子 run：
  - 参数：实际跑的参数，拍平成 `seed_admit.shadow_conf` 这样的键；
  - 指标：`body.admit_rate` 等各范围的放行率、送审率、排除率、放行错误率；非基线再加 `.diff`、`.ci_lo`、`.ci_hi`、`flips.*`、`guardrails.pass/fail/unknown`、`mcnemar.*.p`。
- 同一实验目录重出报告时，先删掉旧 run，看板上始终是最新一份。
- 在看板里勾几个子 run，用 Compare 看参数差异和指标对比图。跨实验对比时，按 tag `guji.books` 筛同一册。

## 六、翻转格抽样页

```bash
guji exp flips <实验名> sample -w $WS [--n 60]     # 分层抽样 → flips/cards.jsonl（id 冻住，--resample 才重抽）
guji exp flips <实验名> page -w $WS                # 出页；工作区有 char_patch 缓存就带字块图（--no-images 不带）
# 用 Artifact 发布（capabilities 带 artifact，见 skill review-artifact），人裁完 Artifact read 回来：
python .claude/skills/review-artifact/scripts/harvest_verdicts.py page.html -o v.jsonl
guji exp flips <实验名> harvest v.jsonl -w $WS     # → labels_extra.jsonl
guji exp report <实验名> -w $WS
```

- 卡上**不印哪边是基线、哪边是变体**，也不印通道与把握度。候选字打乱顺序，只问「这格是哪个字」，另给「都不对」「切坏/非字」「拿不准」三档。
- 每层（变体 × 翻转类型）按大小比例抽，每层至少 5 格，记 `stratum_weight`。
- 已有标签的格不出题。
- 收回的裁决记 `source=human, selection=picked`，只写实验目录，**不写工作区 `feedback/`**。要落成正式人裁仍走 H 道的规矩。

## 六·一、影子开关的分层抽样（估全册错率）

翻转格是被挑出来的，外推不了全册。要估「全册放行错有多少、影子在各阈值下拦对／误拦几格」，用 `guji exp sample`（`open_guji_cv/exp/sample.py`）：

```bash
guji exp sample <实验名> scan  -w $WS     # 基线的每个放行格离线过一遍影子闸 → sample/shadow_scan.jsonl
guji exp sample <实验名> cards -w $WS --n 34   # 出题：影子不同意的层普查，同意层简单随机抽 n 格
#   不同意的格太多时加 --cap 35：超过 35 格的层改层内随机抽 35 格（记权重），估计按层折算（vol04：35+35+14+16=100）
guji exp sample <实验名> page  -w $WS     # 审查页（同翻转页的壳），用 Artifact 发布
guji exp sample <实验名> harvest v.jsonl -w $WS
guji exp sample <实验名> estimate -w $WS  # → sample/estimate.md
```

注意：子动作（scan/cards/…）要写在 `-w` 等选项之前。

- **分层**按影子闸自己的判定：`differs`／`differs_below_thr` 才算「不同意」，再按把握度分成 ≥0.8、0.5–0.8、<0.5 三层。己已巳在影子里合为一类，字面不同也算同意。
- **不同意的层全数出题**（一册只有几十格），得到的是精确数。已有人裁的格不再出题；只有看图结论（模型判）的格照样出题，因为口径 A 下要人认码位。
- **同意层简单随机抽**，标签记 `selection=random`、`stratum=agree`、`weight` = 层格数 ÷ 抽中格数。
- 估计表**不套线上的「异体弃权」**：按口径 A，异体码位放行算错，正是要量的东西。
- 随机层只抽几十格时区间很宽（0 错时 95% 上界约 3/n），报告里照实写。要把全册错误率估准，需要几百上千格随机标签。

## 六·二、粗校基准（M9 D6-5，GUJI-669）

专家的改动进 rc 之前，先在一份**冻结的**页与标签上量两个数：正文送审率变了多少；有标签的格里**新增错放**（基线对、变体错）有几格，必须为 0。设计见 `doc/design/M9-平台粗校-调研与总设计.md` D6 第 5 条，代码在 `open_guji_cv/exp/rough_bench.py`。

```bash
# 跑（现行代码对建库基线；要工作区与读令牌，快照包缺了自动从 R2 取到 <实验根>/_snapshot/）
python scripts/eval_rough_bench.py ../open-guji-dataset/rough-bench -w $WS --jobs 2
guji eval run rough_bench                          # 同上，走评测注册表
# 专家改动：变体 yaml 同 guji exp（params: {seed_admit: {…}}）；改切分的从更早的步起
python scripts/eval_rough_bench.py ../open-guji-dataset/rough-bench -w $WS --var B.yaml [--from row_segment]
# 重建一版（新的人裁要进基准时）
python scripts/rough_bench.py build --snapshot <各册 main 包取回的产物根>
```

- **基准**是测试集仓的 `rough-bench/`：`bench.yaml`（册、每册冻结的页、快照包标签、判准）、`items.jsonl`（冻结的标签，金标信封）、`report.json`（建库时现行代码的基线数）。
- **页**：每册正文页里，标签分最高的 16 页（人裁一格 3 分、看图一格 1 分）加其余正文页里按种子随机的 12 页。
- **标签**：人裁按绑定表对到快照的切分，`valid`／`rebound` 才收（只按锚框几何）；看图结论只收「快照这一格的现行字＝当时显示的字」的。批注 `[S8]` 开头的是出口随机抽样，记 `random`，其余都是 `picked`，只报计数。
- 跑法就是 `guji exp`：快照里 `from` 之前的步硬链接当上游，评测口径照旧关掉 `use_human_verdicts`（不拿人裁考它自己）。有变体时另出完整的 `guji exp` 报告。`pages` 可以按册给（`{vol05: [3, 9], …}`），基准就是这样传页的。
- 基准冻结后不跟着中心库变。新人裁要进基准就重建一版；旧版的数照旧可比。

## 六·三、新放行类别上线前的验收（降人审框架 R3，2026-11-05）

降人审漏斗里每开一类自动放行（新通道、放宽门槛、越过整理本的白名单组、只读文意裁定），上线前按 guji-manager `doc/01-粗校/降人审迭代框架.md` 第五节验：

1. **金标**：该书该类的用户标注，放 ai-team `domain/CV/质检/gold/<书>/<pending_reason>.tsv`（11-05 定，命令 `guji-manager iterate gold …`，见 manager `doc/01-粗校/轮报告与验收工具.md` 第二节）。这份 tsv 不是 `source: gold` 读的 `items.jsonl` 格式，用 `iterate gold` 自带的核对；金标只用来验，不进训练、不进提示词。放行子集要 0 错。
2. **独立盲读抽样**：从变体比基线多放的格里**随机**抽（标签记 `random`，才能算错率），量按放行格数：<100 抽 30，>300 抽 100，>1000 抽 200；要 0 错。报告给的 Wilson 上界就是这一条的读数（0/30 ≈ 10%，0/100 ≈ 3%）。
3. **越过整理本**的组逐书逐组单独抽 30 格，不拿别的书的结果顶。
4. 有错先收紧再测；上线后每轮滚动抽 30 格，「放行字变」或人裁丢失就停标 main。
5. 结论连同金标文件、抽样量写进 [开关登记表](../开关登记表.md) 的证据列。

## 七、已知限制

- 变体只能改参数，不能换代码。要比较两份代码（如 Y1 分支上的 `juan_rule`），等代码合 main，或另开一张卡做 `code: <git ref>` + `git worktree`。
- 报告只比 `seed_admit`。`to` 是更早的步时，`guji exp run` 照跑，但出报告会报错。
- 快照与事件的格号要同一次切分：快照比人裁旧或新，重切后格号会漂，对不上的标签记在「产物里找不到」。
- **重切再比 char_decide 之前，两臂都要先 `guji uid advance`**（CV2 12-03，#2544 踩到）：试跑出的新切分不进字格身份账，带 u 的人裁绑不回新格，会悄悄退回按框绑、丢掉一部分（#2544 第一次因此看到假的「少放行 28」）。从 cut／cell_shrink 等切分步起跑的开关 A/B，两臂各自 `uid advance` 后再重放 char_decide；只跑到切分步、或从 char_decide 起跑的不受影响。
