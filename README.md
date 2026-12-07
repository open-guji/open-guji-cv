# Open Guji CV

古籍书影逐字识别管线：把扫描图做成逐字带坐标的文本。

---

## 是什么

把一册古籍扫描图做成逐字带坐标的文本，分四大步：

1. **版面**（layout）：版框、界行、列与页型；
2. **切字**（cut）：每列切成一个个字格；
3. **识字**（read）：给每格出候选字（参校本对位、字形库、OCR 等）；
4. **定字**（decide）：合并证据定字，拿不准的送人审。

步骤、产物与参数的事实表见 [doc/README.md](doc/README.md)；介绍与教程见 Wiki（[wiki/Home.md](wiki/Home.md)）。

---

## 安装

### 前置要求

- Python 3.12（`pyproject.toml` 允许 ≥3.10，开发与执行机都用 3.12；代码须兼容 3.11，守卫 `tests/guards/test_py311_compat.py`）
- [uv](https://docs.astral.sh/uv/)（改代码时建环境用）

### 0.（只跑不改代码时）用发版附件安装，不必克隆整仓

每个 `vX.Y.Z` 的 [GitHub Release](https://github.com/open-guji/open-guji-cv/releases) 都挂了 wheel、资源包（`models/`、`config/`、`formats/`）、`install_release.py` 和 `SHA256SUMS`。把它们下到同一个目录后：

```bash
python install_release.py --dir <附件目录> [--extras cpu,datastore]
# 或在线：python install_release.py 0.5.9
```

语料走中心库（`guji db pull`）。**字体（`fonts/`）目前不在包里，`db pull` 也不取字体**：IDS 模板渲染（`groups/ids_parts.py`）和 `clustering/match.py` 缺字体时会静默变差，需自行把 `fonts/jigmo`、`iming`、`genmin` 放到 `open_guji_cv` 的上一级目录（或设 `GUJI_FONT_DIR`，对 match.py 无效）。要改代码才需要下面的克隆方式。

### 1. 克隆仓库并建虚拟环境

用 uv 建 `.venv`（Python 3.12）：

```bash
git clone https://github.com/open-guji/open-guji-cv.git
cd open-guji-cv
uv venv .venv --python 3.12 && uv pip install -e ".[torch,dev]"
```

整理一册书还要装 guji-manager（`uv pip install -e ../guji-manager`），要控制台再装 guji-console（`uv pip install -e ../guji-console`）。

### 2. 核对 opencv 版本（必须 5.0.x）

切分结果依赖 opencv 版本：4.10 和 5.0 跑出的 row_segment 产物不同（cv#1098）。执行机与 `uv.lock` 都用 `opencv-python-headless` 5.0.0.93，`pyproject.toml` 钉在 `>=5.0,<5.1`。
装了 paddle（`.[cpu]`／`.[gpu]`）的环境会顺带装上 `opencv-contrib-python` 4.x，把 headless 盖掉。装完一定核对：

```bash
python -c "import cv2; print(cv2.__version__)"   # 要 5.0.x
# 不是 5.0.x：卸掉 opencv-contrib-python / opencv-python，再装 opencv-python-headless
pip uninstall -y opencv-contrib-python opencv-python && pip install --force-reinstall "opencv-python-headless>=5.0,<5.1"
```

版本不对时本机切分结果和执行机对不上，本机干跑的对比不能作数。

---

## 快速开始

```bash
guji-cv pipeline guji_default <册> -w <工作区>                      # 四大步全跑
guji-cv pipeline guji_default <册> --from cut --to cut -w <工作区>   # 只跑一个大步
guji status <册> -w <工作区>                                         # 看各步进度
```

管线怎么选、各步做什么见 [wiki/管线全景.md](wiki/管线全景.md)。整册操作流程（新书启动、跑批、人审）见 [guji-manager](https://github.com/open-guji/guji-manager) 的文档与 Wiki。

---

## 版本与历史

- 版本号规则见 [`doc/版本号规矩.md`](doc/版本号规矩.md)（`vMAJOR.MINOR.PATCH`，git tag 名加 `cv-` 前缀，rc 仅用于窗口候选）。
- 基线 `v0.1.0`（tag `cv-v0.1.0`）= main `26657f84`。
- 历史于 2026-10-16 分 7 段重写，旧历史见备份分支 `archive/pre-compress-2026-10`（同树瘦身备份）和 Owen 的 bundle。

---

## 许可证

详见 [LICENSE](LICENSE)。
