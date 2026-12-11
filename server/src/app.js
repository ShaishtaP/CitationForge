// Builds the Express app (middleware + routes) without starting it.
// index.js starts it for real; tests build their own copy with fake helpers.
import express from "express";
import cors from "cors";
import multer from "multer";
import healthRouter from "./routes/health.js";
import documentsRouter from "./routes/documents.js";
import askRouter from "./routes/ask.js";
import evaluationsRouter from "./routes/evaluations.js";

export function createApp({ documents = documentsRouter, ask = askRouter, evaluations = evaluationsRouter } = {}) {
  const app = express();

  // Only allow requests from our own frontend (e.g. http://localhost:5173 in dev).
  // Trailing slashes are dropped because browsers send the origin without one.
  const allowedOrigins = (process.env.CLIENT_ORIGIN || "http://localhost:5173")
    .split(",")
    .map((origin) => origin.trim().replace(/\/+$/, ""));
  app.use(cors({ origin: allowedOrigins }));

  // Lets us read JSON request bodies via req.body. Evaluation reports hold every question's
  // answer, so that route allows more than the usual 100 KB.
  app.use("/api/evaluations", express.json({ limit: "2mb" }));
  app.use(express.json());

  // Every API route lives under /api.
  app.use("/api/health", healthRouter);
  app.use("/api/documents", documents);
  app.use("/api/ask", ask);
  app.use("/api/evaluations", evaluations);

  // Anything else under /api that we don't handle.
  app.use("/api", (req, res) => {
    res.status(404).json({ error: "Not found" });
  });

  // Errors thrown in any route end up here (Express 5 catches async errors too).
  app.use((err, req, res, next) => {
    if (err instanceof multer.MulterError) {
      const status = err.code === "LIMIT_FILE_SIZE" ? 413 : 400;
      const message = err.code === "LIMIT_FILE_SIZE" ? "PDF is larger than 20 MB." : err.message;
      return res.status(status).json({ error: message });
    }
    console.error(err);
    res.status(500).json({ error: "Something went wrong on the server." });
  });

  return app;
}
