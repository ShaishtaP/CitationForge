# CitationForge roadmap

A scheduled task builds one day of this plan every evening at 9 PM, starting **Tuesday 17 November 2026**, and pushes it to GitHub. What it built and how to try it goes in [DEVLOG.md](DEVLOG.md).

**Status marks:**
- `[ ]` not started
- `[~]` code done, but waiting on you (see the list below)
- `[x]` done: its "done when" is true

**Rule:** everything stays free. If any signup asks for a credit card, stop and pick another service.

## Waiting on you

Things only you can do: creating accounts, passwords, API keys, downloads. The daily build adds to this list; you tick items off.

- [ ] Day 1: create MongoDB Atlas, Render and Vercel accounts and deploy by following [DEPLOY.md](DEPLOY.md). Paste the Atlas connection string into `server/.env` and `retrieval/.env`.
- [ ] Day 3: after Day 1, also create `retrieval/.env` (copy `retrieval/.env.example`) and paste the **same** `MONGODB_URI` there, so Python can save chunks. Then start both servers and upload a manual: `curl -F "file=@retrieval/data/manuals/nist_cybersecurity_framework_2.0.pdf" http://localhost:5000/api/documents`. It should answer `"status":"ready"` with 52 chunks. In Atlas → Browse Collections you'll see `documents` and `chunks`.
- [ ] Day 4: after Day 3 works, try it in the browser. Start the three services (terminal 1: `cd retrieval` then `.venv\Scripts\python -m uvicorn app.main:app --port 8000`; terminal 2: `cd server` then `npm run dev`; terminal 3: `cd client` then `npm run dev`). Open http://localhost:5173, click **Choose File**, pick `retrieval/data/manuals/nist_cybersecurity_framework_2.0.pdf`, click **Upload**. After a second or two it should say "ready: 32 pages, 52 chunks" and the document appears in the list with a green **ready** badge. Uploading the same file again should say "was already uploaded". Before Atlas is set up, the list shows "Database not connected", which is expected.
- [x] Day 2: download public-domain manuals into `retrieval/data/manuals/`. Done 17 Nov: NASA Systems Engineering Handbook and NIST Cybersecurity Framework 2.0 (sources in [retrieval/data/SOURCES.md](../retrieval/data/SOURCES.md)).
- [ ] **Day 8: free Groq API key** (no card needed). Go to https://console.groq.com → sign up → **API Keys** → **Create API Key** → copy it. Open `retrieval/.env` (create it by copying `retrieval/.env.example` if it doesn't exist) and paste it after `GROQ_API_KEY=`. Never paste it in chat. Then restart the Python service and open http://localhost:8000/health: `llm` should say `groq (openai/gpt-oss-20b)`.
- [ ] **Day 5 (now needed): install Python 3.12.** The real embedding model can't install on Python 3.15 yet (its engine, onnxruntime, has no 3.15 version). Until then search uses a simple word-matching stand-in. Steps: python.org → Downloads → Windows → "Python 3.12.x" Windows installer (64-bit, about 25 MB) → run it → tick **"Add python.exe to PATH"** → Install. Then rebuild `retrieval\.venv` with 3.12 and run `POST /reembed` to upgrade any stored chunks.
- [ ] Day 2 (superseded by the Day 5 item above): install Python 3.12 from https://www.python.org/downloads/ (tick "Add python.exe to PATH"). Everything works on your current Python 3.15, so this is not blocking; the next build will switch `retrieval\.venv` to 3.12 once `py -0` lists it.

## Week 1: Live site, documents, search

- [~] **Day 1 (Tue 17 Nov):** *(you)* Create MongoDB Atlas, Render and Vercel accounts and follow [DEPLOY.md](DEPLOY.md). The deploy code is already done. *Done when:* the live link shows two green pills.
- [x] **Day 2 (Wed 18 Nov):** Install Python 3.12, pick 3–4 public-domain manuals, run `cli.py` on them, strip repeated page headers/footers. *Done when:* chunks look clean on real manuals.
- [~] **Day 3 (Thu 19 Nov):** Express Document model and upload route that forwards PDFs to Python `/ingest`. *Done when:* uploading through Express saves chunks to Atlas. *(Code and tests done 18 Nov; the Atlas check waits on Day 1.)*
- [~] **Day 4 (Fri 20 Nov):** React upload page and documents list. *Done when:* you can upload a PDF in the browser. *(Code and tests done 20 Nov; a real upload needs Atlas from Day 1.)*
- [~] **Day 5 (Sat 21 Nov):** Python: embed every chunk with a free local model and store vectors in MongoDB. *Done when:* chunks in the database have vectors. *(Code and tests done 20 Nov; the real model needs Python 3.12, saving needs Atlas.)*
- [~] **Day 6 (Sun 22 Nov):** Python `/search` endpoint returning the top 5 chunks with pages. *Done when:* a question returns the right pages. *(Works on both manuals with the word-matching stand-in; confirm with the real model after Python 3.12.)*
- [x] **Day 7 (Mon 23 Nov):** Catch-up and review the week's code. *(Done 20 Nov: all suites green, README in sync.)*

## Week 2: Answers with citations, plus abstention

- [~] **Day 8 (Tue 24 Nov):** Groq account (free); `/answer` endpoint using numbered passages and `[n]` citations. *Done when:* the command line gives cited answers. *(Code and tests done 20 Nov; needs your free Groq key.)*
- [~] **Day 9 (Wed 25 Nov):** Abstention gates 1 and 2 (score threshold, "insufficient evidence"). *Done when:* off-topic questions get refused. *(Gate 1 already refuses off-topic questions on the NIST manual; gate 2 needs the Groq key.)*
- [~] **Day 10 (Thu 26 Nov):** Express `/api/ask` and chat history in MongoDB. *Done when:* you can ask through Express. *(Asking through Express works now (refusals checked live); cited answers need the Groq key, history needs Atlas.)*
- [~] **Day 11 (Fri 27 Nov):** React chat UI with citation cards (page and snippet). *Done when:* you can ask in the browser and see citations. *(Built 20 Nov and checked in the browser with a stand-in AI; real answers need the Groq key.)*
- [x] **Day 12 (Sat 28 Nov):** Retrieved-context panel and abstention message in the UI. *Done when:* you can see why it answered. *(Done 20 Nov: "Why this answer?" panel and "Not answered" notice, checked in the browser.)*
- [ ] **Day 13 (Sun 29 Nov):** Deploy Python to Hugging Face Spaces (Docker, Python 3.12). *Done when:* the full app works on the live link.
- [ ] **Day 14 (Mon 30 Nov):** Catch-up.

## Week 3: Evaluation data and runner

- [ ] **Day 15 (Tue 1 Dec):** Write about 50 answerable questions, each with its correct page(s). *Done when:* questions file, part 1, exists.
- [ ] **Day 16 (Wed 2 Dec):** Write about 25 tricky unanswerable questions; split into dev and test sets, then freeze the test set. *Done when:* the question set is final.
- [ ] **Day 17 (Thu 3 Dec):** Hybrid retrieval (BM25 + vectors) as a setting. *Done when:* both retrieval modes work.
- [ ] **Day 18 (Fri 4 Dec):** Evaluation runner: recall@k, abstention accuracy, latency, tokens. *Done when:* first real numbers.
- [ ] **Day 19 (Sat 5 Dec):** Citation support check (gate 3) and citation support rate. *Done when:* all 5 metrics work.
- [ ] **Day 20 (Sun 6 Dec):** Save evaluation runs to MongoDB through Express. *Done when:* runs are stored.
- [ ] **Day 21 (Mon 7 Dec):** Catch-up.

## Week 4: Evaluation screen and polish

- [ ] **Day 22 (Tue 8 Dec):** React evaluation screen comparing settings side by side. *Done when:* a comparison table shows in the browser.
- [ ] **Day 23 (Wed 9 Dec):** Charts and per-question drill-down. *Done when:* you can see which questions failed and why.
- [ ] **Day 24 (Thu 10 Dec):** Tune on the dev set, then run the test set once. *Done when:* final numbers recorded.
- [ ] **Day 25 (Fri 11 Dec):** Polish: loading states, errors, mobile layout, upload limits, preloaded manuals. *Done when:* the demo feels finished.
- [ ] **Day 26 (Sat 12 Dec):** README with architecture diagram, metrics table and GIF; make the repo public. *Done when:* the repo is recruiter-ready.
- [ ] **Day 27 (Sun 13 Dec):** Resume bullets and a final live check. *Done when:* done!
- [ ] **Day 28 (Mon 14 Dec):** Catch-up.
