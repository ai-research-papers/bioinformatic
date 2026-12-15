# Design: Local PDF-to-Chapters Markdown Converter (`pdf2chapters`)

Date: 2026-12-15
Status: Draft (pending review & approval)

## 1. Intent & Why

Build a reusable, 100% local CLI tool that converts any single `.pdf` book or textbook into multiple `.md` files—one Markdown file per chapter—along with extracted figure images organized per chapter.

Each chapter `.md` file and its linked figures will serve as the clean source material for downstream generation of interactive learning content per chapter (terminology summaries, micro-lessons, quizzes, etc.) to be deployed on a GitHub website.

Because the output feeds both automated lesson/quiz generation and a public GitHub site:
- Text must be clean and readable (never garbled font output or broken spacing).
- Chapter boundaries must be accurate and predictable.
- Figures (including vector diagrams, not just raw raster images) must be cropped cleanly and linked with GitHub-compatible relative paths.
- Metadata must be machine-readable so downstream scripts can iterate over chapters cleanly.

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **Reusable across arbitrary PDFs**: Works on any textbook or multi-chapter PDF, not hardcoded to a specific book.
- **One `.md` per chapter + per-chapter images**: Produces clean, standalone chapter Markdown files with YAML frontmatter, relative Markdown links to extracted PNG figures in per-chapter folders, a `README.md` book TOC, and a machine-readable `manifest.json`.
- **100% local & offline**: No cloud API keys or network calls during conversion (after one-time local model download).
- **Handles both normal and broken-font / scanned PDFs**: Verified against the two real PDFs in the workspace:
  - `Bioinformatics Algo'ms- Vol I.pdf` (380 pages, PDF bookmarks for Chapters 1–6, normal text layer).
  - `Bioinformatics Algo'ms-Vol II.pdf` (314 pages, **no bookmarks**, corrupted ToUnicode font encoding whose raw text layer extracts as gibberish like `"Onatbats"` for `"Contents"`).
- **Safe & resumable on a 4 GB VRAM laptop**: Processes one chapter at a time to bound GPU/RAM usage and allow resuming interrupted runs without redoing completed chapters.
- **Inspectable & overridable chapter splits**: Supports a fast `--inspect` dry-run to preview detected chapters before running heavy conversion, plus a manual chapter-map JSON override for unusual PDFs.

### Non-Goals (Out of Scope for v1)
- Downstream generation of terminology summaries, micro-lessons, quizzes, or GitHub Pages site scaffolding (this tool only produces the structured chapter Markdown + images + manifest that feeds those workflows).
- Cloud VLM / commercial OCR API integrations.
- Dedicated heavy LaTeX equation OCR (e.g., Texify/Nougat); standard text/Unicode/Docling layout output is sufficient for v1.
- A fast `pymupdf4llm`-only alternate engine (`--fast` mode can be added later if needed, keeping v1 focused on one clean, reliable pipeline). *(Our call — can add if wanted.)*

### Anti-Goals (What Would Make This a Failure)
- Silently outputting garbled text (like Vol II's broken font layer) into Markdown without triggering OCR.
- Dumping an entire 300-page book into a single `.md` file when bookmarks are missing instead of detecting chapters or clearly asking the user for a chapter map.
- Missing vector diagrams by only extracting raw embedded raster images.
- Breaking image paths on GitHub (e.g., absolute Windows paths or backslashes `\` in Markdown image links).
- Crashing mid-book with CUDA OOM on a 4 GB VRAM GPU and losing progress on earlier chapters.

## 3. Constraints

- **OS & Runtime**: Windows, Python 3.11+, managed and invoked via `uv`.
- **Hardware**: NVIDIA GeForce RTX 3050 Laptop GPU (4 GB VRAM) + CPU fallback.
- **Local-only execution**: All PDF parsing, layout detection, OCR, and figure cropping run locally. No external OCR binaries (like manually installing Tesseract) required — OCR uses `RapidOCR` (ONNX) bundled via Python dependencies.
- **GitHub compatibility**: All Markdown image links use forward-slash relative paths (`images/<chapter-slug>/fig-001.png`) and URL-safe ASCII slugs.

## 4. Approaches Considered

### Option 1: Fast & Lightweight (`PyMuPDF` + `pymupdf4llm` + `RapidOCR` fallback)
- Splits by bookmarks/TOC/headings, converts normal text PDFs directly via `pymupdf4llm`, extracts embedded raster images, and falls back to `RapidOCR` on garbled/scanned PDFs.
- **Trade-offs**: Very fast (~20s per normal book) and minimal install, **but** misses or fragments vector-drawn diagrams (very common in algorithm/science textbooks) and produces rougher heading/table/layout structure on OCR'd books like Vol II.

### Option 2: Layout-Aware Local AI (`PyMuPDF` chapter splitter + `Docling` per chapter) — **Selected**
- Uses `PyMuPDF` (`fitz`) for fast inspection, garbled-text detection, chapter boundary discovery, and slicing the PDF into temporary per-chapter PDFs. Runs IBM's local `Docling` engine on each chapter to reconstruct headings, paragraphs, code blocks, tables, and **crop both raster and vector figures** into per-chapter image folders—automatically enabling `force_full_page_ocr=True` (via local RapidOCR) when broken fonts or scanned pages are detected.
- **Trade-offs**: Requires a one-time ~1–2 GB local model download and takes ~5–15 minutes per 350-page book, **but** delivers clean layout structure, accurate raster + vector figure cropping, uniform handling of Vol I and Vol II, safe memory usage on 4 GB VRAM via per-chapter chunking, and resumable runs.

### Option 3: Math-First Deep Learning (`PyMuPDF` chapter splitter + `Marker-PDF`)
- Same chapter pre-splitting, then runs `marker-pdf` (Surya + Texify) per chapter for full LaTeX `$...$` math reconstruction.
- **Trade-offs**: Highest math formula fidelity, **but** heaviest (~3–5 GB downloads), slowest (15–45+ min per book), and tightest on 4 GB VRAM with higher risk of CUDA OOM or slow CPU fallback on Windows.

**Why Option 2 was chosen**: The user picked Option 2 for its balance of high-quality figure extraction (including vector diagrams), clean structural Markdown for lesson generation, automatic handling of broken-font/scanned PDFs, and practical 100% local execution on a 4 GB VRAM laptop.

## 5. System Design

### 5.1 CLI Interface *(Our call on exact flags & ergonomics)*

Packaged as a clean local `uv` Python project (e.g., `pyproject.toml` + `src/pdf2chapters/`) runnable via:

```powershell
uv run pdf2chapters <input.pdf> [options]
```

Key options:
- `-o, --output <dir>`: Output root directory (default: `./output`, creating `<output>/<book-slug>/`).
- `--inspect`: Fast dry-run. Detects text quality (normal vs. garbled/scanned) and chapter boundaries, prints a summary table (`#`, `Type`, `Title`, `PDF Pages`), and exits without running Docling.
- `--export-chapters <path.json>`: Writes the detected chapter split plan to a JSON file so the user can review or hand-edit boundaries before converting.
- `--chapters <path.json>`: Uses a user-provided chapter split JSON instead of auto-detection.
- `--only <spec>`: Convert only selected chapters by printed chapter number (e.g., `--only 1`, `--only 1,3,5`, `--only 7-9` for a Vol II starting at Chapter 7). Extra front/back sections are not matched by numeric `--only`.
- `--include-extra`: Also emit front matter / back matter sections (e.g., Preface, Bibliography) as separate `.md` files. **Default: chapters only** so downstream lesson generation only sees actual chapters. *(Our call.)*
- `--ocr <auto|on|off>`: Controls full-page OCR (default: `auto`, triggered automatically when text-layer quality fails).
- `--resume / --no-resume`: Skip chapters whose `.md` output and manifest entry already exist (default: `--resume` enabled). *(Our call.)*
- `--device <auto|cuda|cpu>`: Compute device for Docling (default: `auto`, with automatic fallback to `cpu` if CUDA runs out of memory). *(Our call.)*
- `--image-scale <float>`: Render scale for cropped figures (default: `2.0`, ~144 DPI crisp PNGs). *(Our call.)*

### 5.2 Output Structure *(Our call on exact file layout & metadata schema)*

For an input like `Bioinformatics Algo'ms- Vol I.pdf`, the tool creates:

```text
output/
  bioinformatics-algoms-vol-i/
    manifest.json
    README.md
    01-where-in-the-genome-does-dna-replication-begin.md
    02-which-dna-patterns-play-the-role-of-molecular-clocks.md
    ...
    images/
      01-where-in-the-genome-does-dna-replication-begin/
        fig-001.png
        fig-002.png
      02-which-dna-patterns-play-the-role-of-molecular-clocks/
        fig-001.png
```

- **Chapter `.md` files & numbering** *(Our call)*:
  - Preserves the book's **printed chapter number** when present (e.g., Vol II starting at Chapter 7 writes `07-<slug>.md` with `chapter: 7`), falling back to 1-based sequential numbering (`01`, `02`, ...) only when chapters are unnumbered.
  - Named `<NN>-<slug>.md` (zero-padded chapter number, lowercase ASCII kebab-case slug, capped at 60 chars).
  - When `--include-extra` is enabled, front matter uses `00-front-<MM>-<slug>.md` and back matter uses `zz-back-<MM>-<slug>.md` (with `chapter: null` in frontmatter/manifest) so extras sort cleanly before/after chapters in GitHub without colliding with or shifting chapter numbers.
  - Begins with YAML frontmatter:
    ```yaml
    ---
    title: "Chapter 1: Where in the Genome Does DNA Replication Begin?"
    order: 1
    type: "chapter"
    chapter: 1
    slug: "01-where-in-the-genome-does-dna-replication-begin"
    source_pdf: "Bioinformatics Algo'ms- Vol I.pdf"
    pdf_pages: [31, 90]
    ocr_used: false
    images_dir: "images/01-where-in-the-genome-does-dna-replication-begin"
    image_count: 18
    ---
    ```
  - All figure links inside the chapter use GitHub-safe forward-slash relative paths:
    `![Figure 1](images/01-where-in-the-genome-does-dna-replication-begin/fig-001.png)`
- **`manifest.json`**:
  - Top-level book metadata (`book_title`, `book_slug`, `source_pdf`, `total_pages`, `ocr_detected`, `detection_method`, `generated_at`) plus an ordered `chapters` list (`order`, `chapter` (`int | null`), `type` (`"chapter" | "front_matter" | "back_matter"`), `title`, `slug`, `markdown_file`, `images_dir`, `images`, `pdf_page_start`, `pdf_page_end`, `ocr_used`, `word_count`).
  - Updated incrementally after each chapter finishes so resumed runs stay consistent.
- **`README.md`**:
  - Clean GitHub-rendered index with links to every generated chapter `.md` file, page range, and figure count.

### 5.3 Pipeline Stages

#### Stage 1: Text Layer Quality Check (`auto` OCR Detection)
- Samples ~10 evenly spaced body pages (avoiding cover/front pages) using `PyMuPDF`.
- Marks `needs_ocr = True` if either:
  1. **Scanned / image-only**: Median extracted text length is below a low threshold (e.g., < 80 characters/page), OR
  2. **Garbled font encoding** (like Vol II): Extracted text has a high ratio of abnormal mid-word punctuation/control symbols (e.g., backticks, brackets, `<`, `>` inside letter tokens) or fails basic readable-word / common-word checks.
- Prints a clear diagnostic explaining why OCR was enabled or skipped (e.g., `Text quality check: GARBLED (score=0.04) -> enabling full-page OCR`).

#### Stage 2: 3-Tier Chapter Detection
1. **Tier 1 — PDF Bookmarks / Outline (`doc.get_toc()`)**:
   - Inspects top-level outline entries (or level where `Chapter` entries appear).
   - Classifies entries into `chapter` vs `front_matter`/`back_matter` (filtering boilerplate like `Cover`, `Contents`, `Copyright`, `Bibliography`, `Index`, `Image Courtesies`, `List of ...` unless `--include-extra` is set).
   - Computes 1-based inclusive `[page_start, page_end]` ranges per chapter (where each entry ends at `next_entry_start - 1`, and the last chapter ends before back-matter starts or at `total_pages`).
2. **Tier 2 — Content-Based Detection (for bookmark-less PDFs like Vol II)**:
   - **2a. Printed Table of Contents parsing**: Scans the first ~25 pages (using PyMuPDF text if clean, or fast local RapidOCR on rendered pages if `needs_ocr=True`) to locate the `Contents` / `Table of Contents` pages. Parses chapter entries (`Chapter N: Title ... <printed_page>`), then calibrates the `printed_page -> pdf_page` offset by checking embedded PDF page labels if present and verifying where the first detected chapter title actually begins in the PDF body (using PyMuPDF text if clean, or RapidOCR on a small candidate window of body pages if `needs_ocr=True`).
   - **2b. Heading scan fallback (clean-text PDFs only)** *(Our call)*: If no printed TOC is found and `needs_ocr=False`, scans pages for chapter-opener patterns (`Chapter N`, `CHAPTER N`, etc. near the top of a page / in large font) to locate chapter start pages. For scanned/garbled PDFs (`needs_ocr=True`) that also lack a parseable printed TOC, skips full-book OCR scanning so `--inspect` stays fast and routes cleanly to Tier 3 (`--chapters`).
3. **Tier 3 — Manual Override / Clear Failure**:
   - If `--chapters <file.json>` is supplied, uses it directly (skipping auto-detection) after validating page bounds.
   - If auto-detection finds zero chapters, exits with a clear error message explaining how to run `--export-chapters` / provide a `--chapters` JSON file rather than silently producing a giant single-file dump.

#### Stage 3: Per-Chapter Slicing & Docling Conversion
- For each selected chapter (skipping already-completed ones when `--resume` is active):
  1. Uses `PyMuPDF` to slice the chapter's exact page range into a temporary PDF inside a temp directory (cleaned up automatically).
  2. Configures `Docling`'s `DocumentConverter` with `PdfPipelineOptions`:
     - `do_ocr = needs_ocr` (with `force_full_page_ocr = True` when `needs_ocr` is true, using RapidOCR).
     - `do_table_structure = True`
     - `generate_picture_images = True`
     - `images_scale = <image_scale>`
     - Device set per `--device`; if CUDA OOM occurs on a chapter, automatically logs a warning and retries that chapter on CPU so the run completes cleanly.
  3. Extracts each detected picture element from Docling's document object, filtering out tiny noise artifacts (e.g., width < 40px and height < 40px) *(Our call)*, and saves real figures to `images/<chapter-slug>/fig-001.png`, `fig-002.png`, etc.
  4. Exports the chapter's Markdown referencing those exact relative paths, prepends YAML frontmatter, writes `<NN>-<slug>.md` atomically, and updates `manifest.json`.
- After all chapters finish, writes `README.md`.

### 5.4 Decisions Made by the User vs. Our Calls

**Decided by the user:**
- Reusable script for any PDF (not just the two Bioinformatics books).
- Single `.pdf` → multiple `.md` files, one per chapter.
- Output feeds downstream interactive lesson generation (terminology summaries, micro-lessons, quizzes) deployed to a GitHub website.
- 100% local / offline execution (no cloud APIs).
- Extract figure images corresponding to each chapter.
- Architecture: Option 2 (`PyMuPDF` chapter splitter + `Docling` per chapter).

**Our calls (review & override if you'd like):**
- Exclude front/back matter (`Cover`, `Contents`, `Bibliography`, `Image Courtesies`) by default, with `--include-extra` to include them as `00-front-<MM>-<slug>.md` / `zz-back-<MM>-<slug>.md`.
- Preserve printed chapter numbers when detected (so a Volume II starting at Chapter 7 outputs `07-...md` and matches `--only 7`), falling back to `01, 02, ...` for unnumbered chapters.
- Keep `--inspect` fast on scanned/garbled PDFs without a printed TOC by restricting the full-book heading-scan fallback (Tier 2b) to clean-text PDFs and routing TOC-less scanned books directly to `--chapters <file.json>`.
- Output layout: flat chapter `.md` files at `<output>/<book-slug>/<NN>-<slug>.md` with figures in `images/<NN>-<slug>/fig-NNN.png`, plus YAML frontmatter, `manifest.json`, and `README.md`.
- Enable `--resume` by default so interrupted conversions pick up where they left off.
- Filter out tiny decorative image fragments (< 40×40 px).
- Automatic CUDA → CPU fallback per chapter if 4 GB VRAM is exceeded.
- Omit `--fast` (`pymupdf4llm`) mode from v1 to keep the tool focused and maintainable.

## 6. Left to the Builder

- Exact internal Python package layout and module boundaries inside `src/pdf2chapters/`.
- Exact garble-detection scoring formula and threshold tuning (must accurately classify Vol I as clean and Vol II as garbled, plus pass synthetic unit tests for clean, scanned, and garbled text).
- Exact TOC regex patterns and multi-line TOC title joining logic (must correctly detect all chapters in Vol II without hardcoding book titles).
- Exact Docling Python API wiring for saving cropped figures with deterministic `fig-NNN.png` names and matching Markdown links.
- Progress logging (e.g. `rich` or clean stdout progress per chapter) and unit/integration test suite structure.
