// Tests for /api/ask with a fake Python /answer and a fake database.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "../src/app.js";
import { createAskRouter } from "../src/routes/ask.js";
import { RetrievalError } from "../src/services/retrieval.js";

// What Python's /answer returns (snake_case), trimmed to what Express reads.
const PYTHON_REPLY = {
  question: "How long should I boil water?",
  answer: "Boil water for at least one minute [1].",
  abstained: false,
  abstain_reason: null,
  citations: [{ n: 1, doc_id: "abc", page_start: 3, page_end: 3, score: 0.81, snippet: "Boil water…" }],
  passages: [
    { n: 1, doc_id: "abc", page_start: 3, page_end: 3, score: 0.81, text: "Boil water for one minute." },
    { n: 2, doc_id: "zzz", page_start: 9, page_end: 10, score: 0.52, text: "Other text." },
  ],
  support: {
    status: "checked",
    model: "openai/gpt-oss-120b",
    claims: [{ text: "Boil water for at least one minute [1].", citations: [1], supporting: [1], supported: true }],
  },
  top_score: 0.81,
  min_score: 0.6,
  model: "openai/gpt-oss-20b",
  usage: { prompt_tokens: 900, completion_tokens: 40 },
  latency_ms: { retrieval: 3.1, llm: 420.5, total: 424 },
};

function fakeModels() {
  const messages = [];
  return {
    messages,
    ChatMessage: {
      create: async (doc) => {
        const saved = { _id: `m${messages.length + 1}`, createdAt: new Date(), ...doc };
        messages.push(saved);
        return saved;
      },
      find: ({ conversationId }) => ({
        sort: async () => messages.filter((m) => m.conversationId === conversationId),
      }),
    },
    Document: {
      find: async ({ docId }) =>
        [{ docId: "abc", title: "Survival Manual" }].filter((d) => docId.$in.includes(d.docId)),
    },
  };
}

async function withServer({ ask, dbReady = true }, fn) {
  const models = fakeModels();
  const calls = [];
  const askFn =
    ask ??
    (async (question, docIds) => {
      calls.push({ question, docIds });
      return PYTHON_REPLY;
    });
  const router = createAskRouter({ ...models, ask: askFn, isDbReady: () => dbReady });
  const server = createApp({ ask: router }).listen(0);
  const base = `http://localhost:${server.address().port}/api/ask`;
  const post = (body) =>
    fetch(base, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  try {
    await fn({ base, post, calls, models });
  } finally {
    server.close();
  }
}

test("asks Python and returns a camelCase answer with titles, saved to history", async () => {
  await withServer({}, async ({ post, calls, models }) => {
    const res = await post({ question: "  How long should I boil water?  ", docIds: ["abc"] });
    assert.equal(res.status, 200);
    const body = await res.json();

    assert.deepEqual(calls, [{ question: "How long should I boil water?", docIds: ["abc"] }]);
    assert.equal(body.answer, "Boil water for at least one minute [1].");
    assert.equal(body.saved, true);
    assert.equal(body.citations[0].title, "Survival Manual"); // id -> title
    assert.equal(body.citations[0].pageStart, 3);
    assert.equal(body.passages[1].title, "zzz"); // unknown document: falls back to the id
    assert.equal(body.support.status, "checked"); // gate 3's verdict reaches the browser
    assert.equal(body.support.claims[0].supported, true);
    assert.equal(body.usage.promptTokens, 900);
    assert.equal(body.latencyMs.total, 424);
    assert.ok(body.conversationId); // a new chat got an id
    assert.equal(models.messages.length, 1);
  });
});

test("the same conversationId groups messages, and GET returns them", async () => {
  await withServer({}, async ({ base, post }) => {
    const first = await (await post({ question: "q1" })).json();
    await post({ question: "q2", conversationId: first.conversationId });
    await post({ question: "other chat" });

    const res = await fetch(`${base}?conversationId=${first.conversationId}`);
    assert.equal(res.status, 200);
    assert.equal((await res.json()).length, 2);
  });
});

test("without a database it still answers, but doesn't save", async () => {
  await withServer({ dbReady: false }, async ({ base, post, models }) => {
    const body = await (await post({ question: "q" })).json();
    assert.equal(body.saved, false);
    assert.equal(body.citations[0].title, "abc"); // no titles without the Documents list
    assert.equal(models.messages.length, 0);

    const history = await fetch(`${base}?conversationId=${body.conversationId}`);
    assert.equal(history.status, 503);
  });
});

test("empty or too-long questions are rejected before calling Python", async () => {
  await withServer({}, async ({ post, calls }) => {
    assert.equal((await post({ question: "   " })).status, 400);
    assert.equal((await post({})).status, 400);
    assert.equal((await post({ question: "x".repeat(1001) })).status, 400);
    assert.equal(calls.length, 0);
  });
});

test("Python's errors pass through with a readable message", async () => {
  const ask = async () => {
    throw new RetrievalError("GROQ_API_KEY is not set in retrieval/.env", 503);
  };
  await withServer({ ask }, async ({ post }) => {
    const res = await post({ question: "q" });
    assert.equal(res.status, 503);
    assert.match((await res.json()).error, /GROQ_API_KEY/);
  });
});

test("GET needs a conversationId", async () => {
  await withServer({}, async ({ base }) => {
    assert.equal((await fetch(base)).status, 400);
  });
});
