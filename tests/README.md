# tests/ 怎么放、怎么跑

口径（测试只依赖本仓、只依赖 `tests/` 下冻结的数据）见 `conftest.py` 模块头与 `fixtures/README.md`；守卫在 `guards/`。

## 目录（清理 B3，2026-12-04）

测试按**被测代码**分在一层子目录里。步骤（`open_guji_cv/steps/`）的测试按四大步分，其余按包分：

| 目录 | 放什么 | 主要负责线 |
|---|---|---|
| `layout/` | 第一大步 版面：page_survey、invert_detect、border_detect、seal_detect | CV1 |
| `cut/` | 第二大步 切字：column_*、row_segment*、cell_shrink 等 | CV2 |
| `read/` | 第三大步 识字：glyph_*、rare_candidates、cell_traits | CV3 |
| `decide/` | 第四大步 定字：align_ref、context_*、cell_state、group_decision、char_decide（seed_admit*） | CV4 |
| `seg/` `impl/` | 切分原语库、各版式（keben／wenben／free…）与套书代码 | CV2 |
| `clustering/` `groups/` `hanzi/` `variants/` `gloss/` | 字形库与聚类、字组与形近字方法、汉字关系库 | CV3 |
| `core/` `cli/` `products/` `feedback/` `gates/` `eval/` `utils/` `datastore/` | 引擎与配置、命令行、产物格式、人裁事件、出口闸、评测、工具 | CV0 与各线 |
| `scripts/` | `scripts/` 下脚本的测试（`scripts/zhengli/` 已搬 guji-manager `tools/zhengli/`，其测试随之搬走） | 各脚本作者 |
| `e2e/` | 从冻结原图真跑几步的慢用例，自动带 `e2e` 标记 | CV0 |
| `guards/` | 守仓库本身：分层、测试卫生、配置登记、指纹与等价登记、文档生成、路径与 IO 纪律 | CV0 |

规矩（`guards/test_suite_hygiene.py` 守着）：

- 文件名全仓唯一（子目录没有 `__init__.py`）。新测试放进对应子目录，不放根下、不套第二层。
- 借别的测试文件里的造数函数直接 `from test_xxx import ...`；`conftest.py` 已把各子目录放进 `sys.path`。共用的造数放 `helpers.py`。
- 用 `Path(__file__)` 拼仓根时注意深度：子目录里的文件是 `Path(__file__).resolve().parents[2]`。

## 怎么跑

| 场景 | 命令 |
|---|---|
| 合 PR 前全套（`-s` 必须带） | `python -m pytest tests -s -p no:cacheprovider -n auto` |
| 改代码时快测（跳过 e2e） | `python -m pytest tests -s -p no:cacheprovider -n auto -m "not e2e"` |
| 某一大步 | `python -m pytest tests/cut -s -p no:cacheprovider` |
| 没有 R2 读令牌的机器（同 CI `cv 测试`） | `python -m pytest tests -s -p no:cacheprovider -n auto -m "not needs_r2"` |

标记：`e2e`（按目录自动标；另有几条不在 `e2e/` 下、从原图跑链的用例直接打了 `@pytest.mark.e2e`）、`needs_r2`（要 R2 上钉死的模型）、`real_sim_default`、`strict_4cd`，说明见 `pyproject.toml`。
