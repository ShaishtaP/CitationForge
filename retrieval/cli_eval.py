"""Run the evaluation from the terminal.

    .venv\\Scripts\\python cli_eval.py                    # dev set, current settings
    .venv\\Scripts\\python cli_eval.py --mode hybrid      # compare a setting
    .venv\\Scripts\\python cli_eval.py --limit 5          # quick try on 5 questions
    .venv\\Scripts\\python cli_eval.py --no-support    # without gate 3, to see what it changes

The manuals are loaded into memory (never into your Atlas database), so evaluation can't mix
with real uploads. Their vectors are cached in eval/.cache, so only the first run waits about a
minute for embedding. Each run's full results are saved in eval/runs/.

To show a run on the evaluation screen, send it to Express (which must be running):
    .venv\\Scripts\\python cli_eval.py --mode hybrid --save
    .venv\\Scripts\\python cli_eval.py --upload eval\\runs\\*.json    # runs you already have

The test set is frozen: it only runs with --i-am-done-tuning (Day 24), so we can't tune
the system to the very questions we report.
"""

import argparse
import glob
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from app.answer import min_score_default  # noqa: E402
from app.chunking import chunk_document  # noqa: E402
from app.embeddings import get_embedder  # noqa: E402
from app.evaluation import run_questions, summarise  # noqa: E402
from app.parsing import parse_pdf  # noqa: E402
from app.questions import DOC_FILES, EVAL_DIR, MANUALS_DIR, load_split  # noqa: E402
from app.report_upload import UploadError, upload  # noqa: E402
from app.search import DEFAULT_CONFIG, MODES, default_mode  # noqa: E402
from app.storage import MemoryStore, set_store  # noqa: E402

CACHE_DIR = EVAL_DIR / ".cache"
RUNS_DIR = EVAL_DIR / "runs"


def load_manuals(config: str = DEFAULT_CONFIG) -> None:
    """Parse, chunk and embed both manuals into a fresh in-memory store (vectors from cache)."""
    store = MemoryStore()
    set_store(store)
    embedder = get_embedder()
    strategy, size = "paragraph", int(config.split("-s")[1])
    for doc, filename in DOC_FILES.items():
        data = (MANUALS_DIR / filename).read_bytes()
        chunks = chunk_document(parse_pdf(data), strategy, size, 40)
        # The cache key changes if the PDF, the chunking or the model changes.
        key = f"{doc}-{config}-{embedder.name}-{hashlib.sha256(data).hexdigest()[:12]}"
        cache = CACHE_DIR / f"{key}.npy"
        if cache.exists():
            vectors = np.load(cache)
        else:
            print(f"Embedding {filename} ({len(chunks)} chunks), once...")
            vectors = embedder.embed_documents([c.text for c in chunks])
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            np.save(cache, vectors)
        store.save_chunks(doc, config, embedder.name, chunks, vectors)


def print_summary(s: dict, settings: dict) -> None:
    pct = lambda v: "-" if v is None else f"{v:.0%}"  # noqa: E731
    print(f"\nSettings: {settings}")
    print(f"Questions: {s['questions']} (errors: {s['errors']}), LLM calls: {s['llm_calls']}")
    print(f"  recall@{settings['k']}                  {pct(s['recall_at_k'])}")
    print(f"  abstention accuracy        {pct(s['abstention_accuracy'])}")
    print(f"    answered when answerable {pct(s['answered_when_answerable'])}  (false refusals: {s['false_refusals']})")
    print(f"    refused when unanswerable {pct(s['refused_when_unanswerable'])} (false answers: {s['false_answers']})")
    print(f"  citation support rate      {pct(s['citation_support_rate'])}  ({s['citations_checked']} citations checked,"
          f" {s['claims_removed']} claims removed, {s['support_check_failures']} checks failed)")
    print(f"  refusal reasons            {s['refusal_reasons']}")
    print(f"  latency                    median {s['latency_ms']['median']} ms, p95 {s['latency_ms']['p95']} ms")
    print(f"  tokens                     {s['tokens']['prompt']} in + {s['tokens']['completion']} out"
          f" ({s['tokens']['per_question']} per question)")
    print(f"  cost                       $0 on the free tier; "
          f"${s['estimated_cost_usd']['at_example_prices']} at example paid prices")


def save_to_database(report: dict, path: Path) -> bool:
    try:
        upload(report, path.stem)  # the file name is the run's id, so sending it twice is harmless
    except UploadError as err:
        print(f"Not saved to the database: {err}")
        return False
    print(f"Saved {path.stem} to the database")
    return True


def upload_files(patterns: list[str]) -> int:
    # PowerShell passes "*.json" on as it is (Bash would expand it), so expand it here.
    paths = [Path(p) for pattern in patterns for p in sorted(glob.glob(pattern))]
    if not paths:
        print("No report files found.")
        return 1
    done = [save_to_database(json.loads(p.read_text(encoding="utf-8")), p) for p in paths]
    return 0 if all(done) else 1


def load_partial(path: Path, settings: dict) -> list[dict]:
    """Rows from an interrupted run with the same settings. Failed questions are asked again."""
    if not path.exists():
        return []
    saved = json.loads(path.read_text(encoding="utf-8"))
    return [r for r in saved["results"] if not r["error"]] if saved["settings"] == settings else []


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate CitationForge on the question set.")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--mode", choices=MODES, default=None, help="search mode (default: SEARCH_MODE)")
    parser.add_argument("--k", type=int, default=5, help="passages the LLM sees")
    parser.add_argument("--min-score", type=float, default=None, help="gate 1 threshold")
    parser.add_argument("--no-support", action="store_true", help="turn gate 3 (citation check) off")
    parser.add_argument("--limit", type=int, default=None, help="only the first N questions (quick try)")
    parser.add_argument("--i-am-done-tuning", action="store_true", help="required for --split test")
    parser.add_argument("--save", action="store_true", help="also save the run to MongoDB, through Express")
    parser.add_argument("--upload", nargs="+", metavar="FILE", help="save existing reports, without running anything")
    args = parser.parse_args()
    if args.upload:
        return upload_files(args.upload)

    if args.split == "test" and not args.i_am_done_tuning:
        print("The test set is frozen until all tuning is finished (Day 24). Use --split dev.\n"
              "If you really are done, add --i-am-done-tuning.")
        return 2
    if args.split == "test" and args.limit:
        print("The test set runs once, as a whole: leave out --limit.")
        return 2
    if args.split == "test" and (earlier := sorted(RUNS_DIR.glob("*-test-*.json"))):
        print(f"The test set was already run: {earlier[0].name}. Running it again would turn it into a tuning set.")
        return 2
    missing = [f for f in DOC_FILES.values() if not (MANUALS_DIR / f).exists()]
    if missing:
        print(f"Missing manuals in {MANUALS_DIR}: {missing}")
        return 1

    load_manuals()
    questions = load_split(args.split)[: args.limit]
    settings = {
        "k": args.k,
        "mode": args.mode or default_mode(),
        "min_score": args.min_score if args.min_score is not None else min_score_default(),
        "check_support": not args.no_support,
    }
    started = time.perf_counter()
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    # Long runs can be cut off (a closed laptop, hours of waiting for the free quota), so every
    # answer is written down. Running the same command again continues from there.
    partial = RUNS_DIR / f"{args.split}-{settings['mode']}-k{args.k}.partial"
    done = load_partial(partial, settings)
    if done:
        print(f"Continuing an interrupted run: {len(done)} questions already answered")

    def checkpoint(rows: list[dict]) -> None:
        partial.write_text(json.dumps({"settings": settings, "results": rows}), encoding="utf-8")

    results = run_questions(questions, settings, progress=print, done=done, checkpoint=checkpoint)
    summary = summarise(results)
    print_summary(summary, settings)
    if args.split == "test" and summary["errors"]:
        print("\nSome questions got no reply. Run the same command again to ask only those.")
        return 1

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = RUNS_DIR / f"{stamp}-{args.split}-{settings['mode']}-k{args.k}.json"
    report = {
        "split": args.split,
        "settings": settings,
        "embedding_model": get_embedder().name,
        "started_at": stamp,
        "duration_s": round(time.perf_counter() - started, 1),
        "summary": summary,
        "results": results,
    }
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    partial.unlink(missing_ok=True)
    print(f"\nSaved {out.relative_to(Path(__file__).parent)}")
    if args.save and not save_to_database(report, out):
        print(f"The report is safe. Try again with: cli_eval.py --upload {out.relative_to(Path(__file__).parent)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
