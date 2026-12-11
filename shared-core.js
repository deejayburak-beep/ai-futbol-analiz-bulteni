(function(global) {
  "use strict";

  function normStr(s) {
    return String(s || "")
      .toLowerCase()
      .replace(/ı/g, "i")
      .replace(/İ/g, "i")
      .replace(/ğ/g, "g")
      .replace(/ü/g, "u")
      .replace(/ş/g, "s")
      .replace(/ö/g, "o")
      .replace(/ç/g, "c")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-z0-9]+/g, " ")
      .trim();
  }

  function isWomenCategory(str) {
    const s = String(str || "");
    return /(?:^|[_.-])w(?:[_.-]|$)|\b(women|women's|womens|wsl|nwsl|femenil|femminile|f[eé]minine|frauen|vrouwen|damallsvenskan|kadin|kadın|bayan)\b/i.test(s);
  }

  function formatWomenLeagueLabel(ligName, sportKey) {
    const s = String(ligName || "").trim();
    if (!s) return s;
    const probe = `${s} ${sportKey || ""}`;
    if (!isWomenCategory(probe) || /kad[iı]n/i.test(s)) return s;
    const isCup = /\b(cup|kupa|kupası|beker|pokal|coupe|copa|coppa|trophy|shield)\b/i.test(s);
    return isCup ? `${s} (Kadınlar Kupası)` : `${s} (Kadınlar)`;
  }

  function getCacheBucket(minutes) {
    const ms = Math.max(1, Number(minutes) || 5) * 60000;
    return Math.floor(Date.now() / ms);
  }

  function syncWatchlistBadge() {
    try {
      const raw = JSON.parse(localStorage.getItem("fav_matches_v1") || "[]");
      const cnt = Array.isArray(raw) ? raw.length : 0;
      const el = document.getElementById("nav-fav-count");
      if (el) el.textContent = String(cnt);
    } catch (_) {}
  }

  if (typeof window !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", syncWatchlistBadge);
    } else {
      syncWatchlistBadge();
    }
    window.addEventListener("storage", function(e) {
      if (!e || e.key === "fav_matches_v1") syncWatchlistBadge();
    });
  }

  global.MacAnalizCore = {
    normStr,
    isWomenCategory,
    formatWomenLeagueLabel,
    getCacheBucket,
    syncWatchlistBadge
  };
})(window);
