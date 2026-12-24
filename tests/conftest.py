# -*- coding: utf-8 -*-
"""测试的共享地基：**测试只依赖本仓库，且只依赖 `tests/` 下冻结的数据。**

## 为什么有这份文件（2026-09-20 用户定的口径）

这之前的测试大面积依赖三种仓外/仓内的**活数据**：

1. 隔壁的测试集仓 `../open-guji-dataset`（金标分片、rare-char 集）；
2. 某本书的工作区 `GUJI_WORKSPACE`（原图 `data_full/`、产物 `products/`、
   派生缓存 `cache/`、字形库 `output/glyph.db`）；
3. 引擎仓里会跟着跑批变的生产目录（`output/`、`corpus/`、`data/`）。

后果有两种，都很坏：
- **数据一变测试就红**——它们断言的是「当下这批产物长什么样」，不是代码行为；
- **数据不在就整条 skip**——云端一跑 94 条静默跳过，看着全绿，其实什么都没测。

所以现在的规矩是：

- **单元测试自己造数据**。产物都是 pydantic 模型，直接 `构造()` 就行，
  不要去扫 `products/` 看碰巧有什么。
- **要真图像的集成测试用 `tests/fixtures/` 里冻结的样本**（从 `data/` 复制过来的
  三张真页），**长期不动**；改 fixture 等于改所有用它的测试的输入。
- **任何测试都不读工作区、不读测试集仓、不读仓内生产目录**。
  `tests/guards/test_suite_hygiene.py` 是这条的守卫，会扫源码拦回去。

## 这份 conftest 提供什么

`_isolated_env`（autouse）把每条测试的起点钉死：清掉所有 `GUJI_*` 环境变量，
并把 `core.workspace` 的「仓内默认根」改指到本条测试的 tmp 目录——于是**忘了用
fixture 的测试会落到空目录，而不是悄悄读到本机跑批的真产物**。这正是老测试
在开发机上绿、在云端红（或反过来）的根源。

**例外：按 sha 钉死的 R2 文件**（用户 2026-11-04 定）。cv 仓的模型、字体、底库语料表搬出 git 以后，
cv 只带路径 → sha 表（`config/model-registry.json`、`font-registry.json`、`corpus-registry.json`），
`pytest_sessionstart` 发现缺文件就先从 R2 取回原位（要 `GUJI_DATA_TOKEN` 或 `_READ`）。内容按 sha 钉死，
和冻结数据一样不会变；取不到时标 `needs_r2` 的测试跳过、收尾打一行计数（12-12 用户定）；
设 `GUJI_TEST_STRICT_ENV=1`（发版机）则照常失败。影子模型与本机 scikit-learn 版本不符时 `shadow_model` 同理。

`ws` 给一个隔离的工作区（fixture 册配置 + 冻结原图 + 小语料，可写），
`keben_book` / `fixture_page` 是它上面的常用便利层。
"""

from __future__ import annotations

import shutil
import sys
from functools import lru_cache
from pathlib import Path

import pytest

#: 让子目录里的测试也能 `from helpers import ...`。pytest 只会把**测试文件自己
#: 所在的目录**塞进 sys.path（tests/clustering 那批拿不到 tests/），根 conftest
#: 最先被导入，在这儿补上。
sys.path.insert(0, str(Path(__file__).resolve().parent))
#: 测试按包／大步分在一层子目录里（tests/README.md）；有的测试借别的测试文件里的造数函数
#: （`from test_pair_shape import a_img`），各子目录也放进 sys.path，搬了目录照样 import 得到。
#: 测试文件名全仓唯一（tests/guards/test_suite_hygiene.py 守着），不会同名遮挡。
for _sub in sorted(Path(__file__).resolve().parent.iterdir()):
    if _sub.is_dir() and any(_sub.glob("test_*.py")) and str(_sub) not in sys.path:
        sys.path.append(str(_sub))

#: `tests/fixtures/` —— 冻结的测试数据。**只读**：测试要写就先 copy 到 tmp。
FIXTURES = Path(__file__).resolve().parent / "fixtures"
FIXTURE_WS = FIXTURES / "workspace"

#: 会改变路径解析的全部环境变量。autouse fixture 逐条清掉，保证「本机设了什么」
#: 不影响测试结果——2026-09-17 那次「本地绿、云端红」就是 `GUJI_WORKSPACE`
#: 只写在本机 `~/.bashrc` 里造成的。
GUJI_ENV_VARS = (
    "GUJI_WORKSPACE", "GUJI_GLYPH_DB", "GUJI_GLYPH_STORE", "GUJI_PRODUCTS_DIR",
    "GUJI_CACHE_DIR", "GUJI_BATCHES_DIR", "GUJI_EXCLUSIONS", "GUJI_FEEDBACK_DIR",
    "GUJI_VERDICTS_DIR", "GUJI_REPORTS_DIR", "GUJI_RAW_ROOT", "GUJI_REPO_ROOT",
    "GUJI_ALLOW_SAMPLE_DB", "GUJI_FONT_DIR", "GUJI_DATASET", "GUJI_CV_ROOT",
)


def pytest_sessionstart(session):
    """缺了表里的模型／字体／底库语料文件就先从 R2 取回（只在主进程做一次，xdist 的 worker 不重复取）。"""
    if hasattr(session.config, "workerinput"):
        return
    import os
    from open_guji_cv.ops import model_blobs as mb
    for kind in ("model", "font", "corpus"):
        if not mb._registry(kind)[1]:
            continue
        if not os.environ.get("GUJI_DATA_TOKEN") and os.environ.get("GUJI_DATA_TOKEN_READ"):
            os.environ["GUJI_DATA_TOKEN"] = os.environ["GUJI_DATA_TOKEN_READ"]
        try:
            r = mb.fetch_registry(kind)
            print(f"\n[conftest] {kind}：从 R2 取回 {r['placed']} 个文件", flush=True)
        except (Exception, SystemExit) as e:  # noqa: BLE001 —— 取不到（没令牌时 fetch 抛 SystemExit）：标了 needs_r2 的测试跳过（GUJI_TEST_STRICT_ENV=1 则失败）
            print(f"\n[conftest] ⚠️ 缺 {kind} 文件，从 R2 取回失败：{e}", flush=True)


def pytest_report_header(config):
    """表头打一行本机依赖检查（Book B9，12-05）：缺 torch／joblib 等时全套会出假红，一眼看出是环境问题。"""
    import importlib.util as _u
    spec = _u.spec_from_file_location("_check_test_env", Path(__file__).resolve().parents[1] / "scripts" / "check_test_env.py")
    mod = _u.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.summary_line()


_E2E_DIR = Path(__file__).resolve().parent / "e2e"


#: 设成 1 时，环境类缺件（R2 文件没取回、影子模型与本机 scikit-learn 版本不符）照常失败、不跳过。
#: 发版机、代合前「环境齐全」的全套要设它，免得缺件被跳过而看不出来（2026-12-12 用户定：平常云端跳过）。
STRICT_ENV_VAR = "GUJI_TEST_STRICT_ENV"


def _missing_r2_files() -> list[str]:
    """表里登记、本机还缺的 R2 文件（模型／字体／底库语料）。开跑前已尝试取回，这里只看取回后的结果。"""
    from open_guji_cv.ops import model_blobs as mb
    out: list[str] = []
    for kind in ("model", "font", "corpus"):
        try:
            out += [str(i.get("path")) for i in mb._registry(kind)[1]]
        except Exception as e:  # noqa: BLE001 —— 表都读不了，也算缺
            out.append(f"<{kind} 表读不了：{e}>")
    return out


def _shadow_model_unusable() -> str | None:
    """影子模型按固定 scikit-learn 版本训练（joblib 反序列化），本机版本对不上就用不了。返回原因，能用返回 None。"""
    import importlib.util as _u
    if _u.find_spec("joblib") is None or _u.find_spec("sklearn") is None:
        return None          # 缺件：相应测试自己 importorskip
    from open_guji_cv.shadow import model as sm
    if not Path(sm.DEFAULT_MODEL).exists():
        return None          # 缺文件：归 needs_r2 那条处理
    try:
        sm.load_model()
    except sm.ShadowModelError as e:
        return str(e)
    except Exception as e:  # noqa: BLE001
        return f"影子模型读不了：{e}"
    return None


def pytest_collection_modifyitems(config, items):
    """`tests/e2e/` 下的用例自动带 `e2e` 标记（从冻结原图真跑几步，单条几十秒）；快测用 `-m "not e2e"`。

    环境类缺件按条件跳过（2026-12-12 用户定「正常云端测试时不再跑」）：
    - `needs_r2`：表里的 R2 文件开跑前没取回（没令牌、网络不通）→ 跳过；
    - `shadow_model`：影子模型与本机 scikit-learn 大小版本不符 → 跳过。
    环境齐全时照常跑；设 `GUJI_TEST_STRICT_ENV=1` 则缺件照常失败（发版机用）。
    """
    import os
    for item in items:
        if _E2E_DIR in Path(str(item.fspath)).resolve().parents:
            item.add_marker(pytest.mark.e2e)
    if os.environ.get(STRICT_ENV_VAR) == "1":
        return
    r2_items = [it for it in items if it.get_closest_marker("needs_r2")]
    missing = _missing_r2_files() if r2_items else []
    if missing:
        skip = pytest.mark.skip(reason=f"环境：缺 R2 文件 {len(missing)} 个（如 {missing[0]}；没令牌或取回失败）"
                                       f"；设 {STRICT_ENV_VAR}=1 改为失败")
        for it in r2_items:
            it.add_marker(skip)
    sh_items = [it for it in items if it.get_closest_marker("shadow_model") and not missing]
    why = _shadow_model_unusable() if sh_items else None
    if why:
        skip = pytest.mark.skip(reason=f"环境：{why}；设 {STRICT_ENV_VAR}=1 改为失败")
        for it in sh_items:
            it.add_marker(skip)


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """收尾打一行：多少条因环境缺件被跳过，免得「全绿」里藏着没跑的。"""
    n = sum(1 for r in terminalreporter.stats.get("skipped", [])
            if isinstance(getattr(r, "longrepr", None), tuple) and "环境：" in str(r.longrepr[2]))
    if n:
        terminalreporter.write_line(f"⚠️ {n} 条因环境缺件跳过（R2 文件／影子模型版本）；"
                                    f"环境齐全再跑或设 {STRICT_ENV_VAR}=1 让它们失败", yellow=True)


@pytest.fixture(scope="session", autouse=True)
def _lenient_book_edition():
    """夹具小库不声明 meta.book_edition：关掉 admit_instance 的「无书 ID 拒写」。真实行为见专测。
    会话级（模块级夹具建库也在它之后）。"""
    from open_guji_cv.clustering.glyph_db import GlyphDB
    GlyphDB.require_book_edition = False
    yield
    GlyphDB.require_book_edition = True


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch, tmp_path):
    """每条测试都从「没有工作区、仓内默认根是空的」开始。

    第二件事比第一件要紧：`core.workspace` 在没有工作区时会退回 `REPO_ROOT/...`
    （`output/glyph.db`、`products/`、`cache/`…）。那些目录在开发机上装着真跑批
    的结果，测试读到就等于依赖了活数据，还会**往仓库里写**。这里把 `REPO_ROOT`
    指到本条测试专属的空目录，读得到的只有自己放进去的东西。
    """
    from open_guji_cv.core import workspace as W

    for k in GUJI_ENV_VARS:
        monkeypatch.delenv(k, raising=False)
    # 本机若设了 GUJI_DATA_TOKEN，训语言模型前会先去 R2 取现成的（datastore/packs.fetch_derived）——
    # 测试只依赖仓内数据、不连网，统一关掉
    monkeypatch.setenv("GUJI_DERIVED_FETCH", "0")
    monkeypatch.setenv("GUJI_AUTO_PACK", "0")       # 整册跑完自动存包（cli_v2._auto_pack）同理关掉
    monkeypatch.setenv("GUJI_ALLOW_MISSING_DEPS", "1")  # 起跑前依赖自检（ops/preflight.py）：云端没装 torch 也要能跑 pipeline 测试
    # 开跑前备模板索引（cli_v2._ensure_rare_index）会拿真 checkpoint 往 models/ 落 emb_*.npz，测试里关掉
    monkeypatch.setenv("GUJI_NO_RARE_INDEX_PREP", "1")
    # `--force` 在进程里设 GUJI_NO_REUSE=1（cli_v2.cmd_pipeline），不清会漏到后面的测试、关掉它们的格级复用
    monkeypatch.delenv("GUJI_NO_REUSE", raising=False)
    # 隔离环境里没有人裁事件目录：`lookup.human_chars` 缺目录会报错（生产防静默丢人裁），测试里放行；
    # 测报错本身的用例自己 delenv（tests/feedback/test_human_chars_lookup.py）
    monkeypatch.setenv("GUJI_ALLOW_NO_EVENTS", "1")
    # 来源三字段严格模式缺省开（2026-11-30）：大量测试直接 append 不带来源的裸事件，统一关掉；测严格模式的用例自己 setenv 打开
    monkeypatch.setenv("GUJI_PROVENANCE_STRICT", "0")
    monkeypatch.setenv("GUJI_OWNER_IDS", '{"member": [], "anon": ["ffffffffffffffff"]}')  # 假名单；真名单在仓外
    # 推库必须有操作人（cli_db.require_actor）；本机设没设 GUJI_ACTOR／USER 都不能影响测试。测拒推的用例自己 delenv
    monkeypatch.setenv("GUJI_ACTOR", "pytest")
    monkeypatch.setenv("GUJI_NO_ENSURE_MANAGER", "1")   # 整理脚本开工的 ensure_manager 别在测试里拉 main、重装本机的 guji-manager
    fake_repo = tmp_path / "_repo_default"
    fake_repo.mkdir(exist_ok=True)
    monkeypatch.setattr(W, "REPO_ROOT", fake_repo)
    # 工作区覆盖是 contextvar，跨测试不会自动还原（上一条测试抛在中途就留下了）。
    monkeypatch.setattr(W, "_WORKSPACE_OVERRIDE", type(W._WORKSPACE_OVERRIDE)(
        "guji_workspace", default=None))
    return fake_repo


def _copy_fixture_workspace(dst: Path) -> Path:
    """把 `tests/fixtures/workspace` 摆成一个可写的工作区。

    册配置与语料是小文本，直接复制；原图几百 KB 且只读，优先做符号链接，
    链接不了（Windows 无权限）再复制——两种情况下布局完全一样。
    """
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("books", "corpus"):
        shutil.copytree(FIXTURE_WS / name, dst / name)
    raw_src, raw_dst = FIXTURE_WS / "raw", dst / "raw"
    try:
        raw_dst.symlink_to(raw_src, target_is_directory=True)
    except (OSError, NotImplementedError):
        shutil.copytree(raw_src, raw_dst)
    return dst


@pytest.fixture
def ws(tmp_path, monkeypatch) -> Path:
    """一个隔离的工作区：fixture 册配置 + 冻结原图 + 小语料，产物/缓存从空开始。

    `GUJI_WORKSPACE` 指向它，所以 `load_book` / `products_root` / `cache_root`
    这些全都落在 tmp 里，跑完即弃。
    """
    root = _copy_fixture_workspace(tmp_path / "ws")
    monkeypatch.setenv("GUJI_WORKSPACE", str(root))
    return root


@pytest.fixture
def keben_book(ws):
    """fixture 册「keben」：八列二十一字的刻本半页，配着三张真页。"""
    from open_guji_cv.core.book import load_book

    return load_book("keben")


@pytest.fixture
def fixture_page_path() -> Path:
    """冻结样页 1 的路径（**只读**，别往这儿写）。"""
    return FIXTURE_WS / "raw" / "keben" / "1.png"


@pytest.fixture
def fixture_page(fixture_page_path) -> "object":
    """冻结样页 1 的灰度图（真扫描件，带双层版框与界行）。"""
    import cv2

    img = cv2.imread(str(fixture_page_path), cv2.IMREAD_GRAYSCALE)
    assert img is not None, f"读不到冻结样页：{fixture_page_path}"
    return img


@pytest.fixture
def repo_root() -> Path:
    """引擎仓真根——只给「扫自己的源码」这类测试用（守卫测试、打包检查），
    **不要**拿它去读 `output/` / `products/` / `data/` 这些会变的目录。"""
    return Path(__file__).resolve().parent.parent


#: 仓内那些**跑批会动**的目录。测试往里写东西 = 污染工作副本，读它 = 依赖活数据。
#: `corpus/` 之所以在列，是因为 `context_decide` 会在 `corpus/external/` 下落一份
#: 22 MB 的 LM 缓存——2026-09-20 实测，一条全链用例因此从 5 秒变成跑不完，
#: 而且 `git status` 看不见（那个缓存在 .gitignore 里）。
VOLATILE_REPO_DIRS = ("output", "products", "cache", "corpus", "runs", "reports",
                      "review", "precleaned", "glyph_store")

_REPO = Path(__file__).resolve().parent.parent


def _volatile_snapshot() -> dict[str, tuple[int, float]]:
    """仓内易变目录的 {路径: (大小, mtime)}。只扫这几个目录，几毫秒。"""
    snap: dict[str, tuple[int, float]] = {}
    for name in VOLATILE_REPO_DIRS:
        d = _REPO / name
        if not d.is_dir():
            continue
        for p in d.rglob("*"):
            if p.is_file():
                try:
                    st = p.stat()
                except OSError:
                    continue
                snap[str(p)] = (st.st_size, st.st_mtime)
    return snap


@pytest.fixture(scope="session", autouse=True)
def _no_writes_into_the_repo():
    """跑完之后仓内那几个易变目录必须**逐字节没动过**。

    `_isolated_env` 已经把 `core.workspace` 的默认根挪到 tmp，但那拦不住**绕过
    workspace 的路径**——`ContextDecideParams.general_corpus_dir` 缺省是
    `"corpus/external"`，按 cwd 解析，于是一条全链用例在仓里写下 22 MB 缓存，
    `.gitignore` 还把它藏了起来。静态扫源码看不出这种（路径来自生产默认值，
    不在测试代码里），所以这里在运行期兜一道。

    ⚠️ 只报**新增/改动**，不报删除：有的用例会清自己造的临时文件。
    """
    before = _volatile_snapshot()
    yield
    after = _volatile_snapshot()
    added = sorted(set(after) - set(before))
    changed = sorted(k for k in set(after) & set(before) if after[k] != before[k])
    bad = [f"新增 {p}" for p in added[:10]] + [f"改动 {p}" for p in changed[:10]]
    assert not bad, (
        "测试往仓内易变目录写了东西——那既污染工作副本，也说明它在依赖活数据：\n"
        + "\n".join(bad)
        + f"\n（共新增 {len(added)} / 改动 {len(changed)}）")


#: `models/`：CNN checkpoint（`best.pt`，入库）+ embedding/GW 模板索引缓存
#: （`emb_*.npz`/`gw_*.npz`，gitignore，可由字体/真刻例现算重建，服务器上会
#: 累积到几百 MB，是生产资产，故不并进 `VOLATILE_REPO_DIRS`——那批检查
#: 「新增+改动」，这里**只查新增**）。新出现的 `emb_*.npz`/`gw_*.npz` 是真问题：
#: 测试拿真实 `DEFAULT_CKPT` 对某个测试小字表（"一二三十土王"/"諭論俞" 这类到处
#: 复用的测试字表）建索引，会把结果落进生产缓存目录，跟真书的索引混在一起
#: （2026-09-27，K 引擎卡手 #54 cross 单；2026-09-28 排查发现不止一处，见
#: `cnn_test_ckpt` fixture，任务书-R-rare前向去重与测试隔离）。
MODELS_DIR = _REPO / "models"


def _models_snapshot() -> set[str]:
    if not MODELS_DIR.is_dir():
        return set()
    return {str(p) for p in MODELS_DIR.rglob("*") if p.is_file()}


@pytest.fixture(scope="session", autouse=True)
def _no_new_files_in_models():
    """跑完之后 `models/` 不许多出文件——理由见上面 `MODELS_DIR` 处的注释。

    只查新增，不查改动：这里不像 `VOLATILE_REPO_DIRS` 那样比对 mtime/size——
    `best.pt` 是入库的生产权重，没有测试应该改它，改了也该在别处先炸；这里
    单守「凭空多出一个文件」这一种情形。"""
    before = _models_snapshot()
    yield
    after = _models_snapshot()
    added = sorted(after - before)
    assert not added, (
        "测试往 models/（CNN checkpoint 与索引缓存目录）写了新文件——多半是拿"
        "真实 checkpoint 对某个测试小字表建了索引、落进了生产缓存目录，"
        "该测试要改用 `cnn_test_ckpt` fixture（tmp 拷贝）：\n"
        + "\n".join(f"新增 {p}" for p in added[:10])
        + f"\n（共新增 {len(added)}）")


@pytest.fixture(scope="session")
def cnn_test_ckpt(tmp_path_factory) -> Path:
    """CNN checkpoint 的会话级临时拷贝。

    需要真实前向的 `CnnCandidates` 测试用它代替 `shared()`/裸 `CnnCandidates()`/
    `cc.CnnCandidates(cc.DEFAULT_CKPT)`——`emb_topk`/`emb_topk_batch` 会把模板
    索引落盘到 `<ckpt 所在目录>/emb_*.npz`（`_gw_index` 同理落 `gw_*.npz`），
    直接用真实 `DEFAULT_CKPT` 会把测试小字表的索引写进真实
    `models/glyph_cnn_r5/`，与真书的索引混在一起（2026-09-28，任务书-R-rare
    前向去重与测试隔离）。`fingerprint()` 按内容算，候选结果与直接用真实路径
    逐位相同，只是落盘目录换了。没有 checkpoint 时原样返回真实路径——
    `.available` 会是 False，调用方本来就该跳过，不差这一次文件拷贝。"""
    from open_guji_cv.clustering.cnn_candidates import DEFAULT_CKPT
    if not DEFAULT_CKPT.exists():
        return DEFAULT_CKPT
    d = tmp_path_factory.mktemp("cnn_ckpt")
    p = d / "best.pt"
    p.write_bytes(DEFAULT_CKPT.read_bytes())
    return p


@pytest.fixture(scope="session", autouse=True)
def _cnn_shared_uses_tmp_ckpt(cnn_test_ckpt):
    """`cnn_candidates.shared()` 整场改绑到 `cnn_test_ckpt` 那份 tmp 拷贝。

    生产代码里有几条路不经测试之手就调 `shared()`：Step6b 组内定形
    （`clustering/variant_form.image_ranks_for`）、Step7 背书、rare 面板……
    它们对 2–4 个字的组内小字表现建 embedding 索引，落进 checkpoint 旁边。
    绑真实 `DEFAULT_CKPT` 时就落进 `models/glyph_cnn_r5/emb_*.npz`，
    `_no_new_files_in_models` 在会话收尾报错——报在**最后一条测试**头上
    （2026-10-25 是 `test_variants_query::test_load_reads_directed`，单跑全过，
    看着像测试互相干扰；真凶是 `test_seed_admit_variant_indirect` 的 𠮓/變）。
    指纹按内容算，结果与真实路径逐位相同，只是落盘目录换了。
    """
    from open_guji_cv.clustering import cnn_candidates as cc

    real = cc.shared
    patched = lru_cache(maxsize=1)(lambda ckpt=str(cnn_test_ckpt): cc.CnnCandidates(ckpt))
    cc.shared = patched
    try:
        yield
    finally:
        cc.shared = real


@pytest.fixture
def no_cnn(monkeypatch):
    """把 Step7 的 CNN 背书通道关掉（`cnn_candidates.shared().available=False`）。

    这条通道开不开取决于本机有没有装 torch、有没有 checkpoint——单测不能跟着环境变。
    2026-10-05 起（overview#407）通道开着时读不到字块会停页，只摆了 glyph_match 的单测
    在有 checkpoint 的机器上就会红；用这个夹具钉成「通道关」，与没装 torch 的环境一致。
    """
    from open_guji_cv.clustering import cnn_candidates

    class _Off:
        available = False

    monkeypatch.setattr(cnn_candidates, "shared", lambda *a, **k: _Off())


#: 2026-10-23 起缺省开的放行开关（sheldon 定「没问题的 feature 缺省开」）。老的单元测试是在
#: 「缺省全关」上造的数据（没字块图、没证人），测别的分支时要先把它们关回去；
#: 新缺省本身由 `test_seed_admit_defaults_on.py` 守。
SEED_ADMIT_SWITCHES_OFF = {"group_flow": (), "context_guard_diff": False, "context_guard_ref_blank": False,
                           "lane_witness3": False, "lane_coord": False,
                           # 2026-10-24 改缺省开的四个（A24）
                           "context_guard_ref_prefer": False, "rare_ref": False, "symbol_review": False,
                           "shadow_veto": False}


@pytest.fixture
def seed_admit_switches_off():
    from open_guji_cv.steps.seed_admit import SeedAdmitParams as P
    saved = {k: (P.model_fields[k].default, P.model_fields[k].default_factory) for k in SEED_ADMIT_SWITCHES_OFF}
    for k, v in SEED_ADMIT_SWITCHES_OFF.items():
        P.model_fields[k].default, P.model_fields[k].default_factory = v, None
    P.model_rebuild(force=True)
    # 书级铁证通道 `BookSpec.iron_gate`（dataclass）：改 `__init__` 的缺省值表
    import inspect
    from open_guji_cv.core.book import BookSpec
    init = BookSpec.__init__
    names = [n for n, q in inspect.signature(init).parameters.items() if q.default is not inspect.Parameter.empty]
    old_defaults = init.__defaults__
    if old_defaults is not None and "iron_gate" in names:
        d = list(old_defaults)
        d[names.index("iron_gate")] = False
        init.__defaults__ = tuple(d)
    try:
        yield
    finally:
        init.__defaults__ = old_defaults
        for k, (d, f) in saved.items():
            P.model_fields[k].default, P.model_fields[k].default_factory = d, f
        P.model_rebuild(force=True)


@pytest.fixture(autouse=True)
def _auto_4cd_products(request, monkeypatch):
    """收尾 `char_decide` 的必需上游 4c `cell_state`、4d `group_decision`（2026-11-28 缺省开，缺产物报错）。

    绝大多数收尾单元测试只造 glyph_match／align_ref／char_index 就直接跑收尾；这里在**测试里**把缺的这两份产物
    按真步骤现算补上（等价于从前收尾内联现算，测的语义不变）。要测「缺了报错」的测试加 `@pytest.mark.strict_4cd`。"""
    if request.node.get_closest_marker("strict_4cd"):
        return
    from open_guji_cv.core.step import STEPS, RunContext
    orig = RunContext.product

    def product(self, kind_id, page):
        if kind_id in ("cell_state", "group_decision") and not self.has_product(kind_id, page):
            return STEPS[kind_id].run_page(self, page)[kind_id]
        return orig(self, kind_id, page)
    monkeypatch.setattr(RunContext, "product", product)


@pytest.fixture(autouse=True)
def _sim_default_off(request, monkeypatch):
    """`glyph_match.sim_model` 2026-12-02 起缺省开通用底座（要权重 `models/glyph_sim_base_v1` 在本机）；造合成书的测试没有权重，
    也不是在测它，夹具把缺省关回去（＝改缺省前的行为）。manager `tests/from_cv` 借这份 conftest。
    要测真缺省的打 `@pytest.mark.real_sim_default`。"""
    if request.node.get_closest_marker("real_sim_default"):
        return
    from open_guji_cv.steps import glyph_match
    monkeypatch.setattr(glyph_match, "_SIM_DEFAULT_ON", False)


@pytest.fixture(autouse=True)
def _near_universal_off(request, monkeypatch):
    """`glyph_near.universal` 2026-12-05 起缺省开（79 个通用 flow_shape 组）；合成书的 3b 测试不是在测它，夹具关回去。
    要测真缺省的打 `@pytest.mark.real_near_universal`。manager `tests/from_cv` 借这份 conftest。"""
    if request.node.get_closest_marker("real_near_universal"):
        return
    from open_guji_cv.steps import glyph_near
    monkeypatch.setattr(glyph_near, "_UNIVERSAL_ON", False)
