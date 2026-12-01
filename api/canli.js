module.exports = async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Cache-Control", "s-maxage=25, stale-while-revalidate=25");

  const headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*"
  };

  const seen = new Set();
  const liveMatches = [];

  const norm = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9çğıöşü]/g, "").slice(0, 7);

  const addMatch = (id, lig, ev, dep, evSkor, depSkor, dakika, durumDetay, kaynak) => {
    if (!ev || !dep) return;
    const key = `${norm(ev)}|${norm(dep)}`;
    if (seen.has(key)) return;
    seen.add(key);
    liveMatches.push({
      id: String(id || key),
      lig: lig || "Canlı Maç",
      ev: String(ev).trim(),
      dep: String(dep).trim(),
      evSkor: evSkor ?? 0,
      depSkor: depSkor ?? 0,
      dakika: dakika || "Canlı",
      durumDetay: durumDetay || "Oynanıyor",
      kaynak
    });
  };

  const [scores365Res, livescoreRes, espnRes] = await Promise.allSettled([
    fetch("https://webws.365scores.com/web/games/current/?appTypeId=5&langId=1&timezoneName=Europe/Istanbul&userCountryId=21&sports=1", { headers }).then(r => r.ok ? r.json() : null),
    fetch("https://prod-public-api.livescore.com/v1/api/app/live/soccer/3.00?MD=1", { headers }).then(r => r.ok ? r.json() : null),
    fetch("https://site.web.api.espn.com/apis/v2/scoreboard/header?sport=soccer", { headers }).then(r => r.ok ? r.json() : null)
  ]);

  // 1. 365Scores (Tum dunya ligleri ve kupalari)
  if (scores365Res.status === "fulfilled" && scores365Res.value && Array.isArray(scores365Res.value.games)) {
    const compMap = {};
    for (const c of (scores365Res.value.competitions || [])) {
      compMap[c.id] = c.name || "";
    }
    for (const g of scores365Res.value.games) {
      if (g.statusGroup !== 3) continue; // 3 = Live / Oynaniyor
      const home = g.homeCompetitor || {};
      const away = g.awayCompetitor || {};
      const dak = g.gameTimeDisplay || g.shortStatusText || "Canlı";
      addMatch(
        `365_${g.id}`,
        compMap[g.competitionId] || g.competitionDisplayName || "Canlı Maç",
        home.name || home.symbolicName || "",
        away.name || away.symbolicName || "",
        home.score ?? 0,
        away.score ?? 0,
        dak,
        g.statusText || "Oynanıyor",
        "365Scores"
      );
    }
  }

  // 2. LiveScore Public Feed
  if (livescoreRes.status === "fulfilled" && livescoreRes.value && Array.isArray(livescoreRes.value.Stages)) {
    for (const stg of livescoreRes.value.Stages) {
      const ligAd = stg.Cnm ? `${stg.Cnm} - ${stg.Snm}` : (stg.Snm || "Canlı Maç");
      for (const ev of (stg.Events || [])) {
        const eps = String(ev.Eps || "");
        if (!eps || eps === "NS" || eps === "FT" || eps === "AET" || eps === "AP" || eps === "Canc." || eps === "Postp.") continue;
        const t1 = (ev.T1 && ev.T1[0]) || {};
        const t2 = (ev.T2 && ev.T2[0]) || {};
        addMatch(
          `ls_${ev.Eid}`,
          ligAd,
          t1.Nm || "",
          t2.Nm || "",
          ev.Tr1 ?? 0,
          ev.Tr2 ?? 0,
          eps === "HT" ? "İY" : eps,
          eps === "HT" ? "Devre Arası" : "Oynanıyor",
          "LiveScore"
        );
      }
    }
  }

  // 3. ESPN Global Header
  if (espnRes.status === "fulfilled" && espnRes.value && Array.isArray(espnRes.value.sports)) {
    for (const sp of espnRes.value.sports) {
      for (const lg of (sp.leagues || [])) {
        for (const ev of (lg.events || [])) {
          const fullSt = ev.fullStatus || {};
          const stType = fullSt.type || {};
          if ((stType.state || ev.status) !== "in") continue;
          const comps = ev.competitors || [];
          const home = comps.find(c => c.homeAway === "home") || comps[0] || {};
          const away = comps.find(c => c.homeAway === "away") || comps[1] || {};
          addMatch(
            `espn_${ev.id}`,
            lg.name || "Canlı Maç",
            home.shortDisplayName || home.displayName || home.name || "",
            away.shortDisplayName || away.displayName || away.name || "",
            home.score ?? 0,
            away.score ?? 0,
            fullSt.displayClock || stType.shortDetail || "Canlı",
            stType.detail || "Oynanıyor",
            "ESPN"
          );
        }
      }
    }
  }

  return res.status(200).json({
    updatedAt: new Date().toISOString(),
    count: liveMatches.length,
    matches: liveMatches
  });
};
