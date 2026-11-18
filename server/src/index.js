// Entry point for the Express server: loads settings from .env, builds the app and starts listening.
import "dotenv/config";
import { createApp } from "./app.js";
import { connectDB } from "./db.js";

const PORT = process.env.PORT || 5000;

createApp().listen(PORT, () => {
  console.log(`Server running on http://localhost:${PORT}`);
});

// Connect in the background so the server answers health checks right away.
connectDB();
