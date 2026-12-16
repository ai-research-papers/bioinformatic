"""CLI entry point for md2bilingual."""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import sys
import time

from dotenv import load_dotenv

from md2bilingual.segmenter import estimate_tokens, segment_markdown
from md2bilingual.translator import _atomic_write_json, load_glossary, translate_segments


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md2bilingual",
        description=(
            "Translate a chapter Markdown file into Interactive Book bilingual.json "
            "using Gemini Flash Structured Output (saving ~50% output tokens by rejoining 'en' locally)."
        ),
    )
    parser.add_argument("input_md", type=Path, help="Path to input chapter .md file.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("bilingual.json"),
        help="Output bilingual.json path (default: ./bilingual.json).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="gemini-2.5-flash",
        help="Gemini model name (default: gemini-2.5-flash).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=15,
        help="Number of translatable segments per API batch (default: 15).",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=2,
        help="Max parallel API requests (default: 2; raise to 4-5 on paid tier).",
    )
    parser.add_argument(
        "--glossary",
        type=Path,
        default=None,
        help="Optional JSON file mapping custom English terms to Vietnamese.",
    )
    parser.add_argument(
        "--resume",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Resume from <output>.checkpoint.json if present (default: --resume).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Segment input Markdown and print estimated batches/tokens without calling the API.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.input_md.is_file():
        print(f"Error: Markdown file not found: {args.input_md}", file=sys.stderr)
        return 1

    if args.batch_size < 1:
        print("Error: --batch-size must be >= 1.", file=sys.stderr)
        return 1

    if args.concurrency < 1:
        print("Error: --concurrency must be >= 1.", file=sys.stderr)
        return 1

    try:
        glossary = load_glossary(args.glossary)
    except Exception as exc:
        print(f"Error loading glossary: {exc}", file=sys.stderr)
        return 1

    md_text = args.input_md.read_text(encoding="utf-8")
    segments = segment_markdown(md_text)
    translatable = [s for s in segments if not s.passthrough]
    passthrough_count = len(segments) - len(translatable)
    num_batches = math.ceil(len(translatable) / args.batch_size) if translatable else 0
    est_input_tokens = sum(estimate_tokens(s.en) for s in translatable)

    print(
        f"Input: {args.input_md.name} | Total segments: {len(segments)} "
        f"(translate={len(translatable)}, passthrough={passthrough_count}) | "
        f"Batches: {num_batches} (size={args.batch_size}) | "
        f"Est. input tokens: ~{est_input_tokens:,}"
    )

    if args.dry_run:
        return 0

    # Load .env silently without logging secret values
    load_dotenv()
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        print(
            "Error: GEMINI_API_KEY not found. Set GEMINI_API_KEY in your environment "
            "or create a local .env file with:\n  GEMINI_API_KEY=your_api_key_here",
            file=sys.stderr,
        )
        return 1

    checkpoint_path = args.output.parent / f"{args.output.name}.checkpoint.json"
    t0 = time.time()
    print(f"Translating with model={args.model}, concurrency={args.concurrency}...", flush=True)
    try:
        result = translate_segments(
            segments,
            checkpoint_path=checkpoint_path,
            model=args.model,
            batch_size=args.batch_size,
            concurrency=args.concurrency,
            glossary=glossary,
            resume=args.resume,
            api_key=api_key,
        )
    except Exception as exc:
        print(f"Error during translation: {exc}", file=sys.stderr)
        print(
            f"Progress saved in {checkpoint_path} — re-run with --resume to continue.",
            file=sys.stderr,
        )
        return 2

    _atomic_write_json(args.output, result)
    checkpoint_path.unlink(missing_ok=True)
    elapsed = time.time() - t0
    print(f"Done! Wrote {len(result)} bilingual segments to {args.output} in {elapsed:.1f}s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
