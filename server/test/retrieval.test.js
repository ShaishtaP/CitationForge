// Tests for the call to Python's /ingest, using a tiny fake Python server.
import { test } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import { ingestPdf } from "../src/services/retrieval.js";

// Starts a fake service that records what it received and replies with `reply`.
async function fakePython(status, reply) {
  const received = [];
  const server = http.createServer((req, res) => {
    let body = "";
    req.on("data", (chunk) => (body += chunk));
    req.on("end", () => {
      received.push({ url: req.url, type: req.headers["content-type"], apiKey: req.headers["x-api-key"], body });
      res.writeHead(status, { "content-type": "application/json" });
      res.end(JSON.stringify(reply));
    });
  });
  await new Promise((resolve) => server.listen(0, resolve));
  process.env.RETRIEVAL_URL = `http://localhost:${server.address().port}/`;
  return { server, received };
}

test("sends the PDF and doc_id as a multipart form to /ingest", async () => {
  const { server, received } = await fakePython(200, { page_count: 2, chunk_count: 4, saved: true });
  try {
    const result = await ingestPdf(Buffer.from("%PDF-1.4"), "a.pdf", "abc123");
    assert.equal(result.chunk_count, 4);
    assert.equal(received[0].url, "/ingest"); // trailing slash in RETRIEVAL_URL is handled
    assert.match(received[0].type, /multipart\/form-data/);
    assert.match(received[0].body, /filename="a.pdf"/);
    assert.match(received[0].body, /name="doc_id"\r\n\r\nabc123/);
  } finally {
    server.close();
  }
});

test("passes on Python's error message and status", async () => {
  const { server } = await fakePython(400, { detail: "PDF has no text" });
  try {
    await assert.rejects(ingestPdf(Buffer.from("%PDF"), "a.pdf", "x"), (err) => err.status === 400 && err.message === "PDF has no text");
  } finally {
    server.close();
  }
});

test("explains when Python is not running", async () => {
  process.env.RETRIEVAL_URL = "http://localhost:1"; // nothing listens on port 1
  await assert.rejects(ingestPdf(Buffer.from("%PDF"), "a.pdf", "x"), /unreachable/);
});

test("askQuestion posts JSON to /answer and keeps a 503 from Python", async () => {
  const { askQuestion } = await import("../src/services/retrieval.js");
  const ok = await fakePython(200, { answer: "x [1]" });
  try {
    assert.equal((await askQuestion("q?", ["d1"])).answer, "x [1]");
    assert.equal(ok.received[0].url, "/answer");
    assert.deepEqual(JSON.parse(ok.received[0].body), { question: "q?", doc_ids: ["d1"] });
  } finally {
    ok.server.close();
  }

  const noKey = await fakePython(503, { detail: "GROQ_API_KEY is not set" });
  try {
    await assert.rejects(askQuestion("q?"), (err) => err.status === 503 && /GROQ_API_KEY/.test(err.message));
  } finally {
    noKey.server.close();
  }
});

test("sends RETRIEVAL_API_KEY as X-API-Key, and no header when it's unset", async () => {
  const { askQuestion } = await import("../src/services/retrieval.js");
  const { server, received } = await fakePython(200, { answer: "x [1]", page_count: 1 });
  try {
    process.env.RETRIEVAL_API_KEY = "s3cret";
    await askQuestion("q?");
    await ingestPdf(Buffer.from("%PDF"), "a.pdf", "x");
    delete process.env.RETRIEVAL_API_KEY;
    await askQuestion("q?");
    assert.deepEqual(received.map((r) => r.apiKey), ["s3cret", "s3cret", undefined]);
  } finally {
    delete process.env.RETRIEVAL_API_KEY;
    server.close();
  }
});

test("a reply that isn't from our service means the free host is still waking it", async () => {
  const server = http.createServer((req, res) => res.writeHead(503).end("<html>Starting…</html>"));
  await new Promise((resolve) => server.listen(0, resolve));
  process.env.RETRIEVAL_URL = `http://localhost:${server.address().port}`;
  try {
    await assert.rejects(ingestPdf(Buffer.from("%PDF"), "a.pdf", "x"), (err) => err.status === 503 && /waking up/.test(err.message));
  } finally {
    server.close();
  }
});

test("a wrong X-API-Key is our mistake (502), not the visitor's", async () => {
  const { server } = await fakePython(401, { detail: "Missing or wrong X-API-Key header" });
  try {
    await assert.rejects(ingestPdf(Buffer.from("%PDF"), "a.pdf", "x"), (err) => err.status === 502);
  } finally {
    server.close();
  }
});
