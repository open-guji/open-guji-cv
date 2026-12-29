# 表格格内读序的连写计数

`impl/table/read_order.py` 用：认出字以后，看哪种读法连得成话。

```bash
python scripts/table_order/build_pairs.py --gold <dataset 仓> --book-text <book-text 仓> --rev <提交> --out models/table_read_order_vN/pairs.npz
```

- 两份料：史記、漢書不含表格的各冊全文，表格金标 `table/<书>/pool/` 的格文（一次当五次）。`items.jsonl` 里的调参页、验收页不进来。
- 出现不到两次的字对不记；字先按异体归一。
- 换模型：放好文件 → `guji model registry` 重写表 → `guji model upload --execute` 传 R2 → 提交表，`TableOrderParams.pairs` 改名。
