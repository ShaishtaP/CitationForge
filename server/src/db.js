// Connects to MongoDB (free Atlas M0 cluster) using Mongoose.
// The server still starts without a database, so the health check can report the problem.
import mongoose from "mongoose";

const RETRY_MS = 30_000;

export async function connectDB() {
  const uri = process.env.MONGODB_URI;
  if (!uri) {
    console.warn("MONGODB_URI is not set. Running without a database.");
    return;
  }

  try {
    // Express and the Python service share this database name.
    const dbName = process.env.MONGODB_DB || "citationforge";
    await mongoose.connect(uri, { dbName, serverSelectionTimeoutMS: 10000 });
    console.log(`MongoDB connected (database: ${mongoose.connection.name})`);
  } catch (err) {
    // Mongoose reconnects by itself after a lost connection, but not if the first try fails.
    console.error(`MongoDB connection failed, trying again in ${RETRY_MS / 1000} s:`, err.message);
    setTimeout(connectDB, RETRY_MS);
  }
}

// A readable status for the health check.
export function getDbStatus() {
  if (!process.env.MONGODB_URI) return "not configured";
  const states = { 0: "disconnected", 1: "connected", 2: "connecting", 3: "disconnecting" };
  return states[mongoose.connection.readyState] ?? "unknown";
}
