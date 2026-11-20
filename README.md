# CitationForge

A document assistant that answers with evidence and abstains when support is missing.

> Status: upload PDFs in the browser (React → Express → Python), which splits them into page-aware chunks saved in MongoDB. Retrieval, citations and evaluation come next.

## Project structure

```
CitationForge/
├── client/               React app (Vite)
│   ├── src/App.jsx       Main page (server status, upload form, documents list)
│   ├── src/components/   UploadForm.jsx, DocumentList.jsx
│   ├── src/api.js        All calls to the backend
│   ├── src/utils.js      Small helpers (PDF check, file sizes)
│   ├── test/             node:test tests (npm test)
│   └── vite.config.js    Dev proxy: /api -> http://localhost:5000
├── server/               Express API
│   ├── src/index.js      Server entry point (starts the app)
│   ├── src/app.js        Builds the app: middleware, routes, error handling
│   ├── src/db.js         MongoDB connection (Mongoose)
│   ├── src/models/       Database models (Document)
│   ├── src/routes/       One file per group of API routes (health, documents)
│   ├── src/services/     Calls to the Python service
│   └── test/             node:test tests (npm test)
├── retrieval/            Python service (FastAPI)
│   ├── app/parsing.py    PDF -> text that remembers page numbers
│   ├── app/cleanup.py    Strips repeated page headers/footers
│   ├── app/chunking.py   Chunking strategies (fixed, paragraph)
│   ├── app/storage.py    Saves chunks to MongoDB
│   ├── app/main.py       API: /health, /ingest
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

Open http://localhost:5173. You should see "Server online", an upload form and the documents list (uploading needs MongoDB and the Python service).

**3. Python retrieval service** (terminal 3, needed for uploads):

```bash
cd retrieval
python -m venv .venv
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

## Free hosting plan

Everything runs on free tiers, with no credit card and no paid APIs. See [docs/DEPLOY.md](docs/DEPLOY.md).

| Part            | Host                        |
| --------------- | --------------------------- |
| React frontend  | Vercel                      |
| Express API     | Render                      |
| Python service  | Hugging Face Spaces         |
| Database        | MongoDB Atlas (M0)          |
| LLM             | Groq / Gemini free tier     |
