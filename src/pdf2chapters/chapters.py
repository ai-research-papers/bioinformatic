"""Stage 2: 3-tier chapter boundary detection and manual JSON import/export."""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import re
from statistics import median
from typing import Callable

import pymupdf

from pdf2chapters.models import (
    ChapterSpec,
    SectionType,
    deduplicate_slugs,
    make_section_slug,
)


class ChapterDetectionError(RuntimeError):
    """Raised when no chapter boundaries can be automatically detected."""


_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

_CHAPTER_NUM_RE = re.compile(
    r"^\s*(?:chapter|ch\.?)\s+(\d+|[IVXLCDM]+)\b",
    re.IGNORECASE,
)
# Matches "8 How Did...", OCR-glued "8How Did...", and "1. Introduction" / "2: Methods" / "3 - Results"
_NUMBERED_TOPLEVEL_RE = re.compile(
    r"^\s*(\d{1,2})(?:\s*[.:\-\u2013\u2014]\s*|\s*)([A-Z][A-Za-z].*)$"
)

_FRONT_MATTER_KEYWORDS = (
    "cover",
    "title page",
    "half title",
    "copyright",
    "contents",
    "table of contents",
    "list of ",
    "preface",
    "overview",
    "about the textbook",
    "about this book",
    "about the author",
    "meet the author",
    "dedication",
    "acknowledg",
    "foreword",
    "prologue",
    "notation",
)

_BACK_MATTER_EXACT = frozenset(
    {
        "bibliography",
        "selected bibliography",
        "references",
        "index",
        "subject index",
        "author index",
        "name index",
        "glossary",
        "colophon",
        "afterword",
        "epilogue",
    }
)

_BACK_MATTER_PREFIXES = (
    "image courtesies",
    "figure credits",
    "photo credits",
    "credits",
    "index of ",
)

_APPENDIX_RE = re.compile(r"^appendi(?:x|ces)\b", re.IGNORECASE)

_TOC_HEADER_RE = re.compile(r"^\s*(?:table\s+of\s+)?contents\s*$", re.IGNORECASE)
_TOC_LINE_PAGE_RE = re.compile(r"^(.*?)(?:\s*[.\u2026·•:：_-]{2,}\s*|\s{2,})[.:：\s]*(\d{1,4})\s*$")
_TOC_LOOSE_PAGE_RE = re.compile(r"^(.*\S)[\s.:：]+(\d{1,4})\s*$")
_TOC_STOP_HEADINGS = ("list of ", "about the textbook", "about this book", "meet the author")


def _roman_to_int(roman: str) -> int | None:
    s = roman.upper()
    if not s or any(ch not in _ROMAN_VALUES for ch in s):
        return None
    total = 0
    prev = 0
    for ch in reversed(s):
        val = _ROMAN_VALUES[ch]
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    return total if total > 0 else None


def extract_chapter_number(title: str) -> int | None:
    """Extract an integer chapter number from titles like 'Chapter 7: ...' or 'Chapter IV'."""
    m = _CHAPTER_NUM_RE.match(title)
    if not m:
        return None
    raw = m.group(1)
    if raw.isdigit():
        return int(raw)
    return _roman_to_int(raw)


def classify_section(title: str, seen_chapter: bool) -> SectionType:
    """Classify an outline/TOC title as front_matter, chapter, or back_matter."""
    if extract_chapter_number(title) is not None:
        return "chapter"
    low = title.strip().lower()
    # "Bibliography Notes" is a per-chapter subsection, not book-level back matter
    if low.startswith("bibliography notes"):
        return "chapter"
    if (
        low in _BACK_MATTER_EXACT
        or _APPENDIX_RE.match(low)
        or any(low == kw or low.startswith(kw) for kw in _BACK_MATTER_PREFIXES)
    ):
        return "back_matter"
    if any(low == kw or low.startswith(kw) for kw in _FRONT_MATTER_KEYWORDS):
        return "front_matter"
    if not seen_chapter and len(low) <= 20 and low in {"title", "halftitle", "frontmatter"}:
        return "front_matter"
    return "chapter"


def _build_specs_from_raw(
    raw_entries: list[tuple[str, SectionType, int | None, int]],
    total_pages: int,
) -> list[ChapterSpec]:
    """Convert ordered (title, section_type, chapter_num, start_page) entries to ChapterSpecs."""
    if not raw_entries:
        return []

    has_explicit_nums = any(t == "chapter" and num is not None for _, t, num, _ in raw_entries)
    seq_chapter = 0
    front_idx = 0
    back_idx = 0

    specs: list[ChapterSpec] = []
    for idx, (title, sec_type, ch_num, start_page) in enumerate(raw_entries):
        clamped_start = max(1, min(total_pages, start_page))
        end_page = total_pages
        for _, _, _, next_start in raw_entries[idx + 1 :]:
            clamped_next = max(1, min(total_pages, next_start))
            if clamped_next > clamped_start:
                end_page = clamped_next - 1
                break
        end_page = max(clamped_start, min(total_pages, end_page))

        if sec_type == "chapter":
            seq_chapter += 1
            resolved_num = ch_num if has_explicit_nums and ch_num is not None else seq_chapter
            slug = make_section_slug(title, "chapter", chapter=resolved_num)
        elif sec_type == "front_matter":
            front_idx += 1
            resolved_num = None
            slug = make_section_slug(title, "front_matter", extra_index=front_idx)
        else:
            back_idx += 1
            resolved_num = None
            slug = make_section_slug(title, "back_matter", extra_index=back_idx)

        specs.append(
            ChapterSpec(
                order=idx + 1,
                chapter=resolved_num,
                type=sec_type,
                title=title.strip(),
                slug=slug,
                pdf_page_start=clamped_start,
                pdf_page_end=end_page,
            )
        )

    return deduplicate_slugs(specs)


def _detect_from_bookmarks(doc: pymupdf.Document) -> list[ChapterSpec] | None:
    """Tier 1: Detect chapter boundaries from PDF bookmarks / outline."""
    toc = doc.get_toc()
    if not toc:
        return None

    levels = sorted({entry[0] for entry in toc})
    chosen_level = levels[0]
    for lvl in levels:
        lvl_entries = [e for e in toc if e[0] == lvl]
        if sum(1 for _, title, _ in lvl_entries if extract_chapter_number(title) is not None) >= 1:
            chosen_level = lvl
            break

    filtered = [
        (title.strip(), int(page))
        for lvl, title, page in toc
        if lvl == chosen_level and title.strip()
    ]
    if not filtered:
        return None

    raw: list[tuple[str, SectionType, int | None, int]] = []
    seen_chapter = False
    for title, page in filtered:
        sec_type = classify_section(title, seen_chapter)
        if sec_type == "chapter":
            seen_chapter = True
        ch_num = extract_chapter_number(title) if sec_type == "chapter" else None
        raw.append((title, sec_type, ch_num, page))

    specs = _build_specs_from_raw(raw, len(doc))
    if not any(s.type == "chapter" for s in specs):
        return None
    return specs


class _DefaultRapidOcrReader:
    """Cached local RapidOCR reader supporting full-page and fast top-strip OCR."""

    def __init__(self) -> None:
        from rapidocr_onnxruntime import RapidOCR

        self._engine = RapidOCR()

    def read_page(self, page: pymupdf.Page, top_fraction: float | None = None) -> str:
        clip = None
        if top_fraction is not None:
            r = page.rect
            clip = pymupdf.Rect(r.x0, r.y0, r.x1, r.y0 + r.height * top_fraction)
        dpi = 115 if top_fraction is None else 120
        pix = page.get_pixmap(dpi=dpi, clip=clip)
        result, _ = self._engine(pix.tobytes("png"))
        if not result:
            return ""

        items = []
        for box, text, _score in result:
            xs = [pt[0] for pt in box]
            ys = [pt[1] for pt in box]
            t = text.strip()
            if t:
                items.append((sum(ys) / 4.0, min(xs), t))
        items.sort(key=lambda it: (it[0], it[1]))
        if not items:
            return ""

        # Group boxes into visual lines by vertical midpoint
        lines: list[tuple[float, list[tuple[float, str]]]] = []
        for ymid, xmin, txt in items:
            if lines and abs(ymid - lines[-1][0]) <= 12.0:
                lines[-1][1].append((xmin, txt))
            else:
                lines.append((ymid, [(xmin, txt)]))

        # Preserve large vertical gaps as blank lines so chapter boundaries remain visible
        ys = [y for y, _ in lines]
        gaps = [ys[i] - ys[i - 1] for i in range(1, len(ys)) if ys[i] - ys[i - 1] > 4.0]
        gap_threshold = median(gaps) * 1.38 if gaps else 9999.0

        rendered: list[str] = []
        for idx, (y, parts) in enumerate(lines):
            if idx > 0 and (y - lines[idx - 1][0]) >= gap_threshold:
                rendered.append("")
            parts.sort(key=lambda pair: pair[0])
            rendered.append(" ".join(txt for _, txt in parts))
        return "\n".join(rendered)


def _read_page_text(
    page: pymupdf.Page,
    needs_ocr: bool,
    ocr_page_fn: Callable[[pymupdf.Page], str] | None,
    default_ocr: _DefaultRapidOcrReader | None,
    cache: dict[tuple[int, float | None], str],
    top_fraction: float | None = None,
) -> str:
    key = (page.number, top_fraction)
    if key in cache:
        return cache[key]
    if not needs_ocr:
        text = page.get_text("text") or ""
    elif ocr_page_fn is not None:
        # Custom test/caller OCR callback always reads full page; reuse across top_fraction queries
        full_key = (page.number, None)
        if full_key not in cache:
            cache[full_key] = ocr_page_fn(page) or ""
        return cache[full_key]
    else:
        assert default_ocr is not None
        text = default_ocr.read_page(page, top_fraction=top_fraction)
    cache[key] = text
    return text


def _extract_page_num(line: str) -> tuple[str, int] | None:
    m = _TOC_LINE_PAGE_RE.match(line) or _TOC_LOOSE_PAGE_RE.match(line)
    if not m:
        return None
    title_part = m.group(1).strip(" .-\u2026·•:：")
    page_num = int(m.group(2))
    if not title_part or page_num <= 0:
        return None
    return title_part, page_num


def _select_spaced_candidates(
    candidates: list[tuple[int, str, int, int]],
    max_count: int,
    min_page_gap: int = 10,
) -> list[tuple[int, str, int]]:
    """Select up to max_count chapter candidates spaced apart by at least min_page_gap pages."""
    if not candidates or max_count <= 0:
        return []
    # Prefer high-priority candidates (immediately after Bibliography Notes or front matter)
    high = [c for c in candidates if c[3] >= 2]
    pool = high if len(high) >= 1 and len(high) <= max_count else candidates
    selected: list[tuple[int, str, int, int]] = []
    for cand in pool:
        if not selected or (cand[2] - selected[-1][2]) >= min_page_gap:
            selected.append(cand)
        elif cand[3] > selected[-1][3]:
            selected[-1] = cand
    # If still more than max_count, keep the highest-priority / largest-gap entries
    if len(selected) > max_count:
        selected = selected[-max_count:]
    return [(lidx, title, pno) for lidx, title, pno, _ in selected]


def _parse_toc_entries(toc_lines: list[str]) -> list[tuple[str, SectionType, int | None, int]]:
    """Parse chapter and back-matter entries with printed page numbers from TOC text lines."""
    explicit_chapters: list[tuple[int, str, int, int]] = []  # (line_idx, title, ch_num, page)
    gap_candidates: list[tuple[int, str, int, int]] = []  # (line_idx, title, page, priority)
    back_matters: list[tuple[int, str, int]] = []  # (line_idx, title, page)

    pending_chapter_num: int | None = None
    pending_title_parts: list[str] = []
    pending_line_idx: int = 0
    saw_blank_before = False
    prev_was_chapter_tail = False
    saw_roman_front = False

    def _flush_pending() -> None:
        nonlocal pending_chapter_num, pending_title_parts
        pending_chapter_num = None
        pending_title_parts = []

    for line_idx, raw_line in enumerate(toc_lines):
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            saw_blank_before = True
            continue

        # Detect front-matter Roman-numeral lines like "Acknowledgments ... xxi"
        if re.search(r"\s+[ivxlcdm]{1,6}\s*$", line, re.IGNORECASE) and _extract_page_num(line) is None:
            saw_roman_front = True
            prev_was_chapter_tail = True
            saw_blank_before = False
            continue

        # Ignore dotted subsection numbers like "7.1 Some Subsection ... 12"
        if re.match(r"^\d+\.\d+\b", line):
            _flush_pending()
            saw_blank_before = False
            prev_was_chapter_tail = False
            continue

        page_match = _extract_page_num(line)
        ch_num = extract_chapter_number(line)

        if ch_num is not None:
            if page_match:
                title_part, page_num = page_match
                explicit_chapters.append((line_idx, title_part, ch_num, page_num))
                _flush_pending()
            else:
                pending_chapter_num = ch_num
                pending_title_parts = [line]
                pending_line_idx = line_idx
            saw_blank_before = False
            prev_was_chapter_tail = False
            saw_roman_front = False
            continue

        m_num_top = _NUMBERED_TOPLEVEL_RE.match(line)
        if m_num_top and not re.match(r"^\d+\.\d+", line):
            cand_num = int(m_num_top.group(1))
            if page_match:
                title_body, page_num = page_match
                rest = re.sub(r"^\d+\s*[.:\-\u2013\u2014]?\s*", "", title_body).strip()
                explicit_chapters.append((line_idx, f"Chapter {cand_num}: {rest}", cand_num, page_num))
                _flush_pending()
                saw_blank_before = False
                prev_was_chapter_tail = False
                saw_roman_front = False
                continue
            else:
                pending_chapter_num = cand_num
                pending_title_parts = [f"Chapter {cand_num}: {m_num_top.group(2).strip()}"]
                pending_line_idx = line_idx
                saw_blank_before = False
                prev_was_chapter_tail = False
                saw_roman_front = False
                continue

        if pending_chapter_num is not None:
            if page_match:
                cont, page_num = page_match
                full_title = " ".join(pending_title_parts + ([cont] if cont else []))
                explicit_chapters.append((pending_line_idx, full_title, pending_chapter_num, page_num))
                _flush_pending()
            else:
                pending_title_parts.append(line)
            saw_blank_before = False
            prev_was_chapter_tail = False
            continue

        if page_match:
            title_part, page_num = page_match
            low_title = title_part.lower()
            sec_type = classify_section(title_part, seen_chapter=bool(explicit_chapters or gap_candidates))
            if sec_type == "back_matter":
                back_matters.append((line_idx, title_part, page_num))
            elif (
                (saw_blank_before or prev_was_chapter_tail or saw_roman_front)
                and sec_type == "chapter"
                and not low_title.startswith("bibliography notes")
            ):
                priority = 2 if (prev_was_chapter_tail or saw_roman_front) else 1
                gap_candidates.append((line_idx, title_part, page_num, priority))
            prev_was_chapter_tail = low_title.startswith("bibliography notes")
            saw_roman_front = False
        else:
            prev_was_chapter_tail = False

        saw_blank_before = False

    if not explicit_chapters:
        return []

    deduped_explicit: list[tuple[int, str, int, int]] = []
    seen_nums: set[int] = set()
    for item in explicit_chapters:
        if item[2] not in seen_nums:
            seen_nums.add(item[2])
            deduped_explicit.append(item)

    recovered: list[tuple[int, str, int, int]] = list(deduped_explicit)
    first_idx, _, first_num, first_page = deduped_explicit[0]
    if first_num > 1 and first_page > 15:
        before_cands = [
            c for c in gap_candidates
            if c[0] < first_idx and 1 <= c[2] < first_page
        ]
        chosen_before = _select_spaced_candidates(before_cands, max_count=first_num - 1)
        start_num = first_num - len(chosen_before)
        for offset_i, (c_idx, c_title, c_page) in enumerate(chosen_before):
            ch_n = start_num + offset_i
            recovered.append((c_idx, f"Chapter {ch_n}: {c_title}", ch_n, c_page))

    for (idx_a, _, num_a, page_a), (idx_b, _, num_b, page_b) in zip(
        deduped_explicit, deduped_explicit[1:]
    ):
        missing = num_b - num_a - 1
        if missing >= 1:
            mid_cands = [
                c for c in gap_candidates
                if idx_a < c[0] < idx_b and page_a < c[2] < page_b
            ]
            chosen_mid = _select_spaced_candidates(mid_cands, max_count=missing)
            if len(chosen_mid) == missing:
                for offset_i, (c_idx, c_title, c_page) in enumerate(chosen_mid):
                    ch_n = num_a + 1 + offset_i
                    recovered.append((c_idx, f"Chapter {ch_n}: {c_title}", ch_n, c_page))

    combined: list[tuple[int, str, SectionType, int | None, int]] = [
        (lidx, title, "chapter", ch_num, pno) for lidx, title, ch_num, pno in recovered
    ]
    max_ch_idx = max(lidx for lidx, _, _, _ in recovered)
    max_ch_page = max(pno for _, _, _, pno in recovered)
    for lidx, title, pno in back_matters:
        if lidx > max_ch_idx and pno > max_ch_page:
            combined.append((lidx, title, "back_matter", None, pno))

    combined.sort(key=lambda item: item[0])
    return [(title, sec_type, ch_num, pno) for _, title, sec_type, ch_num, pno in combined]


def _title_keywords(title: str) -> list[str]:
    cleaned = _CHAPTER_NUM_RE.sub("", title)
    # Split CamelCase words in case OCR omitted spaces (e.g. "WhichAnimalGaveUsSARS?")
    split_camel = re.sub(r"([a-z])([A-Z])", r"\1 \2", cleaned)
    split_camel = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", split_camel)
    words = re.findall(r"[A-Za-z]{4,}", split_camel.lower())
    return [
        w
        for w in words
        if w not in {"with", "from", "that", "this", "does", "what", "when", "where", "which"}
    ]


def _page_matches_chapter(page_text: str, ch_num: int | None, title: str) -> bool:
    top_lines = [ln.strip() for ln in page_text.splitlines() if ln.strip()][:15]
    top_blob = " ".join(top_lines).lower()
    if not top_blob:
        return False
    if ch_num is not None and re.search(rf"\bchapter\s+{ch_num}\b", top_blob):
        return True
    # Normalize spaces inside OCR'd display headings like "W hich Animal Ga ve Us SARS?"
    compact_blob = re.sub(r"\s+", "", top_blob)
    keywords = _title_keywords(title)
    if len(keywords) >= 2:
        hits = sum(1 for kw in keywords if kw in top_blob or kw in compact_blob)
        if hits >= min(3, max(2, len(keywords) // 2)):
            return True
    elif len(keywords) == 1 and (keywords[0] in top_blob or keywords[0] in compact_blob):
        return True
    return False


def _calibrate_toc_offset(
    doc: pymupdf.Document,
    first_chapter: tuple[str, SectionType, int | None, int],
    toc_end_page: int,
    needs_ocr: bool,
    ocr_page_fn: Callable[[pymupdf.Page], str] | None,
    default_ocr: _DefaultRapidOcrReader | None,
    cache: dict[tuple[int, float | None], str],
) -> int:
    """Resolve offset = pdf_page - printed_page for printed TOC entries."""
    title, _, ch_num, printed_page = first_chapter
    total_pages = len(doc)

    # Check PDF /PageLabels first (instant, avoids OCR when embedded labels exist)
    for pdf_page in range(toc_end_page + 1, total_pages + 1):
        label = (doc[pdf_page - 1].get_label() or "").strip()
        if label.isdigit() and int(label) == printed_page:
            return pdf_page - printed_page

    # Search body pages starting right after TOC so negative offsets (printed_page > pdf_page) work too
    search_start = toc_end_page + 1
    search_end = min(total_pages, max(toc_end_page + 50, toc_end_page + printed_page + 35))
    for pdf_page in range(search_start, search_end + 1):
        txt = _read_page_text(
            doc[pdf_page - 1],
            needs_ocr,
            ocr_page_fn,
            default_ocr,
            cache,
            top_fraction=0.40,
        )
        if _page_matches_chapter(txt, ch_num, title):
            return pdf_page - printed_page

    return 0


def _detect_from_printed_toc(
    doc: pymupdf.Document,
    needs_ocr: bool,
    ocr_page_fn: Callable[[pymupdf.Page], str] | None,
    default_ocr: _DefaultRapidOcrReader | None,
) -> list[ChapterSpec] | None:
    """Tier 2a: Locate printed Table of Contents in the first 25 pages and calibrate page offset."""
    total_pages = len(doc)
    scan_limit = min(25, total_pages)
    cache: dict[tuple[int, float | None], str] = {}

    toc_start_page: int | None = None
    for p in range(1, scan_limit + 1):
        # Fast top-38% strip scan to locate "Contents" / "Table of Contents" (handles LaTeX generous top margins)
        text = _read_page_text(
            doc[p - 1], needs_ocr, ocr_page_fn, default_ocr, cache, top_fraction=0.38
        )
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if any(_TOC_HEADER_RE.match(ln) for ln in lines[:6]):
            toc_start_page = p
            break

    if toc_start_page is None:
        return None

    toc_lines: list[str] = []
    toc_end_page = toc_start_page
    max_toc_page = min(total_pages, toc_start_page + 12)
    for p in range(toc_start_page, max_toc_page + 1):
        text = _read_page_text(
            doc[p - 1], needs_ocr, ocr_page_fn, default_ocr, cache, top_fraction=None
        )
        raw_lines = [ln.strip() for ln in text.splitlines()]
        non_empty = [ln for ln in raw_lines if ln]
        if p > toc_start_page:
            first_head = non_empty[0].lower() if non_empty else ""
            if any(first_head.startswith(stop) for stop in _TOC_STOP_HEADINGS):
                break
            numbered_lines = sum(1 for ln in non_empty if _extract_page_num(ln) is not None)
            if numbered_lines == 0:
                break
        toc_lines.extend(raw_lines)
        toc_end_page = p

    parsed = _parse_toc_entries(toc_lines)
    if not any(e[1] == "chapter" for e in parsed):
        return None

    first_ch = next(e for e in parsed if e[1] == "chapter")
    offset = _calibrate_toc_offset(
        doc, first_ch, toc_end_page, needs_ocr, ocr_page_fn, default_ocr, cache
    )

    adjusted: list[tuple[str, SectionType, int | None, int]] = []
    for title, sec_type, ch_num, printed_page in parsed:
        pdf_page = printed_page + offset
        if 1 <= pdf_page <= total_pages:
            adjusted.append((title, sec_type, ch_num, pdf_page))

    if not any(t == "chapter" for _, t, _, _ in adjusted):
        return None

    return _build_specs_from_raw(adjusted, total_pages)


def _detect_from_headings(doc: pymupdf.Document) -> list[ChapterSpec] | None:
    """Tier 2b: Scan clean-text pages for top-of-page Chapter headings."""
    raw: list[tuple[str, SectionType, int | None, int]] = []
    seen_nums: set[int] = set()

    for page_idx in range(len(doc)):
        text = doc[page_idx].get_text("text") or ""
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if not lines:
            continue
        for i, line in enumerate(lines[:5]):
            ch_num = extract_chapter_number(line)
            if ch_num is None or ch_num in seen_nums:
                continue
            if _TOC_LINE_PAGE_RE.match(line):
                continue
            remainder = _CHAPTER_NUM_RE.sub("", line).strip(" :.-\u2013\u2014")
            if not remainder and i + 1 < len(lines):
                title = f"Chapter {ch_num}: {lines[i + 1]}"
            else:
                title = line
            seen_nums.add(ch_num)
            raw.append((title, "chapter", ch_num, page_idx + 1))
            break

    if not raw:
        return None
    return _build_specs_from_raw(raw, len(doc))


def detect_chapters(
    pdf_path: Path,
    needs_ocr: bool = False,
    ocr_page_fn: Callable[[pymupdf.Page], str] | None = None,
) -> tuple[list[ChapterSpec], str]:
    """Detect chapter boundaries via Tier 1 bookmarks, Tier 2a printed TOC, or Tier 2b heading scan."""
    with pymupdf.open(pdf_path) as doc:
        bm_specs = _detect_from_bookmarks(doc)
        if bm_specs:
            return bm_specs, "bookmarks"

        default_ocr = _DefaultRapidOcrReader() if (needs_ocr and ocr_page_fn is None) else None
        toc_specs = _detect_from_printed_toc(
            doc,
            needs_ocr=needs_ocr,
            ocr_page_fn=ocr_page_fn,
            default_ocr=default_ocr,
        )
        if toc_specs:
            return toc_specs, "printed_toc"

        if not needs_ocr:
            heading_specs = _detect_from_headings(doc)
            if heading_specs:
                return heading_specs, "heading_scan"

    raise ChapterDetectionError(
        f"Could not automatically detect chapters in '{pdf_path.name}'. "
        "Provide a manual split file via --chapters <chapters.json>."
    )


def export_chapters_json(chapters: list[ChapterSpec], json_path: Path) -> None:
    """Write detected ChapterSpecs to a human-editable JSON file."""
    json_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(c) for c in chapters]
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_chapters_json(json_path: Path, total_pages: int) -> list[ChapterSpec]:
    """Load and validate a manual chapter split JSON file."""
    raw_data = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, list) or not raw_data:
        raise ValueError("Chapters JSON must be a non-empty list of chapter objects.")

    specs: list[ChapterSpec] = []
    front_idx = 0
    back_idx = 0
    seq_ch = 0
    for idx, item in enumerate(raw_data, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Entry #{idx} must be a JSON object.")
        for req in ("title", "pdf_page_start", "pdf_page_end"):
            if req not in item:
                raise ValueError(f"Entry #{idx} missing required field {req!r}.")

        title = str(item["title"]).strip()
        start = int(item["pdf_page_start"])
        end = int(item["pdf_page_end"])
        if start < 1 or end < start or end > total_pages:
            raise ValueError(
                f"Entry #{idx} ({title!r}) has invalid page range [{start}, {end}] "
                f"for PDF with {total_pages} pages."
            )

        sec_type: SectionType = item.get("type", "chapter")
        if sec_type not in ("chapter", "front_matter", "back_matter"):
            raise ValueError(f"Entry #{idx} has invalid type {sec_type!r}.")

        ch_num = item.get("chapter")
        if sec_type == "chapter":
            seq_ch += 1
            if ch_num is not None:
                ch_num = int(ch_num)
                if ch_num < 1:
                    raise ValueError(f"Entry #{idx} chapter number must be >= 1.")
            else:
                ch_num = seq_ch
            slug = item.get("slug") or make_section_slug(title, "chapter", chapter=ch_num)
        elif sec_type == "front_matter":
            front_idx += 1
            ch_num = None
            slug = item.get("slug") or make_section_slug(title, "front_matter", extra_index=front_idx)
        else:
            back_idx += 1
            ch_num = None
            slug = item.get("slug") or make_section_slug(title, "back_matter", extra_index=back_idx)

        specs.append(
            ChapterSpec(
                order=idx,
                chapter=ch_num,
                type=sec_type,
                title=title,
                slug=slug,
                pdf_page_start=start,
                pdf_page_end=end,
            )
        )

    return deduplicate_slugs(specs)
