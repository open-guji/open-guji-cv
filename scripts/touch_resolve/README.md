# touch_resolve — 粘连切点「先认后切」实验（非生产代码）

**性质**：实验脚本，`open_guji_cv/` 包不 import 这里的任何文件，管线与控制台也不依赖它。
只读生产产物（workspace 的 products / cache / glyph.db），不写产物、不改金标。
产出一律落 `out/`（已 gitignore，可由脚本重算）；合成数据与模型在 `D:\data\touch_synth\`（不进 git）。

**结论正本**：overview 仓 `项目进展/图片初步数字化/进度/Step3-逐字切分/05-高级切分算法.md`「实验记录」节。
**协作备忘**：`NOTES.md`（2026-09-13 两个会话并行写同一目录时的分工与命名约定）。

> 2027-01-01 清理：实验四到十七、v1／v3 U-Net、选择器、标注复核页等做完的实验脚本已删，只留训练与核对现役 U-Net 要用的。
> `NOTES.md` 是当时的实验记录，里面提到的脚本用 `git show 8dd53b92:scripts/touch_resolve/<名字>` 找回。

| 文件 | 作用 |
|---|---|
| `common.py` | 金标 → 当下产物对位、双格窗口、各切法 → 半字图、模板源（本书刻例 / 字体）、CNN 薄包装 |
| `exp1_hypothesis.py` | 实验一：识别 top-k 覆盖（产出后面评测要读的 `per_case.json`） |
| `gold_geometry.py` | 真实粘连点交错深度分布（校准合成器） |
| `templates.py` | 模板配准引擎（v2：(sx,sy) 缩放档 + 重叠罚）与像素归属、分模板贴合度 |
| `exp2_verify_partition.py` | 实验二：成对校验 |
| `exp3_partition_eval.py` `restrat.py` | 实验三：模板归属，err_px / blob 尺子；按 frame_ok 重分层 |
| `synth_pairs.py` | 合成粘连对生成器（干净格叠放，逐像素真值 + 字标签） |
| `train_partition_unet_v2.py` | 类别无关归属 U-Net（现役，`seg/cut_select.py` 用它的权重） |
| `verify_prod_judge.py` | 用与 RowSegmentStep 相同的入参在内存里核对生产判官 |

跑法：一律从仓根用 `.venv` 启动，例如 `.venv/Scripts/python scripts/touch_resolve/exp1_hypothesis.py`
（`Recognizer()` 依赖 CNN 检查点的相对路径）。实验依赖 `out/exp1/per_case.json`（识别 top-k）与
`out/frame_ok.json`（金标坐标系一致的 601 条），先跑 `exp1_hypothesis.py` 与 `restrat.py`。
