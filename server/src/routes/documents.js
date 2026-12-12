// /api/documents: upload a PDF (POST) and list uploaded PDFs (GET).
import crypto from "node:crypto";
import { Router } from "express";
import mongoose from "mongoose";
import multer from "multer";
import DocumentModel from "../models/Document.js";
import { ingestPdf } from "../services/retrieval.js";
import { maxDocuments } from "../settings.js";

export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024; // same 20 MB limit as the Python service

const MAX_TITLE_LENGTH = 120;

// Reading a PDF gets 3 minutes (see services/retrieval.js). A record still "processing" long
// after that was cut off, e.g. because the free server restarted halfway.
const STUCK_AFTER_MS = 5 * 60_000;
const isStuck = (doc) =>
  doc.status === "processing" && Date.now() - new Date(doc.updatedAt ?? 0).getTime() > STUCK_AFTER_MS;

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
    res.json(
      docs.map((doc) =>
        isStuck(doc)
          ? { ...toJson(doc), status: "failed", error: "Reading this PDF was interrupted. Upload it again." }
          : toJson(doc)
      )
    );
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

    if (existing?.status === "processing" && !isStuck(existing)) {
      return res.status(409).json({ error: "That PDF is already being read. It will be ready soon." });
    }
    if (!existing && (await Document.countDocuments({ status: { $ne: "failed" } })) >= maxDocuments()) {
      return res.status(409).json({
        error: `This demo keeps up to ${maxDocuments()} PDFs, and that limit is reached. You can still ask about the ones listed.`,
      });
    }

    const title = ((req.body.title || "").trim() || file.originalname.replace(/\.pdf$/i, "")).slice(0, MAX_TITLE_LENGTH);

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
      if (err.status === 400) {
        // This PDF can never work (e.g. a scan), so tell the uploader and forget it, rather than
        // leaving a failed entry in a list everyone sees.
        await Document.deleteOne({ docId });
        return res.status(400).json({ error: err.message });
      }
      const doc = await Document.findOneAndUpdate(
        { docId },
        { status: "failed", error: err.message },
        { returnDocument: "after" }
      );
      // 502 = "a server behind me failed", unless we know something more exact (503 = waking up).
      res.status(err.status ?? 502).json({ ...toJson(doc), error: err.message });
    }
  });

  return router;
}

// Mongoose documents have a toJSON(); plain objects (in tests) don't.
function toJson(doc) {
  return typeof doc?.toJSON === "function" ? doc.toJSON() : doc;
}

export default createDocumentsRouter();
