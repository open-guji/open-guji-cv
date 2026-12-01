# chuo 辶族（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 巡迎近迥迫述追退逆逋通造連進逸逾遁遇運遍過道違遜遞遠遣適遭遵遷選遺遼邁還邇邊；类型 **不同义**（`near`）；归 `SHAPE_GROUPS`；共用成员 yh xuan xun cp_shu4。
> 3b 看图方法 `handling.methods`：**book_knn flow_shape flow_solver.ids pair_clf group_disc**；文意 开、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids→ctx`（combine=first）。
> 处理方式备注：辶族：书级刻例近邻 book_knn（殿本、全唐文中心库有 config/groups/book_knn/chuo.json，4d 原本地现算；CV4 A3 回放 11-28 开 group_flow_near_from_3b 前补，CV3 定）；5a.2 字组看图判法 flow_shape（结构拆分 A4）
<!-- /登记表块 -->

## 字形差别
走之底加不同部件：通（甬）過（咼）遍（扁）迥（冋）遺（貴）遣（𠳋）逸（兔）遠（袁）邊（臱）……
走之底占了字的左下大半，整字比库形相似度在一族里紧咬（通0.960 迥0.953 過0.946 遇0.943），形近护栏拦下送审。

## 怎么判
方法数组：`composite(crop(0.25, 1.0, 0.0, 0.8) → hog)`（注册在 `groups/registry.py` 的 `SHAPE_GROUPS`）。
- 复核与门：补放须与整理本同字（`FlowSpec.lift_ref_agree`）；陪衬见总表
- 配置：`config/groups/chuo/` 下 ids_bank.json
- 模板库：殿本 vol04–20 已放行格（无疑问，每册每字 ≤4、每字 ≤30）

取右上框（x0.25–1、y0–0.8，避开走之底）做 HOG 一对多（48×48，λ=1，去邻格碎墨），门槛 0.65。补放须与整理本同字（同 men）。
遺還 与 yh 共用：点名排在 yh 之后。**逈 是 迥 的异体，不进组**（码位按刻形分，归异体对的对话）；𮞉 等稀见字只当陪衬。只补放，不复核。

## 试过的和负结果
- 2026-10-24 按册留出（组员格 870）：整字 48×48 0 错门槛 1.03（邊→選 0.84 高把握错，走之底把差别淹了）；整字 32×32 门槛 0.71 给字 29%；
  右上框 x0.25–1 y0–0.8 不设门槛错例最大 0.59（邊→選），0 错门槛取 0.65，给字约 355（41%）；框 x0.3–1 y0–0.75 更差。
- 逈 进库时 迥→逈 0.94 高把握错（两码位刻形都是 冋），剔出。
- 遣→遺 是最常见的错（遣 只 11 个模板），都在门槛下。

## 人工数据
- 无人裁；标签是已放行格的放行字。建库 `research/m7/glyph_expand/build_family.py chuo`，回放 `replay_family.py`。
- 训练集：dataset `char-groups/variant/chuo/`。

## 现状与待办
- 2026-10-24 回放 vol04–20 现有产物：进组 10 格，补放 0；8 格弃权（遍 逸 遣 等送审格判法把握不够）；1 格整理本缺位（vol20:272:6:9a 判 巡 0.98，没有整理本字），1 格不同（坐标对位 𮞉、判 迥）。
- 送审的 𮞉 3 格是 迥／迴 一类的异体，属异体对，不在本组。
- 2026-10-26（全册任务 03）：整理本作 𨕖 的送审格交新组 xuan 選𨕖（按刻形照录，见 xuan.md）。模板库扩到 vol02–99 试过：
  人裁留出更干净，但分差整体变小，回放比旧库少放 53 格已放行，净亏，不改。
- 2026-10-28（第 1 轮）：同 men，加文意第二路（`lift_ref_missing_ctx`），新增 `config/groups/chuo/{prompt.md,rules.yaml}`，默认 L3 组加 chuo。回放新放行 22 格，看图确认。
