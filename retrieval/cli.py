"""Try parsing and chunking a PDF from the terminal, without running the API.

Example:
    python cli.py manual.pdf --strategy fixed --size 150 --overlap 30 --show 3
"""

import argparse
from pathlib import Path

from app.chunking import STRATEGIES, chunk_document, config_id
from app.parsing import parse_pdf


def main():
    parser = argparse.ArgumentParser(description="Parse and chunk a PDF.")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--strategy", choices=sorted(STRATEGIES), default="paragraph")
    parser.add_argument("--size", type=int, default=200, help="max words per chunk")
    parser.add_argument("--overlap", type=int, default=40, help="overlap in words (fixed only)")
    parser.add_argument("--show", type=int, default=3, help="how many chunks to print")
    args = parser.parse_args()

    doc = parse_pdf(args.pdf.read_bytes())
    chunks = chunk_document(doc, args.strategy, args.size, args.overlap)

    print(f"File:        {args.pdf.name}")
    print(f"Pages:       {doc.page_count} (no text on: {doc.empty_pages or 'none'})")
    print(f"Stripped:    {len(doc.stripped_lines)} repeated header/footer line(s)")
    for line in doc.stripped_lines:
        print(f"               - {line}")
    print(f"Config:      {config_id(args.strategy, args.size, args.overlap)}")
    print(f"Chunks:      {len(chunks)}")
    if chunks:
        print(f"Avg words:   {sum(c.word_count for c in chunks) / len(chunks):.1f}")

    for c in chunks[: args.show]:
        pages = f"p.{c.page_start}" if c.page_start == c.page_end else f"pp.{c.page_start}-{c.page_end}"
        preview = c.text[:200].replace("\n", " ")
        print(f"\n[{c.index}] {pages}, {c.word_count} words\n  {preview}{'…' if len(c.text) > 200 else ''}")


if __name__ == "__main__":
    main()
