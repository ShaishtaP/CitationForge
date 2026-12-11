// One run of the evaluation (retrieval/cli_eval.py): the settings used, the scores, and what
// happened to each question. The evaluation screen compares these side by side.
import mongoose from "mongoose";

const evaluationRunSchema = new mongoose.Schema(
  {
    // The report's file name. Uploading the same report twice updates one record, not two.
    runId: { type: String, required: true, unique: true },
    split: { type: String, enum: ["dev", "test"], required: true },
    settings: { k: Number, mode: String, minScore: Number, checkSupport: Boolean },
    embeddingModel: String,
    answerModel: String,
    judgeModel: String,
    startedAt: { type: Date, required: true },
    durationS: Number,
    // Mixed = "any shape": Python decides what it measures, and a new metric
    // shouldn't need a database change here.
    summary: { type: mongoose.Schema.Types.Mixed, required: true },
    results: { type: [mongoose.Schema.Types.Mixed], required: true },
  },
  { timestamps: true }
);

export default mongoose.model("EvaluationRun", evaluationRunSchema);
