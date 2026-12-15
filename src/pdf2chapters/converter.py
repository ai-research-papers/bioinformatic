"""Stage 3: Per-chapter PDF slicing and local Docling conversion with figure extraction."""

from __future__ import annotations

from pathlib import Path
import os
import re
import sys
import tempfile
from typing import Callable, Literal

from PIL import Image
import pymupdf

from pdf2chapters.models import ChapterSpec, ConvertedChapter

DeviceChoice = Literal["auto", "cuda", "cpu"]
RunDoclingFn = Callable[[Path, bool, str, float], tuple[str, list[Image.Image | None]]]

_IMAGE_PLACEHOLDER = "<!-- image -->"
_CONVERTER_CACHE: dict[tuple[bool, str, float], object] = {}


def slice_pdf_pages(src_pdf: Path, start_page: int, end_page: int, dst_pdf: Path) -> Path:
    """Slice 1-based inclusive [start_page, end_page] from src_pdf into dst_pdf."""
    with pymupdf.open(src_pdf) as src_doc:
        total = len(src_doc)
        if start_page < 1 or end_page < start_page or end_page > total:
            raise ValueError(
                f"Invalid page slice [{start_page}, {end_page}] for PDF with {total} pages."
            )
        dst_pdf.parent.mkdir(parents=True, exist_ok=True)
        out_doc = pymupdf.open()
        try:
            out_doc.insert_pdf(src_doc, from_page=start_page - 1, to_page=end_page - 1)
            out_doc.save(dst_pdf)
        finally:
            out_doc.close()
    return dst_pdf


def _get_docling_converter(ocr_used: bool, device: str, image_scale: float):
    """Build or retrieve a cached Docling DocumentConverter for the given options."""
    key = (ocr_used, device, image_scale)
    if key in _CONVERTER_CACHE:
        return _CONVERTER_CACHE[key]

    # Disable experimental HuggingFace Xet transport (known to fail with CAS errors on Windows)
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    device_map = {
        "auto": AcceleratorDevice.AUTO,
        "cuda": AcceleratorDevice.CUDA,
        "cpu": AcceleratorDevice.CPU,
    }
    accel_device = device_map.get(device, AcceleratorDevice.AUTO)

    pipeline_options = PdfPipelineOptions(
        do_ocr=ocr_used,
        do_table_structure=True,
        generate_picture_images=True,
        images_scale=image_scale,
        ocr_options=RapidOcrOptions(force_full_page_ocr=ocr_used),
        accelerator_options=AcceleratorOptions(device=accel_device),
    )

    converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
        }
    )
    _CONVERTER_CACHE[key] = converter
    return converter


def _extract_body_picture_images(doc) -> list[Image.Image | None]:
    """Extract PIL images for BODY-layer PictureItems in export_to_markdown() traversal order."""
    from docling_core.types.doc import ContentLayer, PictureItem

    images: list[Image.Image | None] = []
    for item, _level in doc.iterate_items(
        included_content_layers={ContentLayer.BODY},
        traverse_pictures=False,
    ):
        if isinstance(item, PictureItem):
            try:
                img = item.get_image(doc)
            except Exception:
                img = None
            images.append(img)
    return images


def _run_docling(
    chapter_pdf: Path,
    ocr_used: bool,
    device: str,
    image_scale: float,
) -> tuple[str, list[Image.Image | None]]:
    """Run local Docling on a sliced single-chapter PDF and return (markdown, picture_images)."""
    converter = _get_docling_converter(ocr_used=ocr_used, device=device, image_scale=image_scale)
    result = converter.convert(chapter_pdf)
    doc = result.document

    markdown = doc.export_to_markdown(image_placeholder=_IMAGE_PLACEHOLDER)
    images = _extract_body_picture_images(doc)
    placeholder_count = markdown.count(_IMAGE_PLACEHOLDER)
    if placeholder_count != len(images):
        print(
            f"[warn] Placeholder count ({placeholder_count}) != extracted body pictures ({len(images)}) "
            f"for {chapter_pdf.name}",
            file=sys.stderr,
        )
    return markdown, images


def _is_cuda_oom(exc: BaseException) -> bool:
    msg = str(exc).lower()
    if "out of memory" in msg and ("cuda" in msg or "gpu" in msg or "cublas" in msg):
        return True
    cls_name = type(exc).__name__.lower()
    return "outofmemory" in cls_name


def _clear_cuda_cache() -> None:
    _CONVERTER_CACHE.clear()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def _save_figures_and_rewrite_markdown(
    markdown: str,
    raw_images: list[Image.Image | None],
    book_dir: Path,
    slug: str,
    min_image_px: int,
) -> tuple[str, list[str]]:
    """Save non-artifact figure images and rewrite Docling image placeholders with relative links."""
    images_rel_dir = f"images/{slug}"
    images_abs_dir = book_dir / "images" / slug

    # Clear stale figures from any earlier run of this chapter
    if images_abs_dir.exists():
        for old_png in images_abs_dir.glob("fig-*.png"):
            old_png.unlink(missing_ok=True)

    saved_rel_paths: list[str] = []
    replacements: list[str] = []
    fig_counter = 0

    for img in raw_images:
        if img is None:
            replacements.append("")
            continue
        w, h = img.size
        if w <= 0 or h <= 0 or (w < min_image_px and h < min_image_px):
            replacements.append("")
            continue

        fig_counter += 1
        images_abs_dir.mkdir(parents=True, exist_ok=True)
        filename = f"fig-{fig_counter:03d}.png"
        img.save(images_abs_dir / filename, format="PNG")
        rel_link = f"{images_rel_dir}/{filename}"
        saved_rel_paths.append(rel_link)
        replacements.append(f"![Figure {fig_counter}]({rel_link})")

    # Replace placeholders in document order
    idx = 0

    def _replace_match(_match: re.Match) -> str:
        nonlocal idx
        if idx < len(replacements):
            rep = replacements[idx]
            idx += 1
            return rep
        return ""

    rewritten = re.sub(re.escape(_IMAGE_PLACEHOLDER), _replace_match, markdown)
    # Collapse excessive blank lines left behind when tiny artifacts were dropped
    rewritten = re.sub(r"\n{3,}", "\n\n", rewritten).strip() + "\n"
    return rewritten, saved_rel_paths


def convert_chapter(
    src_pdf: Path,
    spec: ChapterSpec,
    book_dir: Path,
    *,
    ocr_used: bool,
    device: DeviceChoice = "auto",
    image_scale: float = 2.0,
    min_image_px: int = 40,
    run_docling_fn: RunDoclingFn | None = None,
) -> tuple[ConvertedChapter, str]:
    """Slice a single chapter PDF, convert via Docling, save cropped figures, and return metadata + Markdown."""
    runner = run_docling_fn or _run_docling

    with tempfile.TemporaryDirectory(prefix="pdf2chapters_") as tmp_dir:
        sliced_pdf = Path(tmp_dir) / f"{spec.slug}.pdf"
        slice_pdf_pages(src_pdf, spec.pdf_page_start, spec.pdf_page_end, sliced_pdf)

        try:
            raw_md, raw_images = runner(sliced_pdf, ocr_used, device, image_scale)
        except Exception as exc:
            if device != "cpu" and _is_cuda_oom(exc):
                print(
                    f"[warn] CUDA OOM on {spec.slug}; retrying on CPU...",
                    file=sys.stderr,
                )
                _clear_cuda_cache()
                raw_md, raw_images = runner(sliced_pdf, ocr_used, "cpu", image_scale)
            else:
                raise

    rewritten_md, saved_images = _save_figures_and_rewrite_markdown(
        markdown=raw_md,
        raw_images=raw_images,
        book_dir=book_dir,
        slug=spec.slug,
        min_image_px=min_image_px,
    )

    word_count = len(re.findall(r"\b\w+\b", rewritten_md))
    entry = ConvertedChapter(
        order=spec.order,
        chapter=spec.chapter,
        type=spec.type,
        title=spec.title,
        slug=spec.slug,
        markdown_file=f"{spec.slug}.md",
        images_dir=f"images/{spec.slug}",
        images=saved_images,
        pdf_page_start=spec.pdf_page_start,
        pdf_page_end=spec.pdf_page_end,
        ocr_used=ocr_used,
        word_count=word_count,
    )
    return entry, rewritten_md
