"""Gemini Structured Output batch translator with glossary, retry, batch-halving, and checkpointing."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import threading
import time
from typing import Callable

from pydantic import BaseModel, Field

from md2bilingual.segmenter import Segment

BatchRunnerFn = Callable[[list[Segment], str, dict[str, str]], list[dict]]

DEFAULT_GLOSSARY: dict[str, str] = {
    "oriC": "vùng khởi đầu sao chép (oriC)",
    "terC": "vùng kết thúc sao chép (terC)",
    "DnaA box": "DnaA box",
    "k-mer": "k-mer",
    "reverse complement": "trình tự bổ sung đảo ngược (reverse complement)",
    "Hamming distance": "khoảng cách Hamming",
    "skew diagram": "biểu đồ độ lệch (skew diagram)",
    "deamination": "khử amin (deamination)",
    "Okazaki fragments": "các đoạn Okazaki",
    "frequency array": "mảng tần suất (frequency array)",
    "d-neighborhood": "lân cận bậc d (d-neighborhood)",
    "transcription factor": "yếu tố phiên mã (transcription factor)",
    "regulatory motif": "motif điều hòa (regulatory motif)",
    "upstream region": "vùng ngược dòng (upstream region)",
    "motif matrix": "ma trận motif",
    "count matrix": "ma trận đếm",
    "profile matrix": "ma trận hồ sơ (profile matrix)",
    "consensus string": "chuỗi đồng thuận (consensus string)",
    "pseudocounts": "số đếm giả (pseudocounts)",
    "Gibbs sampling": "lấy mẫu Gibbs (Gibbs sampling)",
    "de Bruijn graph": "đồ thị de Bruijn",
    "Eulerian path": "đường đi Euler",
    "Eulerian cycle": "chu trình Euler",
    "Hamiltonian path": "đường đi Hamilton",
    "genome assembly": "lắp ráp hệ gen (genome assembly)",
    "read": "đoạn đọc (read)",
    "contig": "contig (đoạn lắp ráp liên tục)",
    "paired-end read": "đoạn đọc ghép cặp (paired-end read)",
    "cyclopeptide sequencing": "giải trình tự cyclopeptide",
    "mass spectrum": "phổ khối (mass spectrum)",
    "dynamic programming": "quy hoạch động (dynamic programming)",
    "sequence alignment": "gióng hàng trình tự (sequence alignment)",
    "edit distance": "khoảng cách chỉnh sửa (edit distance)",
    "genome rearrangement": "tái sắp xếp hệ gen",
    "reversal": "đảo đoạn (reversal)",
    "phylogenetic tree": "cây phát sinh chủng loại (phylogenetic tree)",
    "parsimony": "nguyên lý tiết kiệm tối đa (parsimony)",
    "suffix tree": "cây hậu tố (suffix tree)",
    "suffix array": "mảng hậu tố (suffix array)",
    "Burrows-Wheeler Transform": "biến đổi Burrows-Wheeler (BWT)",
    "Hidden Markov Model": "mô hình Markov ẩn (HMM)",
    "Viterbi algorithm": "thuật toán Viterbi",
}


class TranslatedItem(BaseModel):
    id: int = Field(description="Exact segment id matching the input segment.")
    vi: str = Field(
        description=(
            "Accurate, natural Vietnamese bioinformatics translation preserving all fenced code blocks, "
            "pseudocode, DNA/protein sequences, numbers, and Markdown table syntax."
        )
    )
    key_terms: list[str] = Field(
        default_factory=list,
        description="0 to 5 concise bioinformatics or algorithm key terms from this segment.",
    )


class TranslationBatchResponse(BaseModel):
    items: list[TranslatedItem]


class BatchValidationError(ValueError):
    """Raised when a model batch response misses IDs, duplicates IDs, or has empty translations."""


def load_glossary(path: Path | None = None) -> dict[str, str]:
    """Load default bioinformatics glossary merged with an optional custom JSON mapping."""
    merged = dict(DEFAULT_GLOSSARY)
    if path is not None:
        custom = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(custom, dict):
            raise ValueError("Glossary JSON must be a flat object mapping English term -> Vietnamese term.")
        for k, v in custom.items():
            merged[str(k)] = str(v)
    return merged


def _atomic_write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _load_checkpoint(checkpoint_path: Path, resume: bool) -> dict[int, dict]:
    if not resume or not checkpoint_path.is_file():
        return {}
    try:
        raw = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Checkpoint root is not an object.")
        restored: dict[int, dict] = {}
        for k, v in raw.items():
            if isinstance(v, dict) and isinstance(v.get("vi"), str) and v["vi"].strip():
                kt = v.get("key_terms", [])
                if isinstance(kt, list) and all(isinstance(t, str) for t in kt):
                    restored[int(k)] = {"vi": v["vi"], "key_terms": kt}
        return restored
    except Exception as exc:
        print(
            f"[warn] Corrupt checkpoint '{checkpoint_path.name}' ({exc}); starting fresh.",
            file=sys.stderr,
        )
        return {}


def _build_system_instruction(glossary: dict[str, str]) -> str:
    glossary_lines = "\n".join(f"- {en} -> {vi}" for en, vi in glossary.items())
    return (
        "You are an expert Vietnamese bioinformatics and computer science textbook translator "
        "translating *Bioinformatics Algorithms: An Active Learning Approach*.\n"
        "Rules:\n"
        "1. Translate every input segment from English into clear, natural, technically precise Vietnamese.\n"
        "2. Preserve ALL fenced code blocks (```), pseudocode identifiers, DNA/protein sequences, "
        "formulas, numbers, Markdown headings (##), and Markdown table pipe syntax (| ... |) intact.\n"
        "3. Return EVERY input segment `id` exactly once with a non-empty `vi` translation and 0-5 concise `key_terms`.\n"
        "4. Do NOT echo the original English paragraph into `vi` except for preserved code/sequences/terms.\n"
        "5. Follow this preferred terminology glossary consistently:\n"
        f"{glossary_lines}"
    )


def _is_transient_error(exc: BaseException) -> bool:
    if isinstance(exc, (BatchValidationError, ValueError, json.JSONDecodeError)):
        return False
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if isinstance(status_code, int) and status_code in {429, 500, 502, 503, 504}:
        return True
    msg = str(exc).lower()
    transient_markers = (
        "429",
        "resource_exhausted",
        "rate limit",
        "quota",
        "500",
        "502",
        "503",
        "504",
        "unavailable",
        "timeout",
        "timed out",
        "connection",
    )
    return any(m in msg for m in transient_markers)


def _make_gemini_batch_runner(
    api_key: str,
    max_retries: int = 4,
    stop_event: threading.Event | None = None,
) -> BatchRunnerFn:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)

    def _run_batch(batch: list[Segment], model: str, glossary: dict[str, str]) -> list[dict]:
        user_payload = json.dumps(
            [{"id": s.id, "en": s.en} for s in batch],
            ensure_ascii=False,
        )
        config = types.GenerateContentConfig(
            system_instruction=_build_system_instruction(glossary),
            response_mime_type="application/json",
            response_schema=TranslationBatchResponse,
            temperature=0.2,
        )

        response = None
        last_exc: Exception | None = None
        for attempt in range(max_retries + 1):
            if stop_event is not None and stop_event.is_set():
                raise RuntimeError("Translation cancelled after an earlier failure.")
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=user_payload,
                    config=config,
                )
                break
            except Exception as exc:
                last_exc = exc
                if attempt < max_retries and _is_transient_error(exc):
                    delay = min(60.0, (2.0 ** (attempt + 1)) + random.uniform(0.2, 1.2))
                    print(
                        f"[warn] Transient API error on batch {[s.id for s in batch[:2]]}... "
                        f"(attempt {attempt + 1}/{max_retries + 1}); retrying in {delay:.1f}s...",
                        file=sys.stderr,
                    )
                    if stop_event is not None:
                        if stop_event.wait(delay):
                            raise RuntimeError("Translation cancelled during retry backoff.") from exc
                    else:
                        time.sleep(delay)
                    continue
                raise

        if response is None:
            assert last_exc is not None
            raise last_exc

        # Parse/validate outside the API retry block so truncated JSON immediately triggers halving
        parsed_obj = getattr(response, "parsed", None)
        if parsed_obj is not None:
            return [
                {"id": it.id, "vi": it.vi, "key_terms": list(it.key_terms)}
                for it in parsed_obj.items
            ]
        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise BatchValidationError("Empty response text from Gemini API.")
        parsed_model = TranslationBatchResponse.model_validate_json(raw_text)
        return [
            {"id": it.id, "vi": it.vi, "key_terms": list(it.key_terms)}
            for it in parsed_model.items
        ]

    return _run_batch


def _validate_batch_items(batch: list[Segment], raw_items: list[dict]) -> dict[int, dict]:
    expected_ids = [s.id for s in batch]
    expected_set = set(expected_ids)
    validated: dict[int, dict] = {}

    if not isinstance(raw_items, list):
        raise BatchValidationError("Batch runner did not return a list.")

    for item in raw_items:
        if not isinstance(item, dict) or "id" not in item or "vi" not in item:
            raise BatchValidationError("Batch item missing required 'id' or 'vi' field.")
        seg_id = int(item["id"])
        if seg_id not in expected_set:
            raise BatchValidationError(f"Unexpected segment id {seg_id} in batch response.")
        if seg_id in validated:
            raise BatchValidationError(f"Duplicate segment id {seg_id} in batch response.")
        vi = str(item["vi"]).strip()
        if not vi:
            raise BatchValidationError(f"Empty translation for segment id {seg_id}.")
        raw_terms = item.get("key_terms", [])
        if not isinstance(raw_terms, list):
            raw_terms = []
        terms = [str(t).strip() for t in raw_terms if str(t).strip()][:5]
        validated[seg_id] = {"vi": vi, "key_terms": terms}

    missing = [sid for sid in expected_ids if sid not in validated]
    if missing:
        raise BatchValidationError(f"Missing segment IDs in batch response: {missing}")

    return validated


def _translate_batch_with_halving(
    batch: list[Segment],
    model: str,
    glossary: dict[str, str],
    runner: BatchRunnerFn,
) -> dict[int, dict]:
    """Translate a batch; on validation/truncation failure, retry once then recursively halve."""
    last_err: Exception | None = None
    for _attempt in range(2):
        try:
            raw_items = runner(batch, model, glossary)
            return _validate_batch_items(batch, raw_items)
        except (BatchValidationError, ValueError, json.JSONDecodeError) as exc:
            last_err = exc

    if len(batch) > 1:
        mid = len(batch) // 2
        print(
            f"[warn] Splitting batch of {len(batch)} segments (IDs {batch[0].id}..{batch[-1].id}) "
            f"after validation failure: {last_err}",
            file=sys.stderr,
        )
        left = _translate_batch_with_halving(batch[:mid], model, glossary, runner)
        right = _translate_batch_with_halving(batch[mid:], model, glossary, runner)
        return {**left, **right}

    raise RuntimeError(
        f"Failed to translate single segment id={batch[0].id} after retries: {last_err}"
    ) from last_err


def translate_segments(
    segments: list[Segment],
    *,
    checkpoint_path: Path,
    model: str = "gemini-2.5-flash",
    batch_size: int = 15,
    concurrency: int = 2,
    glossary: dict[str, str] | None = None,
    resume: bool = True,
    batch_runner: BatchRunnerFn | None = None,
    api_key: str | None = None,
) -> list[dict]:
    """Translate all non-passthrough segments via Gemini batches with checkpointing and verbatim EN rejoin."""
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1.")
    if concurrency < 1:
        raise ValueError("concurrency must be >= 1.")

    resolved_glossary = glossary if glossary is not None else dict(DEFAULT_GLOSSARY)
    translated_map = _load_checkpoint(checkpoint_path, resume=resume)

    # Populate pure passthrough segments locally (0 API tokens)
    for seg in segments:
        if seg.passthrough and seg.id not in translated_map:
            translated_map[seg.id] = {"vi": seg.en, "key_terms": []}

    pending = [seg for seg in segments if not seg.passthrough and seg.id not in translated_map]
    batches = [pending[i : i + batch_size] for i in range(0, len(pending), batch_size)]

    if batches:
        stop_event = threading.Event()
        runner = batch_runner
        if runner is None:
            resolved_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
            if not resolved_key:
                raise RuntimeError("GEMINI_API_KEY (or GOOGLE_API_KEY) is required for live translation.")
            runner = _make_gemini_batch_runner(resolved_key, stop_event=stop_event)

        lock = threading.Lock()
        completed_batches = 0

        def _process(batch_idx: int, batch_items: list[Segment]) -> tuple[int, dict[int, dict]]:
            if stop_event.is_set():
                return batch_idx, {}
            res = _translate_batch_with_halving(batch_items, model, resolved_glossary, runner)
            return batch_idx, res

        pool = ThreadPoolExecutor(max_workers=min(concurrency, len(batches)))
        try:
            futures = {
                pool.submit(_process, idx, batch): batch
                for idx, batch in enumerate(batches, start=1)
            }
            for fut in as_completed(futures):
                _bidx, batch_res = fut.result()
                if not batch_res:
                    continue
                with lock:
                    translated_map.update(batch_res)
                    completed_batches += 1
                    cp_payload = {str(k): v for k, v in sorted(translated_map.items())}
                    _atomic_write_json(checkpoint_path, cp_payload)
                    done_count = len(translated_map)
                    print(
                        f"  [batch {completed_batches}/{len(batches)}] "
                        f"saved {done_count}/{len(segments)} segments",
                        flush=True,
                    )
        except BaseException:
            stop_event.set()
            pool.shutdown(wait=True, cancel_futures=True)
            raise
        else:
            pool.shutdown(wait=True)

    # Assemble final verified bilingual list with 100% verbatim "en"
    output: list[dict] = []
    for seg in segments:
        entry = translated_map.get(seg.id)
        if entry is None:
            raise RuntimeError(f"Internal error: missing translation for segment id={seg.id}")
        output.append(
            {
                "id": seg.id,
                "en": seg.en,
                "vi": entry["vi"],
                "key_terms": list(entry.get("key_terms", [])),
            }
        )
    return output
