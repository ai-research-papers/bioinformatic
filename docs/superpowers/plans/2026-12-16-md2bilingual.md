# Local Python Translator (`md2bilingual`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reusable `uv` Python CLI (`md2bilingual`) that segments any chapter `.md` file and translates it into Interactive Book `bilingual.json` (`[{"id", "en", "vi", "key_terms"}]`) via the Gemini Flash Structured Output API with local passthrough for pure code/DNA, retry/batch-halving, and resumable batch checkpoints.

**Architecture:** Three focused modules under `src/md2bilingual/` inside the existing `uv` workspace: (1) `segmenter.py` deterministically splits Markdown into logical reading units and detects pure-code/DNA passthrough segments, (2) `translator.py` runs concurrent Gemini Structured Output batches (`{id, vi, key_terms}` only — never echoing `"en"`) with exponential backoff, recursive batch-halving, and atomic checkpointing, and (3) `cli.py` wires flags, `.env` key loading, `--dry-run`, atomic final write, and checkpoint cleanup.

**Tech Stack:** Python 3.11+, `uv`, `google-genai`, `pydantic`, `python-dotenv`, `pytest`.

**Spec:** [2026-12-16-md2bilingual-design.md](file:///a:/A-RESOURCE/ai-engineer/bioinformatic/docs/superpowers/specs/2026-12-16-md2bilingual-design.md)

## Global Constraints

- **Same `uv` project:** Lives in `pyproject.toml` alongside `pdf2chapters`, exposed as `uv run md2bilingual`. Skip `git commit` steps (parent folder git ownership).
- **100% Verbatim `"en"`:** The LLM never outputs `"en"`; Python rejoins `"en"` verbatim from the segmented source.
- **Exact Web App Schema:** Output is a UTF-8 JSON array of `{"id": int, "en": str, "vi": str, "key_terms": list[str]}` with sequential `1..N` IDs compatible with `app.js`.
- **Secret Safety:** Read `GEMINI_API_KEY` or `GOOGLE_API_KEY` from env/`.env`; add `.env` and `*.checkpoint.json` to `.gitignore`; never log or print API keys.
- **Resilient Defaults:** `model="gemini-2.5-flash"`, `batch_size=15`, `concurrency=2`, `--resume` enabled by default.

## Review Focus

- **Missing or extra IDs returned by Gemini in a batch:** Must fail validation and split the batch in half recursively rather than writing misaligned or partial `bilingual.json`. (Pinned in Task 2: `test_translate_splits_batch_on_missing_id`.)
- **Interrupted runs mid-chapter:** `--resume` must skip already-checkpointed IDs without re-calling the API; `--no-resume` must ignore old checkpoints. (Pinned in Task 2: `test_translate_resumes_from_checkpoint`.)
- **Pure DNA / pure fenced code vs. prose containing DNA:** Only pure DNA strings, pure numeric lines, or pure fenced code blocks pass through locally (`vi = en`); prose mentioning DNA must still be translated. (Pinned in Task 1: `test_passthrough_only_pure_code_or_dna`.)
- **Missing API key behavior:** `--dry-run` must succeed without `GEMINI_API_KEY`; live translation must fail cleanly with setup instructions and never print secret values. (Pinned in Task 3: `test_cli_dry_run_without_api_key_and_live_requires_key`.)
- **Corrupted checkpoint file from an unclean crash:** Must warn and restart cleanly rather than crashing on `JSONDecodeError`. (Pinned in Task 2: `test_translate_recovers_from_corrupt_checkpoint`.)

## File Map

- Modify: `pyproject.toml` — add `google-genai>=1.0`, include `src/md2bilingual` in wheel packages, add `md2bilingual = "md2bilingual.cli:main"`.
- Modify: `.gitignore` — ignore `.env` and `*.checkpoint.json`.
- Create: `src/md2bilingual/__init__.py`
- Create: `src/md2bilingual/segmenter.py` — `Segment`, `segment_markdown()`, `is_passthrough_segment()`, `estimate_tokens()`.
- Create: `src/md2bilingual/translator.py` — `DEFAULT_GLOSSARY`, `load_glossary()`, `translate_segments()`, Gemini Structured Output runner with retry & batch-halving.
- Create: `src/md2bilingual/cli.py` — `build_parser()`, `main()`.
- Create: `tests/test_md2bilingual_segmenter.py`, `tests/test_md2bilingual_translator.py`, `tests/test_md2bilingual_cli.py`.

---

### Task 1: Project Config & Markdown Segmenter (`segmenter.py`)

**Files:**
- Modify: `pyproject.toml`
- Modify: `.gitignore`
- Create: `src/md2bilingual/__init__.py`
- Create: `src/md2bilingual/segmenter.py`
- Test: `tests/test_md2bilingual_segmenter.py`

**Interfaces:**
- Produces (in `md2bilingual.segmenter`):
  - `@dataclass class Segment(id: int, en: str, passthrough: bool)`
  - `is_passthrough_segment(text: str) -> bool`
  - `segment_markdown(md_text: str) -> list[Segment]`
  - `estimate_tokens(text: str) -> int`

- [ ] **Step 1: Update `pyproject.toml`, `.gitignore`, and create `src/md2bilingual/__init__.py`**

Add `"google-genai>=1.0"` to `dependencies`, add `md2bilingual = "md2bilingual.cli:main"` to `[project.scripts]`, add `"src/md2bilingual"` to `[tool.hatch.build.targets.wheel].packages`, and add `.env` and `*.checkpoint.json` to `.gitignore`. Run `uv sync --dev` (with `BypassSandbox: true` if PyPI access is needed).

- [ ] **Step 2: Write failing tests in `tests/test_md2bilingual_segmenter.py`**

```python
from md2bilingual.segmenter import estimate_tokens, is_passthrough_segment, segment_markdown


def test_segment_markdown_strips_frontmatter_images_and_groups_logical_units():
    md = (
        "---\ntitle: Test\n---\n\n"
        "![Figure 1](images/ch/fig-001.png)\n\n"
        "## Intro\n\nFirst prose paragraph.\n\n"
        "<!-- formula-not-decoded -->\n\n"
        "## Toy Problem:\n\nFind a pattern.\n\nInput: Text.\n\nOutput: Count.\n\n"
        "FIGURE 1.1 Sample table.\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n"
        "```\nPATTERNCOUNT(Text, Pattern)\n```\n"
    )
    segs = segment_markdown(md)
    assert [s.id for s in segs] == [1, 2, 3, 4]
    assert segs[0].en == "## Intro\n\nFirst prose paragraph."
    assert segs[0].passthrough is False
    assert "Input: Text." in segs[1].en and "Output: Count." in segs[1].en
    assert "| A | B |" in segs[2].en
    assert segs[3].en.startswith("```") and segs[3].passthrough is True


def test_passthrough_only_pure_code_or_dna():
    assert is_passthrough_segment("atcaatgatcaacgtaagcttctaagcatgatcaaggtgctcacacagtttatccacaac") is True
    assert is_passthrough_segment("```\nfor i in range(10):\n    print(i)\n```") is True
    assert is_passthrough_segment("116556, 149355, 151913, 152013") is True
    assert is_passthrough_segment("Our example DNA string is ATGATCAAG in Vibrio cholerae.") is False
    assert is_passthrough_segment("FIGURE 1.1 The sequence ATGATCAAG appears three times.") is False
    assert estimate_tokens("hello world test") >= 1
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run --no-sync pytest tests/test_md2bilingual_segmenter.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'md2bilingual.segmenter'`.

- [ ] **Step 4: Implement `src/md2bilingual/segmenter.py` and verify tests pass**

Implement `Segment`, `is_passthrough_segment`, `segment_markdown`, and `estimate_tokens`.
Run: `uv run --no-sync pytest tests/test_md2bilingual_segmenter.py -v`
Expected: All tests PASS.

---

### Task 2: Gemini Structured Batch Translator & Checkpointing (`translator.py`)

**Files:**
- Create: `src/md2bilingual/translator.py`
- Test: `tests/test_md2bilingual_translator.py`

**Interfaces:**
- Consumes: `md2bilingual.segmenter.Segment`, `google.genai`, `pydantic`.
- Produces (in `md2bilingual.translator`):
  - `DEFAULT_GLOSSARY: dict[str, str]`
  - `load_glossary(path: Path | None) -> dict[str, str]`
  - `BatchRunnerFn = Callable[[list[Segment], str, dict[str, str]], list[dict]]`
  - `translate_segments(segments: list[Segment], *, checkpoint_path: Path, model: str = "gemini-2.5-flash", batch_size: int = 15, concurrency: int = 2, glossary: dict[str, str] | None = None, resume: bool = True, batch_runner: BatchRunnerFn | None = None, api_key: str | None = None) -> list[dict]`

- [ ] **Step 1: Write failing tests in `tests/test_md2bilingual_translator.py`**

```python
import json
from pathlib import Path
from md2bilingual.segmenter import Segment
from md2bilingual.translator import load_glossary, translate_segments


def test_translate_skips_passthrough_and_rejoins_verbatim_en(tmp_path: Path):
    segs = [
        Segment(1, "Genome replication starts at oriC.", False),
        Segment(2, "```\nCOUNT(Text, Pattern)\n```", True),
        Segment(3, "DnaA binds to the DnaA box.", False),
    ]
    called_ids = []

    def fake_runner(batch, model, glossary):
        called_ids.append([s.id for s in batch])
        return [{"id": s.id, "vi": f"VI:{s.id}", "key_terms": ["oriC"]} for s in batch]

    out = translate_segments(
        segs, checkpoint_path=tmp_path / "out.checkpoint.json", batch_size=10, batch_runner=fake_runner
    )
    assert called_ids == [[1, 3]]
    assert [x["id"] for x in out] == [1, 2, 3]
    assert out[0]["en"] == segs[0].en and out[0]["vi"] == "VI:1"
    assert out[1]["en"] == segs[1].en and out[1]["vi"] == segs[1].en and out[1]["key_terms"] == []


def test_translate_resumes_from_checkpoint(tmp_path: Path):
    segs = [Segment(i, f"Sentence {i}.", False) for i in range(1, 5)]
    cp = tmp_path / "bilingual.json.checkpoint.json"
    cp.write_text(json.dumps({"1": {"vi": "Câu 1.", "key_terms": []}, "2": {"vi": "Câu 2.", "key_terms": []}}), encoding="utf-8")
    called = []

    def fake_runner(batch, model, glossary):
        called.extend(s.id for s in batch)
        return [{"id": s.id, "vi": f"Câu {s.id}.", "key_terms": []} for s in batch]

    out = translate_segments(segs, checkpoint_path=cp, batch_size=2, resume=True, batch_runner=fake_runner)
    assert called == [3, 4]
    assert [x["vi"] for x in out] == ["Câu 1.", "Câu 2.", "Câu 3.", "Câu 4."]


def test_translate_splits_batch_on_missing_id(tmp_path: Path):
    segs = [Segment(i, f"Sentence {i}.", False) for i in range(1, 5)]
    batch_sizes_seen = []

    def flaky_runner(batch, model, glossary):
        batch_sizes_seen.append(len(batch))
        if len(batch) > 2:
            # Drop last item to trigger validation failure -> recursive halving
            return [{"id": s.id, "vi": f"VI {s.id}", "key_terms": []} for s in batch[:-1]]
        return [{"id": s.id, "vi": f"VI {s.id}", "key_terms": []} for s in batch]

    out = translate_segments(
        segs, checkpoint_path=tmp_path / "cp.json", batch_size=4, concurrency=1, batch_runner=flaky_runner
    )
    assert 4 in batch_sizes_seen and 2 in batch_sizes_seen
    assert [x["id"] for x in out] == [1, 2, 3, 4]


def test_translate_recovers_from_corrupt_checkpoint(tmp_path: Path):
    segs = [Segment(1, "Hello DNA.", False)]
    cp = tmp_path / "corrupt.checkpoint.json"
    cp.write_text("{not valid json", encoding="utf-8")

    out = translate_segments(
        segs,
        checkpoint_path=cp,
        resume=True,
        batch_runner=lambda b, m, g: [{"id": 1, "vi": "Xin chào DNA.", "key_terms": ["DNA"]}],
    )
    assert out[0]["vi"] == "Xin chào DNA."


def test_load_glossary_merges_custom_terms(tmp_path: Path):
    gpath = tmp_path / "glossary.json"
    gpath.write_text(json.dumps({"de Bruijn graph": "đồ thị de Bruijn"}), encoding="utf-8")
    g = load_glossary(gpath)
    assert g["de Bruijn graph"] == "đồ thị de Bruijn"
    assert "oriC" in g
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run --no-sync pytest tests/test_md2bilingual_translator.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'md2bilingual.translator'`.

- [ ] **Step 3: Implement `src/md2bilingual/translator.py` and verify tests pass**

Implement `DEFAULT_GLOSSARY`, `load_glossary`, Pydantic `TranslatedItem`/`TranslationBatchResponse`, `_run_gemini_batch` (using `google.genai.Client(api_key=api_key).models.generate_content` with `response_mime_type="application/json"` and `response_schema=TranslationBatchResponse`, exponential backoff on 429/5xx/transient network errors), and `translate_segments` (thread-safe atomic checkpoint saves, recursive batch-halving on validation errors, verbatim `"en"` rejoin).
Run: `uv run --no-sync pytest tests/test_md2bilingual_translator.py -v`
Expected: All 5 tests PASS.

---

### Task 3: CLI Entry Point, Validation & Chapter 3 Dry-Run (`cli.py`)

**Files:**
- Create: `src/md2bilingual/cli.py`
- Test: `tests/test_md2bilingual_cli.py`

**Interfaces:**
- Consumes: `md2bilingual.segmenter`, `md2bilingual.translator`, `dotenv`.
- Produces (in `md2bilingual.cli`):
  - `build_parser() -> argparse.ArgumentParser`
  - `main(argv: list[str] | None = None) -> int`

- [ ] **Step 1: Write failing tests in `tests/test_md2bilingual_cli.py`**

```python
import json
from pathlib import Path
from md2bilingual.cli import main


def test_cli_dry_run_without_api_key_and_live_requires_key(tmp_path: Path, monkeypatch, capsys):
    md_file = tmp_path / "ch.md"
    md_file.write_text("## Intro\n\nDNA replication begins at oriC.\n\n```\nCODE\n```\n", encoding="utf-8")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr("md2bilingual.cli.load_dotenv", lambda *a, **k: None)

    assert main([str(md_file), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "segments" in out.lower()

    assert main([str(md_file), "-o", str(tmp_path / "bilingual.json")]) != 0
    err = capsys.readouterr().err
    assert "GEMINI_API_KEY" in err


def test_cli_live_writes_atomic_json_and_cleans_checkpoint(tmp_path: Path, monkeypatch):
    md_file = tmp_path / "ch.md"
    md_file.write_text("## Intro\n\nDNA replication begins at oriC.\n", encoding="utf-8")
    out_file = tmp_path / "out" / "bilingual.json"
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-not-logged")

    def fake_translate(segments, *, checkpoint_path, **kwargs):
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_path.write_text("{}", encoding="utf-8")
        return [{"id": 1, "en": segments[0].en, "vi": "Nhân đôi DNA bắt đầu tại oriC.", "key_terms": ["oriC"]}]

    monkeypatch.setattr("md2bilingual.cli.translate_segments", fake_translate)
    assert main([str(md_file), "-o", str(out_file)]) == 0
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(data) == 1 and data[0]["vi"].startswith("Nhân đôi")
    assert not (out_file.parent / f"{out_file.name}.checkpoint.json").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run --no-sync pytest tests/test_md2bilingual_cli.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'md2bilingual.cli'`.

- [ ] **Step 3: Implement `src/md2bilingual/cli.py` and verify full test suite + real Chapter 3 dry-run**

Run: `uv run --no-sync pytest -v`
Expected: All existing `pdf2chapters` tests + all new `md2bilingual` tests PASS (0 warnings).
Then run: `uv run --no-sync md2bilingual "output/bioinformatics-algoms-vol-i/03-how-do-we-assemble-genomes.md" --dry-run`
Expected: Prints exact Chapter 3 segment count, passthrough count, batch count, and estimated token count with exit code 0.
