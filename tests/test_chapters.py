import json
from pathlib import Path
import pytest

from pdf2chapters.chapters import (
    ChapterDetectionError,
    detect_chapters,
    export_chapters_json,
    load_chapters_json,
)
from pdf2chapters.models import ChapterSpec


def test_tier1_bookmarks_classifies_chapters_and_extras(tmp_path: Path, make_text_pdf):
    pdf = make_text_pdf(
        tmp_path / "vol1.pdf",
        [f"Page {i}" for i in range(1, 51)],
        toc=[
            [1, "Cover", 1],
            [1, "Contents", 3],
            [1, "Chapter 1: DNA Replication", 6],
            [1, "Chapter 2: Molecular Clocks", 25],
            [1, "Bibliography", 45],
        ],
    )
    sections, method = detect_chapters(pdf, needs_ocr=False)
    assert method == "bookmarks"
    chapters = [s for s in sections if s.type == "chapter"]
    assert [(c.chapter, c.pdf_page_start, c.pdf_page_end) for c in chapters] == [
        (1, 6, 24),
        (2, 25, 44),
    ]
    assert [s.type for s in sections] == [
        "front_matter",
        "front_matter",
        "chapter",
        "chapter",
        "back_matter",
    ]


def test_bookmarks_same_page_entries_clamped(tmp_path: Path, make_text_pdf):
    pdf = make_text_pdf(
        tmp_path / "samepage.pdf",
        [f"Page {i}" for i in range(1, 21)],
        toc=[
            [1, "Cover", 1],
            [1, "Title Page", 1],
            [1, "Chapter 1: Alpha", 2],
            [1, "Chapter 2: Beta", 10],
        ],
    )
    sections, _ = detect_chapters(pdf, needs_ocr=False)
    for s in sections:
        assert s.pdf_page_start <= s.pdf_page_end


def test_tier2a_printed_toc_with_offset_and_ocr_mock(tmp_path: Path, make_blank_pdf):
    pdf = make_blank_pdf(tmp_path / "vol2.pdf", num_pages=60)
    fake_pages = {
        3: (
            "Contents\n"
            "Chapter 7: Which Animal Gave Us SARS? ....... 2\n"
            "Chapter 8: How Do We Locate Disease-Causing Mutations? ... 30\n"
            "Bibliography ... 50\n"
        ),
        12: "Chapter 7\nWhich Animal Gave Us SARS?\nSome opening text...",
        40: "Chapter 8\nHow Do We Locate Disease-Causing Mutations?\nMore text...",
    }

    def fake_ocr_page(page) -> str:
        return fake_pages.get(page.number + 1, "")

    sections, method = detect_chapters(pdf, needs_ocr=True, ocr_page_fn=fake_ocr_page)
    assert method == "printed_toc"
    chapters = [s for s in sections if s.type == "chapter"]
    assert [(c.chapter, c.pdf_page_start, c.pdf_page_end) for c in chapters] == [
        (7, 12, 39),
        (8, 40, 59),
    ]


def test_tier2a_printed_toc_clean_text(tmp_path: Path, make_text_pdf):
    pages = ["Front page"] * 40
    pages[2] = (
        "Table of Contents\n"
        "Chapter 7: Which Animal Gave Us SARS? ... 1\n"
        "Chapter 8: How Do We Cluster Data? ... 15\n"
    )
    pages[10] = "Chapter 7\nWhich Animal Gave Us SARS?\nIn February 2003..."
    pages[24] = "Chapter 8\nHow Do We Cluster Data?\nClustering..."
    pdf = make_text_pdf(tmp_path / "clean_toc.pdf", pages)

    sections, method = detect_chapters(pdf, needs_ocr=False)
    assert method == "printed_toc"
    chapters = [s for s in sections if s.type == "chapter"]
    assert [(c.chapter, c.pdf_page_start, c.pdf_page_end) for c in chapters] == [
        (7, 11, 24),
        (8, 25, 40),
    ]


def test_tier2b_heading_scan_clean_text(tmp_path: Path, make_text_pdf):
    pages = ["Ordinary body text on page."] * 20
    pages[2] = "Chapter 1\nFirst Topic\nSome body paragraph."
    pages[11] = "Chapter 2\nSecond Topic\nAnother paragraph."
    pdf = make_text_pdf(tmp_path / "headings.pdf", pages)

    sections, method = detect_chapters(pdf, needs_ocr=False)
    assert method == "heading_scan"
    chapters = [s for s in sections if s.type == "chapter"]
    assert [(c.chapter, c.pdf_page_start, c.pdf_page_end) for c in chapters] == [
        (1, 3, 11),
        (2, 12, 20),
    ]


def test_tier2b_skipped_when_needs_ocr_true(tmp_path: Path, make_blank_pdf):
    pdf = make_blank_pdf(tmp_path / "no_toc_scanned.pdf", num_pages=50)
    pages_ocred = []

    def fake_ocr_page(page) -> str:
        pages_ocred.append(page.number + 1)
        return ""

    with pytest.raises(ChapterDetectionError):
        detect_chapters(pdf, needs_ocr=True, ocr_page_fn=fake_ocr_page)
    # Must NOT scan all 50 pages; bounded to first 25 TOC candidate pages
    assert max(pages_ocred) <= 25


def test_tier3_export_and_load_chapters_json(tmp_path: Path):
    specs = [
        ChapterSpec(1, 7, "chapter", "Chapter 7: SARS", "07-sars", 25, 70),
        ChapterSpec(2, 8, "chapter", "Chapter 8: Clustering", "08-clustering", 71, 120),
    ]
    json_path = tmp_path / "chapters.json"
    export_chapters_json(specs, json_path)
    loaded = load_chapters_json(json_path, total_pages=150)
    assert [(c.chapter, c.slug, c.pdf_page_start, c.pdf_page_end) for c in loaded] == [
        (7, "07-sars", 25, 70),
        (8, "08-clustering", 71, 120),
    ]

    # Reject out-of-bounds page end
    with pytest.raises(ValueError):
        load_chapters_json(json_path, total_pages=100)

    # Reject inverted range
    bad_path = tmp_path / "bad.json"
    bad_path.write_text(
        json.dumps([{"chapter": 1, "title": "Ch 1", "pdf_page_start": 20, "pdf_page_end": 10}]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_chapters_json(bad_path, total_pages=50)


def test_tier2a_toc_handles_glued_digits_dropped_single_digits_and_bib_notes(
    tmp_path: Path, make_blank_pdf
):
    pdf = make_blank_pdf(tmp_path / "vol2_realistic.pdf", num_pages=280)
    fake_pages = {
        3: (
            "Contents\n"
            "Acknowledgments ... xxi\n"
            "\n"
            "Which Animal Gave Us SARS? ... 2\n"
            "The Fastest Outbreak ... 3\n"
            "Bibliography Notes ... 66\n"
            "\n"
            "8How Did Yeast Become a Wine Maker? ... 68\n"
            "Introduction to Clustering ... 72\n"
            "Bibliography Notes ... 118\n"
            "\n"
            "How Do We Locate Disease-Causing Mutations? ... 120\n"
            "Suffix Trees ... 131\n"
            "Bibliography Notes ... 177\n"
            "\n"
            "10Why Have Biologists Still Not Developed an HIV Vaccine? ... 178\n"
            "Bibliography Notes ... 232\n"
            "\n"
            "11 Was T. rex Just a Big Chicken? ... 234\n"
            "Bibliography ... 250\n"
        ),
        25: "7\nWhich Animal Gave Us SARS?\nEvolutionary tree reconstruction",
    }

    def fake_ocr_page(page) -> str:
        return fake_pages.get(page.number + 1, "")

    sections, method = detect_chapters(pdf, needs_ocr=True, ocr_page_fn=fake_ocr_page)
    assert method == "printed_toc"
    chapters = [s for s in sections if s.type == "chapter"]
    assert [(c.chapter, c.pdf_page_start, c.pdf_page_end) for c in chapters] == [
        (7, 25, 90),
        (8, 91, 142),
        (9, 143, 200),
        (10, 201, 256),
        (11, 257, 272),
    ]
    assert [s.title for s in sections if s.type == "back_matter"] == ["Bibliography"]


def test_tier2a_toc_recovers_multiple_leading_dropped_digits_and_ignores_chapter_epilogue(
    tmp_path: Path, make_blank_pdf
):
    pdf = make_blank_pdf(tmp_path / "vol2_multi_drop.pdf", num_pages=314)
    fake_pages = {
        3: (
            "Contents\n"
            "Acknowledgments ... xxi\n"
            "\n"
            "WhichAnimalGaveUsSARS? ... 2\n"
            "The Fastest Outbreak ... 3\n"
            "Epilogue: Evolutionary Trees Fight Crime ... 48\n"
            "Bibliography Notes ... 66\n"
            "\n"
            "How Did Yeast Become a Wine Maker? ... 68\n"
            "Bibliography Notes ... 118\n"
            "\n"
            "How Do We Locate Disease-Causing Mutations? ... 120\n"
            "Bibliography Notes ... 177\n"
            "\n"
            "10 Why Have Biologists Still Not Developed an HIV Vaccine? ... 178\n"
            "Bibliography Notes ... 232\n"
            "\n"
            "11 Was T. rex Just a Big Chicken? ... 234\n"
            "Epilogue: From Unmodified to Modified Peptides ... 264\n"
            "Bibliography ... 285\n"
        ),
        25: "74\nW hich Animal\n31\nGa ve Us SARS?\nEvolutionary tree reconstruction",
    }

    def fake_ocr_page(page) -> str:
        return fake_pages.get(page.number + 1, "")

    sections, method = detect_chapters(pdf, needs_ocr=True, ocr_page_fn=fake_ocr_page)
    assert method == "printed_toc"
    chapters = [s for s in sections if s.type == "chapter"]
    assert [(c.chapter, c.pdf_page_start, c.pdf_page_end) for c in chapters] == [
        (7, 25, 90),
        (8, 91, 142),
        (9, 143, 200),
        (10, 201, 256),
        (11, 257, 307),
    ]
    assert [s.title for s in sections if s.type == "back_matter"] == ["Bibliography"]


def test_tier2a_toc_accepts_dotted_and_colon_numbered_chapters(tmp_path: Path, make_text_pdf):
    pages = ["Body text"] * 45
    pages[1] = (
        "Contents\n"
        "1. Introduction ... 1\n"
        "1.1 Motivation ... 3\n"
        "2: Methods ... 15\n"
        "3 - Results ... 30\n"
    )
    pages[4] = "Chapter 1\nIntroduction\nStarting the book..."
    pdf = make_text_pdf(tmp_path / "numbered_punct_toc.pdf", pages)

    sections, method = detect_chapters(pdf, needs_ocr=False)
    assert method == "printed_toc"
    chapters = [s for s in sections if s.type == "chapter"]
    assert [(c.chapter, c.pdf_page_start, c.pdf_page_end) for c in chapters] == [
        (1, 5, 18),
        (2, 19, 33),
        (3, 34, 45),
    ]


def test_tier2a_offset_calibration_handles_negative_offset(tmp_path: Path, make_blank_pdf):
    pdf = make_blank_pdf(tmp_path / "vol2_cont_pages.pdf", num_pages=50)
    fake_pages = {
        3: (
            "Contents\n"
            "Chapter 7: Which Animal Gave Us SARS? ... 350\n"
            "Chapter 8: Evolutionary Trees ... 370\n"
        ),
        12: "Chapter 7\nWhich Animal Gave Us SARS?\nOpening...",
        32: "Chapter 8\nEvolutionary Trees\nNext chapter...",
    }

    sections, method = detect_chapters(
        pdf, needs_ocr=True, ocr_page_fn=lambda page: fake_pages.get(page.number + 1, "")
    )
    assert method == "printed_toc"
    chapters = [s for s in sections if s.type == "chapter"]
    assert [(c.chapter, c.pdf_page_start, c.pdf_page_end) for c in chapters] == [
        (7, 12, 31),
        (8, 32, 50),
    ]


def test_bookmarks_classify_appendix_and_multiword_index_as_back_matter(
    tmp_path: Path, make_text_pdf
):
    pdf = make_text_pdf(
        tmp_path / "appendix_index.pdf",
        [f"Page {i}" for i in range(1, 41)],
        toc=[
            [1, "Chapter 7: SARS", 1],
            [1, "Appendix A: Proofs", 25],
            [1, "Subject Index", 33],
            [1, "Index of Terms", 37],
        ],
    )
    sections, method = detect_chapters(pdf, needs_ocr=False)
    assert method == "bookmarks"
    assert [(s.title, s.type) for s in sections] == [
        ("Chapter 7: SARS", "chapter"),
        ("Appendix A: Proofs", "back_matter"),
        ("Subject Index", "back_matter"),
        ("Index of Terms", "back_matter"),
    ]



