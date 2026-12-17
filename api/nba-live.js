const SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard";
const SUMMARY_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary";

export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");
  res.setHeader("Cache-Control", "public, max-age=10, s-maxage=10, stale-while-revalidate=20");

  if (req.method === "OPTIONS") {
    return res.status(204).end();
  }

  const type = String((req.query && req.query.type) || "scoreboard");
  const eventId = String((req.query && req.query.event) || "").trim();

  let targetUrl = SCOREBOARD_URL;
  if (type === "summary") {
    if (!/^[A-Za-z0-9_-]+$/.test(eventId)) {
      return res.status(400).json({ error: "Gecersiz veya eksik event parametresi" });
    }
    targetUrl = `${SUMMARY_URL}?event=${encodeURIComponent(eventId)}`;
  }

  try {
    const upstream = await fetch(targetUrl, {
      headers: {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json"
      }
    });
    const text = await upstream.text();
    res.status(upstream.status);
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    return res.send(text);
  } catch (err) {
    return res.status(502).json({ error: "ESPN upstream hatasi", detail: String(err && err.message ? err.message : err) });
  }
}
