// Tests for /api/evaluations with a fake database.
import { afterEach, test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "../src/app.js";
import { camelKeys, createEvaluationsRouter } from "../src/routes/evaluations.js";

// What cli_eval.py sends (snake_case), trimmed.
const REPORT = {
  run_id: "20261212-100000-dev-hybrid-k5",
  split: "dev",
  settings: { k: 5, mode: "hybrid", min_score: 0.6, check_support: true },
  embedding_model: "bge-small-en-v1.5",
  answer_model: "openai/gpt-oss-20b",
  judge_model: "openai/gpt-oss-120b",
  started_at: "2026-12-12T10:00:00+00:00",
  duration_s: 480.2,
  summary: { recall_at_k: 0.93, refusal_reasons: { low_retrieval_score: 5 } },
  results: [{ id: "nist-01", found_page: true, answer: "Six Functions [1]." }],
};

function fakeModel() {
  const runs = new Map();
  return {
    runs,
    findOneAndUpdate: async ({ runId }, fields) => runs.set(runId, { runId, ...fields }),
    findOne: async ({ runId }) => runs.get(runId) ?? null,
    // find().select().sort().limit(), like Mongoose's chain.
    find: () => ({
      select: () => ({
        sort: () => ({ limit: async () => [...runs.values()].map(({ results, ...rest }) => rest) }),
      }),
    }),
  };
}

async function withServer({ dbReady = true } = {}, fn) {
  const EvaluationRun = fakeModel();
  const evaluations = createEvaluationsRouter({ EvaluationRun, isDbReady: () => dbReady });
  const server = createApp({ evaluations }).listen(0);
  const base = `http://localhost:${server.address().port}/api/evaluations`;
  const post = (body, headers = {}) =>
    fetch(base, { method: "POST", headers: { "Content-Type": "application/json", ...headers }, body: JSON.stringify(body) });
  try {
    await fn({ base, post, runs: EvaluationRun.runs });
  } finally {
    server.close();
  }
}

// Each test starts without the secret, whatever the last one set.
delete process.env.RETRIEVAL_API_KEY;
afterEach(() => {
  delete process.env.RETRIEVAL_API_KEY;
  delete process.env.NODE_ENV;
});

test("saves a run, lists it without questions, and returns it whole by id", async () => {
  await withServer({}, async ({ base, post }) => {
    assert.equal((await post(REPORT)).status, 201);

    const list = await (await fetch(base)).json();
    assert.equal(list.length, 1);
    assert.equal(list[0].settings.minScore, 0.6); // snake_case became camelCase
    assert.equal(list[0].results, undefined);

    const full = await (await fetch(`${base}/${REPORT.run_id}`)).json();
    assert.equal(full.results[0].foundPage, true);
    assert.equal((await fetch(`${base}/nope`)).status, 404);
  });
});

test("uploading the same run twice keeps one record", async () => {
  await withServer({}, async ({ post, runs }) => {
    await post(REPORT);
    await post({ ...REPORT, duration_s: 1 });
    assert.equal(runs.size, 1);
  });
});

test("a report bigger than Express's usual 100 KB is accepted", async () => {
  await withServer({}, async ({ post }) => {
    const results = Array.from({ length: 50 }, (_, i) => ({ id: `q${i}`, answer: "x".repeat(5000) }));
    assert.equal((await post({ ...REPORT, results })).status, 201);
  });
});

test("only callers with the secret can add runs; reading stays open", async () => {
  process.env.RETRIEVAL_API_KEY = "s3cret";
  await withServer({}, async ({ base, post, runs }) => {
    assert.equal((await post(REPORT)).status, 401);
    assert.equal((await post(REPORT, { "X-API-Key": "wrong" })).status, 401);
    assert.equal(runs.size, 0);
    assert.equal((await post(REPORT, { "X-API-Key": "s3cret" })).status, 201);
    assert.equal((await fetch(base)).status, 200);
  });
});

test("a live site with no secret set refuses writes", async () => {
  process.env.NODE_ENV = "production";
  await withServer({}, async ({ post }) => assert.equal((await post(REPORT)).status, 401));
});

test("incomplete reports get a clear error", async () => {
  await withServer({}, async ({ post }) => {
    for (const change of [{ run_id: "" }, { split: "train" }, { started_at: "soon" }, { summary: null }, { results: [] }]) {
      assert.equal((await post({ ...REPORT, ...change })).status, 400);
    }
  });
});

test("without a database it says so", async () => {
  await withServer({ dbReady: false }, async ({ base }) => assert.equal((await fetch(base)).status, 503));
});

test("camelKeys renames keys but leaves values and refusal reasons alone", () => {
  assert.deepEqual(camelKeys({ latency_ms: { mean_llm: 1 }, refusal_reasons: { low_retrieval_score: 2 }, a: ["b_c"], n: null }), {
    latencyMs: { meanLlm: 1 },
    refusalReasons: { low_retrieval_score: 2 },
    a: ["b_c"],
    n: null,
  });
});
