# CitationForge

A document assistant that answers with evidence and abstains when support is missing.

> Status: upload PDFs, then ask questions in the browser. Answers cite their pages, and the assistant abstains when the documents don't support an answer (with a panel showing why). An evaluation screen compares settings and shows which questions failed and why.

## Project structure

```
CitationForge/
├── client/               React app (Vite)
│   ├── src/App.jsx       Main page (server status, upload form, documents list)
│   ├── src/components/   Chat, upload, documents list, and the evaluation screen
│   ├── src/evaluation.js Evaluation logic: metrics, best run, what went wrong
│   ├── src/api.js        All calls to the backend
│   ├── src/utils.js      Small helpers (PDF check, file sizes)
│   ├── test/             node:test tests (npm test)
│   └── vite.config.js    Dev proxy: /api -> http://localhost:5000
├── server/               Express API
│   ├── src/index.js      Server entry point (starts the app)
│   ├── src/app.js        Builds the app: middleware, routes, error handling
│   ├── src/db.js         MongoDB connection (Mongoose)
│   ├── src/models/       Database models (Document, ChatMessage, EvaluationRun)
│   ├── src/routes/       One file per group of API routes (health, documents, ask, evaluations)
│   ├── src/services/     Calls to the Python service
│   └── test/             node:test tests (npm test)
├── retrieval/            Python service (FastAPI)
│   ├── app/parsing.py    PDF -> text that remembers page numbers
│   ├── app/cleanup.py    Strips repeated page headers/footers
│   ├── app/chunking.py   Chunking strategies (fixed, paragraph)
│   ├── app/embeddings.py Text -> vectors (bge-small-en-v1.5, or a word-matching fallback)
│   ├── app/storage.py    Keeps chunks + vectors (MongoDB, or memory without a database)
│   ├── app/search.py     Finds the best chunks for a question (vector, BM25 or hybrid)
│   ├── app/bm25.py       Keyword search index (NumPy)
│   ├── app/llm.py        Calls a free LLM (Groq or Gemini) over HTTP
│   ├── app/answer.py     Cited answers + abstention gates
│   ├── app/support.py    Gate 3: do the citations back each sentence?
│   ├── app/main.py       API: /health, /ingest, /search, /answer, /reembed
│   ├── app/questions.py  Loads and checks the evaluation question set
│   ├── app/evaluation.py Runs the questions and scores them (cli_eval.py starts it)
│   ├── eval/             Evaluation questions with their answer pages (the answer key)
│   ├── Dockerfile        Container for Hugging Face Spaces
│   ├── cli.py            Try chunking a PDF from the terminal
│   └── tests/            pytest tests
└── docs/DEPLOY.md        Free deployment guide
```

## Running locally

You need Node.js 20+ and Python 3.12+.

**1. Express server** (terminal 1):

```bash
cd server
npm install
cp .env.example .env
npm run dev
```

**2. React client** (terminal 2):

```bash
cd client
npm install
npm run dev
```

Open http://localhost:5173. You should see a status line, an upload form and the documents list. The line says "Ready" once MongoDB and the Python service are running too. To start with the two manuals, put them in `retrieval/data/manuals/` (see [SOURCES.md](retrieval/data/SOURCES.md)) and run `npm run preload` in `server/`.

**3. Python retrieval service** (terminal 3, needed for uploads):

```bash
cd retrieval
py -3.12 -m venv .venv         # macOS/Linux: python3.12 -m venv .venv
.venv/Scripts/activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

Try chunking a PDF without the API:

```bash
python cli.py path/to/manual.pdf --strategy fixed --size 200 --overlap 40
```

Run the tests:

```bash
pytest                 # in retrieval/
npm test               # in server/ and in client/
```

Upload a PDF through Express (needs MongoDB and the Python service running):

```bash
curl -F "file=@retrieval/data/manuals/<file>.pdf" http://localhost:5000/api/documents
curl http://localhost:5000/api/documents
```

## Chunking strategies

Before chunking, running headers and footers (lines that repeat in the top/bottom margin of many pages, like "FM 21-76" or "Page 3-4") are removed, so they don't pollute search. Every chunk stores its character span and its `page_start`/`page_end`, so answers can cite exact pages.

| Strategy    | How it splits                                                       | Config id example |
| ----------- | ------------------------------------------------------------------- | ----------------- |
| `fixed`     | Windows of `size` words; neighbours share `overlap` words           | `fixed-s200-o40`  |
| `paragraph` | Whole paragraphs packed up to `size` words; long ones are split     | `paragraph-s200`  |

## Search

Every chunk is turned into a vector when it's uploaded, using the free local model `BAAI/bge-small-en-v1.5` ([fastembed](https://github.com/qdrant/fastembed), CPU only, no API key). A question is embedded the same way, and `/search` returns the chunks whose vectors point in the most similar direction (cosine similarity), with their pages. Vectors are stored on the chunk documents in MongoDB and searched in memory with NumPy, so no vector database is needed.

```bash
curl -X POST http://localhost:8000/search -H "Content-Type: application/json" \
  -d '{"query": "What happens at a Preliminary Design Review?", "k": 5}'
```

The real model needs Python 3.12 (its engine, onnxruntime, has no Python 3.15 build yet), so create `.venv` with `py -3.12 -m venv .venv`. Without it, a word-matching fallback keeps everything running, with weaker results. After switching models, `POST /reembed` updates stored vectors.

Three search modes, set with `SEARCH_MODE` in `retrieval/.env` or per request (`"mode": "vector"`):

| Mode | Finds | Good at |
| --- | --- | --- |
| `vector` | passages with a similar *meaning* | questions in your own words |
| `bm25` | passages with the same *words*, rare words counting more | exact names and codes like "NPR 7123.1" |
| `hybrid` (default) | both lists, merged by rank (reciprocal rank fusion) | a bit of everything; best on the development questions |

## Answers with citations, or abstention

`POST /answer` (Python) and `POST /api/ask` (Express, which also saves chat history) answer a question in six steps:

1. **Search** for the 5 best chunks.
2. **Gate 1:** if the best chunk scores below the threshold, abstain *without calling the LLM*.
3. **Ask the LLM** with the chunks numbered `[1]`–`[5]`; it must use only them, cite every sentence, and reply in JSON.
4. **Gate 2:** if the LLM reports insufficient evidence, abstain.
5. **Check citations:** drop any `[n]` that points to no passage; with none left, abstain.
6. **Gate 3:** a second, larger model checks each sentence against the passages it cites. Unsupported sentences are removed, and the chat says so; with nothing left, abstain. If that model is busy, the answer is shown marked "not checked".

The chat shows each `[n]` as a button that highlights its source (document, pages, snippet), and a "Why this answer?" panel with the best score against the threshold, every passage the LLM saw, tokens and latency.

LLM settings live in `retrieval/.env`: `LLM_PROVIDER=groq` (default, `openai/gpt-oss-20b`) or `gemini` (`gemini-3.8-flash`), each with its free API key. Gate 3 uses `GROQ_JUDGE_MODEL` (default `openai/gpt-oss-120b`); `SUPPORT_CHECK=off` turns it off.

## Evaluation

87 questions about two public-domain manuals: 57 they answer (each with its page and a word-for-word fact) and 30 they don't. They're split into a *dev* set for tuning and a frozen *test* set that ran once, at the end.

**Test results** (12 Dec 2026, 43 questions: 28 answerable, 15 not; hybrid search, 5 passages, all three gates on):

| Metric | Result |
| --- | --- |
| Refused when the manuals have no answer | **100%** (15 of 15) |
| Answered when they do | 86% (24 of 28) |
| Right decision overall (abstention accuracy) | 91% |
| Right page found (recall@5) | 93% |
| Citations that back their sentence | 95% (judged by the second model) |
| Time per question | 3.7 s typical, 9.6 s slow (p95) |
| Cost | $0 on the free tier; about $0.0004 per question at example paid prices |

It never made up an answer, but it is sometimes too careful: two refusals came from missing the right page, and two from a strict citation check. The set is small, so one question moves a score by 2 to 4 points. [The full story](docs/DEVLOG.md#day-24-tuning-then-the-one-time-test-2026-12-12).

What each metric means:

| Metric | Question it answers |
| --- | --- |
| Recall@k | Did a passage from the right page reach the LLM? |
| Abstention accuracy | Did it answer what it could and refuse what it couldn't? |
| Citation support rate | Do the citations back their sentences? (Judged by the second model.) |
| Latency | How long does a question take: typical (median) and slow (p95)? |
| Tokens and cost | $0 on the free tier; also estimated at example paid prices |

```bash
cd retrieval
python cli_tune.py                          # compare search settings on the dev set, no AI calls
python cli_eval.py --save                   # run the dev set and save it to MongoDB (Express must be running)
python cli_eval.py --upload eval/runs/*.json # save runs you already have
```

Then open http://localhost:5173/#evaluation to compare runs side by side and see each question's outcome. Saving needs the shared `RETRIEVAL_API_KEY` once the site is live; set `SERVER_URL` to send runs to the live server.

## Free hosting plan

Everything runs on free tiers, with no credit card and no paid APIs. See [docs/DEPLOY.md](docs/DEPLOY.md).

| Part            | Host                        |
| --------------- | --------------------------- |
| React frontend  | Vercel                      |
| Express API     | Render                      |
| Python service  | Hugging Face Spaces         |
| Database        | MongoDB Atlas (M0)          |
| LLM             | Groq / Gemini free tier     |
