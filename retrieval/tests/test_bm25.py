import numpy as np

from app.bm25 import BM25Index, tokenize
from app.search import _ranks


def test_tokenize_drops_stopwords_and_keeps_dotted_ids():
    assert tokenize("What is the SEMP for PR.AA and NPR 7123.1?") == ["semp", "pr.aa", "npr", "7123.1"]
    assert tokenize("End of a sentence.") == ["end", "sentence"]  # a final full stop isn't kept


def test_a_rare_word_counts_more_than_a_common_one():
    index = BM25Index(
        [
            "system design system review",
            "system integration and system test",
            "the SEMP describes the system engineering plan",
        ]
    )
    scores = index.scores("system SEMP")
    assert int(np.argmax(scores)) == 2  # "SEMP" appears once, but only there
    assert index.idf("semp") > index.idf("system")


def test_chunks_without_query_words_score_zero():
    scores = BM25Index(["boil water", "build a shelter"]).scores("compass north")
    assert scores.tolist() == [0.0, 0.0]


def test_long_chunks_do_not_win_just_by_being_long():
    short = "risk matrix"
    long = "risk " + " ".join(f"filler{i}" for i in range(60))
    scores = BM25Index([short, long, "unrelated words here"]).scores("risk")
    assert scores[0] > scores[1]  # same one "risk", but the short chunk is mostly about it


def test_empty_index_gives_no_scores():
    assert BM25Index([]).scores("anything").size == 0


def test_ranks_best_is_one():
    assert _ranks(np.array([0.2, 0.9, 0.5])).tolist() == [3, 1, 2]
