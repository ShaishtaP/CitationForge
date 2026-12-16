// Tests for the visitor limits and the "is Python awake?" check.
import { test } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import { createApp } from "../src/app.js";
import { rateLimit, visitorId } from "../src/middleware/rateLimit.js";
import { createAskRouter } from "../src/routes/ask.js";

// Calls the middleware directly, as Express would, and reports what it did.
function call(limit, ip) {
  const result = { passed: false, headers: {} };
  const res = {
    set: (name, value) => (result.headers[name] = value),
    status(code) {
      result.status = code;
      return this;
    },
    json: (body) => (result.body = body),
  };
  limit({ ip }, res, () => (result.passed = true));
  return result;
}

test("a visitor is stopped at the limit, others aren't, and it resets later", () => {
  let time = 0;
  const limit = rateLimit({ max: 2, windowMs: 600_000, message: "Too many.", now: () => time });
  assert.ok(call(limit, "a").passed);
  assert.ok(call(limit, "a").passed);

  time = 60_000;
  const stopped = call(limit, "a");
  assert.equal(stopped.passed, false);
  assert.equal(stopped.status, 429);
  assert.equal(stopped.headers["Retry-After"], "540");
  assert.equal(stopped.body.error, "Too many. Try again in about 9 minutes.");
  assert.ok(call(limit, "b").passed);

  time = 600_000;
  assert.ok(call(limit, "a").passed);
});

test("behind Cloudflare, the visitor is the address in CF-Connecting-IP", () => {
  // Render's proxy address changes per request; the header stays the same for one visitor.
  assert.equal(visitorId({ ip: "10.0.0.7", headers: { "cf-connecting-ip": "1.2.3.4" } }), "1.2.3.4");
  assert.equal(visitorId({ ip: "10.0.0.7", headers: {} }), "10.0.0.7");
});

test("asking is limited, reading a chat isn't", async () => {
  process.env.QUESTIONS_PER_10_MIN = "1";
  const ask = createAskRouter({ isDbReady: () => false });
  const server = createApp({ ask }).listen(0);
  const url = `http://localhost:${server.address().port}/api/ask`;
  const post = () => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  try {
    assert.equal((await post()).status, 400); // no question, but it got through
    assert.equal((await post()).status, 429);
    assert.equal((await fetch(url)).status, 503); // reading got through too (no database here)
  } finally {
    delete process.env.QUESTIONS_PER_10_MIN;
    server.close();
  }
});

test("broken JSON is the sender's mistake (400), not a server error", async () => {
  const server = createApp().listen(0);
  try {
    const res = await fetch(`http://localhost:${server.address().port}/api/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{oops",
    });
    assert.equal(res.status, 400);
  } finally {
    server.close();
  }
});

test("health/retrieval says whether Python answers", async () => {
  const python = http.createServer((req, res) => res.end('{"status":"ok"}'));
  await new Promise((resolve) => python.listen(0, resolve));
  const server = createApp().listen(0);
  const url = `http://localhost:${server.address().port}/api/health/retrieval`;
  try {
    process.env.RETRIEVAL_URL = `http://localhost:${python.address().port}`;
    assert.deepEqual(await (await fetch(url)).json(), { awake: true });
    process.env.RETRIEVAL_URL = "http://localhost:1"; // nothing listens on port 1
    assert.deepEqual(await (await fetch(url)).json(), { awake: false });
  } finally {
    delete process.env.RETRIEVAL_URL;
    python.closeAllConnections();
    python.close();
    server.close();
  }
});
