"""Atomic chapter Markdown writer, incremental manifest persistence, and README generator."""

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile

from pdf2chapters.models import BookManifest, ConvertedChapter, render_frontmatter


def _atomic_write_text(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    return path


def write_chapter_markdown(
    book_dir: Path,
    entry: ConvertedChapter,
    markdown_body: str,
    source_pdf: str,
) -> Path:
    """Write a chapter Markdown file atomically with YAML frontmatter."""
    frontmatter = render_frontmatter(entry, source_pdf)
    body = markdown_body.lstrip("\n")
    full_text = f"{frontmatter}{body}"
    if not full_text.endswith("\n"):
        full_text += "\n"
    return _atomic_write_text(book_dir / entry.markdown_file, full_text)


def load_manifest(book_dir: Path) -> BookManifest | None:
    """Load manifest.json if it exists in book_dir."""
    manifest_path = book_dir / "manifest.json"
    if not manifest_path.exists():
        return None
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return BookManifest.from_dict(data)


def save_manifest(book_dir: Path, manifest: BookManifest) -> Path:
    """Persist manifest.json atomically."""
    payload = json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False) + "\n"
    return _atomic_write_text(book_dir / "manifest.json", payload)


def upsert_manifest_chapter(manifest: BookManifest, entry: ConvertedChapter) -> BookManifest:
    """Insert or replace a chapter entry by slug, keeping entries sorted by order."""
    updated = [c for c in manifest.chapters if c.slug != entry.slug]
    updated.append(entry)
    updated.sort(key=lambda c: (c.order, c.pdf_page_start))
    return replace(manifest, chapters=updated)


def is_chapter_completed(book_dir: Path, manifest: BookManifest | None, slug: str) -> bool:
    """Return True only when slug is recorded in manifest AND its .md exists and is non-empty."""
    if manifest is None:
        return False
    entry = next((c for c in manifest.chapters if c.slug == slug), None)
    if entry is None:
        return False
    md_path = book_dir / entry.markdown_file
    return md_path.is_file() and md_path.stat().st_size > 0


def write_book_readme(book_dir: Path, manifest: BookManifest) -> Path:
    """Generate a GitHub-ready README.md table of contents for the converted book."""
    lines = [
        f"# {manifest.book_title}",
        "",
        f"- **Source PDF:** `{manifest.source_pdf}`",
        f"- **Total Pages:** {manifest.total_pages}",
        f"- **Detection Method:** `{manifest.detection_method}`",
        f"- **OCR Detected:** `{manifest.ocr_detected}`",
        "",
        "## Chapters",
        "",
        "| # | Section | PDF Pages | Figures | Words |",
        "|---|---------|-----------|---------|-------|",
    ]
    for ch in manifest.chapters:
        num_label = str(ch.chapter) if ch.chapter is not None else ch.type.replace("_", " ")
        md_link = ch.markdown_file.replace("\\", "/")
        title_escaped = ch.title.replace("|", "\\|")
        lines.append(
            f"| {num_label} | [{title_escaped}]({md_link}) | "
            f"{ch.pdf_page_start}–{ch.pdf_page_end} | {len(ch.images)} | {ch.word_count} |"
        )
    lines.append("")
    return _atomic_write_text(book_dir / "README.md", "\n".join(lines))
