"""Deterministic Markdown segmenter and non-prose passthrough detector."""

from __future__ import annotations

from dataclasses import dataclass
import re

_FRONTMATTER_RE = re.compile(r"^---\r?\n.*?\r?\n---\r?\n*", re.DOTALL)
_STANDALONE_IMAGE_RE = re.compile(r"^!\[[^\]]*\]\([^)]+\)$")
_DNA_CHARS = frozenset("ACGTNacgtn")


def _is_only_fenced_code(text: str) -> bool:
    """Return True iff text contains at least one fenced code block and zero non-blank lines outside fences."""
    in_fence = False
    saw_fence = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("```"):
            saw_fence = True
            # Handle single-line fenced block like ```code``` without leaving fence open
            if not in_fence and len(line) > 3 and line.endswith("```"):
                continue
            in_fence = not in_fence
            continue
        if not in_fence and line:
            return False
    return saw_fence and not in_fence


@dataclass(frozen=True)
class Segment:
    id: int
    en: str
    passthrough: bool


def is_passthrough_segment(text: str) -> bool:
    """Return True when a segment is pure code, pure DNA sequence, or pure numbers (no prose to translate)."""
    stripped = text.strip()
    if not stripped:
        return True

    # Pure fenced code block(s) with no surrounding or sandwiched prose
    if _is_only_fenced_code(stripped):
        return True

    # Pure numeric / punctuation / symbol data (e.g. position lists "116556, 149355, ...")
    letters = [ch for ch in stripped if ch.isalpha()]
    if not letters:
        return True

    # Pure DNA / RNA sequence block (long string overwhelmingly composed of A/C/G/T/N)
    non_ws = [ch for ch in stripped if not ch.isspace()]
    if len(non_ws) >= 20:
        dna_count = sum(1 for ch in non_ws if ch in _DNA_CHARS)
        if dna_count / len(non_ws) >= 0.90:
            # Guard against short English acronyms or prose containing words with non-DNA letters
            words = re.findall(r"[A-Za-z]{4,}", stripped)
            if not words or all(all(ch in _DNA_CHARS for ch in w) for w in words):
                return True

    return False


def segment_markdown(md_text: str) -> list[Segment]:
    """Split a chapter Markdown document into clean logical reading units matching Chapters 1-2."""
    body = _FRONTMATTER_RE.sub("", md_text, count=1)

    fence = "```"
    raw_blocks: list[str] = []
    cur: list[str] = []
    in_code = False

    for line in body.splitlines():
        if line.strip().startswith(fence):
            in_code = not in_code
            cur.append(line)
            continue
        if not in_code and not line.strip():
            if cur:
                raw_blocks.append("\n".join(cur))
                cur = []
        else:
            cur.append(line)
    if cur:
        raw_blocks.append("\n".join(cur))

    clean = [
        b
        for b in raw_blocks
        if not _STANDALONE_IMAGE_RE.fullmatch(b.strip())
        and b.strip() != "<!-- formula-not-decoded -->"
    ]

    merged: list[str] = []
    i = 0
    while i < len(clean):
        b = clean[i]

        # Merge consecutive fenced code blocks (Docling splits some algorithms into adjacent blocks)
        if b.startswith(fence):
            parts = [b]
            while i + 1 < len(clean) and clean[i + 1].startswith(fence):
                i += 1
                parts.append(clean[i])
            merged.append("\n\n".join(parts))
            i += 1
            continue

        # Merge Problem heading + short description / Input / Output lines
        if b.startswith("## ") and b.rstrip().endswith("Problem:"):
            parts = [b]
            while i + 1 < len(clean) and (
                clean[i + 1].startswith("Input:")
                or clean[i + 1].startswith("Output:")
                or (
                    len(parts) == 1
                    and not clean[i + 1].startswith("#")
                    and not clean[i + 1].startswith("STOP")
                    and len(clean[i + 1]) < 160
                )
            ):
                i += 1
                parts.append(clean[i])
            merged.append("\n\n".join(parts))
            i += 1
            continue

        # Merge FIGURE caption + immediate Markdown table
        if b.startswith("FIGURE ") and i + 1 < len(clean) and clean[i + 1].startswith("|"):
            merged.append(b + "\n\n" + clean[i + 1])
            i += 2
            continue

        # Merge split hyphenated heading (e.g. "## CHARGING STATION (... Prob-" + "lem): ...")
        if b.startswith("## ") and b.rstrip().endswith("-") and i + 1 < len(clean):
            merged.append(b + "\n" + clean[i + 1])
            i += 2
            continue

        # Merge algorithm heading + immediate code block(s)
        if b.startswith("## ") and i + 1 < len(clean) and clean[i + 1].startswith(fence):
            parts = [b]
            while i + 1 < len(clean) and clean[i + 1].startswith(fence):
                i += 1
                parts.append(clean[i])
            if i + 1 < len(clean) and clean[i + 1].strip().startswith("return "):
                i += 1
                parts.append(clean[i])
            merged.append("\n\n".join(parts))
            i += 1
            continue

        # Merge numbered list directly after EXERCISE BREAK / STOP and Think heading
        if (
            (b.startswith("## EXERCISE BREAK:") or b.startswith("## STOP and Think:"))
            and i + 1 < len(clean)
            and clean[i + 1].startswith("1. ")
        ):
            merged.append(b + "\n\n" + clean[i + 1])
            i += 2
            continue

        # Attach standard section heading to its first non-heading prose block
        if (
            b.startswith("## ")
            and not b.startswith("## STOP")
            and not b.startswith("## EXERCISE")
            and i + 1 < len(clean)
            and not clean[i + 1].startswith("#")
        ):
            merged.append(b + "\n\n" + clean[i + 1])
            i += 2
            continue

        merged.append(b)
        i += 1

    return [
        Segment(id=idx + 1, en=text, passthrough=is_passthrough_segment(text))
        for idx, text in enumerate(merged)
    ]


def estimate_tokens(text: str) -> int:
    """Rough ~4 chars/token estimate for dry-run cost/size reporting."""
    stripped = text.strip()
    if not stripped:
        return 0
    return max(1, (len(stripped) + 3) // 4)
