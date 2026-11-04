// A tiny route that tells the frontend "the server is alive".
// Free hosts put servers to sleep, so the UI will use this to show a "waking up" message.
import { Router } from "express";
import { getDbStatus } from "../db.js";

const router = Router();

router.get("/", (req, res) => {
  res.json({
    status: "ok",
    service: "citationforge-server",
    database: getDbStatus(),
    time: new Date().toISOString(),
  });
});

export default router;
