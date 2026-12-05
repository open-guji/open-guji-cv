#!/usr/bin/env python3
"""推格级钉子（manual-cells）前的预检（A22 F3，2026-11-10）。逻辑在 `open_guji_cv/feedback/pins_check.py`。

查五件事，只读、不改本机产物、缓存和中心库：
  1. 钉子列 vs cell_shrink：钉子每一格都要出同号字格（防史記 r16 那种静默丢字）；
  1b. 钉子列几何（SJ r76 切分审计，2026-11-17）：压墨（钉子格线劈字，判据同 seg check cut_through，过 U-Net 裁判，
     强／中档算问题、弱档提示）与一格跨两字（格高 ≥1.2 倍字高、格里墨分两段各高 ≥0.3 倍）；`--geo-hint-only` 降成提示；
  1c. 整列丢字（SJ r75，2026-11-17）：①钉后格数要等于原列格数（旧切分那一列的有字格；没有就比旧钉子），不等要在钉子
     `expected.count_why` 写理由；②列图上格外不能有成段的墨（每行墨 ≥4px、连续 ≥25px、不在任一格内），
     列端框线除外，印章压到的段只当提示；
  2. 照执行机条件（空字块缓存、不现切）重算涉及页的人裁绑定，标出会让 seed_admit 报 no_patch 的事件
     （史記 04 #1746、06 #1747）和不再采信（review／void）的事件；
  3. 给失锚的老事件出补锚草稿（墨框取**旧切分**那一格的页面框，预演落到新切分哪一格），人看图核过才推；
  4. 本册人裁事件 id 有没有重复。

用法一（缺省，沙箱）：本机数据目录是推之前的样子（刚 db pull），新钉子写在一个单独文件里：

    export GUJI_WORKSPACE=<工作区>
    python scripts/seg_pins_check.py --book 04 --items <新 manual-cells items.jsonl> --out <报告目录>

  工具把涉及页的产物、列图拷进临时目录，用新钉子从 row_segment 跑到 cell_shrink（要装 torch），
  旧切分就是本机现有产物。本机产物、缓存一概不动。

用法二（--no-run）：已经把新钉子写进本机分片、本机重跑过，只做检查：

    python scripts/seg_pins_check.py --book 04 --no-run --base-items <改之前的分片> --old-products <旧产物根>

  --pages 可直接点名页。退出码：0 = 可以推；3 = 有问题（看报告）；2 = 用法错或本机条件不够（缺切点裁判权重、
  字形库没拉：结论不可信，拒跑）。沙箱里任何一步失败（如缺原图）一律判不通过。
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--book", required=True, help="册号（book id）")
    ap.add_argument("--items", help="新 manual-cells items.jsonl（沙箱模式：要推的那份）")
    ap.add_argument("--no-run", action="store_true", help="不沙箱重跑：新钉子已在本机分片、本机已重跑")
    ap.add_argument("--base-items", help="改钉子之前的分片：--no-run 时与本机现行分片比；沙箱模式下替代本机分片当基线")
    ap.add_argument("--old-products", help="--no-run 时：旧切分的产物根（出补锚草稿用）")
    ap.add_argument("--pages", help="直接点名页（逗号分隔），盖过按改动算出的页")
    ap.add_argument("--out", default="seg_pins_check_out", help="报告目录")
    ap.add_argument("--geo-hint-only", action="store_true", help="压墨、一格跨两字只当提示，不计入结论")
    a = ap.parse_args(argv)
    if not a.no_run and not a.items:
        ap.error("沙箱模式要 --items（或加 --no-run）")

    from open_guji_cv.core.spec import page_key
    from open_guji_cv.feedback import pins_check as pc
    from open_guji_cv.feedback.lookup import MANUAL_CELLS_SHARD, check_manual_cells
    from open_guji_cv.gold.store import verdict_store
    from open_guji_cv.products.store import ProductStore
    from open_guji_cv.report.slots import CELLS_KIND, cells_step

    book = a.book
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="pins_check_"))
    shard = verdict_store().items_path(MANUAL_CELLS_SHARD)
    if a.no_run:
        new_file = shard
        old = pc.pins_of(pc.read_items(Path(a.base_items)), book) if a.base_items else None
    else:
        new_file = Path(a.items)
        # 基线：给了 --base-items 就用它（本机分片已经推过新钉子时，拿推之前那份比），否则本机分片
        old = pc.pins_of(pc.read_items(Path(a.base_items) if a.base_items else shard), book)
    fmt = check_manual_cells(new_file) if new_file.exists() else [f"{new_file} 不存在"]
    new_items = pc.read_items(new_file)
    new = pc.pins_of(new_items, book)
    notes = pc.pin_notes(new_items, book)
    changed = pc.diff_pins(old, new) if old is not None else {k: "pinned" for k in new}
    if a.pages:
        pages = sorted({int(x) for x in a.pages.split(",") if x.strip()})
    else:
        pages = sorted({pg for pg, _c in changed})
    cols = {k for k, v in changed.items() if v != "removed" and k[0] in pages}

    lines = [f"# 推钉子预检 {book}", "",
             f"- 新钉子：`{new_file}`（格式问题 {len(fmt)} 条）",
             f"- 改动列 {len(changed)}：" + "、".join(f"{p}:{c}({v})" for (p, c), v in changed.items()),
             f"- 涉及页：{','.join(map(str, pages)) or '无'}",
             (f"- 推库后交单从 row_segment 重跑这些页：`guji_jobs submit --book {book} --from row_segment "
              f"--pages {','.join(map(str, pages))} …`"), ""]
    bad = bool(fmt)
    lines += [f"- 格式：{p}" for p in fmt]

    if pages:
        why = pc.glyph_db_missing()
        if why:
            print(f"❌ {why}：人裁绑定要读它。先 `guji db sync -w <工作区>`（或 db pull）拉字形库再跑。", file=sys.stderr)
            return 2

    from open_guji_cv.products.cache import ImageCache
    cache = ImageCache()
    unchecked = False
    if a.no_run:
        store = ProductStore()
        old_store = ProductStore(Path(a.old_products)) if a.old_products else None
    else:
        lines.append(f"- 沙箱：`{tmp}`（从 row_segment 跑到 cell_shrink）")
        try:
            store, sb_cache, rep = pc.sandbox_rerun(book, pages, tmp / "sandbox", new) if pages else (ProductStore(), None, None)
            cache = sb_cache or cache
        except pc.SandboxNotReady as e:
            print(f"❌ {e}", file=sys.stderr)
            return 2
        old_store = ProductStore()
        errs = pc.run_failures(rep) if rep is not None else []
        lines += [f"- 沙箱重跑失败：{e}" for e in errs]
        bad |= bool(errs)
        unchecked = bool(errs)       # 沙箱里有步失败（含上游缺失被拦）：下面各节读到的是残缺产物，不能给「可以推」
    lines.append("")

    # 1. 钉子 vs cell_shrink
    lines += ["## 一、钉子列 vs cell_shrink", ""]
    n1 = 0
    for pg, col in sorted(cols):
        chars = store.read(book, "cell_shrink", page_key(pg), "char_index")
        cc = None if chars is None else next((c for c in chars.columns if c.col == col), None)
        if chars is None:
            lines.append(f"- {book}:{pg}:{col} cell_shrink 没出产物（重跑失败或上游缺失）：缺上游、未检")
            n1 += 1
            unchecked = True
            continue
        for p in pc.check_pin_vs_chars(new[(pg, col)], cc):
            lines.append(f"- {book}:{pg}:{col} {p}")
            n1 += 1
    lines += [f"- 共 {n1} 处问题" if n1 else "- 全部一致", ""]
    bad |= n1 > 0

    # 1b. 钉子列几何：压墨、一格跨两字
    nb, nh = _geometry(lines, book, store, cache, cols)
    bad |= nb > 0 and not a.geo_hint_only

    # 1c. 整列丢字：格数、格外成段墨
    nc, _nch = _coverage(lines, book, store, old_store, cache, cols, new, old or {}, notes)
    bad |= nc > 0

    # 2. 模拟执行机绑定
    rows = pc.simulate_bindings(book, pages, tmp / "exec", store=store) if pages else {}
    verdict = {eid: pc.classify_row(r) for eid, r in rows.items()}
    in_cols = {eid for eid, r in rows.items()
               if tuple(map(int, r["key"].split(":")[1:3])) in {(p, c) for p, c in changed}}
    with open(out / "bindings.tsv", "w", encoding="utf-8") as f:
        f.write("event\tkey\tshape\tstatus\tbound\twhy\tverdict\tin_changed_col\n")
        f.writelines("\t".join(str(x if x is not None else "") for x in (
                eid, r["key"], r.get("shape"), r["status"], r.get("bound"), r.get("why"),
                verdict[eid], int(eid in in_cols))) + "\n" for eid, r in sorted(rows.items(), key=lambda kv: kv[1]["key"]))
    probs = [eid for eid, v in verdict.items() if v != "ok"]
    # 旧切分上照执行机条件再算一遍绑定：补锚草稿要（人裁当时落在哪一格），也用来认「老失锚」——
    # 不在改动列、旧切分下也没绑上的，推不推这次钉子都一样，单列出来、不计入结论（SJ 11-10）
    old_rows = (pc.simulate_bindings(book, pages, tmp / "exec_old", store=old_store)
                if old_store is not None and probs else {})
    probs, preexist = pc.split_preexisting(probs, in_cols, old_rows)
    lines += ["## 二、照执行机条件重算人裁绑定", "",
              f"- 涉及页人裁 {len(rows)} 条，其中改动列里 {len(in_cols)} 条",
              f"- 失锚（执行机 seed_admit 报 no_patch 或悄悄丢人裁）{sum(verdict[e] == 'unbound' for e in probs)} 条；"
              f"对不上（review／void，回待审）{sum(verdict[e] == 'lost' for e in probs)} 条"
              + (f"；另老失锚 {len(preexist)} 条（见下，不计）" if preexist else ""),
              "- 明细 `bindings.tsv`", ""]
    for eid in sorted(probs, key=lambda e: rows[e]["key"]):
        r = rows[eid]
        lines.append(f"- {r['key']} {r.get('shape') or ''} {r['status']}{('/' + r['why']) if r.get('why') else ''}"
                     f"{'' if eid in in_cols else '（不在改动列）'}")
    bad |= any(verdict[e] == "unbound" for e in probs) or any(e in in_cols for e in probs)
    if preexist:
        lines += ["", f"### 老失锚 {len(preexist)} 条（不在改动列、旧切分下也没绑上，不计入结论）", ""]
        for eid in sorted(preexist, key=lambda e: rows[e]["key"]):
            r, o = rows[eid], old_rows[eid]
            lines.append(f"- {r['key']} {r.get('shape') or ''} {r['status']}{('/' + r['why']) if r.get('why') else ''}"
                         f"（旧切分：{o.get('status')}{('/' + o['why']) if o.get('why') else ''}）")

    # 3. 补锚草稿
    lines += ["", "## 三、补锚草稿", ""]
    if old_store is not None and probs:
        step = cells_step(book)
        # old_rows（上面算好）：人裁当时落在哪一格，按那一格的位置出墨框（不按事件格号）
        drafts, skipped = [], []
        from open_guji_cv.feedback.events import EventLog, iter_events_readonly
        has_anchor = {e.id for e in iter_events_readonly(EventLog())
                      if e.id in probs and e.target.anchor and e.target.anchor.get("bbox")}
        for eid in sorted(probs, key=lambda e: rows[e]["key"]):
            r = rows[eid]
            if eid in has_anchor:
                skipped.append(f"{r['key']}：事件自带锚，补锚档不起作用，要人重审")
                continue
            pg = int(r["key"].split(":")[1])
            orow = old_rows.get(eid) or {}
            ob = orow.get("bound") if orow.get("status") in pc.USE or orow.get("bound") else None
            if not ob:
                skipped.append(f"{r['key']}：旧切分下这条人裁也没绑上（{orow.get('status') or '无绑定'}），不出草稿，要人重审")
                continue
            oc = old_store.read(book, step, page_key(pg), CELLS_KIND)
            nc = store.read(book, step, page_key(pg), CELLS_KIND)
            d = (pc.propose_anchor(r["key"], eid, pc.cell_boxes(oc), nc, old_bound=ob)
                 if oc is not None and nc is not None else None)
            if d is None:
                skipped.append(f"{r['key']}：旧切分里没有 {ob} 这一格")
                continue
            d["evidence"]["shape"] = r.get("shape")
            seen = pc.old_char(old_store.read(book, "seed_admit", page_key(pg), "seed_admit"), ob)
            d["evidence"]["old_char"] = seen
            if seen and r.get("shape") and seen != r.get("shape"):
                d["evidence"]["warn"] = f"旧格 {ob} 定的是「{seen}」，人裁是「{r.get('shape')}」"
            drafts.append(d)
        with open(out / "anchors_draft.jsonl", "w", encoding="utf-8") as f:
            for d in drafts:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
        # 已有锚行的事件要替换、不能追加：(event, key) 重复推上中心库会让全员 db pull 失败（SJ 11-10）
        from open_guji_cv.feedback.anchor_backfill import anchors_path
        af = anchors_path(book)
        cur = af.read_text(encoding="utf-8").splitlines() if af.exists() else []
        merged, replaced = pc.merge_anchor_drafts(cur, drafts)
        for d in drafts:
            d["action"] = "replace" if d["event"] in replaced else "append"
        (out / "anchors_merged.jsonl").write_text("\n".join(merged) + ("\n" if merged else ""), encoding="utf-8")
        for d in drafts:
            ev = d["evidence"]
            lines.append(f"- {'【替换原锚行】' if d['action'] == 'replace' else ''}"
                         f"{d['key']} {ev.get('shape') or ''}（旧格 {ev['old_cell']}）→ {ev['pred']}"
                         f"{(' ' + ev['to']) if ev['to'] and ev['to'] != d['key'] else ''}（墨框落入 {ev['inside']:.0%}）"
                         + (f" ⚠️ {ev['warn']}" if ev.get("warn") else ""))
        lines += [f"- {s}" for s in skipped]
        lines += ["", f"草稿 {len(drafts)} 行在 `anchors_draft.jsonl`（其中替换原锚行 {len(replaced)} 条）。"
                  f"逐条看图核人裁原意后，用 `anchors_merged.jsonl`（本机补锚档已并好草稿：已有锚的事件原地替换、"
                  f"新的追加）整份覆盖 `feedback/anchors/{book}.jsonl`，**不要直接追加**（同一事件两行，"
                  f"(event, key) 重复推上中心库会让全员 db pull 失败）；再重跑本预检到 0。"]
    elif probs:
        lines.append("- 没有旧切分（--no-run 时要给 --old-products），不出草稿")
    else:
        lines.append("- 不需要")

    # 4. 重复事件 id
    from open_guji_cv.feedback.events import EventLog, iter_events_readonly
    dup = pc.duplicate_event_ids(e for e in iter_events_readonly(EventLog())
                                 if e.target.key.startswith(f"{book}:"))
    from open_guji_cv.feedback.anchor_backfill import anchors_path
    af = anchors_path(book)
    adup = pc.duplicate_anchor_keys(af.read_text(encoding="utf-8").splitlines()) if af.exists() else {}
    lines += ["", "## 四、人裁事件 id 重复、补锚档 (event, key) 重复", "",
              ("- 事件 id：无" if not dup else "\n".join(f"- 事件 {k} ×{n}" for k, n in sorted(dup.items()))),
              ("- 补锚档：无" if not adup else "\n".join(f"- 补锚档 {e} {k} ×{n}（只留一行）"
                                                        for (e, k), n in sorted(adup.items())))]
    bad |= bool(dup) or bool(adup)

    if unchecked:
        lines += ["", "结论：**缺上游、未检**——沙箱重跑有步失败或 cell_shrink 没出产物，上面各节读到的是残缺产物，不给「可以推」；"
                      "补齐上游（先 `guji db pull`／跑上游步）后重跑本预检"]
        (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return 2
    lines += ["", f"结论：{'有问题，先处理再推' if bad else '可以推'}"]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 3 if bad else 0


def _judge_scale(book: str) -> float:
    """本册 row_segment 的判官画布缩放（`cut_judge_scale`，缺省 1.0），压墨判据与 Step3 用同一个判官。"""
    try:
        from open_guji_cv.eval.seg_screen_run import _engine
        from open_guji_cv.steps.row_segment import RowSegmentStep
        return float(getattr(_engine(book).ctx.params_for(RowSegmentStep()), "cut_judge_scale", 1.0))
    except Exception:  # noqa: BLE001 —— 取不到册配置就按缺省
        return 1.0


def _geometry(lines: list[str], book: str, store, cache, cols) -> tuple[int, int]:
    """第 1b 节：钉子列沙箱重跑后的 row_segment 格网，查压墨与一格跨两字。返回 (问题数, 提示数)。"""
    import cv2

    from open_guji_cv.core.spec import column_key, page_key
    from open_guji_cv.eval import seg_screen as ss
    from open_guji_cv.seg.cut_select import get_judge
    from open_guji_cv.utils.image_io import imread
    lines += ["## 一b、钉子列几何：压墨、一格跨两字", ""]
    judge = get_judge(scale=_judge_scale(book)) if cols else None
    if cols and judge is None:
        lines.append("- ⚠️ 没有 U-Net 归属裁判（torch／权重），压墨只当提示")
    nb = nh = 0
    page_cells = {}
    for pg, col in sorted(cols):
        if pg not in page_cells:
            page_cells[pg] = store.read(book, "row_segment", page_key(pg), "cells")
        pcells = page_cells[pg]
        cc = None if pcells is None else next((c for c in pcells.columns if c.col == col and c.ok), None)
        if cc is None:
            lines.append(f"- {book}:{pg}:{col} row_segment 没有这一列，几何没查")
            nh += 1
            continue
        p = cache.get(book, "column_image", column_key(pg, col)) if cache is not None else None
        gray = imread(str(p), cv2.IMREAD_GRAYSCALE) if p is not None else None
        if gray is None:
            lines.append(f"- {book}:{pg}:{col} 没有列图，几何没查")
            nh += 1
            continue
        for t in ss.pin_geometry(gray, cc, ss.page_pitch(pcells), judge=judge):
            lines.append(f"- {book}:{pg}:{col} {t['note']}{'' if t['block'] else '（提示）'}")
            nb += t["block"]
            nh += not t["block"]
    lines += [f"- 问题 {nb} 处、提示 {nh} 处" if nb or nh else "- 没查出", ""]
    return nb, nh


def _coverage(lines: list[str], book: str, store, old_store, cache, cols, new: dict, old: dict,
              notes: dict) -> tuple[int, int]:
    """第 1c 节：钉后格数 vs 原列格数、列图上格外成段的墨。返回 (问题数, 提示数)。"""
    import cv2

    from open_guji_cv.core.spec import column_key, page_key
    from open_guji_cv.eval import seg_screen as ss
    from open_guji_cv.feedback import pins_check as pc
    from open_guji_cv.utils.image_io import imread
    lines += ["## 一c、整列丢字：钉后格数、格外成段的墨", ""]
    nb = nh = 0
    page_cells, old_cells, page_seals = {}, {}, {}
    for pg, col in sorted(cols):
        k = page_key(pg)
        if pg not in page_cells:
            page_cells[pg] = store.read(book, "row_segment", k, "cells")
            old_cells[pg] = old_store.read(book, "row_segment", k, "cells") if old_store is not None else None
            sl = store.read(book, "seal_detect", k, "seals")
            if sl is None and old_store is not None:
                sl = old_store.read(book, "seal_detect", k, "seals")
            page_seals[pg] = sl.seals if sl is not None else []
        tag = f"{book}:{pg}:{col}"
        oc = old_cells[pg].column(col) if old_cells[pg] is not None else None
        r = pc.check_pin_count(new[(pg, col)], oc, old.get((pg, col)), notes.get((pg, col), ""))
        if r:
            lines.append(f"- {tag} {r['note']}{'' if r['block'] else '（提示）'}")
            nb += r["block"]
            nh += not r["block"]
        pcells = page_cells[pg]
        cc = None if pcells is None else next((c for c in pcells.columns if c.col == col and c.ok), None)
        p = cache.get(book, "column_image", column_key(pg, col)) if cache is not None and cc is not None else None
        gray = imread(str(p), cv2.IMREAD_GRAYSCALE) if p is not None else None
        if gray is None:
            lines.append(f"- {tag} 没有 row_segment 这一列或列图，格外墨没查")
            nh += 1
            continue
        ref = ss.page_pitch(pcells) or cc.period
        segs = pc.uncovered_ink(gray, cc, ref, seal_spans=pc.seal_spans_col(cc, page_seals[pg]))
        for is_seal, part in ((False, [u for u in segs if not u["seal"]]), (True, [u for u in segs if u["seal"]])):
            if not part:
                continue
            tot = sum(u["h"] for u in part)
            where = "、".join(f"{u['y0']}–{u['y1']}" for u in part[:6]) + ("…" if len(part) > 6 else "")
            note = (f"格外成段的墨 {len(part)} 段、共高 {tot}px" + (f"（约 {tot / ref:.1f} 格）" if ref else "")
                    + f"，列图 y {where}，不在任何格里")
            if is_seal:
                lines.append(f"- {tag} {note}；压着印章（提示）")
                nh += 1
            else:
                lines.append(f"- {tag} {note}——钉子是不是漏写了这几格？")
                nb += 1
    lines += [f"- 问题 {nb} 处、提示 {nh} 处" if nb or nh else "- 没查出", ""]
    return nb, nh


if __name__ == "__main__":
    sys.exit(main())
