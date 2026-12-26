"""decide-bench 一键跑分（CV4，2026-11-23）：冻结快照 → guji exp 只跑第四步（关人裁）→ score.py 按书报分＋翻转清单。

用法：
  python -m open_guji_cv.eval.decide_bench.run --shard <dataset>/decide-bench/small --ws 988g3f0wsu=<史記工作区> --ws 995ejelvk0=<…> --ws siku-zongmu=<…> \
      --work <工作目录> --name <这次的名字> [--params '{"seed_admit": {"xxx": 1}}'] [--against <上次 result.jsonl>] [--books 03,vol01]

- 不给 --params：只跑现行代码（变体 A），和 --against 比出翻转清单。
- 给 --params：A（现行）与 B（A＋这些参数）都跑，B 对 A 出翻转清单。
- 快照：<工作目录>/snap/<册> 没有就 `guji products pack fetch <册> --label <bench.yaml 的 pack> --to …`，取回后核 .pack.json 的 digest。
- 工作区要先备好（册配置、书仓 code/、模型、钉版字形库、原图）：见 dataset decide-bench/README.md「备工作区」。
- 跑时去掉 GUJI_ANTHROPIC_API_KEY／GUJI_LLM_ONLINE：文意 AI 只读裁定缓存，不在线问（结果才可复现）。
"""
import re
import argparse, json, os, subprocess, sys
from pathlib import Path
import yaml
from open_guji_cv.eval.decide_bench.guards_check import pinned_pages as _pinned_pages
from open_guji_cv.eval.decide_bench.eval_block import eval_block


def _group_pages(shard, wsid, vol, n):
    """金标里字属于形近字组的格最多的 N 页（确定性：格数降序、页号升序）；组里没格的页不选。
    另加回归例所在页（`_pinned_pages`，不占 N 个名额）。"""
    import collections
    from open_guji_cv.groups import near_registry as NR
    mem = {c for g in NR.load().groups.values() if g.registered for c in g.chars}
    cnt = collections.Counter()
    for line in open(Path(shard) / "items.jsonl", encoding="utf-8"):
        r = json.loads(line)
        an = r.get("anchor") or {}
        if an.get("ws") == wsid and str(an.get("book")) == str(vol) and (r.get("expected") or {}).get("char") in mem:
            cnt[an["page"]] += 1
    return sorted({p for p, _ in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:n]} | _pinned_pages(shard, wsid, vol))


def _gold_pages(shard, wsid, vol):
    """有 active 金标的页（金标稀疏的新册用，qtw-new）。"""
    pg = set()
    for line in open(Path(shard) / "items.jsonl", encoding="utf-8"):
        r = json.loads(line)
        an = r.get("anchor") or {}
        if an.get("ws") == wsid and str(an.get("book")) == str(vol) and r.get("status", "active") == "active":
            pg.add(an["page"])
    return sorted(pg)


_vn = lambda v: str(int(re.search(r"\d+", str(v)).group())) if re.search(r"\d+", str(v)) else str(v)   # 册号按数值比（11-27 册号位数统一）

ap = argparse.ArgumentParser()
ap.add_argument("--shard", required=True)
ap.add_argument("--ws", action="append", required=True, help="工作区id=工作区目录")
ap.add_argument("--work", required=True)
ap.add_argument("--name", required=True)
ap.add_argument("--params")
ap.add_argument("--params-a", help="变体 A 也加这些参数（对比「同一判法本地现算 vs 读 3b」这类，A 不能是现行空参数时用；要同时给 --params）")
ap.add_argument("--against")
ap.add_argument("--b-only", action="store_true", help="只跑 --params 的那个变体（不跑 A），产物当作 A 打分（guji bench ab decide 的 B 臂用，省一半耗时）")
ap.add_argument("--books")
ap.add_argument("--jobs", default="4")
ap.add_argument("--warm-cv", help="11-25 切字拆步前的 cv 检出（如 73133d89 的 worktree）：本工作目录缓存里没有某册字块图时，先用它跑一遍补字块")
ap.add_argument("--group-pages", type=int, default=0,
                help="只跑最多 N 页：挑金标字属于形近字组的格最多的页（按格数降序、页号升序，确定性抽样）；0＝全部页。字组 benchmark 用，单书压到 10 分钟内")
ap.add_argument("--gold-pages", action="store_true", help="只跑有金标（active）的页，页内整页照跑；金标稀疏的新册（全唐文 qtw-new）用，score 只对这些页打分")
ap.add_argument("--no-warm-check", action="store_true", help="cv≥#1952（dev 17888d4）后冻结包可直接跑，不再要求字块缓存/--warm-cv")
ap.add_argument("--guji", default=str(Path(sys.executable).with_name("guji")))
ap.add_argument("--strict-uid", action="store_true", help="身份账没覆盖现行切分的页（带 u 的无框人裁会悄悄丢）→ 跑完（评完分）才退出码 2；缺省只提醒并写 <工作目录>/uid_gaps-<名字>.json（CV0 12-03）。经 guji bench 跑时不传它，缺口页数进 metrics.uid_gap_pages 交可信门")
ap.add_argument("--allow-missing-deps", action="store_true", help="本机缺 torch／joblib／向量索引也照跑（只提醒；缺省拒跑，退出码 2）")
a = ap.parse_args()
from open_guji_cv.eval.decide_bench.env_check import optional_off_steps, require_deps, variant_problems, wants_glyph_candidate
require_deps(allow=a.allow_missing_deps, need_3c=wants_glyph_candidate(a.params, a.params_a))      # 缺件起跑就拒：不降级跑、不退回读快照里的旧产物（CV0 12-02）

shard, work = Path(a.shard), Path(a.work).resolve()
bench = yaml.safe_load(open(shard / "bench.yaml"))
wss = dict(s.split("=", 1) for s in a.ws)
want = {_vn(x) for x in a.books.split(",")} if a.books else None
here = Path(__file__).resolve().parent
env = {k: v for k, v in os.environ.items() if k not in ("GUJI_ANTHROPIC_API_KEY", "GUJI_LLM_ONLINE")}
# 冻结层自己的字块缓存 <工作目录>/cache/<工作区id>/<册>（键只按格号，和动态层／日常跑批或别的书同名册混用会互相覆盖）
env.setdefault("PYTHONIOENCODING", "utf-8"); env.setdefault("HF_HUB_OFFLINE", "1")
runs = {"A": [], "B": []}
#: bench 副本两段走（CV0／CV4 12-03）：manager 只在 bench 一次性副本上设 GUJI_BENCH_UID_ADVANCE=1（只写副本账、不 db sync）
_UID_TWO_STAGE = os.environ.get("GUJI_BENCH_UID_ADVANCE") == "1"
_replayed: dict = {}         # (exp 名, 变体) → 重放 char_decide 后的产物目录（打分读这里）


def _uid_two_stage(b, vol, ws, cfg, v, vroot, final):
    """现行代码跑完的这份产物 advance 进副本身份账（登现行状态），再只重放收尾步，返回重放后的产物目录。
    advance 前后对账：旧 u 接不上的（gone）里挂了裁定的记 uid_gone_ruled（真缺口），其余只记数；写 <工作目录>/uid_gone-<名字>.json。"""
    from open_guji_cv.core.workspace import feedback_root
    from open_guji_cv.eval.decide_bench.uid_cover import advance_delta, ledger_rows, ruled_refs
    _old_ws = os.environ.get("GUJI_WORKSPACE")
    os.environ["GUJI_WORKSPACE"] = str(ws)
    try:
        fb = feedback_root()
    finally:
        if _old_ws is None:
            os.environ.pop("GUJI_WORKSPACE", None)
        else:
            os.environ["GUJI_WORKSPACE"] = _old_ws
    led = Path(fb) / "uid" / f"{vol}.jsonl"
    if not led.is_file():
        return vroot                     # 这册没有身份账（不用 u）：不两段
    before = ledger_rows(led)
    _t0 = _time.monotonic()
    r = subprocess.run([a.guji, "uid", "advance", vol, "-w", str(ws), "--products", str(vroot.parent)],
                       env={**env, "GUJI_WORKSPACE": str(ws)}, cwd=ws, capture_output=True, text=True)
    _tick("uid_advance", _t0)
    if r.returncode != 0:
        raise SystemExit(f"✗ {b['ws']}/{vol} 变体 {v}：副本账 advance 失败（退出码 {r.returncode}），不往下评："
                         f"{(r.stderr or r.stdout).strip()[-400:]}")
    d = advance_delta(before, ledger_rows(led))
    refs = ruled_refs(fb, d["gone"], vol=vol)   # u 按册独立计数，只认这一册的裁定（脉经 1、2 册 u 大面积重叠）
    rec = {"gone": len(d["gone"]), "new": len(d["new"]),
           "ruled": [{"u": u, "page": d["gone"][u], "refs": refs[u]} for u in sorted(refs)]}
    gf = work / f"uid_gone-{a.name}.json"
    allg = json.loads(gf.read_text(encoding="utf-8")) if gf.exists() else {}
    allg[f"{b['ws']}/{vol}/{v}"] = rec
    gf.write_text(json.dumps(allg, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"▶ 副本账 advance {b['ws']}/{vol}/{v}：gone {rec['gone']}（挂裁定 {len(rec['ruled'])}）、new {rec['new']}", flush=True)
    # 只重放收尾步：上游取刚跑完的这份产物（exp 的快照＝这个变体的产物根），参数同这个变体
    name2 = f"{cfg['name']}-r{v}"
    cfg2 = {**cfg, "name": name2, "snapshot": str(vroot.parent), "from": final, "to": final}
    y2 = work / f"{name2}.yaml"
    y2.write_text(yaml.safe_dump(cfg2, allow_unicode=True))
    cmd2 = [a.guji, "exp", "run", str(y2), "-w", str(ws), "--root", str(work / "exp"), "--jobs", a.jobs,
            "--no-mlflow", "--no-report", "--only", v]
    print("▶ 重放收尾", " ".join(cmd2), flush=True)
    _t0 = _time.monotonic()
    subprocess.run(cmd2, check=True, env={**env, "GUJI_WORKSPACE": str(ws)}, cwd=ws)
    _tick("exp_replay", _t0)
    out = work / "exp" / name2 / v / vol
    _vp = {"A": a.params_a, "P": a.params_a, "B": a.params, "Q": a.params}.get(v)
    bad = variant_problems(out, final, optional_off_steps(json.loads(_vp) if _vp else {}))   # 没打开的可选步骤（如缺 r5 向量包的 3c）不算变体失败
    if bad:
        raise SystemExit(f"✗ 变体 {v}（{b['ws']}/{vol}）重放收尾判失败，不往下评：" + "；".join(bad))
    _replayed[(cfg["name"], v)] = out
    return out

def _uid_preflight(b, vol, ws, snap, from_step):
    """起跑前预检身份账（CV0 2026-12-08 性能复查）：起点在识字／定字（不重切）时，变体产物里的切分就是快照里的切分，
    两段走跑完才算出的 uid_gone_ruled 起跑前就定了。先在临时账副本上 advance 快照、对账，挂裁定的旧 u 接不上就直接停，
    不白跑 1–2 小时再被可信门判 failed（12-01～08 这类 bench 约 25 机时）。只在两段走（GUJI_BENCH_UID_ADVANCE=1）时做；
    起点在切字或更早、取不到 pipeline、这册没账、预检本身出错都跳过，照旧跑完由可信门判。"""
    if not _UID_TWO_STAGE or not from_step:
        return
    try:
        from open_guji_cv.core.decide_names import canonical_step
        from open_guji_cv.core.pipeline import load_pipeline
        stage = load_pipeline(bench.get("pipeline") or "keben_body_v2").stage_of(canonical_step(from_step))
    except Exception:  # noqa: BLE001 —— 判不了起点就不预检
        return
    if stage not in ("read", "decide"):
        return
    import shutil
    from open_guji_cv.core.workspace import feedback_root
    from open_guji_cv.eval.decide_bench.uid_cover import advance_delta, ledger_rows, ruled_refs
    _old_ws = os.environ.get("GUJI_WORKSPACE")
    os.environ["GUJI_WORKSPACE"] = str(ws)
    try:
        fb = Path(feedback_root())
    finally:
        if _old_ws is None:
            os.environ.pop("GUJI_WORKSPACE", None)
        else:
            os.environ["GUJI_WORKSPACE"] = _old_ws
    led = fb / "uid" / f"{vol}.jsonl"
    if not led.is_file():
        return
    tmp = work / "uid_preflight" / b["ws"]
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / "uid").mkdir(parents=True)
    shutil.copy2(led, tmp / "uid" / led.name)
    try:
        r = subprocess.run([a.guji, "uid", "advance", vol, "-w", str(ws), "--products", str(snap)],
                           env={**env, "GUJI_WORKSPACE": str(ws), "GUJI_FEEDBACK_DIR": str(tmp)}, cwd=ws,
                           capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            print(f"⚠ 身份账预检没跑成（advance 退出码 {r.returncode}），照旧跑：{(r.stderr or r.stdout).strip()[-300:]}", flush=True)
            return
        d = advance_delta(ledger_rows(led), ledger_rows(tmp / "uid" / led.name))
        refs = ruled_refs(fb, d["gone"], vol=vol)
    except Exception as e:  # noqa: BLE001 —— 预检只管省时，出错照旧跑
        print(f"⚠ 身份账预检没跑成（{type(e).__name__}: {e}），照旧跑", flush=True)
        return
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if refs:
        ex = "、".join(f"u{u}(p{d['gone'][u]})" for u in sorted(refs)[:5])
        raise SystemExit(f"✗ {b['ws']}/{vol}：身份账接不上的裁定 {len(refs)} 格（快照切分上旧 u 落空却挂着裁定，如 {ex}）；"
                         "起点不重切，跑完可信门必判 failed，起跑前停下。先清这些裁定或 guji uid retire-into 并账再交")
    print(f"▶ 身份账预检 {b['ws']}/{vol}：快照切分上 gone {len(d['gone'])}、无挂裁定，照跑", flush=True)


_uid_gap_found = False
import time as _time
_timing: dict = {}         # 分段耗时（秒），写 <工作目录>/timing.json；decide-groups 的 score 带进 metrics.timing_s（看远端固定开销花在哪）
def _tick(k, t0):
    _timing[k] = round(_timing.get(k, 0.0) + _time.monotonic() - t0, 1)
    (work / "timing.json").write_text(json.dumps(_timing, ensure_ascii=False), encoding="utf-8")
sel_pages: dict = {}        # --group-pages：(ws, 册) → 选中的页；score 只对这些页的金标格打分（别的页没跑，不算缺格）
for b in bench["books"]:
    vol = b["vol"]
    if want and _vn(vol) not in want:
        continue
    if b["ws"] not in wss:   # 没给这本书的工作区就跳过（册号跨书重名时 --books 01 只跑给了 --ws 的那本）
        continue
    ws = Path(wss[b["ws"]]).resolve()
    snap = work / "snap" / b["ws"]          # 按工作区分开：史記 01 与脉经 01 同名
    env["GUJI_CACHE_DIR"] = str(work / "cache" / b["ws"])
    pj = snap / vol / ".pack.json"
    if not pj.exists():
        _t0 = _time.monotonic()
        subprocess.run([a.guji, "products", "pack", "fetch", vol, "-w", str(ws), "--label", b["pack"], "--to", str(snap)],
                       check=True, env=env, cwd=ws)
        _tick("pack_fetch", _t0)
    got = json.load(open(pj)).get("digest")
    if got != b["digest"]:
        raise SystemExit(f"{vol} 快照 digest 不符：{got} ≠ {b['digest']}")
    pages = "all"
    if a.group_pages:
        pages = _group_pages(shard, b["ws"], vol, a.group_pages)
        sel_pages[(b["ws"], str(vol))] = set(pages)
    elif a.gold_pages:
        pages = _gold_pages(shard, b["ws"], vol)
        sel_pages[(b["ws"], str(vol))] = set(pages)
    cfg = {"name": f"{a.name}-{b['ws']}-{vol}", "books": [vol], "snapshot": str(snap), "from": bench["from"], "to": bench["to"],
           "pages": pages, "book_params": "keep", "match": "exact", "eval": eval_block(bench["eval"]),
           "variants": ({"P": {"params": json.loads(a.params_a)}, "Q": {"params": json.loads(a.params)}} if a.params_a else {"B": {"params": json.loads(a.params) if a.params else {}}})}
    y = work / f"{a.name}-{b['ws']}-{vol}.yaml"
    y.write_text(yaml.safe_dump(cfg, allow_unicode=True))
    cmd = [a.guji, "exp", "run", str(y), "-w", str(ws), "--root", str(work / "exp"), "--jobs", a.jobs, "--no-mlflow", "--no-report"]
    if not a.params:
        cmd += ["--only", "A"]
    elif a.params_a:
        cmd += ["--only", "P", "--only", "Q"]
    elif a.b_only:
        cmd += ["--only", "B"]
    if not a.no_warm_check and not (Path(env["GUJI_CACHE_DIR"]) / vol / "char_patch" / "_stamps.json").exists():
        if not a.warm_cv and not a.no_warm_check:
            raise SystemExit(f"{vol}：缓存里没有字块图。冻结包早于 11-25 切字拆步、缺 column_bands，现行代码再生不出字块；"
                             f"加 --warm-cv <拆步前的 cv 检出> 先补一遍")
        wy = work / f"{a.name}-{b['ws']}-{vol}-warm.yaml"
        wy.write_text(yaml.safe_dump({**cfg, "name": f"{a.name}-{b['ws']}-{vol}-warm"}, allow_unicode=True))
        print("▶ 补字块（拆步前代码）", vol, flush=True)
        subprocess.run([a.guji, "exp", "run", str(wy), "-w", str(ws), "--root", str(work / "exp"), "--jobs", a.jobs,
                        "--no-mlflow", "--no-report", "--only", "A"], check=True,
                       env={**env, "GUJI_WORKSPACE": str(ws), "PYTHONPATH": a.warm_cv}, cwd=ws)
        import shutil; shutil.rmtree(work / "exp" / f"{a.name}-{b['ws']}-{vol}-warm", ignore_errors=True)
    _t0 = _time.monotonic()
    _uid_preflight(b, vol, ws, snap, bench.get("from"))
    _tick("uid_preflight", _t0)
    print("▶", " ".join(cmd), flush=True)
    _t0 = _time.monotonic()
    subprocess.run(cmd, check=True, env={**env, "GUJI_WORKSPACE": str(ws)}, cwd=ws)
    _tick("exp_run", _t0)
    _final = bench["to"] if isinstance(bench.get("to"), str) else "char_decide"
    for _v in (("P", "Q") if a.params_a else ("B",) if (a.b_only and a.params) else ("A", "B") if a.params else ("A",)):
        _vparams = {"A": json.loads(a.params_a) if a.params_a else {}, "P": json.loads(a.params_a) if a.params_a else {},
                    "B": json.loads(a.params) if a.params else {}, "Q": json.loads(a.params) if a.params else {}}.get(_v, {})
        _bad = variant_problems(work / "exp" / cfg["name"] / _v / vol, _final, optional_off_steps(_vparams))
        if _bad:     # 某步全页失败／最终步没产出：整个变体判失败，不往下评（否则 score 会读到快照里的旧产物）
            raise SystemExit(f"✗ 变体 {_v}（{b['ws']}/{vol}）判失败，不往下评：" + "；".join(_bad))
        _vroot = work / "exp" / cfg["name"] / _v / vol          # 身份账覆盖检查：现行切分的 cells_sha 在账里吗
        if _UID_TWO_STAGE:
            _vroot = _uid_two_stage(b, vol, ws, cfg, _v, _vroot, _final)
        try:
            from open_guji_cv.eval.decide_bench.uid_cover import uid_gaps, format_gaps
            from open_guji_cv.products.store import ProductStore
            _pgs = sorted(int(x.stem[1:]) for x in (_vroot / _final).glob("p*.json") if x.stem[1:].isdigit())
            _gaps = uid_gaps(vol, _pgs, ProductStore(_vroot.parent), cells_from=None)
        except Exception as _e:                                   # noqa: BLE001 —— 检查本身出错只提醒，不挡评测
            print(f"⚠ 身份账覆盖检查没跑成（{type(_e).__name__}: {_e}）", flush=True)
            _gaps = []
        if _gaps:
            _gf = work / f"uid_gaps-{a.name}.json"
            _all = json.loads(_gf.read_text(encoding="utf-8")) if _gf.exists() else {}
            _all[f"{b['ws']}/{vol}/{_v}"] = _gaps
            _gf.write_text(json.dumps(_all, ensure_ascii=False, indent=1), encoding="utf-8")
            print("⚠ " + format_gaps(vol, _gaps), flush=True)
            _uid_gap_found = True
    for v, k in ((("P", "A"), ("Q", "B")) if a.params_a else (("B", "A"),) if (a.b_only and a.params) else (("A", "A"), ("B", "B")) if a.params else (("A", "A"),)):
        runs[k].append(f"{b['ws']}/{vol}={_replayed.get((cfg['name'], v), work / 'exp' / cfg['name'] / v / vol)}")

# 被裁定覆盖档（CV0 12-01）：起跑前按本次读到的裁定库拍快照，score 按它给每个金标格判 covered（人判／model／没覆盖）
cover_args: list = []
for _wsid in sorted({b["ws"] for b in bench["books"] if b["ws"] in wss and (not want or _vn(b["vol"]) in want)}):
    _cf = work / f"ruling-cover-{_wsid}.json"
    _r = subprocess.run([sys.executable, "-m", "open_guji_cv.eval.decide_bench.ruling_cover", "--out", str(_cf)],
                        env={**env, "GUJI_WORKSPACE": str(Path(wss[_wsid]).resolve())}, cwd=str(Path(wss[_wsid]).resolve()))
    if _r.returncode == 0 and _cf.exists():
        cover_args += ["--cover", f"{_wsid}={_cf}"]
    else:
        print(f"⚠ {_wsid} 裁定快照没拍成：被覆盖档不分（covered=unknown，主分含全部格）", flush=True)
items = str(shard / "items.jsonl")
if sel_pages:
    keep = work / "items-pages.jsonl"
    with open(keep, "w", encoding="utf-8") as fo:
        for line in open(items, encoding="utf-8"):
            an = (json.loads(line).get("anchor") or {})
            sp = sel_pages.get((an.get("ws"), str(an.get("book"))))
            if sp is None or an.get("page") in sp:
                fo.write(line)
    items = str(keep)
score = [sys.executable, str(here / "score.py"), "--items", items] + cover_args + sum([["--ws", f"{k}={Path(v).resolve()}"] for k, v in wss.items()], [])   # 本书码位表规范化（score_rev 6）
outA = work / f"{a.name}-A.jsonl"
subprocess.run(score + sum([["--run", r] for r in runs["A"]], []) + ["--out", str(outA)]
               + (["--against", a.against, "--flips", str(work / f"{a.name}-A-flips.tsv")] if a.against else []), check=True)
if a.params and not a.b_only:
    print("\n== 变体 B（A＋参数）对 A")
    subprocess.run(score + sum([["--run", r] for r in runs["B"]], []) + ["--out", str(work / f"{a.name}-B.jsonl"),
                   "--against", str(outA), "--flips", str(work / f"{a.name}-B-flips.tsv")], check=True)
if _uid_gap_found and a.strict_uid:          # --strict-uid：评完分才退出码 2（出了产物和 uid_gaps json 再失败，不整跑崩）
    raise SystemExit(2)
