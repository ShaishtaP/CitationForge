# CitationForge roadmap

A scheduled task builds one day of this plan every evening at 9 PM, starting **Tuesday 17 November 2026**, and pushes it to GitHub. What it built and how to try it goes in [DEVLOG.md](DEVLOG.md).

**Status marks:**
- `[ ]` not started
- `[~]` code done, but waiting on you (see the list below)
- `[x]` done: its "done when" is true

**Rule:** everything stays free. If any signup asks for a credit card, stop and pick another service.

## Waiting on you

Things only you can do: creating accounts, passwords, API keys, downloads. The daily build adds to this list; you tick items off.

- [x] Day 1: Atlas (21 Nov), then Render and Vercel (16 Dec), following [DEPLOY.md](DEPLOY.md).
- [x] **Day 13: Python service on Render** (live 17 Dec) (16 Dec: Hugging Face Docker Spaces now need a paid plan, so it moved to a second free Render service). Follow [DEPLOY.md](DEPLOY.md) step 5: make a shared password, create the Docker service with three secrets, then add `RETRIEVAL_URL` and `RETRIEVAL_API_KEY` to the Express service.
- [x] Day 3: Atlas connected and the NIST manual uploaded through Express (21 Nov): `ready`, 32 pages, 52 chunks with vectors.
- [x] **Deploy:** done 17 Dec. Live at https://citation-forge.vercel.app.
- [ ] **Make the repo public:** say yes when ready.
- [ ] Day 4: after Day 3 works, try it in the browser. Start the three services (terminal 1: `cd retrieval` then `.venv\Scripts\python -m uvicorn app.main:app --port 8000`; terminal 2: `cd server` then `npm run dev`; terminal 3: `cd client` then `npm run dev`). Open http://localhost:5173, click **Choose File**, pick `retrieval/data/manuals/nist_cybersecurity_framework_2.0.pdf`, click **Upload**. After a second or two it should say "ready: 32 pages, 52 chunks" and the document appears in the list with a green **ready** badge. Uploading the same file again should say "was already uploaded". Before Atlas is set up, the list shows "Database not connected", which is expected.
- [x] Day 2: download public-domain manuals into `retrieval/data/manuals/`. Done 17 Nov: NASA Systems Engineering Handbook and NIST Cybersecurity Framework 2.0 (sources in [retrieval/data/SOURCES.md](../retrieval/data/SOURCES.md)).
- [x] **Day 8: free Groq API key.** Done 21 Nov: `/health` shows `groq (openai/gpt-oss-20b)` and real cited answers work.
- [x] **Day 5: install Python 3.12.** Done 20 Nov: Python 3.12.10 installed, `retrieval\.venv` rebuilt with it, and the real embedding model (`bge-small-en-v1.5`) is now used automatically.

## Week 1: Live site, documents, search

- [x] **Day 1 (Tue 17 Nov):** *(you)* Create MongoDB Atlas, Render and Vercel accounts and follow [DEPLOY.md](DEPLOY.md). The deploy code is already done. *Done when:* the live link shows two green pills. *(Done 17 Dec: the live site says "Ready".)*
- [x] **Day 2 (Wed 18 Nov):** Install Python 3.12, pick 3–4 public-domain manuals, run `cli.py` on them, strip repeated page headers/footers. *Done when:* chunks look clean on real manuals.
- [x] **Day 3 (Thu 19 Nov):** Express Document model and upload route that forwards PDFs to Python `/ingest`. *Done when:* uploading through Express saves chunks to Atlas. *(Done 21 Nov: NIST saved to Atlas, 52 chunks.)*
- [~] **Day 4 (Fri 20 Nov):** React upload page and documents list. *Done when:* you can upload a PDF in the browser. *(Atlas works now, so this only needs you to try an upload in the browser: see the Day 4 item above. The NASA manual is a good one; it takes about a minute.)*
- [x] **Day 5 (Sat 21 Nov):** Python: embed every chunk with a free local model and store vectors in MongoDB. *Done when:* chunks in the database have vectors. *(Done 21 Nov: `bge-small-en-v1.5` vectors saved in Atlas.)*
- [x] **Day 6 (Sun 22 Nov):** Python `/search` endpoint returning the top 5 chunks with pages. *Done when:* a question returns the right pages. *(Done 20 Nov: with the real model, 6/6 on-topic questions find the right manual and pages, and 4/4 off-topic ones score below the 0.6 line.)*
- [x] **Day 7 (Mon 23 Nov):** Catch-up and review the week's code. *(Done 20 Nov: all suites green, README in sync.)*

## Week 2: Answers with citations, plus abstention

- [x] **Day 8 (Tue 24 Nov):** Groq account (free); `/answer` endpoint using numbered passages and `[n]` citations. *Done when:* the command line gives cited answers. *(Done 21 Nov. Fix found live: gpt-oss-20b sometimes lists sources only in `citations` and not as `[n]` in the text, so that list is now used as a fallback.)*
- [x] **Day 9 (Wed 25 Nov):** Abstention gates 1 and 2 (score threshold, "insufficient evidence"). *Done when:* off-topic questions get refused. *(Done 21 Nov: the football question is refused at gate 1 (0.45 < 0.6) with no AI call.)*
- [x] **Day 10 (Thu 26 Nov):** Express `/api/ask` and chat history in MongoDB. *Done when:* you can ask through Express. *(Done 21 Nov: answers and refusals come back with `saved: true`.)*
- [x] **Day 11 (Fri 27 Nov):** React chat UI with citation cards (page and snippet). *Done when:* you can ask in the browser and see citations. *(Done 21 Nov: real Groq answer with a NIST p. 9 citation card in the browser.)*
- [x] **Day 12 (Sat 28 Nov):** Retrieved-context panel and abstention message in the UI. *Done when:* you can see why it answered. *(Done 20 Nov: "Why this answer?" panel and "Not answered" notice, checked in the browser.)*
- [x] **Day 13 (Sun 29 Nov):** Deploy Python to Hugging Face Spaces (Docker, Python 3.12). *Done when:* the full app works on the live link. *(Built 22 Nov: `retrieval/Dockerfile`, the Space README, and an `X-API-Key` check so the public Space only answers our Express server. Needs you: Render + Vercel, then the Space, per [DEPLOY.md](DEPLOY.md) steps 2–5. Done 17 Dec, on a second free Render service instead: Hugging Face Docker Spaces now need a paid plan.)*
- [x] **Day 14 (Mon 30 Nov):** Catch-up. *(Done 30 Nov: all suites, lint and build green; README structure updated.)*

## Week 3: Evaluation data and runner

- [x] **Day 15 (Tue 1 Dec):** Write about 50 answerable questions, each with its correct page(s). *Done when:* questions file, part 1, exists. *(Done 30 Nov: 57 questions in `retrieval/eval/questions_answerable.jsonl` (25 NIST, 32 NASA); a test checks every fact is really on its pages.)*
- [x] **Day 16 (Wed 2 Dec):** Write about 25 tricky unanswerable questions; split into dev and test sets, then freeze the test set. *Done when:* the question set is final. *(Done 30 Nov: 30 unanswerable questions; dev 44 / test 43; the test set is locked by a fingerprint test.)*
- [x] **Day 17 (Thu 3 Dec):** Hybrid retrieval (BM25 + vectors) as a setting. *Done when:* both retrieval modes work. *(Done 4 Dec: `mode` = vector / bm25 / hybrid (RRF). On the dev set, recall@5 was vector 83%, BM25 90%, hybrid 93%. The default stays vector until Day 24.)*
- [x] **Day 18 (Fri 4 Dec):** Evaluation runner: recall@k, abstention accuracy, latency, tokens. *Done when:* first real numbers. *(Done 4 Dec: `cli_eval.py`. Dev set with vector: recall@5 83%, abstention accuracy 98%; hybrid: recall@5 93%, 98%.)*
- [x] **Day 19 (Sat 5 Dec):** Citation support check (gate 3) and citation support rate. *Done when:* all 5 metrics work. *(Done 12 Dec: a second model checks every sentence. Dev set, hybrid: 95% of citations back their sentence, with accuracy unchanged at 98%.)*
- [x] **Day 20 (Sun 6 Dec):** Save evaluation runs to MongoDB through Express. *Done when:* runs are stored. *(Done 12 Dec: `cli_eval.py --save` / `--upload`; three runs are in Atlas.)*
- [x] **Day 21 (Mon 7 Dec):** Catch-up. *(Done 12 Dec: README updated; clearer messages at Groq's daily limit of 200,000 tokens per model, about two full evaluation runs.)*

## Week 4: Evaluation screen and polish

- [x] **Day 22 (Tue 8 Dec):** React evaluation screen comparing settings side by side. *Done when:* a comparison table shows in the browser. *(Done 12 Dec: the Evaluation tab.)*
- [x] **Day 23 (Wed 9 Dec):** Charts and per-question drill-down. *Done when:* you can see which questions failed and why. *(Done 12 Dec, checked in the browser on desktop and phone sizes.)*
- [x] **Day 24 (Thu 10 Dec):** Tune on the dev set, then run the test set once. At most two full runs a day fit Groq's free limit. *Done when:* final numbers recorded. *(Done 12 Dec: hybrid, 5 passages, threshold 0.60. Test set: 100% of unanswerable questions refused, 86% of answerable ones answered, recall@5 93%, citation support 95%.)*
- [x] **Day 25 (Fri 11 Dec):** Polish: loading states, errors, mobile layout, upload limits, preloaded manuals. *Done when:* the demo feels finished. *(Done 12 Dec: both manuals and example questions are ready to use, limits per visitor and per PDF, clearer waiting and error messages.)*
- [~] **Day 26 (Sat 12 Dec):** README with architecture diagram, metrics table and GIF; make the repo public. *Done when:* the repo is recruiter-ready. *(README, diagrams and GIF done 12 Dec; Git history checked for secrets. Making it public waits for the user's OK. Live link added 17 Dec.)*
- [x] **Day 27 (Sun 13 Dec):** Resume bullets and a final live check (including how long the status line takes to say "Ready", and that two visitors don't share one question limit). *Done when:* done! *(Bullets written and a full production rehearsal passed on this PC, 13 Dec. Live check done 17 Dec: Ready, cited answer, refusal, Evaluation tab. Not checked: two visitors from different networks.)*
- [x] **Day 28 (Mon 14 Dec):** Catch-up. *(Done 16 Dec: project notes rewritten; the deploy guide now sets `NODE_ENV=production` on Render and ends with a check of the live site.)*
