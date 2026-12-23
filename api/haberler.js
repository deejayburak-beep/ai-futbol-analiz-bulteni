const OWNER = "deejayburak-beep";
const REPO = "ai-futbol-analiz-bulteni";
const BRANCH = "live-data";

const FILE_MAP = {
  football: "haberler.json",
  nba: "nba/nba_haberler.json"
};

export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");
  res.setHeader("Cache-Control", "public, max-age=120, s-maxage=300, stale-while-revalidate=600");

  if (req.method === "OPTIONS") {
    return res.status(204).end();
  }

  const type = String((req.query && req.query.type) || "football").toLowerCase();
  const filePath = FILE_MAP[type];
  if (!filePath) {
    return res.status(400).json({ error: "Gecersiz type parametresi" });
  }

  const token = process.env.GITHUB_LIVE_DATA_TOKEN;
  if (!token) {
    return res.status(500).json({ error: "GITHUB_LIVE_DATA_TOKEN tanimli degil" });
  }

  try {
    const apiUrl = `https://api.github.com/repos/${OWNER}/${REPO}/contents/${filePath}?ref=${BRANCH}`;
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
