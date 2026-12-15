# 字体差异容忍训练实验（CV3，2026-12-15）

目的：让 r5 一类「字体模板↔刻本图」嵌入容忍刻本与字体的风格差异（史記／文渊阁书）。
做法：用本书字形库刻例（留出稀有金标字不进训练）与每字 8 个字体档渲染，做对比损失：
logit(刻例 i, 字 j) = max_f cos(E(刻例_i), E(渲染_{j,f}))/τ，批内含教师空间最近邻的硬负；
对未增广渲染加「与冻结 r5 嵌入的 L2」正则，防止字体模板空间漂走。BN 必须冻结（eval 模式），否则刻例批与渲染批混 BN 统计，损失不降。

环境变量：`EXP`（工作目录，放数据与权重）、`DS`（open-guji-dataset 仓根，要 char-candidates/）、`FULL=1`（评测用全字表 10.2 万字，缺省用 1.2 万子集）。

步骤：
1. `guji db pull -w <史記书仓>`；`python extract_sj.py 988g3f0wsu <书仓>/output/glyph.db $EXP/sj_ex.npz`
2. 基线：`python tol_base2.py`（r5 均值/取最大）
3. 训练：`python tol_train.py --steps 3000 --bs 64 --out $EXP/tol.pt --evalevery 500`
