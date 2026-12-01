export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Cache-Control", "s-maxage=30, stale-while-revalidate=30");

  const now = new Date();
  // Turkiye saati (UTC+3) bazli YYYYMMDD tarih formati
  const trTime = new Date(now.getTime() + 3 * 60 * 60 * 1000);
  const yyyy = trTime.getUTCFullYear();
  const mm = String(trTime.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(trTime.getUTCDate()).padStart(2, "0");
  const todayStr = `${yyyy}${mm}${dd}`;

  const headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*"
  };

  const seen = new Set();
  const liveMatches = [];

  const addMatch = (id, lig, ev, dep, evSkor, depSkor, dakika, durumDetay, kaynak) => {
    if (!ev || !dep) return;
    const key = `${ev.toLowerCase().trim().slice(0, 8)}|${dep.toLowerCase().trim().slice(0, 8)}`;
    if (seen.has(key)) return;
    seen.add(key);
    liveMatches.push({
      id: String(id || key),
      lig: lig || "Canlı Maç",
      ev: ev.trim(),
      dep: dep.trim(),
      evSkor: evSkor ?? 0,
      depSkor: depSkor ?? 0,
      dakika: dakika || "Canlı",
      durumDetay: durumDetay || "Oynanıyor",
      kaynak
    });
  };

  const [fotmobRes, sofascoreRes, espnRes] = await Promise.allSettled([
    fetch(`https://www.fotmob.com/api/matches?date=${todayStr}`, { headers }).then(r => r.ok ? r.json() : null),
    fetch("https://api.sofascore.com/api/v1/sport/football/events/live", { headers }).then(r => r.ok ? r.json() : null),
    fetch("https://site.web.api.espn.com/apis/v2/scoreboard/header?sport=soccer", { headers }).then(r => r.ok ? r.json() : null)
  ]);

  // 1. FotMob (Tum dunya ligleri)
  if (fotmobRes.status === "fulfilled" && fotmobRes.value && Array.isArray(fotmobRes.value.leagues)) {
    for (const lg of fotmobRes.value.leagues) {
      const ligAd = lg.ccode ? `${lg.ccode} - ${lg.name}` : (lg.name || "Canlı Maç");
      for (const m of (lg.matches || [])) {
        const st = m.status || {};
        if (!st.started || st.finished || st.cancelled) continue;
        const dak = (st.liveTime && st.liveTime.short) || (st.reason && st.reason.short) || "Canlı";
        const detay = (st.liveTime && st.liveTime.long) || (st.reason && st.reason.long) || "Oynanıyor";
        addMatch(
          `fm_${m.id}`,
          ligAd,
          (m.home && (m.home.name || m.home.shortName)) || "",
          (m.away && (m.away.name || m.away.shortName)) || "",
          m.home ? m.home.score : 0,
          m.away ? m.away.score : 0,
          dak,
          detay,
          "FotMob"
        );
      }
    }
  }

  // 2. Sofascore (Tum dunya canli etkinlikleri)
  if (sofascoreRes.status === "fulfilled" && sofascoreRes.value && Array.isArray(sofascoreRes.value.events)) {
    for (const ev of sofascoreRes.value.events) {
      const cat = (ev.tournament && ev.tournament.category && ev.tournament.category.name) || "";
      const trn = (ev.tournament && ev.tournament.name) || "";
      const ligAd = cat && trn ? `${cat} - ${trn}` : (trn || "Canlı Maç");
      const stDesc = (ev.status && ev.status.description) || "Canlı";
      let dak = stDesc;
      if (stDesc === "Halftime") dak = "İY";
      else if (ev.time && ev.time.currentPeriodStartTimestamp) {
        const elapsed = Math.floor((Date.now() / 1000 - ev.time.currentPeriodStartTimestamp) / 60);
        if (stDesc.includes("1st") && elapsed >= 0) dak = `${Math.min(elapsed + 1, 45)}'`;
        else if (stDesc.includes("2nd") && elapsed >= 0) dak = `${Math.min(45 + elapsed + 1, 90)}'`;
      }
      addMatch(
        `ss_${ev.id}`,
        ligAd,
        (ev.homeTeam && (ev.homeTeam.name || ev.homeTeam.shortName)) || "",
        (ev.awayTeam && (ev.awayTeam.name || ev.awayTeam.shortName)) || "",
        ev.homeScore ? ev.homeScore.current : 0,
        ev.awayScore ? ev.awayScore.current : 0,
        dak,
        stDesc,
        "Sofascore"
      );
    }
  }

  // 3. ESPN yedek akis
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

  res.status(200).json({
    updatedAt: new Date().toISOString(),
    count: liveMatches.length,
    matches: liveMatches
  });
}
