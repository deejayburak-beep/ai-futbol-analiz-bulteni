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

  function applyLiveNavIndicator(liveCount) {
    const count = Math.max(0, Number(liveCount) || 0);
    const links = document.querySelectorAll('a[href="canli.html"], a[href="/canli"]');
    links.forEach(a => {
      if (!a.dataset.origHtml) {
        a.dataset.origHtml = a.innerHTML;
        a.dataset.origClass = a.className;
      }
      if (count > 0) {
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
          '<span class="ml-0.5 px-1.5 py-0.2 rounded-full bg-rose-500 text-white text-[10px] font-extrabold leading-tight">' + count + '</span>';
      } else {
        a.innerHTML = a.dataset.origHtml;
        a.className = a.dataset.origClass;
        a.style.boxShadow = "";
      }
    });
  }

  function syncCanliExactCount(count) {
    const n = Math.max(0, Number(count) || 0);
    try {
      localStorage.setItem("live_pulse_cache_v1", JSON.stringify({ count: n, ts: Date.now() }));
    } catch (_) {}
    applyLiveNavIndicator(n);
  }

  function bindCanliPageObserver() {
    const el = document.getElementById("count-all");
    if (!el) return false;
    const readAndSync = function() {
      const n = parseInt(String(el.textContent || "").replace(/[^0-9]/g, ""), 10);
      if (!isNaN(n)) syncCanliExactCount(n);
    };
    readAndSync();
    const obs = new MutationObserver(readAndSync);
    obs.observe(el, { childList: true, characterData: true, subtree: true });
    return true;
  }

  async function fetchAccurateEspnLiveCount() {
    const liveIds = new Set();
    const slugs = new Set(["all", "bol.1", "arg.1", "bra.1", "col.1", "chi.1", "per.1", "ecu.1", "uru.1", "par.1", "mex.1", "usa.1", "tur.1", "eng.1", "esp.1", "ita.1", "ger.1", "fra.1"]);

    try {
      const resJson = await fetch("canli_veri.json?t=" + Math.floor(Date.now() / 60000));
      if (resJson.ok) {
        const d = await resJson.json();
        const list = Array.isArray(d) ? d : (Array.isArray(d && d.maclar) ? d.maclar : []);
        for (const m of list) {
          const sk = String((m && (m.sport_key || m.lig_kodu || m.league_slug || m.espn_slug)) || "").trim();
          if (sk && slugs.size < 28) slugs.add(sk);
        }
      }
    } catch (_) {}

    await Promise.all(Array.from(slugs).map(async function(slug) {
      try {
        const r = await fetch("https://site.api.espn.com/apis/site/v2/sports/soccer/" + encodeURIComponent(slug) + "/scoreboard");
        if (!r.ok) return;
        const j = await r.json();
        const events = Array.isArray(j && j.events) ? j.events : [];
        for (const ev of events) {
          const st = ev && ev.status && ev.status.type && ev.status.type.state;
          if (st === "in" && ev.id) liveIds.add(String(ev.id));
        }
      } catch (_) {}
    }));

    return liveIds.size;
  }

  async function refreshLiveNavPulse() {
    try {
      if (bindCanliPageObserver()) return;
      const cnt = await fetchAccurateEspnLiveCount();
      syncCanliExactCount(cnt);
    } catch (_) {}
  }

  if (typeof window !== "undefined") {
    const boot = function() {
      syncWatchlistBadge();
      try {
        const cached = JSON.parse(localStorage.getItem("live_pulse_cache_v1") || "null");
        if (cached && Date.now() - cached.ts < 60000) {
          applyLiveNavIndicator(cached.count);
        }
      } catch (_) {}
      refreshLiveNavPulse();
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", boot);
    } else {
      boot();
    }
    window.addEventListener("storage", function(e) {
      if (!e || e.key === "fav_matches_v1") syncWatchlistBadge();
      if (e && e.key === "live_pulse_cache_v1" && e.newValue) {
        try {
          const parsed = JSON.parse(e.newValue);
          if (parsed && typeof parsed.count === "number") applyLiveNavIndicator(parsed.count);
        } catch (_) {}
      }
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
    syncCanliExactCount,
    refreshLiveNavPulse
  };
})(window);
