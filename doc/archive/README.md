# doc/archive：已退役与过期的文档

这里放不再维护、只备查的文档。代码与数据退役后留在**存档分支**里，主线删掉；要取回用 `git checkout <分支> -- <路径>`。

| 存档分支 | 什么时候 | 里面有什么 |
|---|---|---|
| `archive/pre-cleanup-2026-10-06` | 2026-10-06 cv 大清理 | 根目录旧的跨书 `glyph_store/` 等（2026-12-04 查远端已没有这个分支） |
| `archive/pre-compress-2026-10` | 2026-10 | X1 实验 `steps/step6_signals.py` 等（见 `design/16-各步决策改学习模型-盘点.md` 末尾） |
| `archive/repo-cruft-2026-12` | 2026-12-04 cv 深度清理 B5 | `scripts/_from_overview/`、零引用的 `artifacts/` 快照与卡片、`research/` 实验目录（含 `colend_eval`、`dzg_struct_prior`、`y1_admit` 脚本）、若干散脚本；清单见 ai-team `domain/CV/规划/cv深度清理-B5出仓总表-2026-12-04.md` |
