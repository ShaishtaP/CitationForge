# CitationForge

**Ask questions about PDFs. Every answer cites its pages, and the assistant refuses when the documents don't support one.**

**Try it:** https://citation-forge.vercel.app (free hosting: the first visit after a quiet spell takes a minute or two to wake up)

Many "chat with your PDF" demos answer everything, including things the PDF never says. CitationForge checks itself three times before answering, shows its evidence, and comes with an evaluation that measures how well that works.

![Demo: a cited answer, a refused question, and the evaluation screen](docs/demo.gif)

**Built with** React, Express, MongoDB, and a Python (FastAPI) service for search and answers. It runs entirely on free tiers.

## Results

Measured once on a held-out test set that was frozen before any tuning: 43 questions about two public-domain manuals (NASA's Systems Engineering Handbook and the NIST Cybersecurity Framework).

| Metric | Result |
| --- | --- |
| Refused when the manuals have no answer | **100%** (15 of 15) |
| Answered when they do | 86% (24 of 28) |
| Right decision overall (abstention accuracy) | 91% (39 of 43) |
| Right page found (recall@5) | 93% (26 of 28) |
| Citations that back their sentence | 95% (40 of 42, judged by a second model) |
| Time per question | 3.7 s typical (median), 9.6 s slow (p95) |
| Cost | $0 on the free tier; about $0.0004 per question at example paid prices |

**What it gets wrong:** it's sometimes too careful. Of the four questions it should have answered, two were refused because search missed the right page, and two because the citation check was too strict. The set is small, so one question moves a score by 2 to 7 points. [How the tuning and the test were done](docs/DEVLOG.md#day-24-tuning-then-the-one-time-test-2026-12-12).

## Architecture

```mermaid
flowchart LR
    U([Visitor]) --> C["React client<br/>Vercel"]
    C -->|"/api"| E["Express API<br/>Render"]
    E -->|"documents, chats,<br/>evaluation runs"| M[("MongoDB Atlas")]
    E -->|"X-API-Key"| P["Python service (FastAPI)<br/>Render"]
    P -->|"chunks + vectors"| M
    P -->|"write the answer"| G1["Groq<br/>gpt-oss-20b"]
    P -->|"check the citations"| G2["Groq<br/>gpt-oss-120b"]
```

- **Express** is the only part the browser talks to. It handles uploads, limits per visitor and history, and keeps the Python service private behind a shared key.
- **Python** does the document work: reading PDFs, embeddings (a small local model, so no API cost), search, and the checks below.
- **No vector database:** with about 700 chunks, comparing a question with all of them in NumPy takes milliseconds.

## How a question is answered

```mermaid
flowchart TD
    Q([Question]) --> S["Hybrid search: meaning + keywords<br/>5 best passages"]
    S --> G1{{"Gate 1: is any passage<br/>close enough?"}}
    G1 -->|no| R([Refuse, and say why])
    G1 -->|yes| L["LLM answers from the passages only,<br/>citing each sentence"]
    L --> G2{{"Gate 2: does the LLM say<br/>the evidence is enough?"}}
    G2 -->|no| R
    G2 -->|yes| G3{{"Gate 3: does a second model agree that<br/>the cited pages back each sentence?"}}
    G3 -->|"nothing left"| R
    G3 -->|"keep backed sentences"| A([Answer with page citations])
```

1. **Gate 1** stops questions the documents clearly don't cover, before any AI call.
2. **Gate 2** lets the LLM say that the passages aren't enough. It does most of the refusing.
3. Citations to passages that don't exist are dropped; with none left, it refuses.
4. **Gate 3** uses a different, larger model, because a model tends to agree with its own mistakes. Unsupported sentences are removed, and the chat says so. If that model is busy, the answer is shown marked "not checked".

In the chat, each citation is a button that highlights its source, and "Why this answer?" shows the scores, every passage the LLM saw, and any removed sentences.

## How it's evaluated

87 questions: 57 the manuals answer (each with its page and a word-for-word fact, verified by a test) and 30 they don't, including near misses and false premises. They're split in half: a *dev* set for tuning, and a *test* set that a fingerprint keeps unchanged and that ran once.

| Metric | Question it answers |
| --- | --- |
| Recall@k | Did a passage from the right page reach the LLM? |
| Abstention accuracy | Did it answer what it could and refuse what it couldn't? |
| Citation support rate | Do the citations back their sentences? Counted before gate 3 removes any. |
| Latency | How long does a question take: typical (median) and slow (p95)? |
| Tokens and cost | What would it cost on a paid plan? |

What tuning on the dev set showed:

| Search | Right page in the top 5 |
| --- | --- |
| Vectors (meaning) | 83% |
| BM25 (keywords) | 90% |
| **Hybrid (both, merged by rank)** | **93%** |

```bash
cd retrieval
python cli_tune.py                          # compare search settings on the dev set, no AI calls
python cli_eval.py --save                   # run the dev set and save it to MongoDB (Express must be running)
python cli_eval.py --upload eval/runs/*.json # save runs you already have
```

Then open http://localhost:5173/#evaluation to compare runs side by side and see each question's outcome. Saving needs the shared `RETRIEVAL_API_KEY` once the site is live; set `SERVER_URL` to send runs to the live server.

## Running locally

You need Node.js 20+, Python 3.12+, a free [MongoDB Atlas](https://www.mongodb.com/cloud/atlas/register) database and a free [Groq](https://console.groq.com/keys) API key. After copying the `.env.example` files below, put `MONGODB_URI` in both `.env` files and `GROQ_API_KEY` in `retrieval/.env`.

**1. Express server** (terminal 1):

```bash
cd server
npm install
cp .env.example .env
npm run dev                   # restarts on changes; on Linux, use npm start if this fails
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
source .venv/Scripts/activate # PowerShell: .venv\Scripts\activate; macOS/Linux: source .venv/bin/activate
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

### Settings

The `.env.example` files list the basics. These also work in `retrieval/.env`:

| Setting | What it does |
| --- | --- |
| `LLM_PROVIDER` | `groq` (default) or `gemini`, each with its own free API key |
| `GROQ_MODEL`, `GROQ_JUDGE_MODEL` | The model that answers, and the one that checks citations |
| `SEARCH_MODE` | `hybrid` (default), `vector` or `bm25` |
| `ABSTAIN_MIN_SCORE` | Gate 1's threshold (0.60 for the default embedding model) |
| `SUPPORT_CHECK=off` | Turns gate 3 off: faster, but citations go unchecked |
| `RETRIEVAL_API_KEY` | Shared key between Express and Python (set the same value in both) |
| `SERVER_URL` | Where evaluation runs are sent (default: the local Express server) |

## More detail

### Chunking strategies

Before chunking, running headers and footers (lines that repeat in the top/bottom margin of many pages, like "FM 21-76" or "Page 3-4") are removed, so they don't pollute search. Every chunk stores its character span and its `page_start`/`page_end`, so answers can cite exact pages.

| Strategy    | How it splits                                                       | Config id example |
| ----------- | ------------------------------------------------------------------- | ----------------- |
| `fixed`     | Windows of `size` words; neighbours share `overlap` words           | `fixed-s200-o40`  |
| `paragraph` | Whole paragraphs packed up to `size` words; long ones are split     | `paragraph-s200`  |

### Search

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

### Project structure

```
CitationForge/
├── client/               React app (Vite)
│   ├── src/App.jsx       Main page (server status, upload form, documents list)
│   ├── src/components/   Chat, upload, documents list, and the evaluation screen
│   ├── src/evaluation.js Evaluation logic: metrics, best run, what went wrong
│   ├── src/examples.js   Example questions for first-time visitors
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
│   ├── src/middleware/   Limits per visitor
│   ├── scripts/          npm run preload: loads the two manuals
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
│   ├── Dockerfile        Container for the Python service on Render
│   ├── cli.py            Try chunking a PDF from the terminal
│   └── tests/            pytest tests
└── docs/                 Deployment guide, build log, roadmap
```

## Free hosting

Everything runs on free tiers, with no credit card and no paid APIs. See [docs/DEPLOY.md](docs/DEPLOY.md).

| Part            | Host                        |
| --------------- | --------------------------- |
| React frontend  | Vercel                      |
| Express API     | Render                      |
| Python service  | Render (Docker)             |
| Database        | MongoDB Atlas (M0)          |
| LLM             | Groq / Gemini free tier     |

## Documents

Both manuals are works of the US government in the public domain. They aren't included in this repository; [SOURCES.md](retrieval/data/SOURCES.md) says where to download them.
