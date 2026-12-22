# AI 钉受闸（CV4 2026-12-22，当日更正）

人裁通道（`channel=human`）里混着 AI 级钉（`evidence.pin_level=ai`，level=ai 的 confirm：「AI文意多数放行」「AI 看图」批等）。`evidence.pin_basis` 记事件自带的依据标记（`payload.basis`，如 `wenyi_majority`、`wenyi_2lu`；没有的不写）。

## 现行规则
1. **切分／字形类闸缺省不管 AI 钉**（`seed_admit_common.is_human_ruling(rec, cut=True)`，`GUJI_AI_PIN_GATED=1` 才开，量数用）。脉经册3/4/5/6 重放：开了以后退审 14 格，正确镜像看图全是对的钉，没有真错证据。
2. **第二证据闸**（`ai_pin_second_evidence`，缺省开）：AI 钉字没有库首位／整理本对位字／坐标对位字任一相同（归一后同才算）→ 退回待审，疑问码 `ai_pin_alone`，原因 X02（`vision_flag`），不新增原因码。**缺省只管夹注半格**（`ai_pin_second_scope=half`；`all` 整格也管）。`ai_pin_second_bases`（缺省空）列出的依据标记也算有证据。

## 为什么缺省只管半格
脉经册3/4/5/6 重放：人裁通道 AI 钉放行 543 格，无第二证据整格 17 格——正确镜像裁图看图 17/17 钉对；另有 47 格退审格（含两道闸，31∪52 格去重共 64 格）看图 56 对、8 拿不准（印章遮挡 3、页边 1、干千／屯／賣買／已己各 1）、0 明确钉错。半格无二证错 17.5% 另一线核，所以半格留。

## 教训
12-22 一度报「AI 钉全是钉错」是看图裁块没按右上原点镜像，见 guji-agent 特殊情况「裁图坐标右上原点-看图前先镜像」，公共函数 `plugins/guji/scripts/crop_cell.py`（带自检）。
