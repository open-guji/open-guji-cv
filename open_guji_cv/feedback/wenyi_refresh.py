"""文意缓存的增量刷新（写方，2026-12-01，CV3；CV0 定的口径）。说明见 `doc/3-识字/文意缓存.md`「增量刷新」。

一册换了产物包（重跑、换 cv 版本、重切），邻格的字可能变，缓存键里的 `ctx.sha` 就对不上。
**上下文变了答案就该重判，不把旧答案挪到新键底下**。所以刷新分三步：

1. `plan`：按现行产物重算各格的键。键没变 → `keep`（照用旧答案，什么都不写）；键变了 → `stale`（要重判）；
   现行产物里找不到这个 u → `gone`（格没了，不管）。
2. `export_queue`：把 `stale` 的格导成题目（新上下文＋候选字），送大模型判。**重判要花钱，真跑前先估格数和费用、报同意。**
3. `import_answers`：答案按新键写回缓存（`settle` 定 state）。旧记录留着不删，键对不上自然读不中。

本模块不在任何 Step 的 `code_deps` 里，不调模型，只做对账与读写。

命令行（只写本机）：

    python -m open_guji_cv.feedback.wenyi_refresh plan   --feedback <feedback 根> --vol 24 --products <…/char_decide> --uid <…/uid/24.jsonl> \\
        --align-ref <…/align_ref> --glyph-match <…/glyph_match> --model session:cv3-opus-1130 --prompt-sha 105a93ea3c97272c [--queue 待判.jsonl]
    python -m open_guji_cv.feedback.wenyi_refresh import --feedback <feedback 根> --queue 待判.jsonl --answers 答案.jsonl \\
        --model <名> --wenyi-ver <登记过的版本名> --prompt-sha <sha>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import wenyi as W

#: 两判定字的把握门槛、三判时反对票的把握上限（2026-11-30 首批判字用的口径）
CONF_SETTLE = 0.9
CONF_OBJECT = 0.85


def columns_before_wenyi(columns) -> list[dict]:
    """把一页定字产物还原成文意读口**进遍时**的样子：读口放行过的格（`evidence.wenyi`）换回放行前的字
    （`evidence.lifted_from.char`）。读口算键用的是进遍时的状态，写方拿读口开着的产物算键必须先还原，否则邻格对不上。"""
    out = []
    for c in columns:
        cells = []
        for x in W._get(c, "chars") or []:
            ev = W._get(x, "evidence") or {}
            ch = W._get(x, "char")
            if isinstance(ev, dict) and ev.get("wenyi") and isinstance(ev.get("lifted_from"), dict):
                ch = ev["lifted_from"].get("char")
            cells.append({"id": W._get(x, "id"), "slot": W._get(x, "slot"), "sub": W._get(x, "sub"), "char": ch})
        out.append({"col": W._get(c, "col"), "chars": cells})
    return out


def latest_by_cell(store: W.WenyiStore, vol, model: str | None = None, prompt_sha: str | None = None) -> dict[int, dict]:
    """这一册每个 u 最新的一条记录（可按 model、prompt_sha 筛）。"""
    out: dict[int, dict] = {}
    store._load()
    for k, recs in store._by_cell.items():
        for p in recs:                                   # 新的在前
            if str(p["vol"]) != str(vol):
                break
            if (model is None or p.get("model") == model) and (prompt_sha is None or p.get("prompt_sha") == prompt_sha):
                out[int(p["u"])] = p
                break
    return out


def plan(store: W.WenyiStore, vol, pages: dict[int, list], umap: dict[str, int], *, model: str, prompt_sha: str,
         char_of=None, n: int = W.CTX_N) -> dict:
    """对账一册。→ `{"keep": [...], "stale": [...], "gone": [...]}`，每项带 `u`、旧记录 `prev`；`stale` 另带新上下文。

    `pages`：`{页号: 本页列}`（只用来定读序：列、格 id、slot、sub；切字之后哪一步的产物都行）。
    `char_of`：键的取字函数，正式口径传 `wenyi.stable_char_of(整理本对位字, 3a 首位)`（`CTX_SRC`）。
    不传是旧口径（用列里的 `char`，先 `columns_before_wenyi`），只留给测试和排查用，算出来的键读口不认。
    `umap`：`{格号: u}`（现行切分的身份账）。键只取本页（与读口同口径）。
    同一个 u 在这组 (model, prompt_sha) 下**任何一条**记录的键与现行上下文相同就算 `keep`（换回旧包也能命中旧答案）。"""
    cell_of = {int(u): c for c, u in umap.items()}
    cols = dict(pages) if char_of is not None else {pg: columns_before_wenyi(c) for pg, c in pages.items()}
    out = {"keep": [], "stale": [], "gone": []}
    for u, prev in sorted(latest_by_cell(store, vol, model, prompt_sha).items()):
        cell = cell_of.get(u)
        pg = int(cell.split(":")[1]) if cell else None
        lr = W.context([cols[pg]], cell, n=n, char_of=char_of) if cell and pg in cols else None
        if lr is None:
            out["gone"].append({"u": u, "prev": prev})
            continue
        sha = W.ctx_sha(*lr)
        if store.lookup(vol, u, sha, model, prompt_sha) is not None:
            out["keep"].append({"u": u, "cell": cell, "prev": prev})
        else:
            out["stale"].append({"u": u, "cell": cell, "left": lr[0], "right": lr[1], "ctx_sha": sha, "prev": prev})
    return out


def queue_items(vol, pl: dict) -> list[dict]:
    """`stale` 的格 → 题目。`id` 是 `<册>:u<u>`；`prev_char`／`prev_state` 只供事后对比，**别给模型看**。"""
    return [{"id": W.cell_key(vol, s["u"]), "vol": str(vol), "u": s["u"], "cell": s["cell"], "left": s["left"], "right": s["right"],
             "ctx_sha": s["ctx_sha"], "group": s["prev"].get("group"), "cands": "".join(s["prev"].get("cands") or ()),
             "machine_char": s["prev"].get("machine_char"), "prev_char": s["prev"].get("char"), "prev_state": s["prev"].get("state")}
            for s in pl["stale"]]


def settle(samples: list[dict], cands=(), no_human: bool = False) -> tuple[str, str | None, float | None]:
    """各次采样 → `(state, char, conf)`。口径同 2026-11-30 首批：

    - 没有一次给出字 → pending；
    - 多数票的字不在候选组里（组非空）→ misread（机器把别的字读进了本组，不是文意问题），不给字；
    - 至少两次、全部同字、把握都 ≥0.9 → settled；
    - 至少三次：同字且 ≥0.9 的有两次以上、没有哪次以 ≥0.85 判成别的字 → settled；
    - 其余：`no_human`（登记表 `uncertain: llm_majority` 的组，如己已巳）→ llm_lowconf 按多数票（平票取把握和大的）；否则 pending。"""
    got = [(s.get("char"), float(s.get("conf") or 0)) for s in samples if s.get("char")]
    if not got:
        return "pending", None, None
    tally: dict[str, list[float]] = {}
    for ch, cf in got:
        tally.setdefault(ch, []).append(cf)
    top = max(tally, key=lambda c: (len(tally[c]), sum(tally[c])))
    if cands and top not in cands:
        return "misread", None, None
    hi = [cf for cf in tally[top] if cf >= CONF_SETTLE]
    if len(got) >= 2 and len(tally) == 1 and len(hi) == len(got):
        return "settled", top, min(hi)
    if len(got) >= 3 and len(hi) >= 2 and not any(cf >= CONF_OBJECT for ch, cfs in tally.items() if ch != top for cf in cfs):
        return "settled", top, min(hi)
    if no_human:
        return "llm_lowconf", top, None
    return "pending", None, None


def import_answers(store: W.WenyiStore, queue: list[dict], answers: dict[str, list[dict]], *, model: str, wenyi_ver: str,
                   prompt_sha: str, no_human_groups=frozenset(), registered="check", batch: str | None = None,
                   ts: str | None = None) -> dict[str, int]:
    """把重判答案按新键写回。`answers`：`{题目 id: [{mode, char, conf, why?, read?}, …]}`（每次采样一条）。
    没答案的题跳过（下次 `plan` 还是 stale）。→ 各 state 的条数。"""
    n: dict[str, int] = {}
    for q in queue:
        raw = answers.get(q["id"])
        if not raw:
            n["skipped"] = n.get("skipped", 0) + 1
            continue
        ss = [W.sample(char=a.get("char"), conf=a.get("conf"), model=model, wenyi_ver=wenyi_ver, prompt_sha=prompt_sha,
                       mode=a.get("mode") or "text", why=a.get("why") or "", read=a.get("read")) for a in raw]
        state, ch, conf = settle(ss, q.get("cands") or "", q.get("group") in no_human_groups)
        why = next((s["why"] for s in ss if s["why"] and (ch is None or s["char"] == ch)), "") or state
        store.put(vol=q["vol"], u=q["u"], left=q["left"], right=q["right"], group=q.get("group"), cands=q.get("cands") or "",
                  samples=ss, state=state, char=ch, conf=conf, model=model, wenyi_ver=wenyi_ver, prompt_sha=prompt_sha,
                  notes=W.ai_notes(why[:W.NOTE_LINE_MAX], detail=f"增量刷新重判；上次 {q.get('prev_state')}「{q.get('prev_char') or ''}」"),
                  cell=q.get("cell"), machine_char=q.get("machine_char"), registered=registered, batch=batch, ts=ts)
        n[state] = n.get(state, 0) + 1
    return n


# ── 命令行 ────────────────────────────────────────────────────────────────────────────────

def _read_products(d: Path) -> dict[int, list]:
    pages = {}
    for f in sorted(d.glob("p*.json")):
        x = json.loads(f.read_text(encoding="utf-8"))
        x = x.get(d.name, x)                             # 有的包外面多包一层步名
        if "columns" in x:
            pages[int(f.stem[1:])] = x["columns"]
    return pages


def _read_stable(align_dir: Path | None, match_dir: Path | None):
    """`CTX_SRC` 口径的取字函数：整理本对位字（`align_ref` 产物 `chars[].align_char`）、3a 首位（`glyph_match` 产物 `candidates[0][0]`）。"""
    ref: dict[str, str] = {}
    top: dict[str, str] = {}
    for f in sorted(align_dir.glob("p*.json")) if align_dir else ():
        x = json.loads(f.read_text(encoding="utf-8"))
        x = x.get(align_dir.name, x)
        ref.update({c["id"]: c["align_char"] for c in x.get("chars") or [] if c.get("align_char")})
    for f in sorted(match_dir.glob("p*.json")) if match_dir else ():
        x = json.loads(f.read_text(encoding="utf-8"))
        x = x.get(match_dir.name, x)
        for col in x.get("columns") or []:
            top.update({c["id"]: c["candidates"][0][0] for c in col.get("chars") or [] if c.get("candidates")})
    return W.stable_char_of(ref, top)


def _read_umap(ledger: Path, pages: dict[int, list]) -> tuple[dict[str, int], list[int]]:
    """身份账每页最后一行的 `{格号: u}`。账上这一页的格与产物不一致（不是同一份切分）的页不用，列在第二项里。"""
    last: dict[int, dict] = {}
    for line in ledger.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            last[int(d["page"])] = d
    umap: dict[str, int] = {}
    bad: list[int] = []
    for pg, cols in pages.items():
        m = (last.get(pg) or {}).get("map") or {}
        ids = {x["id"] for c in cols for x in c.get("chars") or []}
        if ids and ids <= set(m):
            umap.update({k: int(v) for k, v in m.items()})
        elif ids:
            bad.append(pg)
    return umap, bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="文意缓存增量刷新（对账、导题、写回；不调模型）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("plan", help="按现行产物重算键：keep／stale／gone；--queue 把 stale 导成题目")
    pp.add_argument("--feedback", required=True)
    pp.add_argument("--vol", required=True)
    pp.add_argument("--products", required=True, help="现行产物目录，定读序用（char_decide／seed_admit／glyph_match，里面是 pNNNN.json）")
    pp.add_argument("--align-ref", help="现行 align_ref 产物目录（整理本对位字）；没有整理本的书不给")
    pp.add_argument("--glyph-match", help="现行 glyph_match 产物目录（3a 首位候选）")
    pp.add_argument("--uid", required=True, help="这一册的身份账 <feedback>/uid/<册>.jsonl")
    pp.add_argument("--model", required=True)
    pp.add_argument("--prompt-sha", required=True)
    pp.add_argument("--queue", help="把 stale 的格写成题目 jsonl")
    pi = sub.add_parser("import", help="重判答案按新键写回缓存（只写本机）")
    pi.add_argument("--feedback", required=True)
    pi.add_argument("--queue", required=True)
    pi.add_argument("--answers", required=True, help="jsonl，每行 {id, samples:[{mode, char, conf, why?, read?}]}")
    pi.add_argument("--model", required=True)
    pi.add_argument("--wenyi-ver", required=True)
    pi.add_argument("--prompt-sha", required=True)
    pi.add_argument("--batch")
    a = ap.parse_args(argv)
    store = W.WenyiStore(a.feedback)
    if a.cmd == "plan":
        pages = _read_products(Path(a.products))
        umap, bad = _read_umap(Path(a.uid), pages)
        if not a.align_ref and not a.glyph_match:
            print("没给 --align-ref／--glyph-match：按旧口径（定字产物的字）算键，读口不认，只供排查", file=sys.stderr)
        char_of = _read_stable(Path(a.align_ref) if a.align_ref else None, Path(a.glyph_match) if a.glyph_match else None) \
            if a.align_ref or a.glyph_match else None
        pl = plan(store, a.vol, pages, umap, model=a.model, prompt_sha=a.prompt_sha, char_of=char_of)
        print(f"册 {a.vol}：keep {len(pl['keep'])}，stale {len(pl['stale'])}（要重判），gone {len(pl['gone'])}"
              + (f"；身份账与产物不是同一份切分的页 {len(bad)} 个：{bad[:10]}" if bad else ""))
        for s in pl["stale"]:
            print(f"  stale u{s['u']} {s['cell']} 上次 {s['prev'].get('state')}「{s['prev'].get('char') or ''}」")
        if a.queue:
            Path(a.queue).write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in queue_items(a.vol, pl)), encoding="utf-8")
            print(f"题目 {len(pl['stale'])} 条 → {a.queue}（重判要花钱：先估费用、报同意再跑）", file=sys.stderr)
        return 0
    from ..groups import wenyi as wg
    queue = [json.loads(x) for x in Path(a.queue).read_text(encoding="utf-8").splitlines() if x.strip()]
    ans = {}
    for x in Path(a.answers).read_text(encoding="utf-8").splitlines():
        if x.strip():
            d = json.loads(x)
            ans[d["id"]] = d["samples"]
    n = import_answers(store, queue, ans, model=a.model, wenyi_ver=a.wenyi_ver, prompt_sha=a.prompt_sha,
                       no_human_groups=wg.no_human_groups(), batch=a.batch)
    print("写回：" + "，".join(f"{k} {v}" for k, v in sorted(n.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
