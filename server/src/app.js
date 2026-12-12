// Builds the Express app (middleware + routes) without starting it.
// index.js starts it for real; tests build their own copy with fake helpers.
import express from "express";
import cors from "cors";
import multer from "multer";
import healthRouter from "./routes/health.js";
import documentsRouter from "./routes/documents.js";
import askRouter from "./routes/ask.js";
import evaluationsRouter from "./routes/evaluations.js";
import { rateLimit } from "./middleware/rateLimit.js";
import { questionsPer10Min, uploadsPerHour } from "./settings.js";

const MINUTE = 60_000;

export function createApp({ documents = documentsRouter, ask = askRouter, evaluations = evaluationsRouter } = {}) {
  const app = express();

  // On Render every request arrives through its proxy. This tells Express to take the visitor's
  // address from the proxy's header; otherwise all visitors would share one rate limit.
  if (process.env.NODE_ENV === "production") app.set("trust proxy", 1);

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
  // Only asking and uploading cost anything, so only those (POST) are limited, not reading.
  app.post(
    "/api/ask",
    rateLimit({ max: questionsPer10Min(), windowMs: 10 * MINUTE, message: "That's a lot of questions at once." })
  );
  app.post(
    "/api/documents",
    rateLimit({ max: uploadsPerHour(), windowMs: 60 * MINUTE, message: "You've reached the upload limit." })
  );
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
    // Express marks mistakes in the request itself (e.g. broken JSON) with a 4xx status.
    if (err.status >= 400 && err.status < 500) {
      return res.status(err.status).json({ error: "The request couldn't be read." });
    }
    console.error(err);
    res.status(500).json({ error: "Something went wrong on the server." });
  });

  return app;
}
