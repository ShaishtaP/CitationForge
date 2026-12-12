// Tests for /api/documents. A fake database and a fake Python service stand in for the
// real ones, so these run anywhere: no Atlas account or running Python needed.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "../src/app.js";
import { createDocumentsRouter } from "../src/routes/documents.js";
import { RetrievalError } from "../src/services/retrieval.js";

const PDF = Buffer.from("%PDF-1.4 tiny fake pdf");

// Pretends to be the Mongoose Document model, keeping rows in a Map.
function fakeDocumentModel() {
  const rows = new Map();
  return {
    rows,
    find: () => ({ sort: async () => [...rows.values()].reverse() }),
    countDocuments: async () => [...rows.values()].filter((r) => r.status !== "failed").length,
    deleteOne: async ({ docId }) => rows.delete(docId),
    findOne: async ({ docId }) => rows.get(docId) ?? null,
    findOneAndUpdate: async ({ docId }, update) => {
      const row = { ...(rows.get(docId) ?? { docId }), ...update };
      rows.set(docId, row);
      return row;
    },
  };
}

// Starts the app on a free port, runs the test body, then stops it.
async function withServer(options, fn) {
  const Document = options.Document ?? fakeDocumentModel();
  const calls = [];
  const ingest =
    options.ingest ??
    (async (buffer, filename, docId) => {
      calls.push({ filename, docId });
      return { page_count: 3, chunk_count: 7, saved: true };
    });
  const documents = createDocumentsRouter({ Document, ingest, isDbReady: () => options.dbReady ?? true });
  const server = createApp({ documents }).listen(0);
  const base = `http://localhost:${server.address().port}/api/documents`;
  try {
    await fn({ base, Document, calls });
  } finally {
    server.close();
  }
}

function uploadForm(buffer = PDF, filename = "manual.pdf", title) {
  const form = new FormData();
  form.append("file", new Blob([buffer]), filename);
  if (title) form.append("title", title);
  return form;
}

test("without a database it answers 503 instead of hanging", async () => {
  await withServer({ dbReady: false }, async ({ base }) => {
    const res = await fetch(base);
    assert.equal(res.status, 503);
    assert.match((await res.json()).error, /MONGODB_URI/);
  });
});

test("upload saves a ready document with page and chunk counts", async () => {
  await withServer({}, async ({ base, Document, calls }) => {
    const res = await fetch(base, { method: "POST", body: uploadForm(PDF, "NASA Handbook.pdf") });
    assert.equal(res.status, 201);
    const doc = await res.json();
    assert.equal(doc.status, "ready");
    assert.equal(doc.title, "NASA Handbook"); // from the filename, without ".pdf"
    assert.equal(doc.pageCount, 3);
    assert.equal(doc.chunkCount, 7);
    assert.equal(doc.docId.length, 16);
    // Python got the same docId, so its chunks link to this record.
    assert.deepEqual(calls, [{ filename: "NASA Handbook.pdf", docId: doc.docId }]);
    assert.equal(Document.rows.size, 1);
  });
});

test("a custom title is used when given", async () => {
  await withServer({}, async ({ base }) => {
    const res = await fetch(base, { method: "POST", body: uploadForm(PDF, "x.pdf", "  My Manual ") });
    assert.equal((await res.json()).title, "My Manual");
  });
});

test("the same PDF twice returns the existing document without re-ingesting", async () => {
  await withServer({}, async ({ base, Document, calls }) => {
    await fetch(base, { method: "POST", body: uploadForm() });
    const res = await fetch(base, { method: "POST", body: uploadForm() });
    assert.equal(res.status, 200);
    assert.equal((await res.json()).duplicate, true);
    assert.equal(calls.length, 1);
    assert.equal(Document.rows.size, 1);
  });
});

test("missing file and non-PDF files are rejected", async () => {
  await withServer({}, async ({ base }) => {
    const empty = await fetch(base, { method: "POST", body: new FormData() });
    assert.equal(empty.status, 400);

    const fake = await fetch(base, { method: "POST", body: uploadForm(Buffer.from("hello"), "notes.pdf") });
    assert.equal(fake.status, 400);
    assert.match((await fake.json()).error, /not a PDF/);
  });
});

test("files over 20 MB get 413", async () => {
  await withServer({}, async ({ base }) => {
    const big = Buffer.concat([PDF, Buffer.alloc(20 * 1024 * 1024)]);
    const res = await fetch(base, { method: "POST", body: uploadForm(big) });
    assert.equal(res.status, 413);
  });
});

test("if Python fails, the document is marked failed with the reason", async () => {
  const ingest = async () => {
    throw new Error("Retrieval service unreachable");
  };
  await withServer({ ingest }, async ({ base, Document }) => {
    const res = await fetch(base, { method: "POST", body: uploadForm() });
    assert.equal(res.status, 502);
    const [row] = Document.rows.values();
    assert.equal(row.status, "failed");
    assert.match(row.error, /unreachable/);
  });
});

test("if Python could not save the chunks, the upload counts as failed", async () => {
  const ingest = async () => ({ page_count: 3, chunk_count: 7, saved: false });
  await withServer({ ingest }, async ({ base }) => {
    const res = await fetch(base, { method: "POST", body: uploadForm() });
    assert.equal(res.status, 502);
    assert.match((await res.json()).error, /retrieval\/\.env/);
  });
});

test("a failed document can be uploaded again", async () => {
  let fail = true;
  const ingest = async () => {
    if (fail) throw new Error("boom");
    return { page_count: 1, chunk_count: 2, saved: true };
  };
  await withServer({ ingest }, async ({ base, Document }) => {
    await fetch(base, { method: "POST", body: uploadForm() });
    fail = false;
    const res = await fetch(base, { method: "POST", body: uploadForm() });
    assert.equal(res.status, 201);
    const doc = await res.json();
    assert.equal(doc.status, "ready");
    assert.equal(doc.error, null);
    assert.equal(Document.rows.size, 1);
  });
});

test("GET lists uploaded documents", async () => {
  await withServer({}, async ({ base }) => {
    await fetch(base, { method: "POST", body: uploadForm() });
    const res = await fetch(base);
    assert.equal(res.status, 200);
    const list = await res.json();
    assert.equal(list.length, 1);
    assert.equal(list[0].status, "ready");
  });
});

test("a PDF Python can't use is refused with the reason and not listed", async () => {
  const ingest = async () => {
    throw new RetrievalError("No readable text in this PDF.", 400);
  };
  await withServer({ ingest }, async ({ base, Document }) => {
    const res = await fetch(base, { method: "POST", body: uploadForm() });
    assert.equal(res.status, 400);
    assert.equal((await res.json()).error, "No readable text in this PDF.");
    assert.equal(Document.rows.size, 0);
  });
});

test("new PDFs are refused once the library is full, known ones aren't", async () => {
  process.env.MAX_DOCUMENTS = "1";
  try {
    await withServer({}, async ({ base }) => {
      assert.equal((await fetch(base, { method: "POST", body: uploadForm() })).status, 201);
      const other = Buffer.from("%PDF-1.4 another one");
      const full = await fetch(base, { method: "POST", body: uploadForm(other) });
      assert.equal(full.status, 409);
      assert.match((await full.json()).error, /up to 1 PDFs/);
      assert.equal((await fetch(base, { method: "POST", body: uploadForm() })).status, 200);
    });
  } finally {
    delete process.env.MAX_DOCUMENTS;
  }
});

test("a PDF still being read isn't read twice, unless it got stuck", async () => {
  const Document = fakeDocumentModel();
  await withServer({ Document }, async ({ base }) => {
    const { docId } = await (await fetch(base, { method: "POST", body: uploadForm() })).json();
    const row = Document.rows.get(docId);

    Object.assign(row, { status: "processing", updatedAt: new Date() });
    assert.equal((await fetch(base, { method: "POST", body: uploadForm() })).status, 409);

    row.updatedAt = new Date(Date.now() - 10 * 60_000); // the server restarted 10 minutes ago
    const [listed] = await (await fetch(base)).json();
    assert.equal(listed.status, "failed");
    assert.match(listed.error, /interrupted/);
    assert.equal((await fetch(base, { method: "POST", body: uploadForm() })).status, 201);
  });
});
