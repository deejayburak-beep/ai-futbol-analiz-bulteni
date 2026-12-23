const OWNER = "deejayburak-beep";
const REPO = "ai-futbol-analiz-bulteni";
const BRANCH = "live-data";

const FILE_MAP = {
  football: { path: "haberler.json", cache: "public, max-age=120, s-maxage=300, stale-while-revalidate=600" },
  nba: { path: "nba/nba_haberler.json", cache: "public, max-age=120, s-maxage=300, stale-while-revalidate=600" },
  "nba-daily": { path: "nba/gunluk_nba.json", cache: "public, max-age=60, s-maxage=120, stale-while-revalidate=300" },
  live: { path: "canli_veri.json", cache: "public, max-age=15, s-maxage=30, stale-while-revalidate=60" },
  standings: { path: "lig_puan_durumlari.json", cache: "public, max-age=45, s-maxage=90, stale-while-revalidate=300" },
  fixtures: { path: "lig_fiksturleri.json", cache: "public, max-age=45, s-maxage=90, stale-while-revalidate=300" },
  "team-stats": { path: "takim_istatistikleri.json", cache: "public, max-age=120, s-maxage=300, stale-while-revalidate=600" },
  "league-stats": { path: "lig_istatistikleri.json", cache: "public, max-age=120, s-maxage=300, stale-while-revalidate=600" },
  squads: { path: "takim_kadrolari.json", cache: "public, max-age=120, s-maxage=300, stale-while-revalidate=600" },
  highlights: { path: "mac_ozetleri.json", cache: "public, max-age=120, s-maxage=300, stale-while-revalidate=600" }
};

export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");

  if (req.method === "OPTIONS") {
    return res.status(204).end();
  }

  const type = String((req.query && req.query.type) || "football").toLowerCase();
  const entry = FILE_MAP[type];
  if (!entry) {
    return res.status(400).json({ error: "Gecersiz type parametresi" });
  }

  res.setHeader("Cache-Control", entry.cache);

  const token = process.env.GITHUB_LIVE_DATA_TOKEN;
  if (!token) {
    return res.status(500).json({ error: "GITHUB_LIVE_DATA_TOKEN tanimli degil" });
  }

  try {
    const apiUrl = `https://api.github.com/repos/${OWNER}/${REPO}/contents/${entry.path}?ref=${BRANCH}`;
    const upstream = await fetch(apiUrl, {
      headers: {
        "Authorization": `Bearer ${token}`,
        "Accept": "application/vnd.github.raw+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "futbolanalizai-vercel-bridge"
      }
    });

    if (!upstream.ok) {
      return res.status(upstream.status).json({ error: `GitHub API HTTP ${upstream.status}` });
    }

    const text = await upstream.text();
    res.status(200);
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    return res.send(text);
  } catch (err) {
    return res.status(502).json({
      error: "GitHub live-data baglanti hatasi",
      detail: String(err && err.message ? err.message : err)
    });
  }
}
