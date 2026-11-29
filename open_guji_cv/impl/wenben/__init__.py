"""写本组共用切分实现（文渊阁写本：史記、汉书；2026-11-29 用户定「写本共用切分代码放回 cv」，CV0 分派、CV2 实现）。

书配置（一般在组配置 wenyuange@3 里）写 `seg_impl: wenben` 打开：本包里的模块覆盖殿本缺省实现 `impl/keben` 里的同名模块
（`core/seg_set.IMPL_OVERLAYS`、`resolve`）；不写这个键的书（殿本、全唐文…）行为不变。书仓 `code/` 的覆盖仍优先。

来源：史記书仓 `code/` k28（汉书书仓 k1 与之逐字节相同），模块原样搬来：
- `roster_segment`：职名页、卷端题署列切分。卷题锚点书名改参数 `row_segment.roster_title_anchor`（空＝史記写法）；
- `roster_glyph`：职名页按字形库重切（与 `impl/keben/roster_glyph` 逐字节相同；留一份是为了史記指纹按原模块名记，见 `core/code_equiv.MOVED`）；
- `jiazhu_step`：雙行小注逐步切＋两行字数可不等（free_split）；
- `seal_ink`：大印下剔印泥、表中间空格位记空；
- `patch_clean`：发前清格；
- `follow_ref_hooks`：follow_ref 同族异体不当对手等钩子（原书仓 `follow_ref_rival.py`）。

史記指纹零差：`core/code_equiv.MOVED` 把这几个模块登记为从 `guji_book.shiji_wyg.*` 搬来，代码没再改时按原名、原哈希进指纹，
史記已出的册不过期。之后改这里的代码，史記、汉书一起过期——改前两本都要用样页（`samples.yaml`）对比。
"""
