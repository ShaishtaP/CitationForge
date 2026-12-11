// /api/evaluations: save an evaluation run (POST, from the Python command line)
// and read runs back for the evaluation screen (GET).
import crypto from "node:crypto";
import { Router } from "express";
import mongoose from "mongoose";
import EvaluationRunModel from "../models/EvaluationRun.js";

// Python writes snake_case keys; JavaScript reads camelCase. Only the names change.
// refusal_reasons is a count per reason ({ low_retrieval_score: 5 }), so its keys are data: keep them.
export function camelKeys(value) {
  if (Array.isArray(value)) return value.map(camelKeys);
  if (value === null || typeof value !== "object") return value;
  return Object.fromEntries(
    Object.entries(value).map(([key, v]) => [
      key.replace(/_([a-z])/g, (_, letter) => letter.toUpperCase()),
      key === "refusal_reasons" ? v : camelKeys(v),
    ])
  );
}

// Anyone can open the website, but only we may add results. The evaluation script sends the
// secret Express already shares with Python. Locally there's usually no secret, and that's fine.
function canWrite(req) {
  const key = process.env.RETRIEVAL_API_KEY;
  if (!key) return process.env.NODE_ENV !== "production"; // on a live site, no secret = no writing
  const hash = (text) => crypto.createHash("sha256").update(text).digest();
  // timingSafeEqual: a plain === would leak, through timing, how many characters were right.
  return crypto.timingSafeEqual(hash(req.get("X-API-Key") ?? ""), hash(key));
}

function problemWith(run) {
  if (typeof run.runId !== "string" || !/^[\w.-]{1,100}$/.test(run.runId)) return "run_id is missing or odd.";
  if (!["dev", "test"].includes(run.split)) return 'split must be "dev" or "test".';
  if (Number.isNaN(Date.parse(run.startedAt))) return "started_at must be a date.";
  if (!run.summary || typeof run.summary !== "object") return "summary is missing.";
  if (!Array.isArray(run.results) || run.results.length === 0) return "results is missing.";
  return null;
}

// The helpers are parameters so tests can swap in fakes (no real database needed).
export function createEvaluationsRouter({
  EvaluationRun = EvaluationRunModel,
  isDbReady = () => mongoose.connection.readyState === 1,
} = {}) {
  const router = Router();

  // Checked first, so a stranger learns nothing else from a POST.
  router.post("/", (req, res, next) => {
    if (!canWrite(req)) return res.status(401).json({ error: "Missing or wrong X-API-Key." });
    next();
  });

  router.use((req, res, next) => {
    if (!isDbReady()) {
      return res.status(503).json({ error: "Database not connected. Set MONGODB_URI in server/.env." });
    }
    next();
  });

  // POST /api/evaluations: one report from cli_eval.py.
  router.post("/", async (req, res) => {
    const run = camelKeys(req.body ?? {});
    const problem = problemWith(run);
    if (problem) return res.status(400).json({ error: problem });
    const { runId, split, settings, embeddingModel, answerModel, judgeModel, startedAt, durationS, summary, results } = run;
    await EvaluationRun.findOneAndUpdate(
      { runId },
      { split, settings, embeddingModel, answerModel, judgeModel, startedAt, durationS, summary, results },
      { upsert: true, runValidators: true }
    );
    res.status(201).json({ runId, saved: true });
  });

  // GET /api/evaluations: newest first, without the per-question rows (they're large).
  router.get("/", async (req, res) => {
    res.json(await EvaluationRun.find({}).select("-results").sort({ startedAt: -1 }).limit(50));
  });

  // GET /api/evaluations/:runId: one run with every question.
  router.get("/:runId", async (req, res) => {
    const run = await EvaluationRun.findOne({ runId: req.params.runId });
    if (!run) return res.status(404).json({ error: "No evaluation run with that id." });
    res.json(run);
  });

  return router;
}

export default createEvaluationsRouter();
