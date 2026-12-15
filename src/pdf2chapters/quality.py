"""Stage 1: Detect scanned or garbled-font PDF text layers."""

from __future__ import annotations

from pathlib import Path
import re
from statistics import median

import pymupdf

from pdf2chapters.models import TextQualityReport

_SUSPICIOUS_MIDWORD_RE = re.compile(
    r"[A-Za-z0-9][`@\\|~^\ufffd][A-Za-z0-9]"
    r"|[`@\\|~^\ufffd][A-Za-z]{2,}"
    r"|[A-Za-z]{2,}[`@\\|~^\ufffd]"
)
_COMMON_LATIN_WORDS = frozenset(
    {
        "the", "and", "of", "to", "in", "is", "for", "that", "with", "as", "are",
        "on", "by", "this", "be", "from", "or", "an", "at", "we", "can", "it",
        "not", "have", "which", "one", "all", "their", "but", "they", "will",
        "was", "were", "has", "been", "into", "if", "when", "then", "also",
        "de", "la", "le", "et", "les", "des", "en", "un", "une",
        "und", "der", "die", "das", "ein", "eine", "mit", "von",
        "el", "los", "las", "del", "que", "por", "para", "con",
    }
)
_VOWELS = frozenset("aeiouy")


def score_text_readability(text: str) -> float:
    """Return a [0.0, 1.0] readability score; lower values indicate garbled encoding."""
    tokens = text.split()
    if not tokens:
        return 0.0

    # Check replacement chars and mid-word symbol corruption
    corrupted = 0
    for tok in tokens:
        if "\ufffd" in tok or _SUSPICIOUS_MIDWORD_RE.search(tok):
            corrupted += 1
        elif any(ord(ch) < 32 and ch not in "\t\n\r" for ch in tok):
            corrupted += 1
    clean_token_ratio = 1.0 - (corrupted / len(tokens))

    alpha_chars = [ch for ch in text if ch.isalpha()]
    if not alpha_chars:
        return round(max(0.0, min(1.0, clean_token_ratio * 0.5)), 4)

    ascii_alpha_ratio = sum(1 for ch in alpha_chars if ch.isascii()) / len(alpha_chars)

    # Non-Latin / heavily accented / unspaced CJK scripts: score character-level corruption
    if ascii_alpha_ratio < 0.85:
        non_ws = [ch for ch in text if not ch.isspace()]
        if not non_ws:
            return 0.0
        bad_chars = sum(
            1
            for ch in non_ws
            if ch == "\ufffd"
            or (ord(ch) < 32 and ch not in "\t\n\r")
            or (0xE000 <= ord(ch) <= 0xF8FF)
        )
        return round(max(0.0, min(1.0, 1.0 - (bad_chars / len(non_ws)))), 4)

    # Predominantly ASCII-Latin text: also check vowel density and common function words
    alpha_words = [
        re.sub(r"^[^A-Za-z]+|[^A-Za-z]+$", "", tok).lower()
        for tok in tokens
    ]
    alpha_words = [w for w in alpha_words if len(w) >= 2 and w.isalpha()]
    if not alpha_words:
        return round(max(0.0, min(1.0, clean_token_ratio * 0.5)), 4)

    vowel_word_ratio = sum(1 for w in alpha_words if any(c in _VOWELS for c in w)) / len(alpha_words)
    common_word_hits = sum(1 for w in alpha_words if w in _COMMON_LATIN_WORDS) / len(alpha_words)
    # Normal English prose has ~25-40% common words; technical text has >= 10%
    common_signal = min(1.0, common_word_hits / 0.12)

    score = 0.40 * clean_token_ratio + 0.30 * vowel_word_ratio + 0.30 * common_signal
    return round(max(0.0, min(1.0, score)), 4)


def _select_sample_pages(total_pages: int, sample_count: int) -> list[int]:
    """Choose up to sample_count evenly spaced 1-based body page numbers."""
    if total_pages <= 0:
        return []
    start = 2 if total_pages > 4 else 1
    end = total_pages - 1 if total_pages > 6 else total_pages
    span = end - start + 1
    if span <= sample_count:
        return list(range(start, end + 1))
    step = (span - 1) / (sample_count - 1)
    return [start + round(i * step) for i in range(sample_count)]


def assess_text_quality(pdf_path: Path, sample_count: int = 10) -> TextQualityReport:
    """Inspect evenly spaced body pages to detect scanned or garbled-font PDFs."""
    with pymupdf.open(pdf_path) as doc:
        total_pages = len(doc)
        sampled = _select_sample_pages(total_pages, sample_count)
        if not sampled:
            return TextQualityReport(
                needs_ocr=True,
                reason="scanned",
                median_chars=0.0,
                readability_score=0.0,
                sampled_pages=[],
            )

        texts = [(doc[p - 1].get_text("text") or "").strip() for p in sampled]

    char_counts = [len(t) for t in texts]
    med_chars = float(median(char_counts))

    if med_chars < 80.0:
        return TextQualityReport(
            needs_ocr=True,
            reason="scanned",
            median_chars=med_chars,
            readability_score=0.0,
            sampled_pages=sampled,
        )

    combined_text = "\n".join(t for t in texts if t)
    readability = score_text_readability(combined_text)
    if readability < 0.55:
        return TextQualityReport(
            needs_ocr=True,
            reason="garbled",
            median_chars=med_chars,
            readability_score=readability,
            sampled_pages=sampled,
        )

    return TextQualityReport(
        needs_ocr=False,
        reason="clean",
        median_chars=med_chars,
        readability_score=readability,
        sampled_pages=sampled,
    )
