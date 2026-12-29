"""align_eval.py 单测：n-gram 锚定 + 序列对齐评测。"""

from open_guji_cv.clustering.align_eval import (align_page, anchor_page,
                                                 build_ngram_index,
                                                 evaluate_book, top_confusions)

CORPUS = ("欽定四庫全書總目卷首一聖諭乾隆三十七年正月初四日奉上諭朕稽古右文聿資治理"
         "幾餘典學日有孜孜因思策府縹緗載籍極博其鉅者羽翼經訓垂範方來固足稱千秋法鑒"
         "即在識小之徒專門撰述細及名物象數兼綜條貫各自成家亦莫不有所發明可爲游藝")


def test_anchor_page_finds_correct_offset():
    index = build_ngram_index(CORPUS)
    text = "卷首一聖諭乾隆三十七年正月"
    offset = anchor_page(text, index)
    assert offset is not None
    assert CORPUS[offset:offset + len(text)] == text


def test_anchor_page_rejects_unrelated_text():
    index = build_ngram_index(CORPUS)
    assert anchor_page("這一頁完全不在語料裡九九八七六五四三", index) is None


def test_anchor_page_too_short():
    index = build_ngram_index(CORPUS)
    assert anchor_page("短", index) is None


def test_align_page_perfect_match_scores_100pct():
    offset = 5
    text = CORPUS[offset:offset + 20]
    matched, total = align_page(text, CORPUS, offset)
    assert matched == total == 20


def test_align_page_tolerates_one_substitution():
    offset = 5
    text = list(CORPUS[offset:offset + 20])
    text[10] = "錯"
    matched, total = align_page("".join(text), CORPUS, offset)
    assert total == 20
    assert matched == 19          # 一字之差，其余全部命中


def test_evaluate_book_end_to_end(tmp_path):
    (tmp_path / "1.txt").write_text("卷首一聖諭乾\n隆三十七年正月初四日奉上諭朕",
                                    encoding="utf-8")
    (tmp_path / "2.txt").write_text("完全不相干的頁面內容九九八七六五四三二一零壹貳",
                                    encoding="utf-8")
    report = evaluate_book(tmp_path, CORPUS)
    assert report["n_pages"] == 2
    assert report["n_anchored"] == 1          # 第 2 页锚定不上，正确剔除
    assert report["accuracy"] == 1.0
    by_page = {p["page"]: p for p in report["pages"]}
    assert by_page["1"]["anchored"] is True
    assert by_page["2"]["anchored"] is False


def test_evaluate_book_page_sort_numeric_not_lexicographic(tmp_path):
    for n in (1, 2, 10):
        (tmp_path / f"{n}.txt").write_text("x", encoding="utf-8")
    report = evaluate_book(tmp_path, CORPUS)
    assert [p["page"] for p in report["pages"]] == ["1", "2", "10"]


def test_top_confusions_reports_replace_only(tmp_path):
    offset = 5
    text = list(CORPUS[offset:offset + 20])
    text[3] = "錯"
    (tmp_path / "1.txt").write_text("".join(text), encoding="utf-8")
    index = build_ngram_index(CORPUS)
    confusions = top_confusions(tmp_path, CORPUS, index)
    assert any(k.endswith(f"→{CORPUS[offset + 3]}") for k, _n in confusions)


def test_wildcard_single_char_matches_and_multi_wildcard_skipped():
    from open_guji_cv.clustering.align_eval import anchor_page_diag
    corpus = "天地玄黃宇宙洪荒日月盈昃辰宿列張寒來暑往秋收冬藏閏餘成歲律呂調陽"
    wc_corpus = corpus[:10] + "〓" + corpus[11:]
    idx_plain = build_ngram_index(wc_corpus)
    idx_wc = build_ngram_index(wc_corpus, wildcard="〓")
    # 含 〓 的片段：无通配时仅前后段可命中；开通配后跨 〓 的 8-gram 也投进正确偏移
    d_plain = anchor_page_diag(corpus[:20], idx_plain)
    d_wc = anchor_page_diag(corpus[:20], idx_wc, wildcard="〓")
    assert d_wc.anchored and d_wc.offset == 0
    assert d_wc.n_votes > d_plain.n_votes
    # 双通配 n-gram 不进索引，避免高误配
    wc2 = corpus[:8] + "〓〓" + corpus[10:]
    idx_wc2 = build_ngram_index(wc2, wildcard="〓")
    assert not any(k.count("〓") > 1 for k in idx_wc2)


def test_variant_map_folds_for_anchor_without_mutating_offset():
    from open_guji_cv.clustering.align_eval import anchor_page_diag
    corpus = "天地玄黃宇宙洪荒日月為霜金生麗水玉出崑岡劍號巨闕珠稱夜光"
    query = corpus.replace("為", "爲")
    vmap = {"為": "爲"}
    idx = build_ngram_index(corpus, variant_map=vmap)
    d_no = anchor_page_diag(query, build_ngram_index(corpus))
    d_yes = anchor_page_diag(query, idx, variant_map=vmap)
    assert d_yes.anchored and d_yes.offset == 0
    assert d_yes.n_votes > d_no.n_votes


def test_pool_radius_override_merges_split_clusters():
    from open_guji_cv.clustering.align_eval import anchor_page_diag
    fill = "甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥"
    head = "".join(fill[(i * 7) % len(fill)] + fill[(i * 3) % len(fill)] for i in range(120))
    a = "天地玄黃宇宙洪荒日月盈昃辰宿列張寒來暑往秋收冬藏閏餘成歲律呂調陽雲騰致雨露結爲霜金生麗水玉出崑岡"
    extra = "劍號巨闕珠稱夜光果珍李柰菜重芥薑"  # 16 字偏移差
    b = "海鹹河淡鱗潛羽翔龍師火帝鳥官人皇始制文字乃服衣裳推位讓國有虞陶唐弔民伐罪周發殷湯坐朝問道垂拱平章"
    corpus = head + a + extra + b + head[::-1]
    noisy = "".join("〇" if i % 10 == 0 else ch for i, ch in enumerate(a + b))
    idx = build_ngram_index(corpus)
    assert not anchor_page_diag(noisy, idx).anchored
    d_r24 = anchor_page_diag(noisy, idx, pool_radius=24)
    assert d_r24.anchored and corpus[d_r24.offset:d_r24.offset + 4] == a[:4]


def test_anchor_page_fallback_diag_rescues_with_6gram_and_rejects_noise():
    from open_guji_cv.clustering.align_eval import anchor_page_fallback_diag
    corpus = (
        "天地玄黃宇宙洪荒日月盈昃辰宿列張寒來暑往秋收冬藏閏餘成歲律呂調陽"
        "雲騰致雨露結爲霜金生麗水玉出崑岡劍號巨闕珠稱夜光果珍李柰菜重芥薑"
    )
    # 每 7 字错 1 字：8-gram 一个都命不中，6-gram 可稳定命中
    noisy = "".join("〇" if i % 7 == 3 else ch for i, ch in enumerate(corpus))
    idx8 = build_ngram_index(corpus, 8)
    d_only8, g_only8 = anchor_page_fallback_diag(noisy, corpus, idx8)
    assert not d_only8.anchored and g_only8 == 8
    d_fb, g_fb = anchor_page_fallback_diag(noisy, corpus, idx8, fallback_grams=(6,))
    assert d_fb.anchored and g_fb == 6 and d_fb.offset == 0
    # 无关噪声依然拒绝
    d_noise, g_noise = anchor_page_fallback_diag(
        "九九八七六五四三二一零壹貳參肆伍陸柒捌玖", corpus, idx8, fallback_grams=(6,)
    )
    assert not d_noise.anchored and g_noise == 8

