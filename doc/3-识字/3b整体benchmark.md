# 3b 形近字组整体 benchmark 与临时校准表

2026-11-28 CV3 建（形近字组整体方案第八、十一节 D「3b 整体」）。脚本头是细则：`scripts/build_near_bench.py`（冻结）、`scripts/eval_near.py`（评测、拟合临时校准）。

## 数据

open-guji-dataset `glyph-near/bench3b/`：

| 文件 | 内容 |
|---|---|
| `bench.json` | 每书：工作区 id、册（`role: test` 报数，`role: fit` 只给临时校准拟合）、钉死的产物包标签、3b 书配置写法的 `groups`、模型文件 sha256 与训练说明 |
| `<书>/<册>/cells.jsonl.gz` | 这一册**每一格**：3a 首位／判档／护栏／候选、标签（`seed_admit` 放行字与通道；人裁 `gold_char`）、被触发格的字块图路径 |
| `<书>/<册>/img/` | 被触发格的 `char_patch`（`.p.png`）与原图裁块（`.r.png`，只给 `patch: raw` 的方法） |
| `<书>/<册>/meta.json` | 包标签、出图 cv 版本、格数、触发数、标签数 |

- 标签：人裁优先；否则放行字，去掉 3b 方法自己的放行通道（`bench.json` `labels.circular_channels`）。
  挂在旧格号上的人裁不算（`eval_near.drift_src`，S12）：dataset `char-groups/labels/unified.jsonl` 的 `variant:*` 和不带 `~q` 的 `central:*` 只按「册:页:列:格」对，切分改过后多半落到别的字上（殿本 vol04 冻结的 3e 测试集 50 格里 18 格，11-29 看图核过），这些格退回放行字。3e 最小测试集挑格仍按「挂了任何人裁」（`pick`），跟冻结答案同一批格。
- `_guard` 的 `gap` 一路（3a 没判 same 的格）量太大，只数不冻图、不判。
- 模型文件不进数据集：`models/…` 在本仓，`config/groups/…` 读本书中心库数据目录（`guji db pull -w <工作区>`）。对不上钉的 sha256 照跑，报告里 `pin_ok: false`。

## 报告（`--out`）

`books.<书>.per_vol.<册>.groups.<组>`：`triggered`／`by_trigger`、`coverage.{silver,gold}`（标签字在组内的格被这组触发的比例）、
`methods.<方法>`：`scored`、`abstain_rate`、`labeled`、`acc`（判出字的格）、`labeled_abstain_rate`、`errors`（前 20）、`ms_per_cell`、
`repeat_equal`（同批格再打一遍是否逐位相同）、`calib.{ece,brier,version,temporary}`（有校准表时）。
刻例库方法（`book_knn`、`near_knn`）另有 `guard_only: true`、`test_in_lib`，见下「刻例库方法只当护栏」。
`per_vol.<册>.agreement`：方法两两、方法对 3a 首位、方法对标签的一致率。`models`：指纹、`model_sha`、sha256 与钉的是否一致。
`headline`：test 册每个「方法:组」一行（manager `guji eval run @near` 取数）。`methods_sha`：各书方法指纹。
`--calib-dir` 覆盖的校准表只记在 `models.<方法:组>.calib`，不进 `methods_sha`（指纹按数据目录里的模型文件算；表真放到模型旁时指纹才变）。
2026-11-28 三书基线与临时表清单见数据集 `glyph-near/bench3b/README.md`。

## 刻例库方法只当护栏（CV0 2026-12-01）

`book_knn`（各组）、`near_knn`（`_guard`）的刻例库是拿本书已放行格建的（`research/char_groups/*_knn_train.py`；near_knn 不收 human 通道，
book_knn 收），**建库时没有扣掉 test 册，库文件里也不记格 id 和册**，所以无法证明 test 册的格不在库里：这两类方法的判对率是结构性泄漏口径，
`use_human_verdicts`、`vis_ruling_skip_human` 一类开关都管不到。按册留出建库（test 册不入库、库文件记来源册）之前：

- 报告里这两类方法带 `guard_only: true`；`read-3b-near` 的 `组内误判` 照数它们，`判对`／`判出`／`准确率` 不算它们，`metrics.只当护栏的方法` 列出名字。
  它们的 `acc` 不得当精度对外引用。
- `test_in_lib`、`test_in_lib_how`（`eval_near.lib_leak`）：
  - 库文件带 `source` 段 → `how: "ids"`：被评格的 id 在库里的格数，另报 `lib_cells_from_vol`（库里来自这一册的格数，重切后 id 变了也数得到）。
  - 不带 → `how: "exact_patch"`：只能数字块图**原样在库里**的格（降维后到最近库格的距离 ≤ 0.001）。建库时的裁块与现在的字块图不同
    （重切、裁法不同）就数不到，是**下限，0 不等于干净**。2026-12-01 三书现役库实跑都是 0（全唐文 046／031、殿本 vol04／vol06；
    被评格到最近库格的距离分布与「库内格到最近另一库格」相同），即没查到「自己查自己」，但同册邻格、人裁放行格在库里的偏差仍在。
- **按册留出建库**（`research/char_groups/near_knn_train.py train`、`book_knn_train.py` 加 `--testset <dataset>/splits/testset.yaml --book <书id>`；
  book_knn 另加 `--exclude-human`，near_knn 的 collect 本来就不收人裁放行格）：清单里这本书 test 册、test 页的格不进库，库文件写 `source` 段
  （`knn-lib-source/1`：`ids` 与 bank 一一对应、`vols` 各册格数、`excluded` 扣了什么、`built`；`research/char_groups/lib_source.py`）。
  现役读口不读这一段，老库照用。**`guard_only` 只在库带 `source`、被评册一格都不在库里、且建库扣了人裁放行格时才取消**；
  评测用的库（按册留出建的）放 dataset `glyph-near/bench3b/libs/<书>/`，与中心库里的生产库分开（口径归 Q9 线程，基线重出后登记）。
- 宫官 `cnn_small` 不属于这一类：按册号 % 5 分 5 折，评某册用没见过该册的那一折（`fold_by: vol_mod`），test 册（01、04）没有进过给它打分的模型；
  只有校准表是全部留出概率一起拟合的（7,447 格里 test 册 188 格），剔掉重拟后 test 册 4 格的 p 变化超过 0.01、判字不变。

## 临时校准表（`--fit-calib DIR`）

- fit 册的 (正类原始分, 标签) 做保序回归（PAV，段值 `(正例+0.5)/(n+1)`），test 册报 holdout ECE（按册留出）。
- 至少 30 格、两类各 5 格才出表；不读校准表的方法（book_knn、near_knn）与已有正式表的（cnn_small 宫官）不出。
- 表是 `near-calib/1` 加 `version`、`temporary: true`、`fit_on`、`holdout`、`in_rate`（`{r, n, r_top, n_top, r_off, n_off}`：拟合册真字落在表能分的字里的比例，按 3a 候选首位在不在这些字里分档，收尾 `oog_norm` 用，见 [收尾产物.md](收尾产物.md)）；放到模型文件旁（`<去 .json>.calib.tmp.json`，模型目录里是 `calib.tmp.json`）生效：11-29 起临时表只用这个名字（CV0 批），cv ≤0.9.16 只读 `.calib.json`、不认 `temporary`，读不到它；新 cv 没有正式表时读临时表、一律当 temporary（只出 p_tmp）。`--fit-calib` 写的就是这个名字；`--calib-dir` 先找 `.calib.tmp.json`、再找旧名（11-28 冻结的 calib-tmp 是旧名）。
  收尾 `glyph_analyzer` 见 `temporary` 只写 `near[组].p_tmp`／`p_tmp_src`（`near:方法:组@版本~tmp`），
  **不进 `cands[].p`、`p_src`**——只给排序展示，不用于自动放行（Sheldon 11-28）。
- 放上线＝推到本书中心库 `config/groups/` 模型文件旁（改了模型目录指纹，3b 与收尾过期），要 Sheldon 批。

## 正式校准表（金标，`scripts/fit_near_calib_gold.py`）

2026-11-30 起。读 dataset `char-groups/gold/<组>`（定向金标，anchor 优先、卡上 split 优先，空的按册号奇偶：奇 dev、偶 test），
金标格按 `anchor.vol`＋`anchor.cell_at_cut` 对 bench3b 冻结格取字块图（对不上的记 `no_patch`，不现算）。
拟合＝fit 册触发格（金标覆盖 silver）＋金标 dev，PAV 出 `near-calib/1`、不带 `temporary`；同一批金标 test 格上
对照 原始分／临时表（`calib-tmp`）／现行正式表／新表，报准确率、ECE、Brier、高把握错（max(p,1−p)≥0.9 判错）。
准入（Sheldon 11-28）：test 组内金标 ≥30、两类在金标里各 ≥10、新表 test 高把握错 0；硬条件 decide-bench 放错 0 另跑。
`--write-calib DIR` 只写准入通过的组（`--write-all` 连没过的也写，只给 A/B 用）。正式表推中心库属外发，先经 CV0／Sheldon 同意。

## 命令

    # 冻结一册（GUJI_WORKSPACE 指书的工作区：产物根里是钉的包，原图、书级代码都在）
    PYTHONPATH=. python scripts/build_near_bench.py <dataset>/glyph-near/bench3b --book 995ejelvk0 --vol 046
    # 评测（＋拟合临时校准）
    PYTHONPATH=. python scripts/eval_near.py <dataset>/glyph-near/bench3b --out report.json [--fit-calib DIR] [--calib-dir DIR]
    guji eval run @near
    # 金标正式校准表与 A/B
    PYTHONPATH=. python scripts/fit_near_calib_gold.py <dataset> --data <数据目录根> --out gold.json [--write-calib DIR]
