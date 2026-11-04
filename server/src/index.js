// Entry point for the Express server.
// It loads settings from .env, sets up middleware, mounts routes and starts listening.
import "dotenv/config";
import express from "express";
import cors from "cors";
import healthRouter from "./routes/health.js";
import { connectDB } from "./db.js";

const app = express();
const PORT = process.env.PORT || 5000;

// Only allow requests from our own frontend (e.g. http://localhost:5173 in dev).
// Trailing slashes are dropped because browsers send the origin without one.
const allowedOrigins = (process.env.CLIENT_ORIGIN || "http://localhost:5173")
  .split(",")
  .map((origin) => origin.trim().replace(/\/+$/, ""));
app.use(cors({ origin: allowedOrigins }));

// Lets us read JSON request bodies via req.body.
app.use(express.json());

// Every API route lives under /api.
app.use("/api/health", healthRouter);

// Anything else under /api that we don't handle.
app.use("/api", (req, res) => {
  res.status(404).json({ error: "Not found" });
});

app.listen(PORT, () => {
  console.log(`Server running on http://localhost:${PORT}`);
});

// Connect in the background so the server answers health checks right away.
connectDB();
