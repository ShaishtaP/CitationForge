// /api/documents: upload a PDF (POST) and list uploaded PDFs (GET).
import crypto from "node:crypto";
import { Router } from "express";
import mongoose from "mongoose";
import multer from "multer";
import DocumentModel from "../models/Document.js";
import { ingestPdf } from "../services/retrieval.js";

export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024; // same 20 MB limit as the Python service

// multer reads the uploaded file into memory (req.file.buffer). We never write it to disk:
// free hosts have no lasting disk, and we only need to pass it on to Python.
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: MAX_UPLOAD_BYTES, files: 1 },
});

// The helpers are parameters so tests can swap in fakes (no real database or Python needed).
export function createDocumentsRouter({
  Document = DocumentModel,
  ingest = ingestPdf,
  isDbReady = () => mongoose.connection.readyState === 1,
} = {}) {
  const router = Router();

  // Without this check, Mongoose would wait silently until a database appears.
  router.use((req, res, next) => {
    if (!isDbReady()) {
      return res.status(503).json({ error: "Database not connected. Set MONGODB_URI in server/.env." });
    }
    next();
  });

  // GET /api/documents: newest first.
  router.get("/", async (req, res) => {
    const docs = await Document.find({}).sort({ createdAt: -1 });
    res.json(docs);
  });

  // POST /api/documents: form field "file" (a PDF), optional "title".
  router.post("/", upload.single("file"), async (req, res) => {
    const file = req.file;
    if (!file) return res.status(400).json({ error: 'Send a PDF in the form field "file".' });

    // Check the first bytes ("%PDF"), not just the name: anyone can rename a file to .pdf.
    if (file.buffer.subarray(0, 4).toString() !== "%PDF") {
      return res.status(400).json({ error: "That file is not a PDF." });
    }

    // A fingerprint of the file's contents, the same way Python makes its doc_id.
    // Uploading the same PDF twice then points to one record instead of two.
    const docId = crypto.createHash("sha256").update(file.buffer).digest("hex").slice(0, 16);

    const existing = await Document.findOne({ docId });
    if (existing?.status === "ready") {
      return res.status(200).json({ ...toJson(existing), duplicate: true });
    }

    const title = (req.body.title || "").trim() || file.originalname.replace(/\.pdf$/i, "");

    // Save "processing" first, so the list shows it while Python works.
    // upsert: create it, or reuse a record left over from a failed attempt.
    await Document.findOneAndUpdate(
      { docId },
      { title, filename: file.originalname, size: file.size, status: "processing", error: null },
      { upsert: true }
    );

    try {
      const result = await ingest(file.buffer, file.originalname, docId);
      if (!result.saved) {
        // Python parsed it but has no database of its own, so the chunks were not stored.
        throw new Error("Retrieval service did not save the chunks. Set MONGODB_URI in retrieval/.env.");
      }
      const doc = await Document.findOneAndUpdate(
        { docId },
        { status: "ready", pageCount: result.page_count, chunkCount: result.chunk_count },
        { returnDocument: "after" }
      );
      res.status(201).json(toJson(doc));
    } catch (err) {
      const doc = await Document.findOneAndUpdate(
        { docId },
        { status: "failed", error: err.message },
        { returnDocument: "after" }
      );
      // 502 = "a server behind me failed", which is what happened.
      res.status(502).json({ ...toJson(doc), error: err.message });
    }
  });

  return router;
}

// Mongoose documents have a toJSON(); plain objects (in tests) don't.
function toJson(doc) {
  return typeof doc?.toJSON === "function" ? doc.toJSON() : doc;
}

export default createDocumentsRouter();
