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

## Day 2 follow-up: checked on real manuals (2026-11-17, evening)

Done in a live session with you, after the 9 PM build.

**Manuals downloaded** (sources in `retrieval/data/SOURCES.md`):
- NASA Systems Engineering Handbook: 297 pages, 652 chunks
- NIST Cybersecurity Framework 2.0: 32 pages, 52 chunks

**What the real manuals showed, and the fixes**

1. *Broken words.* The NASA PDF splits words at line ends with an invisible "soft hyphen" (`\xad`), so chunks read "devel opment" and "man agement". Search would never match "development". Fix: `_clean_block()` in `parsing.py` now joins those halves.
2. *Table-of-contents noise.* 16 NASA chunks were lines like "Preface. . . . . . viii". They carry no answers but look like they match many questions. Fix: `is_dot_leader()` in `cleanup.py` skips any paragraph with 6+ dots in a row (TOCs, lists of figures, indexes). Down to 1 TOC-like chunk: a contents column printed without dots, which is harmless.
3. *Headers/footers* (the 9 PM build's work) were correctly removed: page numbers, "NASA Systems Engineering Handbook", and NIST's "NIST CSWP 29 … February 26, 2024" line.

**Page accuracy check.** For every chunk, I searched the PDF's raw text for its first 6 words. **No chunk was found on a different page than the one it claims.** About 7% of NASA chunks couldn't be found word-for-word because of small text-extraction differences (reading order of two-column pages), not page errors.

**Tests:** 3 new (soft hyphens, dot-leader detection, TOC skipped in a real PDF); 27 in total, all passing.

**Waiting on you:** Day 1 (accounts and deploy). Python 3.12 is still optional.

## Day 3: Express Document model and upload route (2026-11-18, evening)

Built in a live session, a day early, so tonight's 9 PM run moves on to Day 4.

**What I built**

- `POST /api/documents`: upload a PDF (form field `file`, optional `title`). Express saves a Document record as `processing`, sends the PDF to Python's `/ingest`, then marks it `ready` with its page and chunk counts, or `failed` with the reason.
- `GET /api/documents`: lists uploaded documents, newest first.

**Why it works this way (plain words)**

- *Express in the middle.* The React app will only ever talk to Express. Express keeps the list of documents; Python does the heavy PDF work. Each does one job.
- *multer, in memory.* multer reads the upload into memory. We don't save the PDF to disk because free hosts wipe their disk, and Python only needs it for a moment.
- *A fingerprint as the id.* `docId` is a hash of the file's bytes (the same one Python uses). Uploading the same manual twice returns the existing record (`"duplicate": true`) instead of making a copy. A `failed` document can simply be uploaded again.
- *Real PDF check.* It checks that the file starts with `%PDF`, because renaming `notes.txt` to `notes.pdf` shouldn't fool it.
- *No database? Say so.* Without `MONGODB_URI`, Mongoose would wait forever. The route answers `503 Database not connected` right away instead.
- *`app.js` vs `index.js`.* `app.js` builds the app; `index.js` starts it and connects to MongoDB. Tests build their own app with a fake database and a fake Python, so they run without Atlas.

**Files changed:** `server/src/models/Document.js`, `server/src/routes/documents.js`, `server/src/services/retrieval.js`, `server/src/app.js` (new), `server/src/index.js`, `server/test/` (new), `server/package.json` (multer, `npm test`), `server/.env.example` (`RETRIEVAL_URL`), `README.md`.

**Tests:** 13 new Node tests (`cd server && npm test`), all passing: upload, custom title, duplicates, non-PDF, over 20 MB (413), Python failing (502, marked failed), Python not saving, retrying a failed upload, listing, and the multipart call to Python.

**Checked for real:** with both servers running, Express sent the NIST manual to the real Python service and got back 32 pages and 52 chunks (same as Day 2) in about 0.2 seconds. The real upload route answered `Database not connected. Set MONGODB_URI in server/.env.` because Atlas isn't set up yet.

**How to try it** (after Day 1):

```bash
cd retrieval && .venv\Scripts\python -m uvicorn app.main:app --port 8000
cd server && npm run dev
curl -F "file=@retrieval/data/manuals/nist_cybersecurity_framework_2.0.pdf" http://localhost:5000/api/documents
curl http://localhost:5000/api/documents
```

**Waiting on you:** Day 1 (Atlas), then put the same `MONGODB_URI` in `retrieval/.env` too. Day 3 is `[~]` until an upload saves chunks to Atlas.

## Day 4: React upload page and documents list (2026-11-20)

Built by the 9 PM scheduled run.

**What I built**

- An **Upload a PDF** card: choose a file, optionally type a title, click Upload. While Python reads the PDF the button says "Reading the PDF…"; then you see "ready: N pages, M chunks", "was already uploaded", or the server's error message in red.
- A **Documents** card listing every upload, newest first, with file name, size, page and chunk counts, the upload time, and a coloured badge: green `ready`, amber `processing`, red `failed` (with the reason underneath).
- Both cards appear once the server is online. After each upload the list refreshes by itself.

**Why it works this way (plain words)**

- *The list lives in `App.jsx`, not inside `DocumentList`.* The upload form and the list both need the same data. Keeping it in their shared parent means the form can say "refresh" after an upload, and the list just shows what it's given. This is called "lifting state up" and is a very common React pattern.
- *Error messages come from the server.* `api.js` reads the `{ "error": "..." }` the server sends back, so you see "Database not connected. Set MONGODB_URI in server/.env." instead of a bare "503". The message tells you what to fix.
- *Check early, check again later.* The browser checks the file is a PDF under 20 MB before sending (`utils.js`), so a too-big file is refused instantly. Express still checks the real bytes (`%PDF`), because a browser check can be skipped by anyone.
- *No `Content-Type` header on the upload.* With `FormData`, the browser writes that header itself, including a "boundary" that separates the file from the title. Setting it by hand breaks the upload.
- *Pure helpers in their own file.* `utils.js` has no React in it, so plain Node can test it (`npm test`) with nothing new to install.

**Files changed:** `client/src/App.jsx`, `client/src/api.js` (`listDocuments`, `uploadDocument`, readable errors), `client/src/components/UploadForm.jsx` (new), `client/src/components/DocumentList.jsx` (new), `client/src/utils.js` (new), `client/test/utils.test.js` (new), `client/src/App.css`, `client/package.json` (`npm test`), `README.md`, `docs/ROADMAP.md`.

**Tests:** 6 new client tests (PDF check, size limit, size formatting), all passing. Server: 13 passing. Lint is clean and `npm run build` succeeds.

**Not checked tonight:** I couldn't start the dev servers to look at the page in a browser, because starting them needs your approval and you weren't here. So the page itself hasn't been seen running yet; the "Waiting on you" step below covers it.

**How to try it**

```bash
cd retrieval && .venv\Scripts\python -m uvicorn app.main:app --port 8000
cd server && npm run dev
cd client && npm run dev
```

Open http://localhost:5173 and upload `retrieval/data/manuals/nist_cybersecurity_framework_2.0.pdf`. Run the client tests with `cd client && npm test`.

**Waiting on you:** Day 1 (Atlas). Without it the list shows "Database not connected" and uploads are refused with the same message, which is the expected behaviour. Day 4 is `[~]` until an upload works in the browser.

## Day 5: embeddings for every chunk (2026-11-20)

Built in a live session (you asked to build Days 5–12 in one go; the 9 PM task is paused meanwhile).

**What I built**

- `retrieval/app/embeddings.py`: turns text into a vector (a list of numbers). Two versions with the same methods:
  - **FastEmbedder**: the real model, `BAAI/bge-small-en-v1.5` via fastembed. Free, runs on the CPU, no API key. It downloads itself (~130 MB) the first time.
  - **HashEmbedder**: a simple stand-in that only matches shared words. Used by tests, and automatically when fastembed isn't installed.
- `/ingest` now embeds every chunk and stores the vector on the chunk (`embedding`, plus `embedding_model` so we never compare vectors from two different models).
- `retrieval/app/storage.py`: a **MongoStore** (real) and a **MemoryStore** (used when `MONGODB_URI` is empty). With the memory store you can upload and search without Atlas; it just forgets everything on restart.
- `POST /reembed`: re-embeds chunks made with an older model. Use it once after switching to the real model.
- `/health` now says which embedder is active.

**Why (plain words)**

- A *vector* places a piece of text as a point in "meaning space": texts about the same thing end up close together. Searching = finding the chunks closest to the question. We embed chunks once at upload, so a search only has to embed the question.
- Vectors are normalised to length 1, so comparing two is a single multiplication (cosine similarity: 1 = same meaning, ~0 = unrelated).
- **Why a stand-in:** your Python is 3.15, and the real model's engine (onnxruntime) has no 3.15 version yet (checked with pip). Everything else works on 3.15, so I built the code to swap models, and the real one turns on with Python 3.12. I also checked that the exact versions in `requirements.txt` install on Python 3.12 (as Docker will use).

**Files changed:** `retrieval/app/embeddings.py` (new), `retrieval/app/storage.py` (rewritten), `retrieval/app/main.py`, `retrieval/requirements.txt` (numpy, fastembed for Python < 3.15), `retrieval/.env.example` (`EMBEDDER`), `retrieval/tests/conftest.py`, `retrieval/tests/test_embeddings.py` (new).

**Tests:** 8 new, 35 in total, all passing (`cd retrieval && .venv\Scripts\python -m pytest`).

**Waiting on you:** install Python 3.12 (steps in the ROADMAP list). Atlas (Day 1) for vectors to be saved for good.

## Day 6: `/search` returns the best chunks with their pages (2026-11-20)

**What I built**

- `retrieval/app/search.py`: embeds the question, scores it against every chunk in one NumPy step, and returns the top `k` (default 5) with `score`, `doc_id`, `page_start`, `page_end` and the text.
- `POST /search` with JSON `{"query": "...", "k": 5, "doc_ids": [...optional], "config_id": "paragraph-s200"}`.

**Why (plain words)**

- With a few thousand chunks, comparing the question with *every* chunk takes well under a millisecond, so we don't need a separate vector database (another account, another limit). Measured: about 0.2 ms over both manuals (704 chunks).
- Loading vectors from MongoDB is the slow part, so they're kept in memory. Each store has a `version` that goes up on every save; when it changes, search reloads. New uploads are searchable straight away.
- `doc_ids` lets the chat later search only the documents you pick.

**Tried on the real manuals** (in memory, with the word-matching stand-in, because Python 3.12 isn't installed yet):

| Question | Top result | Right? |
|---|---|---|
| What are the six Functions of the Cybersecurity Framework? | NIST p.8–9 (the GOVERN, IDENTIFY… list) | yes |
| What happens at a Preliminary Design Review (PDR)? | NASA p.171 ("PDR occurs near the completion of…") | yes |
| What is the purpose of the GOVERN function? | NASA p.245 | **no**: the stand-in matches words, and "function"/"purpose" appear everywhere |
| How do I bake sourdough bread? | NASA p.28, score 0.21 | should score low; it slips above the stand-in's 0.15 line |

So the plumbing works; quality needs the real model, which matches *meaning*. That's the main reason to install Python 3.12.

**Files changed:** `retrieval/app/search.py` (new), `retrieval/app/main.py`, `retrieval/tests/test_search.py` (new).

**Tests:** 8 new (right page for each of three topics, ordering and `k`, document filter, new uploads searchable at once, empty store, bad input). 43 in total, all passing.

**How to try it** (no database needed, chunks live in memory until restart):

```bash
cd retrieval
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000/docs → `POST /ingest` → upload a manual → then `POST /search` with a question.

## Day 7: catch-up and review (2026-11-20)

- **All checks green:** server 13 tests, client 6 tests + lint + production build, retrieval 43 tests.
- **Reviewed the week's code** (Days 3–6) for how the pieces fit: Express uploads use the default chunking (`paragraph-s200`), which is also what `/search` searches by default; Express only calls an upload "ready" when Python saved the chunks in MongoDB (in-memory chunks would vanish on restart).
- **Good to know:** on Python 3.12 the first `/health` call loads the real model (a few seconds, plus a one-time ~130 MB download). Later calls are instant.
- **README:** added the new Python files and a "Search" section.

Still waiting on you: Atlas (Day 1) and Python 3.12 (Day 5). Days 3–6 are `[~]` until then.

## Days 8–9: cited answers and abstention gates 1–2 (2026-11-20)

Built together because the gates live inside the answer pipeline.

**What I built**

- `retrieval/app/llm.py`: calls a free hosted LLM over plain HTTP. `LLM_PROVIDER=groq` (default, model `openai/gpt-oss-20b`) or `gemini` (model `gemini-3.8-flash`). Keys come only from `retrieval/.env`.
- `retrieval/app/answer.py` and `POST /answer` with `{"question": "...", "k": 5, "doc_ids": [...optional]}`. Steps:
  1. **Search** for the top 5 chunks.
  2. **Gate 1**: if the best chunk scores below `min_score`, abstain *without calling the LLM*.
  3. **Ask the LLM** with passages numbered `[1]`–`[5]` (with their pages). It must use only those passages, cite every sentence, and reply in JSON: `{"answer", "citations", "insufficient_evidence"}`.
  4. **Gate 2**: if the LLM says `insufficient_evidence`, abstain.
  5. **Citation clean-up**: citations to passages that don't exist (e.g. `[9]` when there were 5) are removed; if none are left, abstain.
- The reply includes everything the UI and evaluation need: `answer`, `abstained` + `abstain_reason`, `citations` (number, pages, snippet, score), all `passages` the LLM saw, `top_score` vs `min_score`, tokens used, and timings (retrieval, LLM, total).
- `/health` now shows which LLM is configured.

**Why (plain words)**

- *Numbered passages* make citing easy and checkable: `[2]` means "passage 2", and we know passage 2's pages.
- *Gate 1 before the LLM* saves your free-tier tokens: if nothing in the documents is even close, there's nothing to ask about.
- *JSON output* means we read the answer and the "not enough evidence" flag reliably, instead of guessing from free text.
- *temperature 0* makes the same question give (nearly) the same answer, which matters for evaluation.
- *Model names are settings:* while building this I checked Groq's docs and found its Llama 3 models were retired in August 2026. With names in `.env`, the next retirement is a one-line change.

**Tried on the NIST manual** (word-matching stand-in, no key yet):
- "Who won the 2022 football world cup?" → abstained at gate 1 (top score 0.075 < 0.15). No LLM call.
- "How do I bake sourdough bread?" → abstained at gate 1 (0.127 < 0.15).
- "What are the six Functions…?" → `503 GROQ_API_KEY is not set in retrieval/.env` (clear message; works once the key is added).

**Files changed:** `retrieval/app/llm.py`, `retrieval/app/answer.py` (new), `retrieval/app/main.py`, `retrieval/requirements.txt` (httpx moved from dev to main), `retrieval/requirements-dev.txt`, `retrieval/.env.example` (LLM settings), `retrieval/tests/test_answer.py`, `retrieval/tests/test_llm.py` (new).

**Tests:** 16 new, 59 in total, all passing. A fake LLM covers each path (answer, each abstain reason, missing key 503, bad output 502); Groq and Gemini requests are checked with the network faked, including that the Gemini key goes in a header, not the URL.

**Waiting on you:** a free Groq API key in `retrieval/.env` (steps in the ROADMAP list).

## Day 10: Express `/api/ask` and chat history (2026-11-20)

**What I built**

- `POST /api/ask` with `{ "question": "...", "docIds": [...optional], "conversationId": "...optional" }`. Express checks the question, asks Python's `/answer`, adds document **titles** to citations (Python only knows ids), saves the exchange as a `ChatMessage`, and returns it in camelCase (`pageStart`, `abstainReason`, `latencyMs`...).
- `GET /api/ask?conversationId=...`: that chat's messages, oldest first.
- `server/src/models/ChatMessage.js`: question, answer, abstained + reason, citations, the passages the LLM saw, scores, model, tokens and timings. That's also raw material for the evaluation screen later.

**Why (plain words)**

- *Asking works without a database.* Only the history and titles need MongoDB, so you can try answers as soon as you have a Groq key, even before Atlas. The reply says `"saved": false` in that case.
- *conversationId* groups messages into one chat. The first question gets a new random id; the browser sends it back with the next question.
- *Errors keep their meaning.* A missing key comes back as 503 with Python's message ("GROQ_API_KEY is not set…"), so the chat can show exactly what to fix.

**Checked live** (real Express → real Python, NIST manual in Python's memory store):
- "Who won the 2022 football world cup?" → refused (`low_retrieval_score`, top score 0.075), with 5 passages attached for the "why" panel.
- "What are the six Functions…?" → `503 GROQ_API_KEY is not set in retrieval/.env`.
- An empty question → `400 Type a question first.`

**Files changed:** `server/src/models/ChatMessage.js`, `server/src/routes/ask.js` (new), `server/src/services/retrieval.js` (`askQuestion`, `RetrievalError`), `server/src/app.js`, `server/test/ask.test.js` (new), `server/test/retrieval.test.js`.

**Tests:** 7 new, 20 server tests in total, all passing.

## Days 11–12: chat with citations and the "why this answer" panel (2026-11-20)

**What I built**

- `client/src/components/ChatPanel.jsx`: the "Ask the documents" box at the top of the page. Enter sends (Shift+Enter = new line). It shows "Searching the documents…" while waiting, and any error (like "GROQ_API_KEY is not set") next to the question it belongs to. With two or more ready documents you can tick which ones to search. **New chat** starts over; the chat id is remembered, so with Atlas connected a refresh brings the chat back.
- `client/src/components/AnswerCard.jsx`: one answer.
  - Every `[n]` becomes a small round button; clicking it highlights that source's card (document title, pages, snippet).
  - **Abstentions** look different on purpose: an orange "Not answered" box with the reason in words (e.g. "gate 1: search score too low").
  - **"Why this answer?"** (Day 12), folded away by default: a bar showing the best match score against the "must reach" line, every passage the AI saw (cited ones marked green), the model, tokens and time.
- `client/src/utils.js`: `splitCitations`, `formatPages`, `abstainLabel`, tested with plain Node.
- `client/src/api.js`: `askQuestion`, `getConversation`.

**Why (plain words)**

- *Citations as buttons* turn "trust me" into "check me": one click shows the exact page and words behind a sentence.
- *The "why" panel* makes abstaining understandable instead of looking broken: you can see the best match was 0.20 and needed 0.24.
- *Helpers outside React* (splitting `[n]` out of the text) can be tested without a browser.

**Checked in the browser** (real React → real Express → real Python with both manuals in memory). There's no Groq key yet, so for this check only I ran Python with a throwaway **stand-in AI** that answers by quoting passage [1] (a script in a scratch folder, not in the project):
- "What happens at a Preliminary Design Review (PDR)?" → answer with citation `1` → card "nasa · pp. 171–172" with the snippet; clicking `1` highlights it.
- "Who won the 2022 football world cup?" → "Not answered · gate 1"; the why panel shows "Best match 0.20 · must reach 0.24".
- Phone width (375 px): nothing overflows sideways. No errors in the browser console (only the expected 503s: no database yet).

**A fix found while testing:** with the big NASA manual loaded, the football question first got *through* gate 1, because the word-matching stand-in's threshold (0.15) was too low. I compared 8 questions: off-topic ones scored up to 0.21 and real ones from 0.25, so the stand-in's threshold is now **0.24**. That's a quick calibration for a temporary model; the real tuning happens on the dev set (Day 24) with the real model.

**Files changed:** `client/src/components/ChatPanel.jsx`, `client/src/components/AnswerCard.jsx` (new), `client/src/App.jsx`, `client/src/App.css`, `client/src/api.js`, `client/src/utils.js`, `client/test/utils.test.js`, `retrieval/app/embeddings.py` (threshold), `README.md`.

**Tests:** 3 new client tests (9 total). Everything green: retrieval 59, server 20, client 9, plus lint and build.

## Where things stand after the live build (2026-11-20)

Days 2–12 are built. Most are `[~]` because three things only you can do are still open:

1. **MongoDB Atlas** (Day 1): saves documents, chunks and chat history for good.
2. ~~**Python 3.12** (Day 5)~~: done, see below.
3. **Groq API key** (Day 8): real AI answers.

With just the Groq key you can already try real answers: start Python, upload a manual at http://localhost:8000/docs (`/ingest`, it stays in memory), then ask in the browser. The 9 PM task is paused while we build live; it can be turned back on any time.

## Day 5 follow-up: the real embedding model is live (2026-11-20)

**What changed:** Python 3.12.10 is installed next to 3.15, and `retrieval\.venv` was rebuilt with it (`py -3.12 -m venv .venv`). Now fastembed and its engine onnxruntime install, so the app uses `BAAI/bge-small-en-v1.5` automatically. The model (about 130 MB) downloaded once and is cached. No code changed, and all 59 Python tests still pass.

**Why it matters:** the word-matching stand-in only counts shared words. The real model compares *meaning*. Same 10 questions, both manuals, top result:

| Question | Stand-in (`hash-512`) | Real model (`bge-small`) |
|---|---|---|
| What is the purpose of the GOVERN function? | ❌ NASA p245 (0.25) | ✅ NIST p9 (0.74) |
| Six Functions of the Cybersecurity Framework? | ✅ NIST p8 (0.30) | ✅ NIST p8 (0.77) |
| What is an organizational profile? | ✅ NIST p12 (0.37) | ✅ NIST p12 (0.79) |
| What happens at a Preliminary Design Review? | ✅ NASA p171 (0.29) | ✅ NASA p90 (0.72) |
| How are technical risks managed? | ✅ NASA p139 (0.37) | ✅ NASA p151 (0.82) |
| Verification versus validation? | ✅ NASA p98 (0.30) | ✅ NASA p98 (0.82) |
| 4 off-topic (football, cake, car tyre, France) | best 0.22, below 0.24 | best 0.53, below 0.6 |

With the real model, the gap between "related" (0.72 and up) and "unrelated" (0.53 and below) is wide, so the 0.6 refuse line has room on both sides. The stand-in's gap was 0.22 vs 0.25. The real threshold gets tuned properly on the dev set (Day 24).

**Cost:** embedding the whole NASA manual (650+ chunks) now takes about a minute on this laptop's CPU instead of a fraction of a second. That happens once per upload, and well within the 180-second upload timeout. A question is a single short embedding, so asking stays fast.

## Atlas and Groq connected: the whole app works for real (2026-11-21)

**What changed:** you added `MONGODB_URI` (both `.env` files) and `GROQ_API_KEY`. Both services report `database: connected`, and Python reports `groq (openai/gpt-oss-20b)`.

**Checked from start to finish:**
- **Upload through Express:** NIST saved to Atlas, `ready`, 32 pages, 52 chunks with real-model vectors, in about 10 seconds.
- **"What are the six Functions of the Cybersecurity Framework?"** Answered with citations to pp. 8–10.
- **"What is an organizational profile?"** Answered with citations to pp. 10–12, in about 2.7 seconds.
- **"Who won the football world cup in 2018?"** Refused at gate 1 (best match 0.45, the line is 0.6), with no AI call and no tokens spent.
- **In the browser:** "What does the PROTECT function cover?" gave a cited answer, and the source card points to NIST p. 9.
- **History:** every reply came back `saved: true` (chat history in Atlas).

**Bug found and fixed:** the first real question was refused with "no valid citations", even though Groq's answer was right. The model put its sources only in the JSON `"citations": [1, 3, 5]` list and left the `[n]` markers out of the sentence, and the code only looked for markers in the text. Now, when the text has no markers, that list is used instead, keeping only numbers that point to real passages, and the markers are added after the answer. An answer with no real sources at all is still refused. Two new tests cover this (61 Python tests now).

**Worth noting for Gate 3 (Day 19):** an answer can cite one passage while also using details from the others. Checking that each citation really supports its sentence is exactly what Gate 3 is for.

## Day 13: the Python service is ready for Hugging Face Spaces (2026-11-22)

**What was built**
- **`retrieval/Dockerfile`:** a recipe Hugging Face follows to build a small Linux box with Python 3.12, our packages and our code, started on port 7860. The embedding model is downloaded *while building*, so a Space that has just woken up doesn't make the first question wait for a 130 MB download. It runs as user 1000, which is what Spaces expects.
- **`retrieval/.dockerignore`:** keeps `.env` (secrets), `.venv` and the PDFs out of the image.
- **`retrieval/README.md`:** the front matter block at the top (`sdk: docker`, `app_port: 7860`) is how Spaces knows what to run. It also documents the endpoints.
- **A shared password between Express and Python (`RETRIEVAL_API_KEY`):** a free Space is public, so without this anyone could call `/answer` and use up the Groq allowance, or `/ingest` and fill the 512 MB database. When the key is set, Python refuses requests without the right `X-API-Key` header (401), and Express sends it with every call. `/health` stays open. Locally the key is empty, so nothing changes. 4 new tests (Python 63, server 21).
- **[DEPLOY.md](DEPLOY.md) step 5:** creating the Space, its three secrets, sending only the `retrieval/` folder to it with `git subtree push`, and pointing Render at it.

**Why `git subtree push`:** a Space is its own little git repository, and it only needs the Python folder. `subtree push` sends just `retrieval/` (with its history) to the Space, while GitHub keeps the whole project.

**What's left (you):** Render and Vercel (DEPLOY.md steps 2–4), then the Space (step 5). After that, the live link works from start to finish and Day 13 is done.

**Test build on the laptop (22 Nov):** `docker build` took about 1.5 minutes and made a 738 MB image (Python, PyMuPDF, onnxruntime and the model). Run like the Space (port 7860, `.env` settings and a test `RETRIEVAL_API_KEY`), it connected to Atlas, used `bge-small-en-v1.5` without downloading anything, refused `/search` with no key or the wrong key (401), and answered "What is the purpose of the GOVERN function?" with the right key. So the Dockerfile is known to work before the Space builds it.

## Day 14: catch-up (2026-11-30)

All suites green (Python 63, server 21, client 9), plus lint and build. The README structure now lists the Dockerfile and the new `eval/` folder. Still open for you: the live deploy (Render, Vercel, Hugging Face), and restoring `retrieval/.env.example` (`git restore retrieval/.env.example`).

## Day 15: the answer key, part 1 (57 answerable questions) (2026-11-30)

**Why:** to *measure* the assistant (Days 18–24), we need questions whose right answer we already know, like an exam with a marking scheme. Then a script can check "did search find the right page?" and "did the answer cite it?" for every question, automatically.

**What was built**
- **`retrieval/eval/questions_answerable.jsonl`:** 57 questions (25 on the NIST CSF, 32 on the NASA handbook), one per line. Each one records:
  - `doc` and `pages`: where the answer is (PDF page numbers, the same numbering the chunks use).
  - `facts`: short phrases copied word for word from those pages, which a correct answer should contain.
  - `type`: definition, list, purpose, comparison, fact or reasoning, so results can later be broken down by kind of question.
- The questions are **written in my own words**, not copied from the manual. Otherwise search would only be tested on exact phrase matching.
- **`app/questions.py`:** loads the files and checks their shape.
- **`tests/test_questions.py`:** checks the answer key itself. It opens each manual and confirms **every fact really appears on the pages listed**. When the manuals aren't downloaded (they're not in git), that part is skipped. To prove the check has teeth, I moved every answer one page later: 53 of 57 questions then failed (the other 4 have a phrase that also appears on the next page). 5 new tests, 68 in total.

**Try it:** `cd retrieval` then `.venv\Scripts\python -m pytest tests/test_questions.py -v`.

**Next (Day 16):** about 25 *unanswerable* questions that sound like they belong in these manuals but aren't covered (the real test of refusing), then a dev/test split, with the test set frozen before any tuning.

## Day 16: unanswerable questions, and a locked test set (2026-11-30)

**Why:** an assistant that answers everything would score perfectly on the 57 answerable questions. To measure *refusing well*, we also need questions it should **not** answer. And to keep the final numbers honest, some questions must stay untouched until the very end.

**What was built**
- **`retrieval/eval/questions_unanswerable.jsonl`:** 30 questions in three kinds:
  - **near miss (22):** sounds like it belongs in the manual, but isn't covered. For example, "Which CSF Tier does an organization need to reach for HIPAA compliance?" or "What was the total cost of the James Webb Space Telescope?" These are the hard ones, because search *will* find related-looking passages.
  - **false premise (3):** assumes something untrue. For example, "What is the seventh Function added in CSF 2.0?" (there are six) or "What happens in Phase G, after Closeout?"
  - **off topic (5):** nothing to do with either manual (football, cake, Pride and Prejudice). These should be refused cheaply at gate 1.
- **Proof they're unanswerable:** each question lists `absent` words an answer would need (HIPAA, Webb, Phase G…). A test confirms none of them appears anywhere in either manual, matching **whole words**. That last part fixed a real false alarm: "phase g" was matching "phase **g**ate".
- **`retrieval/eval/split.json`:** the questions split into **dev (44)** and **test (43)**. The split is balanced: both halves cover both manuals, every question type and all three unanswerable kinds, with about a third unanswerable. It's made by `make_split(seed=16)`, so it can always be rebuilt identically, and a test makes sure the file matches.
- **The test set is frozen.** A test stores a *fingerprint* (a short hash) of the 43 test questions. Changing, adding or removing any of them makes the test fail. I tried it: adding one word to a test question turned it red.

**Why dev and test are kept apart:** from now on we'll tune things like the 0.6 threshold and the search settings. If we tuned on the same questions we report, we'd be marking our own homework, and the numbers would look better than reality. So we tune on **dev** only and run **test** once, at the end (Day 24).

**Tests:** 7 new, 75 Python in total.

**Next (Day 17):** hybrid search, which adds classic keyword matching (BM25) next to the meaning-based vectors and combines both, as a setting the evaluation can compare.

## Day 17: hybrid search (keywords + meaning) (2026-12-04)

**Why:** vector search matches *meaning*, but it can blur exact terms ("SEMP", "PR.AA", "Phase D"). Keyword search does the opposite. Combining them usually beats either one, and now we can measure it instead of guessing.

**What was built**
- **`app/bm25.py`:** BM25, the classic keyword-ranking formula, in about 40 lines of NumPy (no new package to install). Rare words count more than common ones ("SEMP" beats "system"), repeated words have diminishing returns, and long chunks don't win just by being long. The tokenizer keeps IDs like `pr.aa` and `7123.1` as one word.
- **Three search modes** in `app/search.py`, chosen with `SEARCH_MODE` in `.env` or `"mode"` in a `/search` or `/answer` request:
  - `vector`: meaning only (the default, unchanged).
  - `bm25`: keywords only.
  - `hybrid`: both lists combined with **reciprocal rank fusion**: each chunk gets `1/(60 + rank)` from each list. Ranks rather than raw scores, because cosine (0–1) and BM25 (0–20+) aren't on the same scale.
- **Gate 1 still means the same thing:** every hit's `score` is the cosine similarity in all modes, and gate 1 now takes the *best* cosine among the passages (in hybrid, the first passage isn't always the closest in meaning).
- **13 new tests** (88 Python in total): BM25 behaviour, every mode finding the right pages, the document filter, the setting and its validation.

**First measurement, on the dev set only** (29 answerable and 15 unanswerable questions; both manuals embedded with the real model; the test set untouched):

| Mode | recall@1 | recall@5 | MRR | ms per query |
|---|---|---|---|---|
| vector | 59% | 83% | 0.70 | 12 |
| bm25 | 62% | 90% | 0.71 | 7 |
| **hybrid** | **66%** | **93%** | **0.75** | 7 |

*recall@5* = how often the right page is somewhere in the 5 passages the AI sees. *MRR* = on average, how high the right page ranks (1.0 = always first). Hybrid missed only 2 of 29 (nasa-14, nasa-24), against 5 for vector.

**Something to remember for Day 24:** only 5–6 of the 15 unanswerable dev questions score below the 0.6 line. Near misses like "HIPAA" or "James Webb" find related-looking passages, so gate 1 lets them through and gate 2 (the AI saying "not enough evidence") has to catch them. The evaluation runner (Day 18) will show how well that works.

**The default stays `vector` for now.** The roadmap tunes settings on Day 24, using the full evaluation rather than one quick check. To try hybrid today, add `SEARCH_MODE=hybrid` to `retrieval/.env`.

## Day 18: the evaluation runner, and the first real numbers (2026-12-04)

**What was built**
- **`app/evaluation.py`:** asks every question in a set through the *real* pipeline (search, gate 1, Groq, gate 2, citation check) and marks each reply against the answer key:
  - **recall@k:** for answerable questions, did a passage from the right page reach the AI?
  - **abstention accuracy:** answered the answerable ones *and* refused the unanswerable ones. It's split into "answered when answerable" (a refusal there is a **false refusal**) and "refused when unanswerable" (an answer there is a **false answer**, the dangerous kind).
  - **latency:** median and p95 (the slowest 5%).
  - **tokens and cost:** $0 on Groq's free tier, plus an estimate at example paid prices (`EVAL_PRICE_IN` / `EVAL_PRICE_OUT`), to show what it would cost at scale.
- **`cli_eval.py`:** runs it from the terminal and prints a summary.
  - Manuals are loaded **into memory, never into Atlas**.
  - Vectors are cached in `eval/.cache/`, so only the first run embeds (about a minute).
  - Full reports go to `eval/runs/`.
  - The **frozen test set refuses to run** without `--i-am-done-tuning`.
  - Groq's free-tier rate limits are waited out (it uses the wait time Groq asks for) instead of failing.
- **8 new tests** with a fake pipeline, so every score is checked exactly (95 Python in total).

**Try it**
```powershell
cd retrieval
.venv\Scripts\python cli_eval.py --mode hybrid
```

**First real numbers (dev set: 29 answerable + 15 unanswerable; k=5; threshold 0.6; Groq `openai/gpt-oss-20b`)**

| | vector | hybrid |
|---|---|---|
| recall@5 | 83% | **93%** |
| abstention accuracy | 98% | 98% |
| answered when answerable | 97% (1 false refusal) | 97% (1 false refusal) |
| refused when unanswerable | **100%** (0 false answers) | **100%** (0 false answers) |
| refused at gate 1 / gate 2 | 5 / 11 | 6 / 10 |
| latency median / p95 | 1.39 s / 2.44 s | 1.36 s / 1.95 s |
| tokens per question | about 1,550 | about 1,550 |
| cost | $0 (about $0.012 for the run at example paid prices) | same |

**What the numbers say**
- **Refusing works.** All 15 unanswerable dev questions were refused, including near misses like HIPAA and James Webb. Gate 1 caught 5–6, and **gate 2 (the AI saying "not enough evidence") caught the rest**, which confirms Day 17's guess.
- **Hybrid finds the right page more often** (93% against 83%) with the same accuracy, and it's slightly faster.
- **Some recall misses aren't mistakes.** Facts sometimes repeat: the four Tiers are on p. 12 *and* in the glossary on p. 31, and the verification methods appear again on p. 206. The AI answered correctly from the other page, but our answer key lists one page. Day 19's citation-support check judges by what the cited text actually says, so it'll measure this more fairly.
- **One over-cautious refusal per mode** (nist-24 / nasa-27): the right page was there, but the AI still said "not enough evidence". That's something to watch when tuning on Day 24.

## Day 19: gate 3, checking that citations back their sentences (2026-12-12)

**What was built**
- **`app/support.py`:** after the AI writes an answer, a *second, larger* model (`openai/gpt-oss-120b`, also free) reads each sentence next to the passages it cites and says whether they back it. It's a different model because a model tends to agree with its own mistakes.
  - Unsupported sentences are **removed**, and so are citations that don't help. With nothing left, the assistant abstains.
  - If the checking model is busy, the answer is still shown, marked "not checked".
- **The fifth metric, citation support rate:** of all the citations the AI wrote, how many back a sentence? It's counted *before* anything is removed.
- **In the chat:** "Citations checked by a second model", or how many sentences were removed. "Why this answer?" lists them with the reason.
- Settings: `SUPPORT_CHECK=off` turns gate 3 off; `GROQ_JUDGE_MODEL` picks another checker.

**A design mistake the first full run found:** the AI often writes several sentences and puts all its citations at the very end. I first judged such a group as *one* claim, so in question nist-13 a single unsupported sentence threw away four correct ones. Now each sentence is judged on its own, and the ones that stay each show their own citations.

**Dev set results (hybrid, k=5, threshold 0.6)**

| | gate 3 off (4 Dec) | gate 3 on |
|---|---|---|
| recall@5 | 93% | 93% |
| abstention accuracy | 98% | 98% |
| false answers / false refusals | 0 / 1 | 0 / 1 |
| **citation support rate** | not measured | **95%** (57 citations; 5 sentences removed) |
| latency median / p95 | 1.4 s / 1.9 s | 2.3 s / 6.2 s |
| tokens per question | about 1,550 | about 2,330 |

So gate 3 costs about a second and half as many tokens again, and it removed 5 sentences their pages didn't fully back. It's strict: it removes a true sentence if the *cited* page doesn't say it. The verdicts come from a model, so treat 95% as a good estimate, not proof.

## Day 20: evaluation runs saved to MongoDB (2026-12-12)

- **`/api/evaluations` in Express:** `POST` saves a run, `GET` lists them, `GET /:runId` returns every question. Only a caller with the shared secret (`RETRIEVAL_API_KEY`) can save; anyone can read. On a live site with no secret set, saving is refused.
- **`cli_eval.py --save`** saves a run when it finishes, and **`--upload FILE...`** saves reports you already have. The file name is the run's id, so sending one twice updates it.
- The two 4 Dec runs and the new one are in Atlas.

## Day 21: catch-up (2026-12-12)

- README now covers the search modes, gate 3 and the evaluation.
- **Groq's free tier also has a daily limit: 200,000 tokens per model**, which is about two full dev runs. Today's runs reached it. The chat now says how long to wait ("in about 12 minutes"), and the evaluation says it's waiting instead of looking stuck. **Plan Day 24 around this:** at most two full runs a day.

## Days 22–23: the evaluation screen (2026-12-12)

- **Compare settings:** tick up to three runs; the best value in each row is marked. Ties and one-question differences are explained, so nobody reads too much into them.
- **At a glance:** bar charts in plain HTML and CSS, so there's no chart library to learn. Quality and time are separate charts because they don't share a scale. Colours were checked for colour-blind readers in the light and dark themes.
- **Question by question:** opens on the questions worth a look, worst first. Each shows what happened and why, the reply, the answer key, the pages search found, and gate 3's verdict on each sentence.
- The logic (which run is best, what went wrong) is in `client/src/evaluation.js`, with its own tests.

**Try it:** start the server and the client, then open http://localhost:5173/#evaluation

## Day 25: polish (2026-12-12)

**For visitors**
- **Both manuals are already there** (NASA: 297 pages, 652 chunks; NIST: 32 pages, 52 chunks), with three example questions to click. One has no answer in the manuals on purpose, because refusing is half of what this project shows. `cd server && npm run preload` loads the manuals into a fresh database.
- **One status line** instead of two: "Ready", or what's being woken up. Free servers sleep, so the page wakes the Python service while you're still reading.
- **Waiting messages change over time**, so a slow free server doesn't look stuck. A failed question has an **Ask again** button.
- **Phones and dark mode:** tighter spacing, bigger citation buttons for fingers, readable link and error colours. Clicking a citation scrolls to its source.

**Limits that protect the free quotas** (the site has no login, so anyone can use it)
- Per visitor: 20 questions per 10 minutes and 5 uploads per hour. In total: 20 PDFs. All three can be changed in `server/.env`.
- Per PDF: 20 MB, 400 pages, no password, and real text. Scans used to be saved as "ready" with nothing to search; now they're refused with the reason.
- The upload form says that everyone can see what you upload.

**Problems found by trying it**
- **The first question after a restart could time out.** All the vectors are downloaded from Atlas first, and that took anywhere from 1 second to over 5 minutes, depending on how fast the free tier was at that moment. Now the index loads when the service starts, and the status line says so until it's ready. The download is also smaller (0.84 MB instead of 2.0 MB) because vectors are stored as compact binary. Atlas itself can still be slow, so **measure this on the live site (Day 27)**. If it's slow there too, the two manuals' index could be built into the Space.
- **One big upload froze the Python service** for everyone else for about a minute. Uploads now run in their own thread.
- **A saved chat could wipe out a question** asked while it was still loading.
- A server that had just woken up said "database not connected" because it answered before Atlas was ready. The page now waits for it.

**Try it:** start the three services, open http://localhost:5173 and click an example question.

## Day 24: tuning, then the one-time test (2026-12-12)

**Settings, locked before the test questions were asked:** hybrid search, 200-word chunks, 5 passages, gate 1 threshold 0.60, gate 3 on.

Search settings can be compared without any AI calls, so I added `cli_tune.py`. It only reads the development questions:

| Right page found (44 dev questions, 29 answerable) | 3 passages | 5 passages | 8 passages |
|---|---|---|---|
| vector | 79% | 83% | 90% |
| bm25 | 72% | 90% | 90% |
| **hybrid** | 83% | **93%** | 97% |

- **Hybrid** is best at every passage count, so it's now the app's default (it was vector).
- **5 passages, not 8:** 8 finds the page for one more question, but sends the AI about 60% more text. On a free tier that isn't worth it.
- **200-word chunks:** 120 words gave 90% and 300 words 93%, the second with 60% more text.
- **Threshold 0.60:** it stops 6 of the 15 unanswerable questions before any AI call and loses no answerable one. The lowest answerable score was 0.67, so there's room to spare.

With 29 answerable questions, one question is about 3 points, so small differences here mean little.

### The test set, run once

| | dev, same settings (44 questions) | **test (43 questions)** |
|---|---|---|
| right page found (recall@5) | 93% | **93%** (26 of 28) |
| right decision to answer or refuse | 98% | **91%** (39 of 43) |
| answered when the manuals cover it | 97% | **86%** (24 of 28) |
| refused when they don't | 100% | **100%** (15 of 15) |
| citations that back their sentence | 95% | **95%** (40 of 42) |
| typical / slow answer (median / p95) | 2.3 s / 6.2 s | 3.7 s / 9.6 s |
| tokens per question | about 2,330 | about 2,170 |

**What the numbers say**
- **No made-up answers.** All 15 questions the manuals don't cover were refused, as on dev.
- **It refuses too often.** The 98% on dev was a bit flattering, which is exactly why a test set exists. The four questions it should have answered:
  - **nasa-01, nasa-02** (how NASA defines "systems engineering" and "a system"): search missed the right page, so the AI said it didn't have enough evidence. Refusing was the right reaction to the wrong passages.
  - **nist-11** (the three components of CSF 2.0): the right page was found and the answer was right, but the checking model rejected it because the passage didn't name "CSF 2.0". Too picky.
  - **nasa-07** (the systems engineer's dilemma): the answer "performance must be reduced" was right but left out the condition, so the checking model rejected it.
- **Slower than dev** because Groq took longer to reply that evening (the answering model's typical time went from 1.1 s to 2.2 s). The search itself takes 7 ms.

**How far to trust this:** 43 questions is a small set, so one question is 2 to 4 points. The AI's wording also varies between runs: one dev question was refused once and answered four times with the same settings. "Answered" means it answered with checked citations; whether each answer is complete wasn't marked by hand.

**No more tuning against these questions.** The two fixes worth trying later are better search for definitions and a less picky checker. They would need *new* test questions to be measured fairly.

The report is in `retrieval/eval/runs/` (the only one committed) and in the Evaluation tab.

## Day 26: a README for recruiters (2026-12-12)

- **README rewritten:** what it does, a demo GIF and the test results come first; setup and details come later. It also says what the app gets wrong.
- **Two diagrams** (the services, and the path of one question through the three gates), written in Mermaid, which GitHub draws from text.
- **`docs/demo.gif`** was recorded from the real app: a cited answer, a refusal, and the test results.
- **Checked the whole Git history for secrets** before going public: the real keys and passwords in the `.env` files appear nowhere, and the commits only show GitHub's no-reply email.

**Two problems found while recording**
- If the database was unreachable when the page opened, the page kept saying so even after the server had reconnected. It now keeps checking.
- `npm run dev` sometimes restarted the server in the middle of a question, because Windows reported changes inside `node_modules`. It now watches only `src`.

## Day 27: rehearsal for going live (2026-12-13)

The app isn't online yet, so the live check was rehearsed on this PC: a clean copy from Git, installed from scratch and run with the production settings, with the website on a separate address from the API.

| Check | Result |
| --- | --- |
| Clean install, tests and website build | Pass |
| Time until "Ready" | 5 s (Atlas has been much slower on other days, so measure it again online) |
| Python service, or saving a run, without the shared key | Refused (401) |
| API calls from another website's address | Not allowed by the browser rules (CORS) |
| Question 21 from one visitor within 10 minutes | Refused (429), while a second visitor still gets through |
| A question with an answer, and one without | Cited answer in 2.6 s; refusal in 1.4 s |

**Found and fixed:** `npm audit` reported a critical security problem in the MongoDB driver. Mongoose is now 9.13.4, which brings the fixed driver, and all server tests still pass.

**Not covered:** the Docker build for Hugging Face, and how Render passes on a visitor's address (the limits depend on it). Check both on the live site.

## Day 29: online (2026-12-16 and 17)

The app is live at **https://citation-forge.vercel.app**. The user created the accounts and entered every key; the steps are in [DEPLOY.md](DEPLOY.md).

| Part | Host |
| --- | --- |
| Website | Vercel |
| Express API | Render (free) |
| Python service | A second free Render service, built from `retrieval/Dockerfile` |

**Two changes on the way**
- **Counting visitors behind Cloudflare.** On Render, the 21st question in 10 minutes still went through: requests pass through Cloudflare, so the address Express saw changed on every request. The limit now counts the `CF-Connecting-IP` header, which Cloudflare fills with the visitor's real address and won't let a visitor fake (a fake one gets 403 from Cloudflare). After the fix, question 21 got 429.
- **Hugging Face became paid.** Its Docker Spaces now need a PRO plan, so the Python service moved to a second free Render service. Measured on the laptop, it uses about 290 MB with the model and both manuals loaded, under Render's 512 MB. The Dockerfile now starts on Render's `PORT`.

**Checked on the live site (17 Dec)**

| Check | Result |
| --- | --- |
| Status line | Ready |
| "What are the four CSF Tiers?" (clicked on the website) | Answer citing NIST pp. 31 and 12–13, "Citations checked by a second model" |
| Product verification vs. validation | Cited answer from the NASA handbook |
| Cyber insurance (no answer in the manuals) | Refused |
| Evaluation tab | Shows the 12 Dec test results |
| Python service or saving a run without the key | Refused (401) |
| A sleeping Python service | About 30 s to answer `/health`, then about 50 s more until search is ready |

**Not checked:** two visitors on different networks (needs a second network), and an upload from the user's browser.
