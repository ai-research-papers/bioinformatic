"""Core data models, slug/filename helpers, and chapter filtering."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import re
import unicodedata
from typing import Literal

import yaml

SectionType = Literal["chapter", "front_matter", "back_matter"]

_CHAPTER_PREFIX_RE = re.compile(
    r"^\s*(?:chapter|ch\.?)\s+(?:\d+|[IVXLCDM]+)\s*[:.\-\u2013\u2014]?\s*",
    re.IGNORECASE,
)


@dataclass
class ChapterSpec:
    order: int
    chapter: int | None
    type: SectionType
    title: str
    slug: str
    pdf_page_start: int
    pdf_page_end: int


@dataclass
class TextQualityReport:
    needs_ocr: bool
    reason: Literal["clean", "scanned", "garbled"]
    median_chars: float
    readability_score: float
    sampled_pages: list[int]


@dataclass
class ConvertedChapter:
    order: int
    chapter: int | None
    type: SectionType
    title: str
    slug: str
    markdown_file: str
    images_dir: str
    images: list[str]
    pdf_page_start: int
    pdf_page_end: int
    ocr_used: bool
    word_count: int


@dataclass
class BookManifest:
    book_title: str
    book_slug: str
    source_pdf: str
    total_pages: int
    ocr_detected: bool
    detection_method: str
    generated_at: str
    chapters: list[ConvertedChapter]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> BookManifest:
        chapters = [ConvertedChapter(**c) for c in data.get("chapters", [])]
        return cls(
            book_title=data["book_title"],
            book_slug=data["book_slug"],
            source_pdf=data["source_pdf"],
            total_pages=int(data["total_pages"]),
            ocr_detected=bool(data["ocr_detected"]),
            detection_method=data["detection_method"],
            generated_at=data["generated_at"],
            chapters=chapters,
        )


def slugify(text: str, max_len: int = 60) -> str:
    """Convert arbitrary text to a lowercase ASCII kebab-case slug."""
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    # Remove apostrophes inside words (e.g. Algo'ms -> algoms)
    ascii_text = ascii_text.replace("'", "").replace("\u2019", "")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    if not slug:
        slug = "section"
    if len(slug) > max_len:
        slug = slug[:max_len].rstrip("-")
        if not slug:
            slug = "section"
    return slug


def make_section_slug(
    title: str,
    section_type: SectionType,
    chapter: int | None = None,
    extra_index: int = 1,
    max_len: int = 60,
) -> str:
    """Build a GitHub-safe sortable slug for chapters and front/back matter."""
    if section_type == "chapter":
        num = chapter if chapter is not None else extra_index
        prefix = f"{num:02d}-"
        cleaned = _CHAPTER_PREFIX_RE.sub("", title).strip() or title
    elif section_type == "front_matter":
        prefix = f"00-front-{extra_index:02d}-"
        cleaned = title
    else:
        prefix = f"zz-back-{extra_index:02d}-"
        cleaned = title

    body_max = max(1, max_len - len(prefix))
    body = slugify(cleaned, max_len=body_max)
    return f"{prefix}{body}"


def deduplicate_slugs(specs: list[ChapterSpec], max_len: int = 60) -> list[ChapterSpec]:
    """Ensure every ChapterSpec has a unique slug by appending -2, -3, ... on collision."""
    seen: dict[str, int] = {}
    result: list[ChapterSpec] = []
    for spec in specs:
        base = spec.slug
        if base not in seen:
            seen[base] = 1
            result.append(spec)
        else:
            count = seen[base] + 1
            while True:
                suffix = f"-{count}"
                trimmed = base[: max(1, max_len - len(suffix))].rstrip("-")
                candidate = f"{trimmed}{suffix}"
                if candidate not in seen:
                    seen[base] = count
                    seen[candidate] = 1
                    result.append(replace(spec, slug=candidate))
                    break
                count += 1
    return result


def parse_only_spec(spec: str) -> set[int]:
    """Parse chapter selection strings such as '1', '1,3,5', '7-9', '1, 3-5'."""
    if not spec or not spec.strip():
        raise ValueError("Chapter selection cannot be empty.")

    selected: set[int] = set()
    for raw_part in spec.split(","):
        part = raw_part.strip()
        if not part:
            raise ValueError(f"Empty token in chapter selection: {spec!r}")
        if "-" in part:
            bounds = part.split("-")
            if len(bounds) != 2 or not bounds[0].strip().isdigit() or not bounds[1].strip().isdigit():
                raise ValueError(f"Invalid chapter range: {part!r}")
            start, end = int(bounds[0].strip()), int(bounds[1].strip())
            if start < 1 or end < start:
                raise ValueError(f"Invalid chapter range bounds: {part!r}")
            selected.update(range(start, end + 1))
        else:
            if not part.isdigit():
                raise ValueError(f"Invalid chapter number: {part!r}")
            num = int(part)
            if num < 1:
                raise ValueError(f"Chapter number must be >= 1: {part!r}")
            selected.add(num)
    return selected


def filter_chapters(
    chapters: list[ChapterSpec],
    include_extra: bool = False,
    only: set[int] | None = None,
) -> list[ChapterSpec]:
    """Filter sections according to --include-extra and --only."""
    if only is not None:
        return [c for c in chapters if c.type == "chapter" and c.chapter in only]
    if include_extra:
        return list(chapters)
    return [c for c in chapters if c.type == "chapter"]


def render_frontmatter(entry: ConvertedChapter, source_pdf: str) -> str:
    """Render YAML frontmatter block for a chapter Markdown file."""
    data = {
        "title": entry.title,
        "order": entry.order,
        "type": entry.type,
        "chapter": entry.chapter,
        "slug": entry.slug,
        "source_pdf": source_pdf,
        "pdf_pages": [entry.pdf_page_start, entry.pdf_page_end],
        "ocr_used": entry.ocr_used,
        "images_dir": entry.images_dir,
        "image_count": len(entry.images),
    }
    dumped = yaml.safe_dump(data, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{dumped}\n---\n\n"
