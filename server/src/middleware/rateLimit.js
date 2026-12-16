// Limits how often one visitor may call a route. The live demo has no login and runs on free
// quotas, so without this one person (or a bot) could use everything up for everyone.
//
// The counts live in memory: they reset when the server restarts, which is fine for a demo.

// Who is the visitor? On Render, requests pass through Cloudflare, so the address Express sees
// changes from request to request. Cloudflare puts the visitor's real address in this header
// (and replaces any fake one a visitor sends). Without Cloudflare in front, use req.ip.
export function visitorId(req) {
  return req.headers?.["cf-connecting-ip"] || req.ip;
}
export function rateLimit({ max, windowMs, message, now = Date.now }) {
  const visits = new Map(); // visitor -> { count, resetsAt }

  return (req, res, next) => {
    const time = now();
    // Forget visitors whose window has passed, so the Map doesn't grow forever.
    for (const [ip, visit] of visits) if (visit.resetsAt <= time) visits.delete(ip);

    const visitor = visitorId(req);
    const visit = visits.get(visitor) ?? { count: 0, resetsAt: time + windowMs };
    visits.set(visitor, visit);

    if (visit.count >= max) {
      const seconds = Math.ceil((visit.resetsAt - time) / 1000);
      const minutes = Math.ceil(seconds / 60);
      res.set("Retry-After", String(seconds)); // the standard header for "try again in N seconds"
      const wait = minutes === 1 ? "a minute" : `${minutes} minutes`;
      return res.status(429).json({ error: `${message} Try again in about ${wait}.` });
    }
    visit.count += 1;
    next();
  };
}
