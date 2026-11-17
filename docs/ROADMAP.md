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
- [ ] Day 2: download 3–4 public-domain manuals (under ~20 MB each) into `retrieval/data/manuals/` (create the folder). Suggestions, all US government and free to reuse:
  1. **Army survival manual (ATP 3-50.21, the successor to FM 21-76):** go to https://armypubs.army.mil, search "ATP 3-50.21", open the PDF and save it.
  2. **FEMA "Are You Ready? An In-depth Guide to Citizen Preparedness":** go to https://www.ready.gov, search "Are You Ready guide", download the PDF.
  3. **OSHA Small Business Handbook (OSHA 2209):** go to https://www.osha.gov/publications, search "Small Business Handbook", download the PDF.
  4. **FAA Weight and Balance Handbook (FAA-H-8083-1):** go to https://www.faa.gov/regulations_policies/handbooks_manuals/aviation, open it, download the PDF.

  Then, from `retrieval/`, run `.venv\Scripts\python cli.py data\manuals\<file>.pdf --show 5` on each. Check the "Stripped" list only contains headers/footers/page numbers and the chunks read cleanly. Tell the daily build (or note in DEVLOG) if something looks wrong. The PDFs stay on your computer: `data/manuals/` is git-ignored.
- [ ] Day 2 (optional now, needed for parity with deployment): install Python 3.12 from https://www.python.org/downloads/ (tick "Add python.exe to PATH"). Everything works on your current Python 3.15, so this is not blocking; the next build will switch `retrieval\.venv` to 3.12 once `py -0` lists it.

## Week 1: Live site, documents, search

- [~] **Day 1 (Tue 17 Nov):** *(you)* Create MongoDB Atlas, Render and Vercel accounts and follow [DEPLOY.md](DEPLOY.md). The deploy code is already done. *Done when:* the live link shows two green pills.
- [~] **Day 2 (Wed 18 Nov):** Install Python 3.12, pick 3–4 public-domain manuals, run `cli.py` on them, strip repeated page headers/footers. *Done when:* chunks look clean on real manuals.
- [ ] **Day 3 (Thu 19 Nov):** Express Document model and upload route that forwards PDFs to Python `/ingest`. *Done when:* uploading through Express saves chunks to Atlas.
- [ ] **Day 4 (Fri 20 Nov):** React upload page and documents list. *Done when:* you can upload a PDF in the browser.
- [ ] **Day 5 (Sat 21 Nov):** Python: embed every chunk with a free local model and store vectors in MongoDB. *Done when:* chunks in the database have vectors.
- [ ] **Day 6 (Sun 22 Nov):** Python `/search` endpoint returning the top 5 chunks with pages. *Done when:* a question returns the right pages.
- [ ] **Day 7 (Mon 23 Nov):** Catch-up and review the week's code.

## Week 2: Answers with citations, plus abstention

- [ ] **Day 8 (Tue 24 Nov):** Groq account (free); `/answer` endpoint using numbered passages and `[n]` citations. *Done when:* the command line gives cited answers.
- [ ] **Day 9 (Wed 25 Nov):** Abstention gates 1 and 2 (score threshold, "insufficient evidence"). *Done when:* off-topic questions get refused.
- [ ] **Day 10 (Thu 26 Nov):** Express `/api/ask` and chat history in MongoDB. *Done when:* you can ask through Express.
- [ ] **Day 11 (Fri 27 Nov):** React chat UI with citation cards (page and snippet). *Done when:* you can ask in the browser and see citations.
- [ ] **Day 12 (Sat 28 Nov):** Retrieved-context panel and abstention message in the UI. *Done when:* you can see why it answered.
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
