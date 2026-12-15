"""CLI entry point for pdf2chapters."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

import pymupdf

from pdf2chapters.chapters import (
    ChapterDetectionError,
    detect_chapters,
    export_chapters_json,
    load_chapters_json,
)
from pdf2chapters.converter import convert_chapter
from pdf2chapters.models import (
    BookManifest,
    ChapterSpec,
    filter_chapters,
    parse_only_spec,
    slugify,
)
from pdf2chapters.output import (
    is_chapter_completed,
    load_manifest,
    save_manifest,
    upsert_manifest_chapter,
    write_book_readme,
    write_chapter_markdown,
)
from pdf2chapters.quality import assess_text_quality


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pdf2chapters",
        description=(
            "Convert a single PDF into one Markdown file per chapter with "
            "per-chapter cropped figure images, YAML frontmatter, and manifest.json."
        ),
    )
    parser.add_argument("input_pdf", type=Path, help="Path to the input .pdf file.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("output"),
        help="Output root directory (default: ./output).",
    )
    parser.add_argument(
        "--inspect",
        action="store_true",
        help="Fast dry-run: detect text quality and chapter boundaries, print summary, and exit.",
    )
    parser.add_argument(
        "--export-chapters",
        type=Path,
        default=None,
        help="Export detected chapter split plan to a JSON file and exit.",
    )
    parser.add_argument(
        "--chapters",
        type=Path,
        default=None,
        help="Use a manual chapter split JSON file instead of auto-detection.",
    )
    parser.add_argument(
        "--only",
        type=str,
        default=None,
        help="Convert only selected chapter numbers (e.g. '1', '1,3,5', '7-9').",
    )
    parser.add_argument(
        "--include-extra",
        action="store_true",
        help="Also include front matter and back matter sections as separate .md files.",
    )
    parser.add_argument(
        "--ocr",
        choices=("auto", "on", "off"),
        default="auto",
        help="Full-page OCR mode (default: auto).",
    )
    parser.add_argument(
        "--resume",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Skip chapters whose .md file and manifest entry already exist (default: --resume).",
    )
    parser.add_argument(
        "--device",
        choices=("auto", "cuda", "cpu"),
        default="auto",
        help="Compute device for Docling (default: auto, with CUDA->CPU OOM fallback).",
    )
    parser.add_argument(
        "--image-scale",
        type=float,
        default=2.0,
        help="Render scale for cropped figure PNGs (default: 2.0).",
    )
    return parser


def _print_chapter_table(chapters: list[ChapterSpec]) -> None:
    print(f"{'#':>4}  {'Type':<12}  {'PDF Pages':<10}  {'Slug':<42}  Title")
    print("-" * 100)
    for ch in chapters:
        num = str(ch.chapter) if ch.chapter is not None else "-"
        pages = f"{ch.pdf_page_start}-{ch.pdf_page_end}"
        print(f"{num:>4}  {ch.type:<12}  {pages:<10}  {ch.slug:<42}  {ch.title}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    pdf_path: Path = args.input_pdf
    if not pdf_path.is_file():
        print(f"Error: PDF file not found: {pdf_path}", file=sys.stderr)
        return 1

    if args.image_scale <= 0:
        print("Error: --image-scale must be greater than 0.", file=sys.stderr)
        return 1

    only_set: set[int] | None = None
    if args.only is not None:
        try:
            only_set = parse_only_spec(args.only)
        except ValueError as exc:
            print(f"Error: invalid --only specification: {exc}", file=sys.stderr)
            return 1

    with pymupdf.open(pdf_path) as doc:
        total_pages = len(doc)
        book_title = (doc.metadata.get("title") or "").strip() or pdf_path.stem

    # Stage 1: Text quality assessment
    quality = assess_text_quality(pdf_path)
    if args.ocr == "on":
        ocr_used = True
    elif args.ocr == "off":
        ocr_used = False
    else:
        ocr_used = quality.needs_ocr

    print(
        f"PDF: {pdf_path.name} ({total_pages} pages) | "
        f"Text quality: {quality.reason.upper()} "
        f"(median_chars={quality.median_chars:.0f}, score={quality.readability_score:.2f}) | "
        f"OCR: {'ON' if ocr_used else 'OFF'}"
    )

    # Stage 2: Chapter detection or manual override
    if args.chapters is not None:
        if not args.chapters.is_file():
            print(f"Error: chapters JSON file not found: {args.chapters}", file=sys.stderr)
            return 1
        try:
            all_sections = load_chapters_json(args.chapters, total_pages=total_pages)
        except (ValueError, OSError, KeyError) as exc:
            print(f"Error loading chapters JSON: {exc}", file=sys.stderr)
            return 1
        detection_method = "manual_json"
    else:
        try:
            all_sections, detection_method = detect_chapters(pdf_path, needs_ocr=ocr_used)
        except ChapterDetectionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

    selected = filter_chapters(all_sections, include_extra=args.include_extra, only=only_set)

    if args.export_chapters is not None:
        export_targets = all_sections if args.include_extra else selected
        export_chapters_json(export_targets, args.export_chapters)
        print(f"Exported {len(export_targets)} section(s) to {args.export_chapters}")
        return 0

    print(f"Detection method: {detection_method} | Selected sections: {len(selected)}")
    if not selected:
        print("Error: no matching chapters selected.", file=sys.stderr)
        return 1

    if args.inspect:
        _print_chapter_table(selected)
        return 0

    # Stage 3: Per-chapter slicing & Docling conversion
    book_slug = slugify(pdf_path.stem)
    book_dir = args.output / book_slug
    book_dir.mkdir(parents=True, exist_ok=True)

    existing_manifest = load_manifest(book_dir)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = existing_manifest or BookManifest(
        book_title=book_title,
        book_slug=book_slug,
        source_pdf=pdf_path.name,
        total_pages=total_pages,
        ocr_detected=quality.needs_ocr,
        detection_method=detection_method,
        generated_at=now_iso,
        chapters=[],
    )

    converted_count = 0
    skipped_count = 0
    for idx, spec in enumerate(selected, start=1):
        if args.resume and is_chapter_completed(book_dir, manifest, spec.slug):
            print(f"[{idx}/{len(selected)}] Skipping {spec.slug} (already converted; use --no-resume to force)")
            skipped_count += 1
            continue

        t0 = time.time()
        print(
            f"[{idx}/{len(selected)}] Converting {spec.slug} "
            f"(pages {spec.pdf_page_start}-{spec.pdf_page_end}, OCR={'ON' if ocr_used else 'OFF'})...",
            flush=True,
        )
        entry, md_body = convert_chapter(
            pdf_path,
            spec,
            book_dir,
            ocr_used=ocr_used,
            device=args.device,
            image_scale=args.image_scale,
        )
        write_chapter_markdown(book_dir, entry, md_body, pdf_path.name)
        manifest = upsert_manifest_chapter(manifest, entry)
        manifest.generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        save_manifest(book_dir, manifest)
        converted_count += 1
        elapsed = time.time() - t0
        print(
            f"    -> {entry.markdown_file} ({entry.word_count} words, "
            f"{len(entry.images)} figures, {elapsed:.1f}s)",
            flush=True,
        )

    write_book_readme(book_dir, manifest)
    print(
        f"Done! Output: {book_dir} "
        f"(converted={converted_count}, skipped={skipped_count}, total_in_manifest={len(manifest.chapters)})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
