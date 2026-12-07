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

function getDateStrings() {
  const now = new Date();
  const yesterday = new Date(now.getTime() - 24 * 60 * 60 * 1000);
  const fmt = (d) =>
    `${d.getUTCFullYear()}${String(d.getUTCMonth() + 1).padStart(2, "0")}${String(d.getUTCDate()).padStart(2, "0")}`;
  return [fmt(yesterday), fmt(now)];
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
  const dates = getDateStrings();
  const seenByEventId = new Map();
  const seenBySig = new Map();

  await Promise.all(LEAGUES.map(async ([slug, country]) => {
    const lim = slug === "all" ? "&limit=300" : "";
    for (const ymd of dates) {
      const data = await fetchEspn(`https://site.web.api.espn.com/apis/site/v2/sports/soccer/${slug}/scoreboard?dates=${ymd}${lim}`);
      if (!data || !Array.isArray(data.events)) continue;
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

        const evId = String(ev.id);
        const rawLeague = String(((ev.league || {}).name) || lgName);
        const isDfb = slug.includes("dfb") || slug.includes("pokal") || /dfb|pokal/i.test(rawLeague);
        const isHt = String(st.shortDetail || "").toLowerCase().includes("ht");

        const item = {
          id: `espn_${evId}`,
          espnEventId: evId,
          leagueSlug: slug,
          ulke: country,
          lig: isDfb ? "Almanya Kupası" : rawLeague,
          ev_sahibi: hName,
          deplasman: aName,
          ev_skor: String(h.score ?? "0"),
          dep_skor: String(a.score ?? "0"),
          dakika: isHt ? "HT" : (((comp.status || {}).displayClock) || st.shortDetail || "Canlı"),
          durum: isHt ? "HT" : "LIVE"
        };

        const existingById = seenByEventId.get(evId);
        if (!existingById || (existingById.leagueSlug === "all" && slug !== "all")) {
          seenByEventId.set(evId, item);
        }
      }
    }
  }));

  for (const item of seenByEventId.values()) {
    const sig = `${normName(item.ev_sahibi)}_${normName(item.deplasman)}_${item.lig}`;
    if (!seenBySig.has(sig) || (seenBySig.get(sig).leagueSlug === "all" && item.leagueSlug !== "all")) {
      seenBySig.set(sig, item);
    }
  }

  return Array.from(seenBySig.values());
}

function countRedCardsFromEvents(sum, homeTeamId, awayTeamId) {
  let homeRed = 0;
  let awayRed = 0;
  const keyEvents = Array.isArray(sum?.keyEvents) ? sum.keyEvents : [];
  const details = Array.isArray(sum?.header?.competitions?.[0]?.details)
    ? sum.header.competitions[0].details
    : [];

  for (const ev of keyEvents) {
    const typeText = `${ev?.type?.text || ""} ${ev?.text || ""}`.toLowerCase();
    if (!typeText.includes("red card") && !typeText.includes("second yellow")) continue;
    const tid = String(ev?.team?.id || "");
    if (tid && tid === homeTeamId) homeRed++;
    else if (tid && tid === awayTeamId) awayRed++;
  }

  if (homeRed === 0 && awayRed === 0) {
    for (const d of details) {
      if (!d?.redCard) continue;
      const tid = String(d?.team?.id || "");
      if (tid && tid === homeTeamId) homeRed++;
      else if (tid && tid === awayTeamId) awayRed++;
    }
  }

  return [String(homeRed), String(awayRed)];
}

async function fetchMatchStats(leagueSlug, eventId) {
  const sum = await fetchEspn(`https://site.web.api.espn.com/apis/site/v2/sports/soccer/${leagueSlug}/summary?event=${eventId}`);
  const teams = ((sum || {}).boxscore || {}).teams || [];
  if (teams.length < 2) return null;

  const compTeams = sum?.header?.competitions?.[0]?.competitors || [];
  const homeComp = compTeams.find(c => c.homeAway === "home");
  const awayComp = compTeams.find(c => c.homeAway === "away");

  const homeBox =
    teams.find(t => t.homeAway === "home") ||
    (homeComp ? teams.find(t => String(t?.team?.id) === String(homeComp?.team?.id)) : null) ||
    teams[0];
  const awayBox =
    teams.find(t => t.homeAway === "away") ||
    (awayComp ? teams.find(t => String(t?.team?.id) === String(awayComp?.team?.id)) : null) ||
    teams[1];

  const toMap = (t) => {
    const mp = {};
    for (const s of (t.statistics || [])) {
      mp[String(s.name || "").toLowerCase()] = String(s.displayValue ?? s.value ?? "0");
    }
    return mp;
  };

  const hm = toMap(homeBox);
  const am = toMap(awayBox);
  const p = (k, def = "0") => [hm[k] || def, am[k] || def];

  let redCards = p("redcards", "0");
  if (redCards[0] === "0" && redCards[1] === "0") {
    redCards = countRedCardsFromEvents(
      sum,
      String(homeBox?.team?.id || homeComp?.team?.id || ""),
      String(awayBox?.team?.id || awayComp?.team?.id || "")
    );
  }

  return {
    source: "espn",
    stats: {
      possession: p("possessionpct", "50"),
      shots: p("totalshots", "0"),
      shotsOnTarget: p("shotsontarget", "0"),
      corners: p("woncorners", "0"),
      fouls: p("foulscommitted", "0"),
      yellowCards: p("yellowcards", "0"),
      redCards
    }
  };
}

export default {
  async fetch(request, env, ctx) {
    if (request.method === "OPTIONS") return new Response(null, { headers: CORS_HEADERS });

    const cache = caches.default;
    const cacheKey = new Request(request.url, { method: "GET" });
    const cached = await cache.match(cacheKey);
    if (cached) return cached;

    const url = new URL(request.url);
    let payload;

    if (url.searchParams.get("stats") === "1") {
      const eventId = (url.searchParams.get("eventId") || "").trim();
      const leagueSlug = (url.searchParams.get("leagueSlug") || "").trim();

      if (eventId && leagueSlug) {
        payload = (await fetchMatchStats(leagueSlug, eventId)) || { stats: null };
      } else {
        const home = normName(url.searchParams.get("home") || "");
        const away = normName(url.searchParams.get("away") || "");
        if (!home || !away) {
          payload = { stats: null };
        } else {
          const list = await getAllEspnLive();
          const hit =
            list.find(m => normName(m.ev_sahibi) === home && normName(m.deplasman) === away) ||
            list.find(m => normName(m.ev_sahibi).includes(home) && normName(m.deplasman).includes(away));
          payload = hit ? ((await fetchMatchStats(hit.leagueSlug, hit.espnEventId)) || { stats: null }) : { stats: null };
        }
      }
    } else {
      const matches = await getAllEspnLive();
      payload = { updated_at: new Date().toISOString(), count: matches.length, matches };
    }

    const response = new Response(JSON.stringify(payload), { headers: CORS_HEADERS });
    ctx.waitUntil(cache.put(cacheKey, response.clone()));
    return response;
  }
};