"""Shared pytest fixtures for generating synthetic PDFs via PyMuPDF."""

from __future__ import annotations

from pathlib import Path
import pymupdf
import pytest


@pytest.fixture
def make_text_pdf():
    """Factory creating a multi-page PDF with embedded Unicode text and optional TOC."""

    def _factory(
        path: Path,
        pages: list[str],
        toc: list[list] | None = None,
        font_size: float = 11.0,
    ) -> Path:
        doc = pymupdf.open()
        for page_text in pages:
            page = doc.new_page(width=595, height=842)
            # Use insert_htmlbox so arbitrary Unicode (Vietnamese, CJK, etc.) renders and extracts cleanly
            rect = pymupdf.Rect(50, 50, 545, 792)
            escaped = (
                page_text.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace("\n", "<br>")
            )
            page.insert_htmlbox(
                rect,
                f"<div style='font-family: sans-serif; font-size: {font_size}pt;'>{escaped}</div>",
            )
        if toc is not None:
            doc.set_toc(toc)
        doc.save(path)
        doc.close()
        return path

    return _factory


@pytest.fixture
def make_blank_pdf():
    """Factory creating a blank/image-only multi-page PDF with no text layer."""

    def _factory(path: Path, num_pages: int) -> Path:
        doc = pymupdf.open()
        for _ in range(num_pages):
            doc.new_page(width=595, height=842)
        doc.save(path)
        doc.close()
        return path

    return _factory
