const SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard";
const SUMMARY_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary";

function getTurkeyDateParam() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Istanbul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit"
  }).formatToParts(new Date());
  const y = parts.find((p) => p.type === "year")?.value || "";
  const m = parts.find((p) => p.type === "month")?.value || "";
  const d = parts.find((p) => p.type === "day")?.value || "";
  return `${y}${m}${d}`;
}

async function fetchJson(url) {
  const res = await fetch(url, {
    headers: {
      "User-Agent": "Mozilla/5.0",
      "Accept": "application/json"
    }
  });
  if (!res.ok) {
    throw new Error(`ESPN HTTP ${res.status}`);
  }
  return res.json();
}

export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");
  res.setHeader("Cache-Control", "public, max-age=10, s-maxage=10, stale-while-revalidate=20");

  if (req.method === "OPTIONS") {
    return res.status(204).end();
  }

  const type = String((req.query && req.query.type) || "scoreboard");
  const eventId = String((req.query && req.query.event) || "").trim();

  if (type === "summary") {
    if (!/^[A-Za-z0-9_-]+$/.test(eventId)) {
      return res.status(400).json({ error: "Gecersiz veya eksik event parametresi" });
    }
    try {
      const upstream = await fetch(`${SUMMARY_URL}?event=${encodeURIComponent(eventId)}`, {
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

  try {
    const todayParam = getTurkeyDateParam();
    const [defaultRes, todayRes] = await Promise.allSettled([
      fetchJson(SCOREBOARD_URL),
      fetchJson(`${SCOREBOARD_URL}?dates=${todayParam}`)
    ]);

    const baseData = defaultRes.status === "fulfilled"
      ? defaultRes.value
      : (todayRes.status === "fulfilled" ? todayRes.value : null);

    if (!baseData) {
      throw new Error("ESPN scoreboard verisi alinamadi");
    }

    const eventMap = new Map();
    const addEvents = (data) => {
      if (!data || !Array.isArray(data.events)) return;
      for (const ev of data.events) {
        if (ev && ev.id) eventMap.set(String(ev.id), ev);
      }
    };

    if (defaultRes.status === "fulfilled") addEvents(defaultRes.value);
    if (todayRes.status === "fulfilled") addEvents(todayRes.value);

    const mergedEvents = Array.from(eventMap.values()).sort((a, b) =>
      String(a.date || "").localeCompare(String(b.date || ""))
    );

    res.status(200);
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    return res.json({
      ...baseData,
      events: mergedEvents
    });
  } catch (err) {
    return res.status(502).json({ error: "ESPN upstream hatasi", detail: String(err && err.message ? err.message : err) });
  }
}
