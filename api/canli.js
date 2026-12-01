module.exports = async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Cache-Control", "s-maxage=25, stale-while-revalidate=25");

  const now = new Date();
  const trTime = new Date(now.getTime() + 3 * 60 * 60 * 1000);
  const yyyy = trTime.getUTCFullYear();
  const mm = String(trTime.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(trTime.getUTCDate()).padStart(2, "0");
  const todayCompact = `${yyyy}${mm}${dd}`;
  const todayDash = `${yyyy}-${mm}-${dd}`;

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

  const bbcUrl = `https://web-cdn.api.bbci.co.uk/wc-poll-data/container/sport-data-scores-fixtures?selectedEndDate=${todayDash}&selectedStartDate=${todayDash}&todayDate=${todayDash}&urn=urn%3Abbc%3Asportsdata%3Afootball%3Atournament-collection%3Acollated&useSdApi=false`;

  const [espnAllRes, espnHeaderRes, bbcRes] = await Promise.allSettled([
    fetch(`https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates=${todayCompact}`, { headers }).then(r => r.ok ? r.json() : null),
    fetch("https://site.web.api.espn.com/apis/v2/scoreboard/header?sport=soccer", { headers }).then(r => r.ok ? r.json() : null),
    fetch(bbcUrl, { headers }).then(r => r.ok ? r.json() : null)
  ]);

  // 1. ESPN All Leagues (Dunya geneli tum ligler)
  if (espnAllRes.status === "fulfilled" && espnAllRes.value && Array.isArray(espnAllRes.value.events)) {
    for (const ev of espnAllRes.value.events) {
      const comp = (ev.competitions && ev.competitions[0]) || {};
      const statusObj = comp.status || ev.status || {};
      const stType = statusObj.type || {};
      if (stType.state !== "in") continue;
      const comps = comp.competitors || [];
      const home = comps.find(c => c.homeAway === "home") || comps[0] || {};
      const away = comps.find(c => c.homeAway === "away") || comps[1] || {};
      const ligAd = (ev.league && ev.league.name) ||
                    (ev.season && ev.season.slug ? ev.season.slug.replace(/-/g, " ").toUpperCase() : "") ||
                    "Canlı Maç";
      addMatch(
        `espn_${ev.id}`,
        ligAd,
        (home.team && (home.team.shortDisplayName || home.team.displayName)) || "",
        (away.team && (away.team.shortDisplayName || away.team.displayName)) || "",
        home.score ?? 0,
        away.score ?? 0,
        statusObj.displayClock || stType.shortDetail || "Canlı",
        stType.detail || "Oynanıyor",
        "ESPN"
      );
    }
  }

  // 2. ESPN Global Header
  if (espnHeaderRes.status === "fulfilled" && espnHeaderRes.value && Array.isArray(espnHeaderRes.value.sports)) {
    for (const sp of espnHeaderRes.value.sports) {
      for (const lg of (sp.leagues || [])) {
        for (const ev of (lg.events || [])) {
          const fullSt = ev.fullStatus || {};
          const stType = fullSt.type || {};
          if ((stType.state || ev.status) !== "in") continue;
          const comps = ev.competitors || [];
          const home = comps.find(c => c.homeAway === "home") || comps[0] || {};
          const away = comps.find(c => c.homeAway === "away") || comps[1] || {};
          addMatch(
            `espnh_${ev.id}`,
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

  // 3. BBC Sport Live Scores
  if (bbcRes.status === "fulfilled" && bbcRes.value && Array.isArray(bbcRes.value.eventGroups)) {
    for (const grp of bbcRes.value.eventGroups) {
      const baseLig = grp.displayLabel || "Canlı Maç";
      for (const sg of (grp.secondaryGroups || [])) {
        const ligAd = sg.displayLabel ? `${baseLig} - ${sg.displayLabel}` : baseLig;
        for (const ev of (sg.events || [])) {
          if (ev.status !== "LIVE") continue;
          const home = ev.home || {};
          const away = ev.away || {};
          const prog = ev.eventProgress || {};
          addMatch(
            `bbc_${ev.id}`,
            ligAd,
            home.fullName || home.shortName || "",
            away.fullName || away.shortName || "",
            home.score ?? 0,
            away.score ?? 0,
            prog.period === "HALF_TIME" ? "İY" : (prog.minutesElapsed ? `${prog.minutesElapsed}'` : "Canlı"),
            prog.period || "Oynanıyor",
            "BBC Sport"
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
