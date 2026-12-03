const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "public, max-age=5, s-maxage=5, must-revalidate"
};

const LEAGUES = [
  ["tur.1", "Türkiye"], ["tur.2", "Türkiye"], ["tur.cup", "Türkiye"],
  ["eng.1", "İngiltere"], ["eng.2", "İngiltere"], ["eng.fa", "İngiltere"], ["eng.league_cup", "İngiltere"],
  ["esp.1", "İspanya"], ["esp.2", "İspanya"], ["esp.copa_del_rey", "İspanya"],
  ["ita.1", "İtalya"], ["ita.2", "İtalya"], ["ita.coppa_italia", "İtalya"],
  ["ger.1", "Almanya"], ["ger.2", "Almanya"], ["ger.dfb_pokal", "Almanya"],
  ["fra.1", "Fransa"], ["fra.2", "Fransa"], ["fra.coupe_de_france", "Fransa"],
  ["ned.1", "Hollanda"], ["por.1", "Portekiz"], ["bel.1", "Belçika"],
  ["uefa.champions", "Avrupa"], ["uefa.europa", "Avrupa"], ["uefa.europa.conf", "Avrupa"],
  ["all", "Dünya"]
];

function normName(s) {
  return String(s || "").toLowerCase()
    .replace(/ğ/g, "g").replace(/ü/g, "u").replace(/ş/g, "s")
    .replace(/ı/g, "i").replace(/ö/g, "o").replace(/ç/g, "c")
    .replace(/[^a-z0-9\s]/g, " ").replace(/\s+/g, " ").trim();
}

async function fetchEspn(url) {
  try {
    const r = await fetch(url, { headers: { "User-Agent": "Mozilla/5.0" } });
    return r.ok ? await r.json() : null;
  } catch (_) {
    return null;
  }
}

async function getAllEspnLive() {
  const d = new Date();
  const ymd = `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}`;
  const seen = new Map();

  await Promise.all(LEAGUES.map(async ([slug, country]) => {
    const lim = slug === "all" ? "&limit=300" : "";
    const data = await fetchEspn(`https://site.web.api.espn.com/apis/site/v2/sports/soccer/${slug}/scoreboard?dates=${ymd}${lim}`);
    if (!data || !Array.isArray(data.events)) return;
    const lgName = ((data.leagues || [{}])[0]).name || slug;

    for (const ev of data.events) {
      const comp = (ev.competitions || [{}])[0];
      const st = ((comp.status || {}).type) || {};
      const stateLow = String(st.state || "").toLowerCase();
      const stName = String(st.name || "").toUpperCase();
      const stShort = String(st.shortDetail || "").toUpperCase();
      const stDetail = String(st.detail || "").toUpperCase();
      const dispClock = String(((comp.status || {}).displayClock) || "").toUpperCase();
      const isFinishedStatus =
        st.completed === true ||
        stateLow !== "in" ||
        /\b(FINAL|FULL|FT|AET|PEN|POSTP|CANC|ABD|AWD|SUSP|INT|ENDED|COMPLETED)\b/.test(
          `${stName} ${stShort} ${stDetail} ${dispClock}`
        );
      if (isFinishedStatus) continue;
      const comps = comp.competitors || [];
      const h = comps.find(c => c.homeAway === "home") || comps[0] || {};
      const a = comps.find(c => c.homeAway === "away") || comps[1] || {};
      const hName = (h.team || {}).displayName || "";
      const aName = (a.team || {}).displayName || "";
      if (!hName || !aName) continue;

      const sig = `${normName(hName)}_${normName(aName)}`;
      const isHt = String(st.shortDetail || "").toLowerCase().includes("ht");
      const item = {
        id: `espn_${ev.id}`,
        espnEventId: String(ev.id),
        leagueSlug: slug,
        ulke: country,
        lig: ((slug.includes("dfb") || slug.includes("pokal") || String(((ev.league || {}).name) || lgName).toLowerCase().includes("dfb") || String(((ev.league || {}).name) || lgName).toLowerCase().includes("pokal")) ? "Almanya Kupası" : (((ev.league || {}).name) || lgName)),
        ev_sahibi: hName,
        deplasman: aName,
        ev_skor: String(h.score ?? "0"),
        dep_skor: String(a.score ?? "0"),
        dakika: isHt ? "HT" : (((comp.status || {}).displayClock) || st.shortDetail || "Canlı"),
        durum: isHt ? "HT" : "LIVE"
      };
      if (!seen.has(sig) || (seen.get(sig).leagueSlug === "all" && slug !== "all")) {
        seen.set(sig, item);
      }
    }
  }));

  return Array.from(seen.values());
}

export default {
  async fetch(request) {
    if (request.method === "OPTIONS") return new Response(null, { headers: CORS_HEADERS });
    const url = new URL(request.url);

    if (url.searchParams.get("stats") === "1") {
      const home = normName(url.searchParams.get("home") || "");
      const away = normName(url.searchParams.get("away") || "");
      const list = await getAllEspnLive();
      const hit = list.find(m => normName(m.ev_sahibi).includes(home) && normName(m.deplasman).includes(away));
      if (!hit) return new Response(JSON.stringify({ stats: null }), { headers: CORS_HEADERS });

      const sum = await fetchEspn(`https://site.web.api.espn.com/apis/site/v2/sports/soccer/${hit.leagueSlug}/summary?event=${hit.espnEventId}`);
      const teams = ((sum || {}).boxscore || {}).teams || [];
      if (teams.length < 2) return new Response(JSON.stringify({ stats: null }), { headers: CORS_HEADERS });

      const toMap = (t) => {
        const mp = {};
        for (const s of (t.statistics || [])) mp[String(s.name || "").toLowerCase()] = String(s.displayValue ?? s.value ?? "0");
        return mp;
      };
      const hm = toMap(teams[0]), am = toMap(teams[1]);
      const p = (k, def = "0") => [hm[k] || def, am[k] || def];

      return new Response(JSON.stringify({
        source: "espn",
        stats: {
          possession: p("possessionpct", "50"),
          shots: p("totalshots", "0"),
          shotsOnTarget: p("shotsontarget", "0"),
          corners: p("woncorners", "0"),
          fouls: p("foulscommitted", "0"),
          yellowCards: p("yellowcards", "0"),
          redCards: p("redcards", "0")
        }
      }), { headers: CORS_HEADERS });
    }

    const matches = await getAllEspnLive();
    return new Response(JSON.stringify({ updated_at: new Date().toISOString(), count: matches.length, matches }), { headers: CORS_HEADERS });
  }
};
