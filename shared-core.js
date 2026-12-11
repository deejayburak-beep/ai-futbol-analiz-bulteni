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

  function isMatchCurrentlyLive(m) {
    if (!m || typeof m !== "object") return false;
    const st = String(m.durum || m.status || m.state || m.dakika || "").trim().toUpperCase();
    if (/^(FT|MS|AET|PEN|CANC|PST|POSTP|ABD|SUSP|NS|PRE|BITTI|BİTTİ|ERTELENDİ|İPTAL|SCHEDULED)/.test(st)) {
      return false;
    }
    if (m.is_live === true || m.isLive === true || m.canli === true) return true;
    return /^(1H|2H|HT|ET|BT|P|LIVE|IN_PLAY|INPLAY|1Y|2Y|İY|IY|DA|UZ|PEN\.|CANLI)/.test(st) || /^\d{1,3}['’+]?$/.test(st);
  }

  function applyLiveNavIndicator(liveCount) {
    const links = document.querySelectorAll('a[href="canli.html"], a[href="/canli"]');
    links.forEach(a => {
      if (!a.dataset.origHtml) {
        a.dataset.origHtml = a.innerHTML;
        a.dataset.origClass = a.className;
      }
      if (liveCount > 0) {
        const isCurrentPage = /canli(\.html)?$/i.test(window.location.pathname) || a.className.includes("border-emerald-500");
        if (!isCurrentPage) {
          a.className = a.dataset.origClass
            .replace("border-slate-700/80", "border-rose-500/80")
            .replace("bg-slate-900/90", "bg-rose-950/60")
            .replace("text-slate-200", "text-rose-100");
          a.style.boxShadow = "0 0 16px rgba(244, 63, 94, 0.35)";
        }
        a.innerHTML =
          '<span class="relative flex h-2.5 w-2.5 shrink-0">' +
            '<span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-rose-400 opacity-90"></span>' +
            '<span class="relative inline-flex rounded-full h-2.5 w-2.5 bg-rose-500"></span>' +
          '</span>' +
          '<span>Canlı</span>' +
          '<span class="ml-0.5 px-1.5 py-0.2 rounded-full bg-rose-500 text-white text-[10px] font-extrabold leading-tight">' + liveCount + '</span>';
      } else {
        a.innerHTML = a.dataset.origHtml;
        a.className = a.dataset.origClass;
        a.style.boxShadow = "";
      }
    });
  }

  async function fetchEspnLiveCount() {
    try {
      const res = await fetch("https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard");
      if (!res.ok) return 0;
      const d = await res.json();
      const events = Array.isArray(d && d.events) ? d.events : [];
      let cnt = 0;
      for (const ev of events) {
        const state = ev && ev.status && ev.status.type && ev.status.type.state;
        if (state === "in") cnt++;
      }
      return cnt;
    } catch (_) {
      return 0;
    }
  }

  async function refreshLiveNavPulse() {
    try {
      let liveCount = 0;
      const bucket = Math.floor(Date.now() / 30000);
      const res = await fetch("canli_veri.json?t=" + bucket).catch(() => null);
      if (res && res.ok) {
        const data = await res.json();
        const list = Array.isArray(data) ? data : (Array.isArray(data.maclar) ? data.maclar : (Array.isArray(data.matches) ? data.matches : []));
        liveCount = list.filter(isMatchCurrentlyLive).length;
      }
      if (liveCount === 0) {
        liveCount = await fetchEspnLiveCount();
      }
      applyLiveNavIndicator(liveCount);
    } catch (_) {}
  }

  if (typeof window !== "undefined") {
    const boot = function() {
      syncWatchlistBadge();
      refreshLiveNavPulse();
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", boot);
    } else {
      boot();
    }
    window.addEventListener("storage", function(e) {
      if (!e || e.key === "fav_matches_v1") syncWatchlistBadge();
    });
    setInterval(refreshLiveNavPulse, 45000);
  }

  global.MacAnalizCore = {
    normStr,
    isWomenCategory,
    formatWomenLeagueLabel,
    getCacheBucket,
    syncWatchlistBadge,
    applyLiveNavIndicator,
    refreshLiveNavPulse
  };
})(window);
