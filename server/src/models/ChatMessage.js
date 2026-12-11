// One question and its answer (or abstention), so a conversation can be shown again later
// and the evaluation screen can look back at real questions.
import mongoose from "mongoose";

// A passage the answer used (or could have used). Kept small: no vectors, just what the UI shows.
const passageSchema = new mongoose.Schema(
  {
    n: Number, // its number in the prompt, e.g. 2 for [2]
    docId: String,
    title: String,
    pageStart: Number,
    pageEnd: Number,
    score: Number,
    text: String,
  },
  { _id: false } // no separate id needed for these small sub-records
);

// Gate 3's verdict on one sentence of the answer.
const claimSchema = new mongoose.Schema(
  { text: String, citations: [Number], supporting: [Number], supported: Boolean, reason: String },
  { _id: false }
);

const chatMessageSchema = new mongoose.Schema(
  {
    // Groups messages into one chat; the browser keeps it and sends it with each question.
    conversationId: { type: String, required: true, index: true },
    question: { type: String, required: true },
    answer: { type: String, default: "" },
    abstained: { type: Boolean, default: false },
    abstainReason: { type: String, default: null }, // e.g. "low_retrieval_score"
    citations: [passageSchema], // only the passages the answer cites
    passages: [passageSchema], // everything the LLM saw, for the "why" panel
    // Gate 3: did a second model confirm the citations? status: checked, failed, off, not_needed.
    support: { status: String, model: String, claims: [claimSchema] },
    topScore: Number,
    minScore: Number,
    model: String,
    usage: { promptTokens: Number, completionTokens: Number },
    latencyMs: { retrieval: Number, llm: Number, total: Number },
  },
  { timestamps: true }
);

export default mongoose.model("ChatMessage", chatMessageSchema);
