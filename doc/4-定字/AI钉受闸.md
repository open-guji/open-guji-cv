# AI 钉受闸（CV4 2026-12-22）

人裁通道（`channel=human`）里混着 AI 级钉（`evidence.pin_level=ai`，level=ai 的 confirm：「AI文意多数放行」「AI 看图」批等），此前一律当人裁、跳过所有收紧闸（约 64 处 `provenance/channel == human` 的判断）。

## 两件事
1. **切分／字形类闸管 AI 钉**（`seed_admit_common.is_human_ruling(rec, cut=True)`）：`_jiazhu_uneven`、`_symbol_*`、`_seal_blank_flip`、`_seg_box`、`_flat_bar`、`table_hold`、`alt_noref`、`_foreign_hold`、`_ink_mark`、`_stroke_veto`、`_shadow_veto`、并格闸。AI 文意看不到这些；真人裁（`pin_level` 为 human／无字段）豁免不变。`GUJI_AI_PIN_GATED=0` 关（量数用）。
2. **第二证据闸**（`ai_pin_second_evidence`，缺省开）：AI 钉字没有库首位／整理本对位字／坐标对位字任一相同（归一后同才算；己已巳、日曰等文意字组不豁免）→ 退回待审，疑问码 `ai_pin_alone`，原因 X02（`vision_flag`，不新增原因码）。整格半格同口径。

形近／异体／分差类闸（`near_agree_pass`、`_near_pair_noref`、`_iron_near_pair`、`_variant_tie`、`_ref_diff_hold` 等）默认不管 AI 钉，避免退审→又判→又退循环。

## 数
脉经册 3／4／5／6（真实重放，`char_decide --force`）：人裁通道 AI 钉放行 543 格；切分／字形闸退 14 格，看图 14/14 钉错（空格被钉成字，或字被钉成别的字）；第二证据闸再退 17 格（含 己×2：5:22:6:2 图上是陽、5:54:4:14 空格），看图 17/17 钉错（空格补「上」等）。
