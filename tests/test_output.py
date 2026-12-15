from pathlib import Path

from pdf2chapters.models import BookManifest, ConvertedChapter
from pdf2chapters.output import (
    is_chapter_completed,
    load_manifest,
    save_manifest,
    upsert_manifest_chapter,
    write_book_readme,
    write_chapter_markdown,
)


def _sample_entry(order: int = 1, chapter: int = 1, slug: str = "01-replication") -> ConvertedChapter:
    return ConvertedChapter(
        order=order,
        chapter=chapter,
        type="chapter",
        title=f"Chapter {chapter}: Replication",
        slug=slug,
        markdown_file=f"{slug}.md",
        images_dir=f"images/{slug}",
        images=[f"images/{slug}/fig-001.png"],
        pdf_page_start=10,
        pdf_page_end=40,
        ocr_used=False,
        word_count=1200,
    )


def test_write_chapter_markdown_and_manifest_roundtrip(tmp_path: Path):
    entry = _sample_entry()
    md_path = write_chapter_markdown(tmp_path, entry, "# Heading\n\nBody text.\n", "book.pdf")
    content = md_path.read_text(encoding="utf-8")
    assert content.startswith("---\n")
    assert "# Heading" in content

    manifest = BookManifest(
        "Book", "book", "book.pdf", 100, False, "bookmarks", "2026-12-15T00:00:00Z", []
    )
    manifest = upsert_manifest_chapter(manifest, entry)
    save_manifest(tmp_path, manifest)

    loaded = load_manifest(tmp_path)
    assert loaded is not None
    assert len(loaded.chapters) == 1
    assert loaded.chapters[0].slug == "01-replication"
    assert is_chapter_completed(tmp_path, loaded, "01-replication") is True


def test_resume_reconverts_when_markdown_missing_or_empty(tmp_path: Path):
    entry = _sample_entry()
    manifest = BookManifest(
        "Book", "book", "book.pdf", 100, False, "bookmarks", "2026-12-15T00:00:00Z", [entry]
    )
    save_manifest(tmp_path, manifest)

    assert is_chapter_completed(tmp_path, manifest, "01-replication") is False
    (tmp_path / "01-replication.md").write_text("", encoding="utf-8")
    assert is_chapter_completed(tmp_path, manifest, "01-replication") is False
    (tmp_path / "01-replication.md").write_text("---\ntitle: x\n---\n\nhi", encoding="utf-8")
    assert is_chapter_completed(tmp_path, manifest, "01-replication") is True


def test_write_book_readme_contains_relative_links(tmp_path: Path):
    manifest = BookManifest(
        "Bioinformatics",
        "bioinformatics",
        "book.pdf",
        380,
        False,
        "bookmarks",
        "2026-12-15T00:00:00Z",
        [_sample_entry(1, 1, "01-replication"), _sample_entry(2, 2, "02-clocks")],
    )
    readme = write_book_readme(tmp_path, manifest)
    text = readme.read_text(encoding="utf-8")
    assert "[Chapter 1: Replication](01-replication.md)" in text
    assert "[Chapter 2: Replication](02-clocks.md)" in text
    assert "\\" not in text
