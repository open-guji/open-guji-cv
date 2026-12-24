# AI 判「不对」否决读口（`not_a_char` level=ai）

2026-12-21，CV4，字貫册3 单横（一／二／丁）错放：机器放行 197 格，AI 整列复核判 63 格不是字仍放行（册4 182 格判坏 118）。
原因：`review-pages ingest --level ai` 对「不对」不写任何事件，放行闸也没有读口。

## 事件形状（不新增 kind）

```
kind = confirm，target.unit = cell，target.key = 格号（带锚框、u，同其它 AI 钉）
payload = {v: "not_a_char", shape: <被否的字>, level: "ai", channel: "llm", by: <审阅者>, source: "char_review", why: <AI 理由，可空>}
actor = model
```

`level` 必须是 `ai`（`events.event_level`）。**人裁的 `not_a_char`（level=human）走老路**：进排除名单、不进字形库、格消失。

## 读法（`feedback.lookup.human_chars(ai_veto=…)` ＋ `seed_admit._ai_veto_pass`）

- 同格（过绑定表后的现格）**最新一条**是 AI 的 `not_a_char`，其后没有更晚的钉／人裁：
  - 这格之前的 AI 钉、种子作废（不进 `human_chars` 返回值）；
  - 机器放行的一律退回待审：`doubts` 加 `vision_flag`（待审原因 **X02 `vision_flagged`「看图觉得不对」**，manager 按疑问码补，不新增原因码）与 `ai_not_a_char`；
    `evidence.ai_not_a_char = {event, shape, why, prev}`，`evidence.demoted_from.by = "ai_not_a_char"`；
  - 没放行的格也记疑问码（待审原因读得到）。
- **不当人裁、不进排除名单、不进字形库、不进金标**。AI 判错了，人审能放回。
- 人裁永远优先：同格已有人裁钉（level=human）、人跳过、人判无字的，不理 AI 否决；之后的人裁／AI 钉照常盖过它。人裁过的格（channel／provenance=human）与排除名单上的格不动。
- 不分书、不设开关：没有这类事件时产物逐字节不变。

## manager 侧必须跳过 AI 级的消费者（GM2）

`crop_exclude`（写排除名单）、`gold_add`（instances 金标 not_text）、`glyphdb_admit` 的撤票（withdraws）对 `not_a_char`／`damaged`／`figure` 一律只认 `event_level == "human"`；level=ai／machine 跳过。否则 AI 的否决会变成排除名单里的「人裁」、撤掉字形库里更早的人裁刻例。

测试：`tests/feedback/test_ai_veto.py`。
