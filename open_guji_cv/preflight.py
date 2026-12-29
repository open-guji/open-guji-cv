"""`guji pipeline`／`guji step` 开跑前的依赖自检（GUJI-654）。

缺 torch、缺权重、缺 joblib 在引擎里都是**悄悄退回旧办法或整页失败**：产物照出，只打一条警告
（10-21 重跑 vol08：册配置开了 `shadow_veto`，没装 joblib，seed_admit 69 页全失败，pipeline 照样返回 0）。
这里在起跑前就把「这次要跑的步骤，本机缺什么」查出来，缺了直接拒跑（退出码 2）。
`--allow-missing-deps` 或环境变量 `GUJI_ALLOW_MISSING_DEPS=1` 放行（只提醒）。

只查**这次要跑的步骤用得上的**东西：只跑 Step1 的人不需要 torch。"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from .core.decide_names import ADMIT_STEP_ACTIVE

INSTALL_HINT = 'uv pip install -e ".[torch,dev,datastore,shadow,pdf]"（要控制台另装 guji-console）'


def _have(mod: str) -> bool:
    return importlib.util.find_spec(mod) is not None


def rare_index_problem() -> str | None:
    """罕见字索引能不能与发布版一致：字体档齐、本机规格算出的版本在已发布清单里（判据同 manager `ops/index_gate`）。

    缺字体时索引会用残缺字体现建、不报错，`rare_ref` 静默少认字（康熙候选包 5 格）。
    放在这里而不放进认字模块：认字模块的源码进步指纹与向量包版本号，改一行就让各书产物过期。"""
    from .core.font_files import missing
    gone = [i["path"] for i in missing() if i["path"].lower().endswith((".ttf", ".otf"))]
    if gone:
        return (f"缺 {len(gone)} 个字体档（如 {gone[0]}）：罕见字索引会用残缺字体现建，rare_ref 静默少认字。"
                f"先 `guji font fetch`（要读令牌）")
    from .clustering import cnn_candidates as cc
    from .clustering import emb_pack
    if not Path(cc.DEFAULT_CKPT).is_file():
        return None                                  # 缺权重另有一条
    spec = emb_pack.current_spec()
    if emb_pack.find(spec):
        return None
    return (f"罕见字索引版本对不上发布版：本机 {emb_pack.version_of(spec)}，已发布 "
            f"{', '.join(m['version'] for m in emb_pack.manifests()) or '无'}。"
            f"先 `guji font fetch`／`guji model fetch`")


def check(eng, steps: list[str]) -> list[str]:
    """返回缺的东西，一条一句人话；空表＝齐了。"""
    from .clustering import cnn_candidates as CNN
    from .seg.cut_select import DEFAULT_CKPT as JUDGE_CKPT
    out: list[str] = []
    if "row_segment" in steps and _params(eng, "row_segment", "cut_judge") in ("unet", "unet_f64"):
        if not _have("torch"):
            out.append("没装 torch：Step3 row_segment 的切点裁判（cut_judge=unet）会悄悄退回旧规则，产物和装了 torch 的不一样")
        elif not Path(JUDGE_CKPT).is_file():
            out.append(f"缺切点裁判权重 {JUDGE_CKPT}：Step3 会悄悄退回旧规则")
    if {"row_segment", "align_ref", "char_decide"} <= set(steps) and _params(eng, "row_segment", "stroke_moves") \
            and not _have("torch"):
        out.append("没装 torch：定字后的笔画归属第二遍出不了表，格界不会按整理本挪")
    msg = _cv2_version_mismatch(eng, steps)
    if msg:
        out.append(msg)
    cq = _params(eng, "cut_gate", "cell_quality") if ("cell_shrink" in steps or "cut_gate" in steps) else None
    if cq:
        from .gates import cell_quality as CQ
        why = CQ.unusable(cq)
        hold = (_params(eng, "cut_gate", "quality_hold_cell") or 0) > 0 or (_params(eng, "cut_gate", "quality_hold_col_n") or 0) > 0 \
            or bool(_params(eng, "cut_gate", "quality_hold_alt"))
        if why and hold:
            out.append(f"册配置开了 cut_gate.cell_quality={cq}，但{why}：出口闸字框质量分算不了（这一步会整页失败）")
        # 只打分不拦的配置（含缺省开）缺依赖时降级为未评，不报（cut_gate.quality_flags）
    if "line_ocr" in steps and not _have("paddleocr"):
        out.append("没装 paddleocr：自由版式 Step2-b line_ocr 跑不了，Step3 cell_cut 只用规则切字（装 `.[cpu]`）")
    if "rare_candidates" in steps:
        if not _have("torch"):
            out.append("没装 torch：Step5-b rare_candidates 没有 embedding 候选")
        elif not Path(CNN.DEFAULT_CKPT).is_file():
            out.append(f"缺识别权重 {CNN.DEFAULT_CKPT}：Step5-b 没有 embedding 候选")
    if "rare_candidates" in steps or ("glyph_candidate" in steps and _params(eng, "glyph_candidate", "enabled")):
        msg = rare_index_problem()
        if msg:
            out.append(msg)
    if "glyph_candidate" in steps and _params(eng, "glyph_candidate", "enabled"):
        # 3c 按图候选（12-08，CV0 定）：报的「r5 权重或全字表向量包不可用」就是这两样缺一，整步会整页失败、几十分钟后才知道。
        # 全字表包按 current_spec 找、与书无关（不是 12-03 说的按书字表索引）。
        msg = _glyph_candidate_missing()
        if msg:
            out.append(msg)
    if "glyph_ocr" in steps and _params(eng, "glyph_ocr", "enabled"):
        from .clustering import uni_ocr as UO
        if not _have("onnxruntime"):
            out.append("册配置开了 glyph_ocr，但没装 onnxruntime：3f 外部单字 OCR 会整页失败（装 `.[onnx]`）")
        elif not list(UO.model_dir().glob("model.onnx.part*")):
            out.append(f"缺外部 OCR 模型 {UO.model_dir()}/model.onnx.part*：3f 会整页失败（guji model fetch）")
    if ADMIT_STEP_ACTIVE in steps and _params(eng, ADMIT_STEP_ACTIVE, "shadow_veto"):
        gone = [m for m in ("joblib", "sklearn", "pandas") if not _have(m)]   # pandas：影子模型 scores 要（12-17 脉经 2 缺它，影子闸静默弃权）
        if gone:
            out.append(f"册配置开了 shadow_veto，但没装 {'、'.join(gone)}：Step7 seed_admit 会整页失败（装 `.[shadow]`）")
    msg = _glyph_db_missing(eng, steps)
    if msg:
        out.append(msg)
    msg = _glyph_db_stale(eng, steps)
    if msg:
        out.append(msg)
    if ADMIT_STEP_ACTIVE in steps and _params(eng, ADMIT_STEP_ACTIVE, "use_human_verdicts"):
        msg = _human_events_missing(_params(eng, ADMIT_STEP_ACTIVE, "db_path"))
        if msg:
            out.append(msg)
    return out


HARD_ALLOW_ENV = "GUJI_ALLOW_NO_CTX_LM"
"""放行 `check_hard` 的唯一开关（只提醒、照跑）。**`--allow-missing-deps`／`GUJI_ALLOW_MISSING_DEPS` 不放行这一类**。"""


def check_hard(eng, steps: list[str]) -> list[str]:
    """缺了就**不许降级**的依赖（2026-12-21 CV4，用户定：缺依赖直接报错停下，对所有书生效）。

    与 `check` 的区别：`--allow-missing-deps` 放不过去。起因：云端缺 transformers，4b 填空模型加载失败，
    `context_rank` 悄悄全记 ran=False、manager 现算候选悄悄只留图像序（`by` 带 noctx），汉书／后汉书／三国志／康熙字典／
    全唐文／脉经约 4.4 万条待审候选没有上下文排序，无人察觉。书层把对应开关关掉的不算缺依赖，这里只查**开着的**。
    返回缺的东西，一条一句人话；空表＝齐了。"""
    out: list[str] = []
    if "context_rank" in steps and _params(eng, "context_rank", "enabled"):
        msg = ctx_lm_problem()
        if msg:
            out.append(msg)
    if "context_layered" in steps and _params(eng, "context_layered", "enabled"):
        from .clustering import ctx_ngram
        if not ctx_ngram.index_path().is_file():
            out.append(f"4b 语料计数索引没取回（{ctx_ngram.REL_PATH}）：先 `guji model fetch`")
    if ADMIT_STEP_ACTIVE in steps:
        msg = _l2_encoder_problem(_l2_models(eng))
        if msg:
            out.append(msg)
    out.extend(_cand_ondemand_problems(eng, steps))
    if "context_decide" in steps:
        msg = corpus_problem(eng)
        if msg:
            out.append(msg)
    return out


def _cand_ondemand_problems(eng, steps: list[str]) -> list[str]:
    """3c 按需触发（glyph_candidate_late／glyph_final）的配置冲突（2026-12-22）：全格 3c 与按需二选一；
    读 3c 的开关（read_3c、align_ref.fuzzy_replace）只认全格；按需版要 glyph_analyzer 与 glyph_final 同开。"""
    out: list[str] = []
    late = "glyph_candidate_late" in steps and bool(_params(eng, "glyph_candidate_late", "enabled"))
    if not late:
        return out
    if _params(eng, "glyph_candidate", "enabled"):
        out.append("glyph_candidate（全格 3c）与 glyph_candidate_late（按需 3c）同时开着：二选一，按需书把 glyph_candidate.enabled 关掉")
    for sid in ("align_ref", "context_decide", ADMIT_STEP_ACTIVE):
        if _params(eng, sid, "read_3c"):
            out.append(f"{sid}.read_3c 开着，但本书用按需 3c（稀疏产物）：读 3c 的放行只认全格 3c，关掉 read_3c 或改回全格")
    if _params(eng, "align_ref", "fuzzy_replace"):
        out.append("align_ref.fuzzy_replace 开着会隐藏读 3c，本书用按需 3c（稀疏产物）：关掉 fuzzy_replace 或改回全格")
    if not _params(eng, "glyph_analyzer", "enabled"):
        out.append("glyph_candidate_late 开着但 glyph_analyzer 没开：按需候选没有地方并入")
    if not _params(eng, "glyph_final", "enabled"):
        out.append("glyph_candidate_late 开着但 glyph_final 没开：按需候选不会并进最终 cands")
    msg = _glyph_candidate_missing()
    if msg:
        out.append(msg)
    return out


def deps_status(eng, steps: list[str]) -> dict:
    """这次跑实际用到的文意依赖现状，写进 `_deps.json` 供事后排障（2026-12-22 CV4；不进指纹，不改任何判定）。
    `ctx_lm`＝4b 填空模型（context_rank 开着才查）；`l2`＝每个配了小头的字组 → 编码器来源与状态：
    `ok@<GUJI_CTX_ENCODER_DIR 或 name@rev>` ／ `unavailable:<原因>`；`off`＝这次没用到。"""
    import os
    out: dict = {"ctx_lm": "off", "l2": {}, "torch": None, "transformers": None, "encoder_dir": os.environ.get("GUJI_CTX_ENCODER_DIR")}
    for m in ("torch", "transformers"):
        try:
            out[m] = __import__(m).__version__
        except Exception:  # noqa: BLE001
            pass
    if "context_rank" in steps and _params(eng, "context_rank", "enabled"):
        from .clustering import ctx_fill
        msg = ctx_lm_problem()
        out["ctx_lm"] = f"unavailable:{msg}" if msg else f"ok@{ctx_fill.LM_NAME}@{ctx_fill.LM_REV}"
    if "context_decide" in steps:
        out["corpus"] = corpus_problem(eng) or "ok"
    if ADMIT_STEP_ACTIVE in steps or "glyph_match" in steps:
        out["glyph_db"] = glyph_db_state(eng)
    if ADMIT_STEP_ACTIVE in steps:
        import json
        from .groups import ctx_l2
        for g, path in sorted(_l2_models(eng).items()):
            try:
                enc = json.loads(Path(path).read_text(encoding="utf-8")).get("encoder") or {}
            except (OSError, ValueError, TypeError):
                continue
            key = (enc.get("name"), enc.get("revision"))
            if not key[0]:
                continue
            src = os.environ.get("GUJI_CTX_ENCODER_DIR") or f"{key[0]}@{key[1]}"
            out["l2"][g] = f"ok@{src}" if ctx_l2._encoder(*key) is not None else "unavailable:encoder_load_failed"
    return out


def glyph_db_state(eng=None) -> dict:
    """这次跑读到的字形库索引现状（`_deps.json` 的 `glyph_db`，评测对照用；CV4 2026-12-22）：
    `{"path", "exemplars"（glyph.db 里的刻例数，读不了／不存在＝None）, "fingerprint"（刻例 id 集合的 sha256 前 16 位，同 AB 自检）, "store_has_exemplars"（数据目录 glyph_store 里有没有刻例）}`。
    铁证通道（iron）、库匹配都靠它：库是空壳时这些通道悄悄不触发，两臂对照就成了「同一缺陷比同一缺陷」。"""
    import sqlite3
    from .core.workspace import glyph_db_path, glyph_store_path
    out: dict = {"path": None, "exemplars": None, "store_has_exemplars": False}
    try:
        ex = Path(glyph_store_path()) / "exemplars.jsonl"
        out["store_has_exemplars"] = ex.is_file() and ex.stat().st_size > 0
        db = _params(eng, ADMIT_STEP_ACTIVE, "db_path") if eng is not None else None
        db = Path(db) if db else Path(glyph_db_path())
        out["path"] = str(db)
        if db.is_file():
            with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as c:
                out["exemplars"] = c.execute("SELECT count(*) FROM exemplars").fetchone()[0]
                # 刻例指纹（A/B 自检 `eval/decide_bench/ab_guard` 用：证明两臂真读了不同的库）；失败不拦跑批
                try:
                    from .eval.decide_bench.ab_guard import sha_ids
                    out["fingerprint"] = sha_ids(f"{g}:{i}" for g, i in c.execute("SELECT glyph_id, instance_id FROM exemplars"))
                except Exception:  # noqa: BLE001
                    out["fingerprint"] = None
    except Exception:  # noqa: BLE001
        pass
    return out


def glyph_db_empty_problem() -> str | None:
    """评测（decide-bench／exp／pack 对照）专用：数据目录有刻例而 glyph.db 缺／空 → 一句人话；**不认 `GUJI_ALLOW_MISSING_GLYPH_DB`**
    （那个开关给空库新书用，评测拿它绕过就会让 iron／库匹配悄悄不触发，12-22 同一天两次「通道没触发却报 0 翻转」）。"""
    st = glyph_db_state()
    if st["store_has_exemplars"] and not st["exemplars"]:
        return (f"字形库索引 {st['path']} 缺或为空，而数据目录 glyph_store 里有刻例：评测对着空库跑，iron／库匹配不会触发、翻转数不可信。"
                "先 `guji db pull` 重建；评测不接受 GUJI_ALLOW_MISSING_GLYPH_DB 绕过")
    return None


def write_deps(eng, steps: list[str]) -> None:
    """把 `deps_status` 落到 `<产物根>/<册>/_deps.json`（尽力而为，写不了不拦跑批）。"""
    import json
    try:
        d = Path(eng.store.root) / eng.book.id
        d.mkdir(parents=True, exist_ok=True)
        (d / "_deps.json").write_text(json.dumps(deps_status(eng, steps), ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _prefer_local_encoder(key) -> None:
    """文意 L2 编码器与 4b 是同一份 SikuRoBERTa（bb25260d）。官方仓只有旧 .bin，新 torch（≥2.6 默认 weights_only）读不了，
    联网取就会 UnpicklingError、ctx_l2 整批悄悄弃权（2026-12-22 实测 torch 2.16／transformers 5.27）；R2 上有逐位相同的 safetensors 分片
    （`ctx_fill._local_dir()`）。没人设 `GUJI_CTX_ENCODER_DIR` 时指向它（只设本进程环境，子进程继承；权重逐位同，不改任何判定）。"""
    import os
    if os.environ.get("GUJI_CTX_ENCODER_DIR"):
        return
    from .clustering import ctx_fill
    if tuple(key) != (ctx_fill.LM_NAME, ctx_fill.LM_REV):
        return
    try:
        d = ctx_fill._local_dir()
    except Exception:  # noqa: BLE001 —— 分片没取回：照旧去联网取，取不到就报缺
        return
    if d is not None:
        os.environ["GUJI_CTX_ENCODER_DIR"] = str(d)


def _l2_models(eng) -> dict:
    """本书实际挂的文意 L2 小头 {组: 小头文件}：显式 `group_flow_models` 加上约定位置 `config/groups/l2model/<组>.json`
    （与 `seed_admit_groups._resolve_group_flow_paths` 同一解法，在副本上算，不动参数）。"""
    from . import steps as _s  # noqa: F401
    from .core.step import STEPS
    step = STEPS.get(ADMIT_STEP_ACTIVE)
    if step is None:
        return {}
    try:
        p = eng._params(step).model_copy()
        if getattr(p, "group_flow", None):
            from .steps.seed_admit_groups import _resolve_group_flow_paths
            _resolve_group_flow_paths(p)
        return dict(getattr(p, "group_flow_models", None) or {})
    except Exception:  # noqa: BLE001 —— 取不到就当没配，不因预检本身出错拦住别的书
        return {}


def corpus_problem(eng=None) -> str | None:
    """4b 的泛古籍语料（`corpus/external/*.txt`，按 sha 存 R2）缺了或与登记表（`config/corpus-registry.json`）不符 → 一句人话；齐了 None。

    起因（2026-12-22 CV4）：`context_decide` 缺这两份语料时**不报错**，n-gram 语言模型只剩本册整理本，margin／ctx_margin 全变，
    产物照出、只有 `corpus_fingerprint` 悄悄不同；册钉了语料库（`corpus: N`）的由 `require_pin_clean` 拦（`GUJI_CORPUS_DRIFT=warn` 会放过），
    没钉的册、开了 warn 的回放都拦不住（史記16 回放的基线缺语料，量出一格假的 审→放）。对所有书生效；只看用缺省泛语料目录的（测试自带小语料不查）。"""
    from .core import corpus_files as cf
    from .core.model_pack import _sha256
    from .steps.context_decide import ContextDecideParams
    if eng is not None:
        gdir = _params(eng, "context_decide", "general_corpus_dir")
        if gdir is not None and gdir != ContextDecideParams.model_fields["general_corpus_dir"].default:
            return None
    root = cf._root()
    bad: list[str] = []
    for it in cf.load_registry():
        rel = it["path"]
        if not rel.startswith("corpus/external/"):
            continue
        p = root / rel
        if not p.is_file():
            bad.append(f"{rel}（缺）")
        elif p.stat().st_size != it.get("size") or _sha256(p) != it.get("sha256"):
            bad.append(f"{rel}（内容与登记表不符）")
    if not bad:
        return None
    return ("4b 的泛古籍语料不齐：" + "、".join(bad) + "。缺了 4b 的语言模型只剩本册整理本，ctx margin 全变、产物照出且没人发现；"
            "先 `guji corpus fetch` 取回（需读令牌）")


def ctx_lm_problem() -> str | None:
    """4b 填空模型（SikuRoBERTa）真能加载吗；能返回 None，否则一句人话说缺什么。manager 现算候选（`guji pending cands`）同口径。"""
    miss = [m for m in ("torch", "transformers") if not _have(m)]
    if miss:
        return (f"没装 {'、'.join(miss)}：4b 填空模型（context_rank／待审卡候选的上下文排序）加载不了，"
                f"会悄悄退成只有图像序（装 `.[torch]`；确实不要 4b 就把 context_rank.enabled 关掉）")
    from .clustering import ctx_fill
    if ctx_fill.shared() is None:
        return (f"4b 填空模型 {ctx_fill.LM_NAME} 的权重取不到（models/ctx_siku_v1 分片没取回且联网拉官方仓失败）："
                "先 `guji model fetch`，或备好 HuggingFace 缓存")
    return None


def _l2_encoder_problem(models) -> str | None:
    """书层配了文意 L2 小头（`group_flow_models`）而编码器加载不了：ctx_l2 会整批悄悄弃权 `abstain:no_encoder`，
    己已巳／日曰等字组的文意判全部掉回人审。只查配了小头的书；小头文件读不出就跳过（缺文件由别处报）。"""
    if not models:
        return None
    miss = [m for m in ("torch", "transformers") if not _have(m)]
    if miss:
        return (f"书层配了文意 L2 小头（{'、'.join(sorted(models))}），但没装 {'、'.join(miss)}：ctx_l2 会整批悄悄弃权 abstain:no_encoder，"
                "字组文意判全部掉回人审（装 `.[torch]`；或设 GUJI_CV_L2_STRICT=1 让它报错）")
    import json
    from .groups import ctx_l2
    seen: set = set()
    for g, path in sorted(models.items()):
        try:
            enc = json.loads(Path(path).read_text(encoding="utf-8")).get("encoder") or {}
        except (OSError, ValueError, TypeError):
            continue
        key = (enc.get("name"), enc.get("revision"))
        if not key[0] or key in seen:
            continue
        seen.add(key)
        _prefer_local_encoder(key)
        if ctx_l2._encoder(*key) is None:
            return (f"文意 L2 编码器 {key[0]} 加载不了（{g} 组小头用它）：权重取不到或没网：ctx_l2 会整批悄悄弃权，"
                    "字组文意判全部掉回人审（备好 HuggingFace 缓存，或设 GUJI_CV_L2_STRICT=1）")
    return None


def _cv2_major() -> int | None:
    """本机 OpenCV 主版本；没装或读不出返回 None。"""
    try:
        import cv2
        return int(str(cv2.__version__).split(".")[0])
    except Exception:  # noqa: BLE001
        return None


def _cv2_version_mismatch(eng, steps: list[str]) -> str | None:
    """走了 cv2 浮点实现的步骤，OpenCV 主版本不是 5 就拒跑（cv#1098）。

    OpenCV 4.10 与 5.0 的 warpPerspective／remap／float32 resize 末位不同（2026-12-05 同图实测），
    列图差 1 级灰度，UNet 距离分量跟着差（全唐文 012:99:1 dis_unet 151/154），挤格判断翻转、同 commit 产物不同。
    `column_warp.det_warp`（缺省开）与 `row_segment.cut_judge: unet_f64`（缺省）走 numpy 双精度实现，
    与 OpenCV 版本无关，所以只在两者之一被写成旧行为（det_warp: false／cut_judge: unet）时才查。
    pyproject 钉了 `opencv-python-headless>=5.0,<5.1`；不是 5 说明这台机器没按锁装。"""
    legacy = []
    if "column_warp" in steps and _params(eng, "column_warp", "det_warp") is False:
        legacy.append("column_warp.det_warp=false")
    if "row_segment" in steps and _params(eng, "row_segment", "cut_judge") == "unet":
        legacy.append("row_segment.cut_judge=unet")
    if not legacy:
        return None
    major = _cv2_major()
    if major is None or major == 5:
        return None
    return (f"本机 OpenCV 主版本 {major}，不是执行机的 5.x，而这次要跑的步骤用了依赖 OpenCV 浮点实现的旧行为"
            f"（{'、'.join(legacy)}）：同 commit 的产物会和执行机不同（cv#1098）。按 uv.lock 装 opencv-python-headless 5.0.x，"
            "或把这两项改回缺省（det_warp 开、cut_judge: unet_f64，与 OpenCV 版本无关）")


def _glyph_db_missing(eng, steps: list[str]) -> str | None:
    """`GUJI_GLYPH_DB` 显式指向一个不存在的文件 → 拒跑（CV0 优化清单 12-08 第 9 项）。

    文件不存在时 `assert_db_not_silently_empty` 放行（全新工作区、单测临时库不算异常），
    下游打开时建出一个空库，整册「库里没有这个字」、放行 0，不报错（12-07 文渊阁沙箱借库首跑
    三起：宋史／明史、遼金元、新唐書）。只查用户**显式设了**环境变量的情形：没设时库路径
    按工作区解析，新书没库是正常的。确属要对着空库跑，设 `GUJI_ALLOW_MISSING_GLYPH_DB=1`。"""
    import os
    env = os.environ.get("GUJI_GLYPH_DB")
    if not env or os.environ.get("GUJI_ALLOW_MISSING_GLYPH_DB") == "1":
        return None
    if not any(s in steps for s in ("glyph_match", ADMIT_STEP_ACTIVE)):
        return None
    p = Path(env).expanduser()
    if p.is_file():
        return None
    return (f"GUJI_GLYPH_DB={env} 指向的字形库不存在：glyph_match／{ADMIT_STEP_ACTIVE} 会对着新建的空库跑，"
            "整册「库里没有这个字」、放行 0。借库沙箱先 `guji db pull` 建库再拷过去（或改指已有的 glyph.db）；"
            "确属要对着空库跑，设 GUJI_ALLOW_MISSING_GLYPH_DB=1")


def _glyph_db_stale(eng, steps: list[str]) -> str | None:
    """glyph.db 是派生索引，由数据目录的 `glyph_store/` 重建；字形库真源有刻例而 glyph.db 缺／0 字节／没有刻例 → 拒跑。

    2026-12-10 全唐文现网待审 lib_missing 的 100 格里 99 格库里其实 ≥3 例，且 detail 缺 own_has／all_zero 细分：
    收尾标签读到的是空壳 glyph.db（`lib_own`／`lib_split` 都是 None），库「缺字」是读不到库的假象。
    这类机器上 glyph_match 同样对着空壳跑，整册「库里没有这个字」。真新书（store 没刻例）不拦。
    `GUJI_ALLOW_MISSING_GLYPH_DB=1` 放行。"""
    import os
    if os.environ.get("GUJI_ALLOW_MISSING_GLYPH_DB") == "1":
        return None
    if not any(s in steps for s in ("glyph_match", ADMIT_STEP_ACTIVE)):
        return None
    from .core.workspace import glyph_db_path, glyph_store_path
    ex = Path(glyph_store_path()) / "exemplars.jsonl"
    try:
        if not ex.is_file() or ex.stat().st_size == 0:
            return None
    except OSError:
        return None
    db = _params(eng, ADMIT_STEP_ACTIVE, "db_path") if ADMIT_STEP_ACTIVE in steps else None
    db = Path(db) if db else Path(glyph_db_path())
    why = None
    if not db.is_file():
        why = "不存在"
    elif db.stat().st_size == 0:
        why = "是 0 字节空文件"
    else:
        import sqlite3
        try:
            with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as c:
                n = c.execute("SELECT count(*) FROM exemplars").fetchone()[0]
            if not n:
                why = "里面没有刻例"
        except sqlite3.Error as e:
            why = f"读不了（{type(e).__name__}）"
    if why is None:
        return None
    return (f"字形库索引 {db} {why}，而 {ex.parent} 里有刻例：glyph_match／{ADMIT_STEP_ACTIVE} 会对着空库跑，"
            "整册「库里没有这个字」、待审原因标成库缺字。先 `guji db pull`（或 `guji glyph-db rebuild --no-replay --store "
            f"{ex.parent}`）重建；确属要对着空库跑，设 GUJI_ALLOW_MISSING_GLYPH_DB=1")


def _human_events_missing(db_path) -> str | None:
    """字形库里有人裁、事件目录却不在 → 数据目录没指对，只在事件里的人裁会被机器通道顶掉（A24 2026-10-25）。

    `feedback.lookup.human_chars` 找不到事件目录静默返回空；殿本 vol06／vol10 沙箱重跑实测，
    只在事件里的人裁（H-M7-ctx-label-1022 等）88／68 格改由 match_ref 等放行，产物照出、没有报错。"""
    if not db_path or not Path(db_path).is_file():
        return None
    from .feedback.events import EventLog
    log = EventLog()
    ev = log.events_dir
    if ev.is_dir() or log.decisions_dir.is_dir():      # 单字决定 2026-12-12 起在 decisions/
        return None
    from .steps.seed_admit import _human_shapes
    n = len(_human_shapes(db_path))
    if not n:
        return None
    return (f"字形库有 {n} 条人裁，事件目录 {ev} 却不在：Step7 seed_admit 读不到只在事件里的人裁，"
            "会被机器通道放行顶掉（查 GUJI_DATA_HOME／GUJI_FEEDBACK_DIR／GUJI_WORKSPACE）")


def _params(eng, step_id: str, field: str):
    """某一步解析后的参数值（册 yaml、管线 yaml、`--params` 都算进去）；这一步不在管线里返回 None。"""
    from . import steps as _s  # noqa: F401 —— 确保 Step 已注册
    from .core.step import STEPS
    step = STEPS.get(step_id)
    if step is None:
        return None
    return getattr(eng._params(step), field, None)


def _glyph_candidate_missing() -> str | None:
    """3c glyph_candidate 要的两样：r5 CNN 权重（shared().available）与全字表向量包（load_current）。缺一返回人话。
    与 steps/glyph_candidate.py:_load 同一判据，所以预检通过＝那一步不会因它们报错。"""
    from .clustering import cnn_candidates as CNN
    from .clustering import emb_pack as EP
    if not CNN.shared().available:
        return f"开了 3c glyph_candidate，但缺 r5 CNN 权重 {CNN.DEFAULT_CKPT}（guji model fetch）：整步会整页失败"
    if EP.load_current(download=True) is None:
        return "开了 3c glyph_candidate，但本机没有现役规格的全字表向量包（guji cache pull-rare-index）：整步会整页失败"
    return None
