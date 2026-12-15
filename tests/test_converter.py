from pathlib import Path
from PIL import Image
import pymupdf
import pytest

from pdf2chapters.converter import convert_chapter, slice_pdf_pages
from pdf2chapters.models import ChapterSpec


def test_slice_pdf_pages_inclusive_range(tmp_path: Path, make_text_pdf):
    src = make_text_pdf(tmp_path / "book.pdf", [f"Page {i}" for i in range(1, 11)])
    dst = slice_pdf_pages(src, 3, 5, tmp_path / "slice.pdf")
    with pymupdf.open(dst) as doc:
        assert len(doc) == 3
        assert "Page 3" in doc[0].get_text()
        assert "Page 5" in doc[2].get_text()

    with pytest.raises(ValueError):
        slice_pdf_pages(src, 0, 2, tmp_path / "bad1.pdf")
    with pytest.raises(ValueError):
        slice_pdf_pages(src, 5, 3, tmp_path / "bad2.pdf")
    with pytest.raises(ValueError):
        slice_pdf_pages(src, 1, 11, tmp_path / "bad3.pdf")


def test_convert_chapter_markdown_links_use_forward_slashes(tmp_path: Path, make_text_pdf):
    src = make_text_pdf(tmp_path / "book.pdf", ["Ch1 p1", "Ch1 p2"])
    spec = ChapterSpec(1, 1, "chapter", "Chapter 1: Intro", "01-intro", 1, 2)

    tiny = Image.new("RGB", (20, 20), "white")
    real_fig = Image.new("RGB", (300, 200), "blue")

    def fake_docling(chapter_pdf: Path, ocr_used: bool, device: str, image_scale: float):
        assert chapter_pdf.exists()
        return ("# Intro\n\n<!-- image -->\n\nParagraph.\n\n<!-- image -->\n", [tiny, real_fig])

    entry, md = convert_chapter(
        src, spec, tmp_path / "out", ocr_used=False, run_docling_fn=fake_docling
    )
    assert entry.images == ["images/01-intro/fig-001.png"]
    assert entry.images_dir == "images/01-intro"
    assert (tmp_path / "out" / "images" / "01-intro" / "fig-001.png").exists()
    assert "![Figure 1](images/01-intro/fig-001.png)" in md
    assert "\\" not in md
    assert "<!-- image -->" not in md
    assert entry.word_count >= 2


def test_convert_chapter_cuda_oom_falls_back_to_cpu(tmp_path: Path, make_text_pdf):
    src = make_text_pdf(tmp_path / "book.pdf", ["Page 1"])
    spec = ChapterSpec(1, 1, "chapter", "Chapter 1: Intro", "01-intro", 1, 1)
    devices_tried = []

    def flaky_docling(chapter_pdf: Path, ocr_used: bool, device: str, image_scale: float):
        devices_tried.append(device)
        if device != "cpu":
            raise RuntimeError("CUDA out of memory.")
        return ("# Recovered on CPU\n", [])

    entry, md = convert_chapter(
        src, spec, tmp_path / "out", ocr_used=True, device="auto", run_docling_fn=flaky_docling
    )
    assert devices_tried == ["auto", "cpu"]
    assert "Recovered on CPU" in md
    assert entry.ocr_used is True


def test_extract_body_picture_images_excludes_furniture_layer():
    from docling_core.types.doc import ContentLayer, PictureItem
    from pdf2chapters.converter import _extract_body_picture_images

    header_logo = Image.new("RGB", (100, 100), "red")
    body_fig1 = Image.new("RGB", (200, 150), "green")
    body_fig2 = Image.new("RGB", (250, 180), "blue")

    class FakePic(PictureItem):
        pass

    pic_furniture = object.__new__(FakePic)
    pic_body1 = object.__new__(FakePic)
    pic_body2 = object.__new__(FakePic)
    img_map = {id(pic_furniture): header_logo, id(pic_body1): body_fig1, id(pic_body2): body_fig2}
    FakePic.get_image = lambda self, doc: img_map[id(self)]

    class FakeDoc:
        pictures = [pic_furniture, pic_body1, pic_body2]

        def iterate_items(self, *, included_content_layers=None, traverse_pictures=False):
            assert included_content_layers == {ContentLayer.BODY}
            assert traverse_pictures is False
            yield (pic_body1, 0)
            yield ("text-item", 0)
            yield (pic_body2, 0)

    extracted = _extract_body_picture_images(FakeDoc())
    assert extracted == [body_fig1, body_fig2]

