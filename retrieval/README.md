# CitationForge retrieval service

The Python part of [CitationForge](https://github.com/ShaishtaP/CitationForge). It parses PDFs into page-aware chunks, embeds them with `BAAI/bge-small-en-v1.5`, searches them with NumPy, and answers questions with `[n]` page citations, or abstains when the passages don't support an answer.

| Endpoint | What it does | Needs `X-API-Key` |
|---|---|---|
| `GET /health` | Status, database, embedder, LLM | no |
| `POST /ingest` | PDF → chunks → vectors → MongoDB | yes* |
| `POST /search` | Top-k chunks for a question | yes* |
| `POST /answer` | Cited answer or abstention | yes* |
| `POST /reembed` | Re-embed chunks after a model change | yes* |

\* Only when `RETRIEVAL_API_KEY` is set (it is on the deployed service; the Express server sends it).

Settings (on Render: the service's Environment page): `MONGODB_URI`, `GROQ_API_KEY`, `RETRIEVAL_API_KEY`, optionally `LLM_PROVIDER`, `GEMINI_API_KEY`, `ABSTAIN_MIN_SCORE`.

Run locally without Docker: see the main README. With Docker:

```bash
docker build -t citationforge-retrieval .
docker run --rm -p 7860:7860 --env-file .env citationforge-retrieval
```
