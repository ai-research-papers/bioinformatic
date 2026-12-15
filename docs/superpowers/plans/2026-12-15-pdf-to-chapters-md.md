# Local PDF-to-Chapters Markdown Converter (`pdf2chapters`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reusable, 100% local `uv` Python CLI (`pdf2chapters`) that splits any single `.pdf` into one Markdown file per chapter with per-chapter cropped figure images, YAML frontmatter, `manifest.json`, and `README.md`.

**Architecture:** Three-stage local pipeline: (1) `PyMuPDF` inspects body pages to detect scanned or garbled-font PDFs (like Vol II), (2) a 3-tier chapter detector resolves chapter boundaries via PDF bookmarks, printed TOC (with RapidOCR when needed) / clean-text heading scan, or manual JSON override, and (3) `PyMuPDF` slices one chapter PDF at a time for local `Docling` conversion with figure cropping, relative GitHub-safe image links, CUDA-to-CPU OOM fallback, and resumable incremental output.

**Tech Stack:** Python 3.11+, `uv`, `pymupdf` (`fitz`), `docling`, `rapidocr-onnxruntime`, `pillow`, `pyyaml`, `pytest`.

**Spec:** [2026-12-15-pdf-to-chapters-md-design.md](file:///a:/A-RESOURCE/ai-engineer/bioinformatic/docs/superpowers/specs/2026-12-15-pdf-to-chapters-md-design.md)

## Global Constraints

- **OS & Runtime:** Windows, Python 3.11+, managed and invoked via `uv` (`uv run pdf2chapters ...`). Note: the workspace is inside a parent directory with unrelated git ownership, so skip `git commit` steps unless a dedicated local repo is initialized.
- **100% Local & Offline:** No cloud APIs or external OCR binaries (such as manual Tesseract installs); OCR uses `rapidocr-onnxruntime` via Python dependencies.
- **4 GB VRAM Safe:** Process one chapter at a time; auto-fallback from CUDA to CPU per chapter if CUDA OOM occurs.
- **GitHub Compatibility:** All Markdown image links must use forward-slash relative paths (`images/<chapter-slug>/fig-NNN.png`) and lowercase ASCII kebab-case slugs (max 60 chars).
- **Chapter Numbering & Defaults:** Chapters only by default (`--include-extra` adds `00-front-<MM>-<slug>.md` and `zz-back-<MM>-<slug>.md` with `chapter: null`); preserve printed chapter numbers when present (e.g., `07-...md` for Vol II Ch. 7), `--only` matches printed chapter numbers, `--resume` is enabled by default, filter tiny image artifacts `< 40x40` px.
- **Fast `--inspect`:** Tier 2b (full-book heading scan) runs only when `needs_ocr=False`; TOC-less OCR PDFs fail cleanly to Tier 3 (`--chapters <file.json>`).

## Review Focus

- **Clean non-Latin Unicode PDFs (e.g., Vietnamese/CJK/Cyrillic) must not false-positive as garbled:** Quality scoring must not mark valid non-Latin Unicode text as garbled just because English stopwords are absent. (Pinned in Task 2: `test_assess_clean_unicode_not_flagged_garbled`.)
- **Duplicate or prefix-colliding chapter slugs must not overwrite files or image folders:** Identical titles or titles truncated to the same 60-char slug must be deterministically disambiguated (`-2`, `-3`). (Pinned in Task 1: `test_deduplicate_slugs`.)
- **Bookmarks pointing to the same PDF page must not yield invalid `page_end < page_start` ranges:** Same-page outline entries must clamp `page_end >= page_start` without crashing slicing. (Pinned in Task 3: `test_bookmarks_same_page_entries_clamped`.)
- **Interrupted runs where a `.md` file was deleted or left empty must reconvert under `--resume`:** Resume logic must verify both the manifest record and a non-empty `.md` file on disk. (Pinned in Task 4: `test_resume_reconverts_when_markdown_missing_or_empty`.)
- **Windows backslashes in paths must never leak into Markdown links:** Image links in chapter `.md` files and `README.md` must always use `/` even on Windows. (Pinned in Task 5: `test_convert_chapter_markdown_links_use_forward_slashes`.)

## File Map

- `pyproject.toml` — `uv` project metadata, runtime & dev dependencies, `pdf2chapters` CLI entry point, pytest config.
- `src/pdf2chapters/__init__.py` — package version export.
- `src/pdf2chapters/models.py` — dataclasses (`ChapterSpec`, `TextQualityReport`, `ConvertedChapter`, `BookManifest`), slug/filename helpers, `--only` parser, chapter filtering, YAML frontmatter renderer.
- `src/pdf2chapters/quality.py` — Stage 1 text readability & scanned/garbled PDF detector.
- `src/pdf2chapters/chapters.py` — Stage 2 3-tier chapter detector (bookmarks, printed TOC + RapidOCR + offset calibration, clean-text heading scan) and manual chapter JSON load/export.
- `src/pdf2chapters/output.py` — atomic chapter `.md` writer, incremental `manifest.json` persistence, `--resume` check, `README.md` generator.
- `src/pdf2chapters/converter.py` — Stage 3 `PyMuPDF` chapter slicer, `Docling` per-chapter converter with figure extraction/filtering, Markdown relative-link rewriting, and CUDA→CPU OOM fallback.
- `src/pdf2chapters/cli.py` — `argparse` CLI wiring all flags, progress output, and exit codes.
- `tests/conftest.py` — reusable synthetic PDF builders using `PyMuPDF`.
- `tests/test_models.py`, `tests/test_quality.py`, `tests/test_chapters.py`, `tests/test_output.py`, `tests/test_converter.py`, `tests/test_cli.py` — unit and integration tests.

---

### Task 1: Project Scaffolding & Core Models

**Files:**
- Create: `pyproject.toml`
- Create: `src/pdf2chapters/__init__.py`
- Create: `src/pdf2chapters/models.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Consumes: standard library (`dataclasses`, `re`, `unicodedata`, `typing`), `pyyaml`.
- Produces (in `pdf2chapters.models`):
  - `SectionType = Literal["chapter", "front_matter", "back_matter"]`
  - `@dataclass class ChapterSpec(order: int, chapter: int | None, type: SectionType, title: str, slug: str, pdf_page_start: int, pdf_page_end: int)`
  - `@dataclass class TextQualityReport(needs_ocr: bool, reason: Literal["clean", "scanned", "garbled"], median_chars: float, readability_score: float, sampled_pages: list[int])`
  - `@dataclass class ConvertedChapter(order: int, chapter: int | None, type: SectionType, title: str, slug: str, markdown_file: str, images_dir: str, images: list[str], pdf_page_start: int, pdf_page_end: int, ocr_used: bool, word_count: int)`
  - `@dataclass class BookManifest(book_title: str, book_slug: str, source_pdf: str, total_pages: int, ocr_detected: bool, detection_method: str, generated_at: str, chapters: list[ConvertedChapter])`
  - `slugify(text: str, max_len: int = 60) -> str`
  - `make_section_slug(title: str, section_type: SectionType, chapter: int | None = None, extra_index: int = 1) -> str`
  - `deduplicate_slugs(specs: list[ChapterSpec]) -> list[ChapterSpec]`
  - `parse_only_spec(spec: str) -> set[int]`
  - `filter_chapters(chapters: list[ChapterSpec], include_extra: bool = False, only: set[int] | None = None) -> list[ChapterSpec]`
  - `render_frontmatter(entry: ConvertedChapter, source_pdf: str) -> str`

- [ ] **Step 1: Create `pyproject.toml` and `src/pdf2chapters/__init__.py`**

Configure `pyproject.toml` with `requires-python = ">=3.11"`, `build-system` using `hatchling`, dependencies `pymupdf>=1.24`, `docling>=2.0`, `rapidocr-onnxruntime>=1.3`, `pillow>=10.0`, `pyyaml>=6.0`, optional/dev dependency group `pytest>=8.0`, `[project.scripts]` entry `pdf2chapters = "pdf2chapters.cli:main"`, and `src` layout. Export `__version__ = "0.1.0"` in `src/pdf2chapters/__init__.py`.

- [ ] **Step 2: Sync `uv` environment and verify `pytest` runs**

Run: `uv sync --dev` (use `BypassSandbox: true` if network is required for wheel downloads) then `uv run pytest --version`
Expected: `pytest 8.x` (or newer) prints with exit code 0.

- [ ] **Step 3: Write failing tests in `tests/test_models.py`**

```python
import pytest
import yaml
from pdf2chapters.models import (
    ChapterSpec,
    ConvertedChapter,
    deduplicate_slugs,
    filter_chapters,
    make_section_slug,
    parse_only_spec,
    render_frontmatter,
    slugify,
)


def test_slugify_basic_and_max_len():
    assert slugify("Bioinformatics Algo'ms- Vol I") == "bioinformatics-algoms-vol-i"
    assert slugify("Chapter 1: Where in the Genome?") == "chapter-1-where-in-the-genome"
    long_slug = slugify("A " + "very " * 20 + "long title", max_len=60)
    assert len(long_slug) <= 60
    assert not long_slug.endswith("-")


def test_make_section_slug_preserves_chapter_number_and_extras():
    assert (
        make_section_slug("Chapter 7: Which Animal Gave Us SARS?", "chapter", chapter=7)
        == "07-which-animal-gave-us-sars"
    )
    assert (
        make_section_slug("About the Textbook", "front_matter", extra_index=1)
        == "00-front-01-about-the-textbook"
    )
    assert (
        make_section_slug("Bibliography", "back_matter", extra_index=2)
        == "zz-back-02-bibliography"
    )


def test_deduplicate_slugs():
    specs = [
        ChapterSpec(1, 1, "chapter", "Intro", "01-intro", 1, 10),
        ChapterSpec(2, 1, "chapter", "Intro", "01-intro", 11, 20),
        ChapterSpec(3, 1, "chapter", "Intro", "01-intro", 21, 30),
    ]
    deduped = deduplicate_slugs(specs)
    assert [s.slug for s in deduped] == ["01-intro", "01-intro-2", "01-intro-3"]


def test_parse_only_spec():
    assert parse_only_spec("1") == {1}
    assert parse_only_spec("1,3,5") == {1, 3, 5}
    assert parse_only_spec("7-9") == {7, 8, 9}
    assert parse_only_spec("1, 3-5") == {1, 3, 4, 5}
    for bad in ["", "0", "-1", "5-3", "abc"]:
        with pytest.raises(ValueError):
            parse_only_spec(bad)


def test_filter_chapters_defaults_and_only():
    specs = [
        ChapterSpec(1, None, "front_matter", "Cover", "00-front-01-cover", 1, 5),
        ChapterSpec(2, 7, "chapter", "Chapter 7: SARS", "07-sars", 6, 50),
        ChapterSpec(3, 8, "chapter", "Chapter 8: Trees", "08-trees", 51, 100),
        ChapterSpec(4, None, "back_matter", "Index", "zz-back-01-index", 101, 110),
    ]
    assert [c.chapter for c in filter_chapters(specs)] == [7, 8]
    assert len(filter_chapters(specs, include_extra=True)) == 4
    assert [c.chapter for c in filter_chapters(specs, include_extra=True, only={7})] == [7]


def test_render_frontmatter():
    entry = ConvertedChapter(
        order=1,
        chapter=1,
        type="chapter",
        title="Chapter 1: Replication",
        slug="01-replication",
        markdown_file="01-replication.md",
        images_dir="images/01-replication",
        images=["images/01-replication/fig-001.png"],
        pdf_page_start=31,
        pdf_page_end=90,
        ocr_used=False,
        word_count=5000,
    )
    fm = render_frontmatter(entry, "Bioinformatics Algo'ms- Vol I.pdf")
    assert fm.startswith("---\n") and fm.endswith("---\n\n")
    parsed = yaml.safe_load(fm.strip().strip("-"))
    assert parsed["title"] == "Chapter 1: Replication"
    assert parsed["order"] == 1
    assert parsed["type"] == "chapter"
    assert parsed["chapter"] == 1
    assert parsed["pdf_pages"] == [31, 90]
    assert parsed["image_count"] == 1
```

- [ ] **Step 4: Run test to verify it fails**

Run: `uv run pytest tests/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf2chapters.models'`.

- [ ] **Step 5: Implement `src/pdf2chapters/models.py`**

Implement all dataclasses and functions listed in the Interfaces block. In `make_section_slug`, strip leading `Chapter <N>[:.\-\s]*` (supporting Arabic or Roman numerals) from chapter titles before slugifying so `Chapter 7: Which Animal...` becomes `07-which-animal...` rather than `07-chapter-7-which-animal...`. Cap final slug at 60 characters without trailing hyphens; in `deduplicate_slugs`, append `-2`, `-3`, ... (trimming base slug if needed to stay `<= 60` chars).

- [ ] **Step 6: Run tests to verify they pass**

Run: `uv run pytest tests/test_models.py -v`
Expected: All 6 tests PASS.

---

### Task 2: Text Layer Quality Check (`quality.py`)

**Files:**
- Create: `tests/conftest.py`
- Create: `src/pdf2chapters/quality.py`
- Test: `tests/test_quality.py`

**Interfaces:**
- Consumes: `pdf2chapters.models.TextQualityReport`, `fitz` (`pymupdf`).
- Produces (in `pdf2chapters.quality`):
  - `score_text_readability(text: str) -> float` (returns `[0.0, 1.0]`, higher = cleaner)
  - `assess_text_quality(pdf_path: Path, sample_count: int = 10) -> TextQualityReport`
- Produces (in `tests/conftest.py`):
  - `make_text_pdf(path: Path, pages: list[str], toc: list[list] | None = None) -> Path`
  - `make_blank_pdf(path: Path, num_pages: int) -> Path`

- [ ] **Step 1: Create `tests/conftest.py` and failing tests in `tests/test_quality.py`**

In `tests/conftest.py`, add helper factories using `fitz.open()` to build small test PDFs with selectable text, optional TOC (`doc.set_toc(toc)`), or blank/image-only pages.

In `tests/test_quality.py`:

```python
from pathlib import Path
import pytest
from pdf2chapters.quality import assess_text_quality, score_text_readability


def test_assess_clean_english_pdf(tmp_path: Path, make_text_pdf):
    body = "DNA replication begins at a specific region in the genome called the origin of replication. " * 6
    pdf = make_text_pdf(tmp_path / "clean.pdf", [body] * 12)
    report = assess_text_quality(pdf)
    assert report.needs_ocr is False
    assert report.reason == "clean"
    assert report.readability_score >= 0.6


def test_assess_scanned_pdf(tmp_path: Path, make_blank_pdf):
    pdf = make_blank_pdf(tmp_path / "scanned.pdf", num_pages=10)
    report = assess_text_quality(pdf)
    assert report.needs_ocr is True
    assert report.reason == "scanned"
    assert report.median_chars < 80


def test_assess_garbled_vol2_style_pdf(tmp_path: Path, make_text_pdf):
    garbled = (
        "UJ@OJ FA@GFH EFSB R_ _F\\_> Tjb Cfstbst Nutlrbfk Trnulhb ft tjb Gbtrnpnhb Jntbh "
        "Na Cblrufry <6, <==?, f Oj`absb dnotnr afgbd H`u I`fahua tn Jnae Knae tn fttbad "
        "f wbdd`ae fad ojbokbd `atn \\nng 066 nc tjb Gbtrnpnhb Jntbh. "
    ) * 4
    pdf = make_text_pdf(tmp_path / "garbled.pdf", [garbled] * 12)
    report = assess_text_quality(pdf)
    assert report.needs_ocr is True
    assert report.reason == "garbled"


def test_assess_clean_unicode_not_flagged_garbled(tmp_path: Path, make_text_pdf):
    viet = (
        "Thuật toán sinh tin học giúp phân tích trình tự ADN và tìm vị trí khởi đầu sao chép "
        "trong hệ gen của vi khuẩn một cách chính xác và hiệu quả. "
    ) * 5
    pdf = make_text_pdf(tmp_path / "viet.pdf", [viet] * 8)
    report = assess_text_quality(pdf)
    assert report.needs_ocr is False
    assert report.reason == "clean"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_quality.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf2chapters.quality'`.

- [ ] **Step 3: Implement `src/pdf2chapters/quality.py`**

Implement `score_text_readability(text: str) -> float` and `assess_text_quality(pdf_path: Path, sample_count: int = 10) -> TextQualityReport`:
- Sample up to `sample_count` evenly spaced 1-based body pages (skipping page 1 if `total_pages > 4` and last page if `total_pages > 6`).
- If `median_chars < 80`: return `needs_ocr=True, reason="scanned"`.
- For `score_text_readability(text)`:
  - Tokenize on whitespace. Measure:
    1. `clean_token_ratio`: fraction of tokens free of abnormal mid-word symbols (`` ` ``, `@`, `\`, `<`, `>`, `|`, `~`, `[`, `]`, `^`, `_`, `\ufffd`, or control chars embedded inside alphanumeric runs).
    2. If the text is predominantly ASCII Latin letters (`>= 85%` of alphabetic chars are ASCII `[A-Za-z]`): combine `clean_token_ratio` with a basic Latin readability signal (fraction of lowercase alpha tokens of length `>= 2` containing at least one vowel `aeiouy`, plus presence of common English/European function words like `the`, `and`, `of`, `to`, `in`, `is`, `for`, `that`, `with`, `de`, `la`, `et`, `und`, `der` — note Vol II garbled text has almost zero common words AND many mid-word backticks/symbols AND vowel-starved tokens like `Tjb`, `Cfstbst`, `Gbtrnpnhb`, `Jntbh`).
    3. If the text has significant non-ASCII Unicode letters (`< 85%` ASCII alpha): base score on `clean_token_ratio` and absence of replacement/control chars so clean Vietnamese/CJK/Cyrillic PDFs score cleanly (`>= 0.8`).
- Flag `reason="garbled"` when `readability_score < 0.55`.

- [ ] **Step 4: Run tests and verify on synthetic + real workspace PDFs**

Run: `uv run pytest tests/test_quality.py -v`
Expected: All 4 tests PASS.
Also run a quick smoke check via `uv run python -c "from pathlib import Path; from pdf2chapters.quality import assess_text_quality; print('Vol I:', assess_text_quality(Path(\"Bioinformatics Algo'ms- Vol I.pdf\"))); print('Vol II:', assess_text_quality(Path(\"Bioinformatics Algo'ms-Vol II.pdf\")))"` (or using `glob.glob("*.pdf")`).
Expected: Vol I reports `needs_ocr=False, reason='clean'`; Vol II reports `needs_ocr=True, reason='garbled'`.

---

### Task 3: 3-Tier Chapter Detection & Manual JSON (`chapters.py`)

**Files:**
- Create: `src/pdf2chapters/chapters.py`
- Test: `tests/test_chapters.py`

**Interfaces:**
- Consumes: `pdf2chapters.models` (`ChapterSpec`, `SectionType`, `make_section_slug`, `deduplicate_slugs`), `fitz`, `rapidocr_onnxruntime` (lazy-imported for OCR TOC scanning).
- Produces (in `pdf2chapters.chapters`):
  - `class ChapterDetectionError(RuntimeError)`
  - `detect_chapters(pdf_path: Path, needs_ocr: bool = False, ocr_page_fn: Callable[[fitz.Page], str] | None = None) -> tuple[list[ChapterSpec], str]`
  - `load_chapters_json(json_path: Path, total_pages: int) -> list[ChapterSpec]`
  - `export_chapters_json(chapters: list[ChapterSpec], json_path: Path) -> None`

- [ ] **Step 1: Write failing tests in `tests/test_chapters.py`**

```python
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
        "front_matter", "front_matter", "chapter", "chapter", "back_matter"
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
        3: "Contents\nChapter 7: Which Animal Gave Us SARS? ....... 2\nChapter 8: How Do We Locate Disease-Causing Mutations? ... 30\nBibliography ... 50\n",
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
```

Also include in `tests/test_chapters.py`:
- `test_tier2a_printed_toc_clean_text`: clean bookmark-less PDF with printed `Contents` page at page 3 (`Chapter 7 ... 1`, `Chapter 8 ... 15`) and Chapter 7 heading on PDF page 11 -> detects `method == "printed_toc"`, `[(7, 11, 24), (8, 25, 40)]`.
- `test_tier2b_heading_scan_clean_text`: clean bookmark-less PDF with NO `Contents` page, `Chapter 1\nFirst Topic` on page 3 and `Chapter 2\nSecond Topic` on page 12 -> detects `method == "heading_scan"`, `[(1, 3, 11), (2, 12, 20)]`.
- `test_tier2b_skipped_when_needs_ocr_true`: scanned PDF with no bookmarks and no TOC (`ocr_page_fn` returns `""`) -> raises `ChapterDetectionError` without scanning all pages.
- `test_tier3_export_and_load_chapters_json`: roundtrips `ChapterSpec` list, and rejects out-of-bounds (`pdf_page_end > total_pages`) or inverted (`pdf_page_start > pdf_page_end`) ranges with `ValueError`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_chapters.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf2chapters.chapters'`.

- [ ] **Step 3: Implement `src/pdf2chapters/chapters.py`**

Implement:
- `extract_chapter_number(title: str) -> int | None` (parses `Chapter 7`, `Ch. 7`, Roman numerals `Chapter IV`).
- `classify_section(title: str, seen_chapter: bool) -> SectionType` (explicit `Chapter <N>` -> `"chapter"`; boilerplate titles like `cover`, `title page`, `copyright`, `contents`, `table of contents`, `list of ...`, `preface`, `overview`, `about the textbook`, `dedication`, `acknowledgements`, `foreword` -> `"front_matter"`; `bibliography`, `references`, `index`, `glossary`, `appendix`, `image courtesies`, `colophon` -> `"back_matter"`; non-boilerplate entries after front matter -> `"chapter"`).
- **Tier 1 (`_detect_from_bookmarks`)**: reads `doc.get_toc()`. Finds the shallowest outline level containing `Chapter` entries (or level 1 if none mention `Chapter`). Computes inclusive `[start, end]` ranges, clamping `end = max(start, next_start - 1)`. Assigns sequential chapter numbers only if chapters lack explicit numbers. Deduplicates slugs via `deduplicate_slugs`.
- **Tier 2a (`_detect_from_printed_toc`)**: scans pages `1..min(25, total_pages)` using PyMuPDF text if `not needs_ocr`, else RapidOCR on rendered PNGs (at ~150 DPI). Locates `Contents` / `Table of Contents` block (spanning consecutive TOC pages until chapter entries end). Parses chapter lines (`Chapter N ... <page>`, handling titles split across 2 lines where the page number is on the next line or right-aligned, and optional back-matter entries like `Bibliography` to bound the last chapter!). Calibrates `offset = actual_pdf_page - printed_page` by checking `/PageLabels` first or searching a window of pages (`toc_end + 1 .. min(total_pages, toc_end + printed_page + 25)`) for the first chapter's title/number. Validates resulting PDF page ranges within `[1, total_pages]`.
- **Tier 2b (`_detect_from_headings`)**: runs **only when `not needs_ocr`**. Scans pages for `Chapter <N>` lines near the top of a page (first 5 lines or larger-than-median font size), collects start pages and titles, builds `ChapterSpec` list.
- If zero chapters are detected across all enabled tiers, raises `ChapterDetectionError`.
- `export_chapters_json` / `load_chapters_json`: clean human-editable JSON schema (`[{"chapter": 7, "type": "chapter", "title": "...", "pdf_page_start": 25, "pdf_page_end": 70}, ...]`), recomputing `order` and `slug` cleanly on load and validating `1 <= start <= end <= total_pages`.

- [ ] **Step 4: Run tests and smoke-test `--inspect` detection on real Vol I & Vol II**

Run: `uv run pytest tests/test_chapters.py -v`
Expected: All tests PASS.
Then run a quick smoke test against both real PDFs in the workspace (`Bioinformatics Algo'ms- Vol I.pdf` and `Bioinformatics Algo'ms-Vol II.pdf`) to verify Vol I detects Chapters 1–6 via `"bookmarks"` and Vol II detects its chapters (Chapters 7–11 / whatever is in Vol II's printed TOC!) via `"printed_toc"` with accurate PDF page offsets! Fix any real-world TOC parsing nuance uncovered on Vol II and add a unit test for it.

---

### Task 4: Output Writer, Incremental Manifest & Resume (`output.py`)

**Files:**
- Create: `src/pdf2chapters/output.py`
- Test: `tests/test_output.py`

**Interfaces:**
- Consumes: `pdf2chapters.models` (`BookManifest`, `ConvertedChapter`, `render_frontmatter`).
- Produces (in `pdf2chapters.output`):
  - `write_chapter_markdown(book_dir: Path, entry: ConvertedChapter, markdown_body: str, source_pdf: str) -> Path`
  - `load_manifest(book_dir: Path) -> BookManifest | None`
  - `save_manifest(book_dir: Path, manifest: BookManifest) -> Path`
  - `upsert_manifest_chapter(manifest: BookManifest, entry: ConvertedChapter) -> BookManifest`
  - `is_chapter_completed(book_dir: Path, manifest: BookManifest | None, slug: str) -> bool`
  - `write_book_readme(book_dir: Path, manifest: BookManifest) -> Path`

- [ ] **Step 1: Write failing tests in `tests/test_output.py`**

```python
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


def _sample_entry(order=1, chapter=1, slug="01-replication") -> ConvertedChapter:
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

    manifest = BookManifest("Book", "book", "book.pdf", 100, False, "bookmarks", "2026-12-15T00:00:00Z", [])
    manifest = upsert_manifest_chapter(manifest, entry)
    save_manifest(tmp_path, manifest)

    loaded = load_manifest(tmp_path)
    assert loaded is not None
    assert len(loaded.chapters) == 1
    assert loaded.chapters[0].slug == "01-replication"
    assert is_chapter_completed(tmp_path, loaded, "01-replication") is True


def test_resume_reconverts_when_markdown_missing_or_empty(tmp_path: Path):
    entry = _sample_entry()
    manifest = BookManifest("Book", "book", "book.pdf", 100, False, "bookmarks", "2026-12-15T00:00:00Z", [entry])
    save_manifest(tmp_path, manifest)

    assert is_chapter_completed(tmp_path, manifest, "01-replication") is False
    (tmp_path / "01-replication.md").write_text("", encoding="utf-8")
    assert is_chapter_completed(tmp_path, manifest, "01-replication") is False
    (tmp_path / "01-replication.md").write_text("---\ntitle: x\n---\n\nhi", encoding="utf-8")
    assert is_chapter_completed(tmp_path, manifest, "01-replication") is True


def test_write_book_readme_contains_relative_links(tmp_path: Path):
    manifest = BookManifest(
        "Bioinformatics", "bioinformatics", "book.pdf", 380, False, "bookmarks", "2026-12-15T00:00:00Z",
        [_sample_entry(1, 1, "01-replication"), _sample_entry(2, 2, "02-clocks")],
    )
    readme = write_book_readme(tmp_path, manifest)
    text = readme.read_text(encoding="utf-8")
    assert "[Chapter 1: Replication](01-replication.md)" in text
    assert "[Chapter 2: Replication](02-clocks.md)" in text
    assert "\\" not in text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_output.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf2chapters.output'`.

- [ ] **Step 3: Implement `src/pdf2chapters/output.py`**

Implement atomic writes (write to `.tmp` in same directory, then `os.replace`) for both `.md` and `manifest.json`, `upsert_manifest_chapter` keeping chapters sorted by `order`, `is_chapter_completed` checking manifest membership + non-empty file size (`st_size > 0`), and `write_book_readme` generating a clean Markdown TOC table with forward-slash links, page ranges, and figure counts.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_output.py -v`
Expected: All 3 tests PASS.

---

### Task 5: Per-Chapter Slicing & Docling Conversion (`converter.py`)

**Files:**
- Create: `src/pdf2chapters/converter.py`
- Test: `tests/test_converter.py`

**Interfaces:**
- Consumes: `pdf2chapters.models` (`ChapterSpec`, `ConvertedChapter`), `fitz`, `docling`, `PIL.Image`.
- Produces (in `pdf2chapters.converter`):
  - `slice_pdf_pages(src_pdf: Path, start_page: int, end_page: int, dst_pdf: Path) -> Path`
  - `convert_chapter(src_pdf: Path, spec: ChapterSpec, book_dir: Path, *, ocr_used: bool, device: Literal["auto", "cuda", "cpu"] = "auto", image_scale: float = 2.0, min_image_px: int = 40, run_docling_fn: Callable | None = None) -> tuple[ConvertedChapter, str]`

- [ ] **Step 1: Write failing tests in `tests/test_converter.py`**

```python
from pathlib import Path
from PIL import Image
import fitz
import pytest
from pdf2chapters.converter import convert_chapter, slice_pdf_pages
from pdf2chapters.models import ChapterSpec


def test_slice_pdf_pages_inclusive_range(tmp_path: Path, make_text_pdf):
    src = make_text_pdf(tmp_path / "book.pdf", [f"Page {i}" for i in range(1, 11)])
    dst = slice_pdf_pages(src, 3, 5, tmp_path / "slice.pdf")
    with fitz.open(dst) as doc:
        assert len(doc) == 3
        assert "Page 3" in doc[0].get_text()
        assert "Page 5" in doc[2].get_text()


def test_convert_chapter_filters_tiny_images_and_uses_forward_slashes(tmp_path: Path, make_text_pdf):
    src = make_text_pdf(tmp_path / "book.pdf", ["Ch1 p1", "Ch1 p2"])
    spec = ChapterSpec(1, 1, "chapter", "Chapter 1: Intro", "01-intro", 1, 2)

    tiny = Image.new("RGB", (20, 20), "white")
    real_fig = Image.new("RGB", (300, 200), "blue")

    def fake_docling(chapter_pdf: Path, ocr_used: bool, device: str, image_scale: float):
        # Returns (markdown_with_placeholders, list_of_pil_images)
        return ("# Intro\n\n<!-- image -->\n\nParagraph.\n\n<!-- image -->\n", [tiny, real_fig])

    entry, md = convert_chapter(
        src, spec, tmp_path / "out", ocr_used=False, run_docling_fn=fake_docling
    )
    assert entry.images == ["images/01-intro/fig-001.png"]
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_converter.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf2chapters.converter'`.

- [ ] **Step 3: Implement `src/pdf2chapters/converter.py`**

Implement:
- `slice_pdf_pages(src_pdf, start_page, end_page, dst_pdf)`: opens `src_pdf` with `fitz`, validates `1 <= start_page <= end_page <= len(doc)`, inserts `from_page=start_page-1, to_page=end_page-1` into a new `fitz.open()`, saves to `dst_pdf`.
- Default Docling runner `_run_docling(chapter_pdf: Path, ocr_used: bool, device: str, image_scale: float) -> tuple[str, list[Image.Image | None]]`:
  - Builds `PdfPipelineOptions`: `do_ocr=ocr_used`, `do_table_structure=True`, `generate_picture_images=True`, `images_scale=image_scale`, `ocr_options=RapidOcrOptions(force_full_page_ocr=ocr_used)`, `accelerator_options=AcceleratorOptions(device=...)` mapping `"auto" -> AcceleratorDevice.AUTO`, `"cuda" -> AcceleratorDevice.CUDA`, `"cpu" -> AcceleratorDevice.CPU`.
  - Runs `DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}).convert(chapter_pdf)`.
  - Exports Markdown with image placeholder `<!-- image -->` (`doc.export_to_markdown(image_placeholder="<!-- image -->")`) and collects PIL images in document order from `doc.pictures` (`pic.get_image(doc)`).
- In `convert_chapter`:
  - Uses `tempfile.TemporaryDirectory()` for the sliced chapter PDF so it is always cleaned up.
  - Calls `run_docling_fn` (default `_run_docling`); if `device == "auto"` (or `"cuda"`) raises an OOM error (`"out of memory"` in message or `torch.cuda.OutOfMemoryError`), clears `torch.cuda.empty_cache()` if available, logs a warning, and retries once with `device="cpu"`.
  - Walks each `<!-- image -->` placeholder paired with its extracted PIL image: if image is `None` or `(w < min_image_px and h < min_image_px)` (or `w <= 0 or h <= 0`), removes the placeholder; otherwise saves PNG to `book_dir / "images" / spec.slug / f"fig-{fig_idx:03d}.png"` and replaces placeholder with `f"![Figure {fig_idx}](images/{spec.slug}/fig-{fig_idx:03d}.png)"` (always forward slashes).
  - Computes `word_count` and returns `(ConvertedChapter, markdown_body)`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_converter.py -v`
Expected: All 3 tests PASS.

---

### Task 6: CLI Entry Point & End-to-End Verification (`cli.py`)

**Files:**
- Create: `src/pdf2chapters/cli.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `models`, `quality`, `chapters`, `converter`, `output`.
- Produces (in `pdf2chapters.cli`):
  - `build_parser() -> argparse.ArgumentParser`
  - `main(argv: list[str] | None = None) -> int`

- [ ] **Step 1: Write failing tests in `tests/test_cli.py`**

```python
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
                order=spec.order, chapter=spec.chapter, type=spec.type,
                title=spec.title, slug=spec.slug, markdown_file=f"{spec.slug}.md",
                images_dir=f"images/{spec.slug}", images=[],
                pdf_page_start=spec.pdf_page_start, pdf_page_end=spec.pdf_page_end,
                ocr_used=kwargs["ocr_used"], word_count=42,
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_cli.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf2chapters.cli'`.

- [ ] **Step 3: Implement `src/pdf2chapters/cli.py`**

Wire all flags from the spec (`input_pdf`, `-o/--output`, `--inspect`, `--export-chapters`, `--chapters`, `--only`, `--include-extra`, `--ocr`, `--resume/--no-resume` via `argparse.BooleanOptionalAction`, `--device`, `--image-scale`), print concise progress/diagnostics (text quality check result, detection method, chapter table, per-chapter conversion progress, final summary), and return exit code `0` on success or non-zero with clear stderr messages on errors.

- [ ] **Step 4: Run full unit test suite**

Run: `uv run pytest -v`
Expected: All tests across all 6 test files PASS.

- [ ] **Step 5: Real-world verification on workspace PDFs (Vol I & Vol II)**

1. Run `uv run pdf2chapters "Bioinformatics Algo'ms- Vol I.pdf" --inspect`
   Expected: Reports `clean` text quality, detects Chapters 1–6 via `bookmarks`, prints clean page ranges.
2. Run `uv run pdf2chapters "Bioinformatics Algo'ms-Vol II.pdf" --inspect`
   Expected: Reports `garbled` text quality -> OCR enabled, detects Vol II chapters via `printed_toc`, prints clean chapter titles and page ranges.
3. Run a real single-chapter Docling conversion on Vol I (`uv run pdf2chapters "Bioinformatics Algo'ms- Vol I.pdf" --only 1 -o output`) and inspect the generated `.md`, YAML frontmatter, `images/<slug>/fig-001.png`, `manifest.json`, and `README.md` to verify clean Markdown, cropped figures, and zero broken links.
4. Run a real single-chapter Docling + OCR conversion on Vol II (first detected chapter via `--only <N>`) and verify readable English Markdown (zero `"Onatbats"` gibberish!) plus cropped figures.
