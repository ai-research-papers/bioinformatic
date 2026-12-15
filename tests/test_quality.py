from pathlib import Path

from pdf2chapters.quality import assess_text_quality, score_text_readability


def test_assess_clean_english_pdf(tmp_path: Path, make_text_pdf):
    body = (
        "DNA replication begins at a specific region in the genome called the origin of replication. "
        * 6
    )
    pdf = make_text_pdf(tmp_path / "clean.pdf", [body] * 12)
    report = assess_text_quality(pdf)
    assert report.needs_ocr is False
    assert report.reason == "clean"
    assert report.readability_score >= 0.6


def test_assess_scanned_pdf(tmp_path: Path, make_blank_pdf):
    pdf = make_blank_pdf(tmp_path / "scanned.pdf", num_pages=10)
    report = assess_text_quality(pdf)
    assert report.needs_ocr is True
    assert report.reason == "scanned"
    assert report.median_chars < 80


def test_assess_garbled_vol2_style_pdf(tmp_path: Path, make_text_pdf):
    garbled = (
        "UJ@OJ FA@GFH EFSB R_ _F\\_> Tjb Cfstbst Nutlrbfk Trnulhb ft tjb Gbtrnpnhb Jntbh "
        "Na Cblrufry <6, <==?, f Oj`absb dnotnr afgbd H`u I`fahua tn Jnae Knae tn fttbad "
        "f wbdd`ae fad ojbokbd `atn \\nng 066 nc tjb Gbtrnpnhb Jntbh. "
    ) * 4
    pdf = make_text_pdf(tmp_path / "garbled.pdf", [garbled] * 12)
    report = assess_text_quality(pdf)
    assert report.needs_ocr is True
    assert report.reason == "garbled"


def test_assess_clean_unicode_not_flagged_garbled(tmp_path: Path, make_text_pdf):
    viet = (
        "Thuật toán sinh tin học giúp phân tích trình tự ADN và tìm vị trí khởi đầu sao chép "
        "trong hệ gen của vi khuẩn một cách chính xác và hiệu quả. "
    ) * 5
    pdf = make_text_pdf(tmp_path / "viet.pdf", [viet] * 8)
    report = assess_text_quality(pdf)
    assert report.needs_ocr is False
    assert report.reason == "clean"
    assert score_text_readability(viet) >= 0.6


def test_assess_unspaced_cjk_technical_pdf_not_flagged_garbled(tmp_path: Path, make_text_pdf):
    cjk_tech = (
        "动态规划算法使用数组dp[i]记录子问题最优解并通过max_len变量更新当前最长序列长度。\n"
        "在基因组序列比对中状态转移方程a_1与b_2决定了最终得分矩阵的计算复杂度。\n"
    ) * 4
    pdf = make_text_pdf(tmp_path / "cjk_tech.pdf", [cjk_tech] * 8)
    report = assess_text_quality(pdf)
    assert report.needs_ocr is False
    assert report.reason == "clean"
    assert score_text_readability(cjk_tech) >= 0.6

