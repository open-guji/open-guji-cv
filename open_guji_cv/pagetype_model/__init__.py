# -*- coding: utf-8 -*-
"""页型「正文/非正文」二分的学习模型（可选件，默认关；P1 道 2026-10-01）。

只能把页判成「非正文」让 border_detect 闸拦下，**绝不**升级；模型只在很有把握时才判非正文，
其余一律走现行规则（`classify_page_type`）。**离线工具，不进管线**：没有 Step 调它，只给
`scripts/pagetype_model_train.py` 与 `research/pagetype_model/` 用（判决闸 `gate.py` 无人调，2026-12 删）。代码分两块：

- `signals`：页级信号抽取（带版本号 `SIGNAL_VERSION`）；
- `model`：模型文件（元数据 + 指纹）读写（`core/model_override` 换缺省模型路径时也改它的 `DEFAULT_MODEL`）。
"""
