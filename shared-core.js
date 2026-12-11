(function(global) {
  "use strict";

  const WORKER_SCORE_URL = "https://canli-skor-api.deejayburak.workers.dev";
  const CACHE_KEY = "live_pulse_cache_v2";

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

  function ensurePulseStyle() {
    if (document.getElementById("live-nav-aura-style")) return;
    const st = document.createElement("style");
    st.id = "live-nav-aura-style";
    st.textContent =
      "@keyframes liveBtnAuraLeak {" +
      "  0%, 100% { opacity: 0.25; transform: scale(0.97); box-shadow: 0 0 8px 1px rgba(244, 63, 94, 0.35); }" +
      "  50% { opacity: 0.95; transform: scale(1.04); box-shadow: 0 0 22px 6px rgba(244, 63, 94, 0.72); }" +
      "}" +
      ".live-nav-aura-ring { animation: liveBtnAuraLeak 1.8s ease-in-out infinite; }";
    document.head.appendChild(st);
  }

  function applyLiveNavIndicator(liveCount) {
    const count = Math.max(0, Number(liveCount) || 0);
    const links = document.querySelectorAll('a[href="canli.html"], a[href="/canli"]');
    if (!links.length) return;
    ensurePulseStyle();

    links.forEach(a => {
      if (!a.dataset.origHtml) {
        a.dataset.origHtml = a.innerHTML;
        a.dataset.origClass = a.className;
      }
      if (count > 0) {
        const isCurrentPage = /canli(\.html)?$/i.test(window.location.pathname) || a.dataset.origClass.includes("border-emerald-500");
        const baseCls = isCurrentPage
          ? a.dataset.origClass
          : a.dataset.origClass
              .replace("border-slate-700/80", "border-rose-500/80")
              .replace("bg-slate-900/90", "bg-rose-950/55")
              .replace("text-slate-200", "text-white");
        a.className = baseCls + " relative overflow-visible";
        a.innerHTML =
          '<span aria-hidden="true" class="live-nav-aura-ring pointer-events-none absolute -inset-1 rounded-xl bg-rose-500/30 blur-sm -z-10"></span>' +
          '<span class="relative flex h-2.5 w-2.5 shrink-0">' +
            '<span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-rose-400 opacity-90"></span>' +
            '<span class="relative inline-flex rounded-full h-2.5 w-2.5 bg-rose-500"></span>' +
          '</span>' +
          '<span class="relative">Canlı</span>' +
          '<span class="relative ml-0.5 px-1.5 py-0.2 rounded-full bg-emerald-500 text-slate-950 text-[10px] font-extrabold leading-tight shadow-sm">' + count + '</span>';
      } else {
        a.innerHTML = a.dataset.origHtml;
        a.className = a.dataset.origClass;
      }
    });
  }

  function saveAndApplyCount(count) {
    const n = Math.max(0, Number(count) || 0);
    try {
      localStorage.setItem(CACHE_KEY, JSON.stringify({ count: n, ts: Date.now() }));
    } catch (_) {}
    applyLiveNavIndicator(n);
  }

  function bindCanliPageObserver() {
    const el = document.getElementById("count-all");
    if (!el) return false;
    const readAndSync = function() {
      const n = parseInt(String(el.textContent || "").replace(/[^0-9]/g, ""), 10);
      if (!isNaN(n)) saveAndApplyCount(n);
    };
    readAndSync();
    const obs = new MutationObserver(readAndSync);
    obs.observe(el, { childList: true, characterData: true, subtree: true });
    return true;
  }

  async function refreshLiveNavPulse() {
    try {
      if (bindCanliPageObserver()) return;
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 4500);
      const res = await fetch(WORKER_SCORE_URL + "?t=" + Date.now(), { cache: "no-store", signal: ctrl.signal });
      clearTimeout(timer);
      if (!res.ok) return;
      const data = await res.json();
      const matches = Array.isArray(data && data.matches) ? data.matches : (Array.isArray(data) ? data : []);
      saveAndApplyCount(matches.length);
    } catch (_) {}
  }

  if (typeof window !== "undefined") {
    const boot = function() {
      syncWatchlistBadge();
      try {
        const cached = JSON.parse(localStorage.getItem(CACHE_KEY) || "null");
        if (cached && Date.now() - cached.ts < 120000) {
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
      if (e && e.key === CACHE_KEY && e.newValue) {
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
    refreshLiveNavPulse
  };
})(window);
