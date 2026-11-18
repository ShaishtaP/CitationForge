// One uploaded PDF. The chunks themselves live in the "chunks" collection (saved by the
// Python service); this record is the summary the React app lists.
import mongoose from "mongoose";

const documentSchema = new mongoose.Schema(
  {
    // Same id the Python service stores on every chunk, so we can find a document's chunks.
    docId: { type: String, required: true, unique: true },
    title: { type: String, required: true },
    filename: { type: String, required: true },
    size: { type: Number, required: true }, // bytes
    pageCount: { type: Number, default: 0 },
    chunkCount: { type: Number, default: 0 },
    // processing -> ready, or processing -> failed (with an error message).
    status: { type: String, enum: ["processing", "ready", "failed"], default: "processing" },
    error: { type: String, default: null },
  },
  { timestamps: true } // adds createdAt and updatedAt automatically
);

export default mongoose.model("Document", documentSchema);
