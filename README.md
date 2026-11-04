# CitationForge

A document assistant that answers with evidence and abstains when support is missing.

> Status: project skeleton (React + Express talking to each other). Retrieval, citations and evaluation come next.

## Project structure

```
CitationForge/
├── client/            React app (Vite)
│   ├── src/App.jsx    Main page
│   ├── src/api.js     All calls to the backend
│   └── vite.config.js Dev proxy: /api -> http://localhost:5000
└── server/            Express API
    ├── src/index.js   Server entry point
    └── src/routes/    One file per group of API routes
```

## Running locally

You need Node.js 20+.

**1. Start the server** (terminal 1):

```bash
cd server
npm install
cp .env.example .env
npm run dev
```

**2. Start the client** (terminal 2):

```bash
cd client
npm install
npm run dev
```

Open http://localhost:5173. You should see "Server online".

## Free hosting plan

Everything runs on free tiers, no credit card and no paid APIs.

| Part            | Host                        |
| --------------- | --------------------------- |
| React frontend  | Vercel                      |
| Express API     | Render                      |
| Python service  | Hugging Face Spaces         |
| Database        | MongoDB Atlas (M0)          |
| LLM             | Groq / Gemini free tier     |
