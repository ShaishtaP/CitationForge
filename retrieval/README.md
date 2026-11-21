---
title: CitationForge Retrieval
emoji: 📚
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

<!-- The block above is read by Hugging Face Spaces (sdk: docker, port 7860). Keep it at the very top. -->

# CitationForge retrieval service

The Python part of [CitationForge](https://github.com/ShaishtaP/CitationForge). It parses PDFs into page-aware chunks, embeds them with `BAAI/bge-small-en-v1.5`, searches them with NumPy, and answers questions with `[n]` page citations, or abstains when the passages don't support an answer.

| Endpoint | What it does | Needs `X-API-Key` |
|---|---|---|
| `GET /health` | Status, database, embedder, LLM | no |
| `POST /ingest` | PDF → chunks → vectors → MongoDB | yes* |
| `POST /search` | Top-k chunks for a question | yes* |
| `POST /answer` | Cited answer or abstention | yes* |
| `POST /reembed` | Re-embed chunks after a model change | yes* |

\* Only when `RETRIEVAL_API_KEY` is set (it is on the public Space; the Express server sends it).

Settings (Space → Settings → Variables and secrets): `MONGODB_URI`, `GROQ_API_KEY`, `RETRIEVAL_API_KEY`, optionally `LLM_PROVIDER`, `GEMINI_API_KEY`, `ABSTAIN_MIN_SCORE`.

Run locally without Docker: see the main README. With Docker:

```bash
docker build -t citationforge-retrieval .
docker run --rm -p 7860:7860 --env-file .env citationforge-retrieval
```
