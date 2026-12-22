(function(global) {
  "use strict";

  const WORKER_SCORE_URL = "https://canli-skor-api.deejayburak.workers.dev";
  const CACHE_KEY = "live_pulse_cache_v3";
  let cachedCatalogSlugs = null;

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
      "  0%, 100% { opacity: 0.15; box-shadow: 0 0 4px 0px rgba(244, 63, 94, 0.25); }" +
      "  50% { opacity: 0.55; box-shadow: 0 0 10px 1px rgba(244, 63, 94, 0.42); }" +
      "}" +
      ".live-nav-aura-ring { animation: liveBtnAuraLeak 2.2s ease-in-out infinite; }";
    document.head.appendChild(st);
  }

  function applyLiveNavIndicator(liveCount) {
    const count = Math.max(0, Number(liveCount) || 0);
    const links = document.querySelectorAll('a[href="canli.html"], a[href="/canli.html"], a[href="/canli"]');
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
              .replace("border-slate-700/80", "border-rose-500/65")
              .replace("bg-slate-900/90", "bg-rose-950/35")
              .replace("text-slate-200", "text-white");
        a.className = baseCls + " relative overflow-visible";
        a.innerHTML =
          '<span aria-hidden="true" class="live-nav-aura-ring pointer-events-none absolute inset-0 rounded-xl bg-rose-500/15 blur-[2px] z-0"></span>' +
          '<span class="relative z-10 flex h-2 w-2 shrink-0">' +
            '<span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-rose-400 opacity-85"></span>' +
            '<span class="relative inline-flex rounded-full h-2 w-2 bg-rose-500"></span>' +
          '</span>' +
          '<span class="relative z-10">Canl\u0131</span>' +
          '<span class="relative z-10 ml-0.5 px-1.5 py-0.2 rounded-full bg-emerald-500 text-white text-[10px] font-extrabold leading-tight">' + count + '</span>';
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

  async function getCatalogSlugs() {
    if (Array.isArray(cachedCatalogSlugs)) return cachedCatalogSlugs;
    const slugSet = new Set(["all"]);
    try {
      const res = await fetch("api_futbol_katalogu.json?b=" + getCacheBucket(5));
      if (res.ok) {
        const cat = await res.json();
        const walk = function(node) {
          if (!node || typeof node !== "object") return;
          if (Array.isArray(node)) {
            node.forEach(walk);
            return;
          }
          for (const k of Object.keys(node)) {
            const v = node[k];
            if (typeof v === "string" && /^[a-z]{2,4}\.[a-z0-9._-]+$/i.test(v)) {
              slugSet.add(v.toLowerCase());
            } else if (/^[a-z]{2,4}\.[a-z0-9._-]+$/i.test(k)) {
              slugSet.add(k.toLowerCase());
            }
            if (v && typeof v === "object") walk(v);
          }
        };
        walk(cat);
      }
    } catch (_) {}
    cachedCatalogSlugs = Array.from(slugSet);
    return cachedCatalogSlugs;
  }

  window.SHARED_ESPN_SLUGS = ["all", "arg.1", "aus.1", "aus.w.1", "aut.1", "bel.1", "bol.1", "bra.1", "bra.2", "caf.nations", "chi.1", "chn.1", "col.1", "crc.1", "cze.1", "den.1", "ecu.1", "eng.1", "eng.2", "eng.3", "eng.4", "eng.fa", "eng.league_cup", "eng.trophy", "eng.w.1", "eng.w.fa", "esp.1", "esp.2", "esp.copa_del_rey", "esp.w.1", "fifa.cwc", "fifa.friendly", "fifa.friendly.w", "fifa.world", "fifa.worldq.conmebol", "fifa.worldq.uefa", "fifa.wwc", "fin.1", "fra.1", "fra.2", "fra.coupe_de_france", "fra.w.1", "ger.1", "ger.2", "ger.dfb_pokal", "gre.1", "gua.1", "hon.1", "irl.1", "ita.1", "ita.2", "ita.coppa_italia", "jpn.1", "ksa.1", "mex.1", "mex.w.1", "ned.1", "ned.2", "ned.cup", "ned.w.1", "nor.1", "par.1", "per.1", "por.1", "por.taca.portugal", "rus.1", "sco.1", "sco.2", "sui.1", "swe.1", "swe.2", "tur.1", "tur.2", "uefa.champions", "uefa.champions_qual", "uefa.euro", "uefa.europa", "uefa.europa.conf", "uefa.euroq", "uefa.nations", "uefa.wchampions", "uru.1", "usa.1", "usa.ncaa.m.1", "usa.ncaa.w.1", "usa.nwsl", "ven.1"];

  async function fetchCombinedLiveCount() {
    const matchKeys = new Set();

    // 1. Worker akisi
    const workerTask = (async function() {
      try {
        const ctrl = new AbortController();
        const t = setTimeout(() => ctrl.abort(), 4000);
        const r = await fetch(WORKER_SCORE_URL + "?t=" + Date.now(), { cache: "no-store", signal: ctrl.signal });
        clearTimeout(t);
        if (!r.ok) return;
        const d = await r.json();
        const list = Array.isArray(d && d.matches) ? d.matches : (Array.isArray(d) ? d : []);
        for (const m of list) {
          const hk = normStr(m && (m.ev_sahibi || m.home));
          const ak = normStr(m && (m.deplasman || m.away));
          if (hk && ak) matchKeys.add(hk + "_vs_" + ak);
        }
      } catch (_) {}
    })();

    // 2. ESPN genel futbol scoreboard uzerinden canli maclar (400 veren gecersiz slug taramasi olmadan)
    const espnTask = (async function() {
      try {
        const slugs = window.SHARED_ESPN_SLUGS || ["all", "arg.1", "aus.1", "aus.w.1", "aut.1", "bel.1", "bol.1", "bra.1", "bra.2", "caf.nations", "chi.1", "chn.1", "col.1", "crc.1", "cze.1", "den.1", "ecu.1", "eng.1", "eng.2", "eng.3", "eng.4", "eng.fa", "eng.league_cup", "eng.trophy", "eng.w.1", "eng.w.fa", "esp.1", "esp.2", "esp.copa_del_rey", "esp.w.1", "fifa.cwc", "fifa.friendly", "fifa.friendly.w", "fifa.world", "fifa.worldq.conmebol", "fifa.worldq.uefa", "fifa.wwc", "fin.1", "fra.1", "fra.2", "fra.coupe_de_france", "fra.w.1", "ger.1", "ger.2", "ger.dfb_pokal", "gre.1", "gua.1", "hon.1", "irl.1", "ita.1", "ita.2", "ita.coppa_italia", "jpn.1", "ksa.1", "mex.1", "mex.w.1", "ned.1", "ned.2", "ned.cup", "ned.w.1", "nor.1", "par.1", "per.1", "por.1", "por.taca.portugal", "rus.1", "sco.1", "sco.2", "sui.1", "swe.1", "swe.2", "tur.1", "tur.2", "uefa.champions", "uefa.champions_qual", "uefa.euro", "uefa.europa", "uefa.europa.conf", "uefa.euroq", "uefa.nations", "uefa.wchampions", "uru.1", "usa.1", "usa.ncaa.m.1", "usa.ncaa.w.1", "usa.nwsl", "ven.1"];
        const batchSize = 15;
        for (let i = 0; i < slugs.length; i += batchSize) {
          const slice = slugs.slice(i, i + batchSize);
          await Promise.all(slice.map(async function(slug) {
            try {
              const r = await fetch("https://site.web.api.espn.com/apis/site/v2/sports/soccer/" + encodeURIComponent(slug) + "/scoreboard");
              if (!r.ok) return;
              const j = await r.json();
              const events = Array.isArray(j && j.events) ? j.events : [];
              for (const ev of events) {
                const comp = (ev.competitions || [{}])[0];
                const st = (comp.status && comp.status.type && comp.status.type.state) || (ev && ev.status && ev.status.type && ev.status.type.state);
                if (st !== "in") continue;
                const comps = comp.competitors || [];
                const h = comps.find(c => c.homeAway === "home") || comps[0] || {};
                const a = comps.find(c => c.homeAway === "away") || comps[1] || {};
                const hk = normStr((h.team || {}).displayName || (h.team || {}).shortDisplayName);
                const ak = normStr((a.team || {}).displayName || (a.team || {}).shortDisplayName);
                if (hk && ak) matchKeys.add(hk + "_vs_" + ak);
              }
            } catch (_) {}
          }));
        }
      } catch (_) {}
    })();

    await Promise.all([workerTask, espnTask]);
    return matchKeys.size;
  }

  async function refreshLiveNavPulse() {
    try {
      if (bindCanliPageObserver()) return;
      const cnt = await fetchCombinedLiveCount();
      saveAndApplyCount(cnt);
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
    setInterval(refreshLiveNavPulse, 60000);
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
