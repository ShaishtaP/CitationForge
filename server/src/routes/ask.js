// /api/ask: ask a question about the uploaded documents (POST) and read a chat's history (GET).
import crypto from "node:crypto";
import { Router } from "express";
import mongoose from "mongoose";
import ChatMessageModel from "../models/ChatMessage.js";
import DocumentModel from "../models/Document.js";
import { askQuestion } from "../services/retrieval.js";

const MAX_QUESTION_LENGTH = 1000;

// Python replies in snake_case (page_start); JavaScript code reads camelCase (pageStart).
function toPassage(p, titles) {
  return {
    n: p.n,
    docId: p.doc_id,
    title: titles.get(p.doc_id) ?? p.doc_id, // Python only knows ids; we know the titles
    pageStart: p.page_start,
    pageEnd: p.page_end,
    score: p.score,
    text: p.text ?? p.snippet,
  };
}

function toMessage(reply, conversationId, titles) {
  return {
    conversationId,
    question: reply.question,
    answer: reply.answer,
    abstained: reply.abstained,
    abstainReason: reply.abstain_reason,
    citations: reply.citations.map((c) => toPassage(c, titles)),
    passages: reply.passages.map((p) => toPassage(p, titles)),
    support: reply.support && {
      status: reply.support.status,
      model: reply.support.model,
      claims: reply.support.claims,
    },
    topScore: reply.top_score,
    minScore: reply.min_score,
    model: reply.model,
    usage: { promptTokens: reply.usage.prompt_tokens, completionTokens: reply.usage.completion_tokens },
    latencyMs: reply.latency_ms,
  };
}

// The helpers are parameters so tests can swap in fakes (no real database or Python needed).
export function createAskRouter({
  ChatMessage = ChatMessageModel,
  Document = DocumentModel,
  ask = askQuestion,
  isDbReady = () => mongoose.connection.readyState === 1,
} = {}) {
  const router = Router();

  // POST /api/ask  { question, docIds?: [...], conversationId? }
  router.post("/", async (req, res) => {
    const question = typeof req.body?.question === "string" ? req.body.question.trim() : "";
    if (!question) return res.status(400).json({ error: "Type a question first." });
    if (question.length > MAX_QUESTION_LENGTH) {
      return res.status(400).json({ error: `Questions can be up to ${MAX_QUESTION_LENGTH} characters.` });
    }
    const docIds = Array.isArray(req.body.docIds) ? req.body.docIds.filter((id) => typeof id === "string") : [];
    // A new chat gets a new random id; the browser sends it back with the next question.
    const conversationId = typeof req.body.conversationId === "string" && req.body.conversationId
      ? req.body.conversationId
      : crypto.randomUUID();

    let reply;
    try {
      reply = await ask(question, docIds);
    } catch (err) {
      return res.status(err.status ?? 502).json({ error: err.message });
    }

    // Answering works without a database; only the titles and the history need one.
    const dbReady = isDbReady();
    const titles = new Map();
    if (dbReady) {
      const ids = [...new Set(reply.passages.map((p) => p.doc_id))];
      const docs = await Document.find({ docId: { $in: ids } });
      for (const d of docs) titles.set(d.docId, d.title);
    }

    const message = toMessage(reply, conversationId, titles);
    if (!dbReady) return res.json({ ...message, saved: false });

    const saved = await ChatMessage.create(message);
    const json = typeof saved.toJSON === "function" ? saved.toJSON() : saved;
    res.json({ ...json, saved: true });
  });

  // GET /api/ask?conversationId=...  -> that chat's messages, oldest first.
  router.get("/", async (req, res) => {
    if (!isDbReady()) {
      return res.status(503).json({ error: "Database not connected. Set MONGODB_URI in server/.env." });
    }
    const { conversationId } = req.query;
    if (typeof conversationId !== "string" || !conversationId) {
      return res.status(400).json({ error: "Add ?conversationId=..." });
    }
    const messages = await ChatMessage.find({ conversationId }).sort({ createdAt: 1 });
    res.json(messages);
  });

  return router;
}

export default createAskRouter();
