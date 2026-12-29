"""Step 适配层。import 本包即注册全部 Step（KINDS 在 products.kinds 里先注册）。

怎么加一个新 Step
-----------------
1. 在 products/kinds/ 里声明它的产物种类（numeric 给 pydantic 模型，图像给 ProductKindSpec）；
2. 新建 steps/<id>.py：定义 params 模型、`StepSpec`（consumes / produces / version / code_deps），
   继承 `core.step.Step`，实现 `run_page`；产图像的再实现 `render`；
3. 在下面 import 它；共用的 Step 写进 pipelines/_skeleton.yaml，某套书专用的写进它那条链 yaml 的 `slots:`（合法拓扑位置）。

三条铁律：
- **不改算法只包壳**：run_page 里只调现有函数，参数从 `ctx.params_for(self)` 与 `ctx.book` 拿；
- **不写图像产物**：图像只 `ctx.cache.put`，并保证 `render` 能确定性再生；
- **改契约先改模型**：产物字段变了先改 kinds/，再升 spec.version。

不产出内容、只判定上一步产物够不够格进下一步的，是「闸」而不是 Step——
写在 `gates/` 里，见那个包的说明；不要写进这里、不要塞进 pipeline yaml。
"""

from ..products import kinds  # noqa: F401  —— 先注册产物种类
from . import params_hooks  # noqa: F401  —— 参数链里读步骤模块的五环登记进 core.step（清理 S2，core 不反向 import steps）
from . import page_survey  # noqa: F401  —— Step0 页面预检（任务卡 #54 第22条），排最前
from . import invert_detect  # noqa: F401  —— Step0 反色带候选（自动认＋送审，2026-10-22）
from . import seal_detect  # noqa: F401  —— 印章定位（印章系统化，2026-10-22；拓扑上紧跟 border_detect）
from . import (border_detect, column_warp, column_band, column_end, column_geometry, row_segment,  # noqa: F401
               cell_shrink, glyph_match, rare_candidates,
               context_decide, align_ref, seed_admit)
from . import row_segment_pins  # noqa: F401  —— row_segment 钉子过期判据，登记进 core.stale_hooks（不进 code_deps）
from . import char_decide_ruling_warn  # noqa: F401  —— char_decide 跳过时的裁定警告，登记进 core.stale_hooks.register_warn（只警告，不进 code_deps）
from . import cell_state  # noqa: F401  —— 第四步 4c 格况（2026-11-28，缺省关）
from . import group_decision  # noqa: F401  —— 第四步 4d 字组（2026-11-28，缺省关）
from . import glyph_near, glyph_ocr, glyph_candidate, cell_traits, glyph_vis, glyph_analyzer, context_layered, context_rank, glyph_candidate_late, glyph_final  # noqa: F401  —— 第三步重构：3b 形近字组、3c 按图候选、3d 其他特征、3e 看图大模型、收尾汇总（2026-11-27/28，缺省关）
from . import line_detect, column_crop, row_segment_runs  # noqa: F401  —— 现代印刷链（modern_body.yaml）
from . import table_chars  # noqa: F401  —— 表格页适配器（2026-12-22，缺省关、不在缺省管线）
from . import table_pre  # noqa: F401  —— 表格格放行前筛证据，只出证据（2026-12-22，缺省关、不在缺省管线）
from . import table_order  # noqa: F401  —— 表格格内读序，认出字以后重定（2026-12-29，缺省关、不在缺省管线）
from . import gap_detect  # noqa: F401  —— 无框抄本版式 plain（2026-12-15，HLM 己卯本）
from . import block_detect, column_trace, line_ocr, cell_cut, free_to_cells  # noqa: F401  —— 自由版式链（keben_free.yaml，2026-10-27；line_ocr 10-28）
from .. import gates  # noqa: F401  —— 闸挂在对应 Step 的 spec 上，必须晚于上面几行
