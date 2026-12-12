"""Compare search settings on the development questions, without any AI calls.

    .venv\\Scripts\\python cli_tune.py

Recall and the gate 1 threshold only depend on search, so they can be tuned for free. This never
reads the test set. Full runs, with answers, are cli_eval.py.
"""

import sys
from statistics import mean

from cli_eval import load_manuals
from app.evaluation import page_found
from app.questions import load_split
from app.search import MODES, search

SIZES = (120, 200, 300)  # most words per chunk
KS = (3, 5, 8)
THRESHOLDS = (0.50, 0.55, 0.58, 0.60, 0.62, 0.65, 0.70)


def main() -> int:
    questions = load_split("dev")
    answerable = [q for q in questions if q["answerable"]]
    for size in SIZES:
        config = f"paragraph-s{size}"
        load_manuals(config)
        print(f"\nChunks of up to {size} words: share of questions whose page was found (recall@k)")
        for mode in MODES:
            hits = {q["id"]: search(q["question"], max(KS), config, None, mode) for q in questions}
            cells = [f"k={k} {mean(page_found(q, hits[q['id']][:k]) for q in answerable):.0%}" for k in KS]
            missed = [q["id"] for q in answerable if not page_found(q, hits[q["id"]][:5])]
            words = mean(len(h["text"].split()) for rows in hits.values() for h in rows[:5]) * 5
            print(f"  {mode:7} {'  '.join(cells)}  (k=5: {words:.0f} words to the AI; missed {', '.join(missed)})")

            if mode == "bm25":
                continue
            # Gate 1 uses the best cosine among the passages, exactly as answer.py does.
            best = {i: max(h["score"] for h in rows[:5]) for i, rows in hits.items()}
            rows = []
            for t in THRESHOLDS:
                lost = sum(best[q["id"]] < t for q in answerable)
                stopped = sum(best[q["id"]] < t for q in questions if not q["answerable"])
                rows.append(f"{t:.2f}: {stopped} stopped/{lost} lost")
            print(f"          gate 1 (unanswerable stopped/answerable lost)  {'  '.join(rows)}")
            print(f"          lowest answerable score {min(best[q['id']] for q in answerable):.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
