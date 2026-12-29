# 表格判官的训练

判官（`open_guji_cv/impl/table/one_char.py`）判一个框里是不是恰好一个字，`impl/table/cell_layout.py` 用它从几种切法里挑。

```bash
# 1. 出样本：dataset table/<书id>/pool/ 备选页的金标框＋现行候选里切对、切错的框。三四个进程各跑一片
for i in 0 1 2; do OMP_NUM_THREADS=1 python scripts/table_judge/make_samples.py --gold <dataset> --images <图目录> --out <样本目录> --shard $i/3 --per-vol 55 --hard <现有判官> & done; wait
# 2. 训练（60 多万个样本四核约十分钟一轮；机器上别同时跑别的重活，会慢几倍）
python scripts/table_judge/train.py --samples <样本目录> --out models/table_one_char_vN/model.pt --epochs 4
```

- `--images`：按 `sha256/<前两位>/<sha>.png` 放的原图（金标 `input.image_sha256`）。
- `--hard`：坏样本一多半挑现有判官看走眼的。网络结构随代码走，旧结构的模型装不进来：改过结构的，先不带它训一版，再拿这一版带上它训第二版。
- `--init`：从已有的模型接着训，学习率降到四分之一。第二版就是先从头训 4 轮，再换一批难样本接着训 3 轮。
- `--only`、`--skip`、`--seed`：只出某几册、跳过某几页（留着看难页的分数）、换一批页。
- 留出样本上的准确率高不等于页上切得好：12-29 又接着训过一版（71 万个样本），留出 99.4%→99.6%，最挤的 13 页却从 81.3% 到 80.8%，没有用。选模型看调参页和难页的 `cell_read_ok`。
- 调参页、验收页在 `items.jsonl`，不在 `pool/`，所以不进训练；`pool/` 里 `skip` 的格也不用。
- 候选切法（`cell_layout.candidates`）改了，坏样本的样子跟着变，要重出样本重训。
- 换模型：放好文件 → `guji model registry` 重写表 → `guji model upload --execute` 传 R2 → 提交表。

## 小字形库

切完认一遍用的（`impl/table/reader.py`，参数 `table_chars.reader`）。字例取两部书正文已入库的字，每字聚成几个代表：

```bash
python scripts/table_judge/build_reader.py --glyphs <字例.npz> --gold <dataset> --net models/glyph_sim_wyg/model.pt --out models/table_reader_vN
```

- 字例.npz：`X`（归一成 64×64 的二值图，按位打包）、`y`（字）、`m`（`书id:冊:頁:…`）。从书文 char.json＋cord.json 取框、从原图裁，每字至多 40 例，先取表格所在的几册。
- 金标页上的字例自动去掉，免得考题混进教材。
- 改门槛（`LO`、`GAIN`、`SAY`）看调参页和备选页，别看验收页。

定字那步（`table_order.reader`）用的第二份，把表格金标的字块也收进来（`grow_reader.py`，验收页不收，最像别的字的字块不收）：

```bash
python scripts/table_judge/grow_reader.py --gold <dataset> --images <原图缓存> --cache <特征.pkl> --suspect <可疑.json> --out models/table_reader_v2
```

- 金标的调参页、备选页都在里头，拿它们量分会偏高。量某一册用 `--skip 988g3f0wsu:11` 另建一份不含这册的；验收页可以直接量。
- 切字那步（`table_chars.reader`）还用第一份：它的门槛是照第一份的分数定的，换第二份救 10 格坏 9 格，没有好处。
- `--suspect` 列出不收的字块，多半是书文录错或框切歪，拿去查金标。
