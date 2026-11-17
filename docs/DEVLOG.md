# CitationForge dev log

What the daily build did each run, why, and how to try it yourself.

## Day 2: Strip repeated page headers and footers (2026-11-17)

**What I built**

- `retrieval/app/cleanup.py` (new): finds running headers and footers and removes them before chunking.
- `retrieval/app/parsing.py`: now reads every page first (with each paragraph's position), runs the cleanup, then joins pages. Page offsets are recorded *after* cleanup, so `page_at()` still returns the right page.
- `ParsedDocument.stripped_lines`: the list of removed lines. `/ingest` returns it, and `cli.py` prints it.
- `retrieval/tests/test_cleanup.py`: 8 new tests (24 in total, all passing).

**How it decides what a header is (two clues together)**

1. *Position:* only paragraphs in the top or bottom 10% of the page are candidates.
2. *Repetition:* digits are replaced with `#`, so "Page 12" and "Page 13" both become `page #`. If the same line shows up in the margin of at least 3 pages and at least 40% of pages, it is removed. (40%, not 50%, because books often alternate left/right page headers.)

My first version only used "first/last 2 paragraphs of the page" instead of the real position. A test caught that it deleted body text like "Lesson 3: …" on short pages, so I switched to the position check. Long paragraphs (over 15 words) are never treated as headers.

**Why it matters**

Manuals print the same title and page number on every page. Without cleanup, that noise ends up in hundreds of chunks, makes search match the wrong things, and can cut a sentence in half across a page break.

**Files changed:** `retrieval/app/cleanup.py`, `retrieval/app/parsing.py`, `retrieval/app/main.py`, `retrieval/cli.py`, `retrieval/tests/test_cleanup.py`, `README.md`, `.gitignore` (ignores `retrieval/data/manuals/` so PDFs never get committed), `docs/ROADMAP.md`.

**How to try it**

```bash
cd retrieval
.venv\Scripts\python -m pytest
.venv\Scripts\python cli.py data\manuals\<your-manual>.pdf --show 5
```

Look at the `Stripped:` lines in the output: they should only be titles, chapter names and page numbers.

I checked it on a generated 6-page PDF: both the header and the `n-1` page numbers were removed, the live `/ingest` endpoint returned `stripped_lines: ["#-#", "u.s. army survival manual"]`, and every lesson stayed on its own page number.

**Waiting on you**

- Download 3–4 public-domain manuals into `retrieval/data/manuals/` and run `cli.py` on them (steps in the ROADMAP "Waiting on you" list). Day 2 is marked `[~]` until the chunks look clean on real manuals.
- Optional: install Python 3.12. `py -0` only lists 3.15 on this machine. Everything installs and passes on 3.15, so nothing is blocked; deployment will use 3.12 in Docker.
- Day 1 (accounts and deploy) is still open.
