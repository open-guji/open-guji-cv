# 表格判官的训练

判官（`open_guji_cv/impl/table/one_char.py`）判一个框里是不是恰好一个字，`impl/table/cell_layout.py` 用它从几种切法里挑。

```bash
# 1. 出样本：dataset table/<书id>/pool/ 备选页的金标框＋现行候选里切对、切错的框。四个进程各跑一片
for i in 0 1 2 3; do OMP_NUM_THREADS=1 python scripts/table_judge/make_samples.py --gold <dataset> --images <图目录> --out <样本目录> --shard $i/4 --per-vol 55 & done
# 2. 训练（四核约十分钟）
python scripts/table_judge/train.py --samples <样本目录> --out models/table_one_char_vN/model.pt --epochs 8
```

- `--images`：按 `sha256/<前两位>/<sha>.png` 放的原图（金标 `input.image_sha256`）。
- 调参页、验收页在 `items.jsonl`，不在 `pool/`，所以不进训练；`pool/` 里 `skip` 的格也不用。
- 候选切法（`cell_layout.candidates`）改了，坏样本的样子跟着变，要重出样本重训。
- 换模型：放好文件 → `guji model registry` 重写表 → `guji model upload --execute` 传 R2 → 提交表。
