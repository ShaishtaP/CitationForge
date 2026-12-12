// A tiny route that tells the frontend "the server is alive".
// Free hosts put servers to sleep, so the UI will use this to show a "waking up" message.
import { Router } from "express";
import { getDbStatus } from "../db.js";
import { isRetrievalAwake } from "../services/retrieval.js";

const router = Router();

router.get("/", (req, res) => {
  res.json({
    status: "ok",
    service: "citationforge-server",
    database: getDbStatus(),
    time: new Date().toISOString(),
  });
});

// Is the Python service up? Asking also wakes it: a free Space sleeps after 48 quiet hours.
// It's a separate route because Render calls the one above all the time to check on us.
router.get("/retrieval", async (req, res) => {
  res.json({ awake: await isRetrievalAwake() });
});

export default router;
