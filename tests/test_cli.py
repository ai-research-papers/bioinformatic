import json
from pathlib import Path

from pdf2chapters.cli import main
from pdf2chapters.models import ConvertedChapter


def test_cli_inspect_prints_table_and_exits_zero(tmp_path: Path, make_text_pdf, capsys):
    pdf = make_text_pdf(
        tmp_path / "sample-book.pdf",
        ["DNA replication in genomes is well studied. " * 10] * 10,
        toc=[[1, "Cover", 1], [1, "Chapter 1: Start", 2], [1, "Chapter 2: Next", 6]],
    )
    code = main([str(pdf), "--inspect"])
    assert code == 0
    out = capsys.readouterr().out
    assert "Chapter 1: Start" in out
    assert "Chapter 2: Next" in out
    assert "Cover" not in out  # chapters only by default


def test_cli_export_and_manual_chapters_roundtrip(tmp_path: Path, make_text_pdf):
    pdf = make_text_pdf(
        tmp_path / "book.pdf",
        ["Clean text for testing chapter export. " * 10] * 8,
        toc=[[1, "Chapter 1: Alpha", 1], [1, "Chapter 2: Beta", 5]],
    )
    export_path = tmp_path / "chapters.json"
    assert main([str(pdf), "--export-chapters", str(export_path)]) == 0
    data = json.loads(export_path.read_text(encoding="utf-8"))
    assert len(data) == 2
    assert main([str(pdf), "--chapters", str(export_path), "--inspect"]) == 0


def test_cli_full_conversion_and_resume(tmp_path: Path, make_text_pdf, monkeypatch):
    pdf = make_text_pdf(
        tmp_path / "book.pdf",
        ["Clean text for conversion test. " * 10] * 6,
        toc=[[1, "Chapter 1: Alpha", 1], [1, "Chapter 2: Beta", 4]],
    )
    converted_slugs = []

    def fake_convert(src_pdf, spec, book_dir, **kwargs):
        converted_slugs.append(spec.slug)
        return (
            ConvertedChapter(
                order=spec.order,
                chapter=spec.chapter,
                type=spec.type,
                title=spec.title,
                slug=spec.slug,
                markdown_file=f"{spec.slug}.md",
                images_dir=f"images/{spec.slug}",
                images=[],
                pdf_page_start=spec.pdf_page_start,
                pdf_page_end=spec.pdf_page_end,
                ocr_used=kwargs["ocr_used"],
                word_count=42,
            ),
            f"# {spec.title}\n\nHello world.\n",
        )

    monkeypatch.setattr("pdf2chapters.cli.convert_chapter", fake_convert)
    out_root = tmp_path / "out"

    # First run converts both chapters
    assert main([str(pdf), "-o", str(out_root)]) == 0
    assert converted_slugs == ["01-alpha", "02-beta"]
    assert (out_root / "book" / "manifest.json").exists()
    assert (out_root / "book" / "README.md").exists()

    # Second run with default --resume skips both
    converted_slugs.clear()
    assert main([str(pdf), "-o", str(out_root)]) == 0
    assert converted_slugs == []

    # Third run with --no-resume and --only 2 reconverts only Chapter 2
    assert main([str(pdf), "-o", str(out_root), "--no-resume", "--only", "2"]) == 0
    assert converted_slugs == ["02-beta"]


def test_cli_missing_file_returns_nonzero(tmp_path: Path, capsys):
    code = main([str(tmp_path / "does-not-exist.pdf")])
    assert code != 0
    assert "not found" in capsys.readouterr().err.lower()
