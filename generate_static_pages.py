import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

ROOT = Path(".")
BASE_URL = "https://futbolanalizai.com"

STATS_FILE = ROOT / "takim_istatistikleri.json"
STANDINGS_FILE = ROOT / "lig_puan_durumlari.json"
FIXTURES_FILE = ROOT / "lig_fiksturleri.json"
ESPN_PAST_FILE = ROOT / "espn_gecmis_istatistikler.json"
SITEMAP_FILE = ROOT / "sitemap.xml"
TEAMS_DIR = ROOT / "takimlar"
LEAGUES_DIR = ROOT / "ligler"

EXCLUDED_KEY_SUBSTRINGS = (
    "women",
    "brazil",
    "saudi_arabia",
    "nations_league",
    "euro_qualification",
    "european_championship",
    "liga3",
    "league1",
    "league2",
    "cup",
    "pokal",
    "trophy",
    "qualifying",
    "qualification",
)

ALLOWED_KEY_SUBSTRINGS = (
    "england_premier",
    "england_championship",
    "spain_la_liga",
    "spain_segunda_division",
    "france_ligue_one",
    "france_ligue_two",
    "germany_bundesliga",
    "germany_bundesliga2",
    "turkey_super_lig",
    "turkey_1_lig",
    "italy_serie_a",
    "italy_serie_b",
    "netherlands_eredivisie",
    "netherlands_eerste_divisie",
    "portugal_primeira_liga",
    "portugal_liga_portugal_2",
    "belgium_first_div",
    "belgium_challenger_pro",
    "scotland_premiership",
    "scotland_championship",
    "austria_bundesliga",
    "austria_2_liga",
    "switzerland_superleague",
    "switzerland_challenge_league",
    "greece_super_league",
    "greece_super_league_2",
    "croatia_hnl",
    "croatia_prva_nl",
    "czech_liga",
    "czech_fnl",
    "poland_ekstraklasa",
    "poland_i_liga",
    "denmark_superliga",
    "denmark_1st_division",
    "norway_eliteserien",
    "norway_obos_ligaen",
    "sweden_allsvenskan",
    "sweden_superettan",
    "uefa_champs_league",
    "uefa_europa_league",
    "uefa_europa_conference_league",
)

TR_LEAGUE_LABELS = {
    "soccer_turkey_super_league": ("Türkiye", "Süper Lig"),
    "soccer_turkey_1_lig": ("Türkiye", "1. Lig"),
    "soccer_england_premier_league": ("İngiltere", "Premier League"),
    "soccer_england_championship": ("İngiltere", "Championship"),
    "soccer_spain_la_liga": ("İspanya", "La Liga"),
    "soccer_spain_segunda_division": ("İspanya", "La Liga 2"),
    "soccer_france_ligue_one": ("Fransa", "Ligue 1"),
    "soccer_france_ligue_two": ("Fransa", "Ligue 2"),
    "soccer_germany_bundesliga": ("Almanya", "Bundesliga"),
    "soccer_germany_bundesliga2": ("Almanya", "2. Bundesliga"),
    "soccer_italy_serie_a": ("İtalya", "Serie A"),
    "soccer_italy_serie_b": ("İtalya", "Serie B"),
    "soccer_netherlands_eredivisie": ("Hollanda", "Eredivisie"),
    "soccer_portugal_primeira_liga": ("Portekiz", "Primeira Liga"),
    "soccer_belgium_first_div": ("Belçika", "Pro League"),
    "soccer_austria_bundesliga": ("Avusturya", "Bundesliga"),
    "soccer_switzerland_superleague": ("İsviçre", "Super League"),
    "soccer_greece_super_league": ("Yunanistan", "Super League"),
    "soccer_poland_ekstraklasa": ("Polonya", "Ekstraklasa"),
    "soccer_denmark_superliga": ("Danimarka", "Superliga"),
    "soccer_norway_eliteserien": ("Norveç", "Eliteserien"),
    "soccer_sweden_allsvenskan": ("İsveç", "Allsvenskan"),
    "soccer_sweden_superettan": ("İsveç", "Superettan"),
    "soccer_uefa_champs_league": ("UEFA", "Şampiyonlar Ligi"),
    "soccer_uefa_europa_league": ("UEFA", "Avrupa Ligi"),
    "soccer_uefa_europa_conference_league": ("UEFA", "Konferans Ligi"),
}


def slugify_tr(text: str) -> str:
    s = str(text or "").strip().lower().replace("\u0307", "")
    tr_map = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u"})
    s = s.translate(tr_map)
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def league_slug(sport_key: str) -> str:
    s = str(sport_key or "").strip().lower()
    if s.startswith("soccer_"):
        s = s[7:]
    return slugify_tr(s)


def is_target_league(sport_key: str) -> bool:
    k = str(sport_key or "").strip().lower()
    if not k:
        return False
    if any(bad in k for bad in EXCLUDED_KEY_SUBSTRINGS):
        return False
    return any(good in k for good in ALLOWED_KEY_SUBSTRINGS)


def format_dt(raw_dt: str) -> str:
    s = str(raw_dt or "").strip()
    if not s:
        return ""
    for fmt in (None, "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            if fmt is None:
                dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
                return dt.strftime("%d.%m.%Y %H:%M")
            dt = datetime.strptime(s, fmt)
            return dt.strftime("%d.%m.%Y %H:%M" if "%H" in fmt else "%d.%m.%Y")
        except ValueError:
            continue
    return s


def fmt_num(val, suffix: str = "", decimals: int = 2) -> str:
    if val is None or val == "":
        return "—"
    try:
        num = float(val)
        if num.is_integer() and decimals == 0:
            return f"{int(num)}{suffix}"
        return f"{num:.{decimals}f}{suffix}"
    except (TypeError, ValueError):
        return f"{html.escape(str(val))}{suffix}"


def shell_layout(
    *,
    title: str,
    description: str,
    canonical_url: str,
    active_nav: str,
    breadcrumb_html: str,
    main_html: str,
    schema_obj: dict,
) -> str:
    nav_items = [
        ("bulten", "/index.html", "⚽ Maç Bülteni"),
        ("ligler", "/ligler.html", "🏆 Ligler"),
        ("canli", "/canli.html", "🔴 Canlı"),
        ("takimlar", "/takimlar.html", "📊 Takımlar"),
        ("haberler", "/haberler.html", "📰 Haberler"),
        ("asistan", "/asistan.html", "🤖 AI Asistan"),
    ]
    nav_links = []
    for key, href, label in nav_items:
        is_act = key == active_nav
        cls = (
            "inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-bold "
            "border border-emerald-500/70 bg-emerald-500/15 text-emerald-300 transition whitespace-nowrap shrink-0"
            if is_act
            else "inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-bold "
            "border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white transition whitespace-nowrap shrink-0"
        )
        nav_links.append(f'        <a href="{href}" class="{cls}">{label}</a>')

    schema_json = json.dumps(schema_obj, ensure_ascii=False, indent=2)
    nav_block = "\n".join(nav_links)

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title)}</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <link rel="icon" type="image/svg+xml" href="/icons/takimlar.svg" />
  <link rel="icon" type="image/png" href="/assets/match-data-badge.png" />
  <link rel="apple-touch-icon" href="/assets/match-data-badge.png" />
  <style>
    html {{ scrollbar-gutter: stable; }}
    html, body {{ max-width: 100%; overflow-x: hidden; }}
    @media (max-width: 640px) {{
      header nav a {{ padding-left: 0.4rem; padding-right: 0.4rem; font-size: 11px; }}
    }}
  </style>
  <meta name="description" content="{html.escape(description)}" />
  <link rel="canonical" href="{canonical_url}" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="AI Futbol &amp; İstatistik Analiz Bülteni" />
  <meta property="og:title" content="{html.escape(title)}" />
  <meta property="og:description" content="{html.escape(description)}" />
  <meta property="og:url" content="{canonical_url}" />
  <meta property="og:image" content="{BASE_URL}/assets/match-data-banner.jpg" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{html.escape(title)}" />
  <meta name="twitter:description" content="{html.escape(description)}" />
  <meta name="twitter:image" content="{BASE_URL}/assets/match-data-banner.jpg" />
  <script type="application/ld+json">
{schema_json}
  </script>
</head>
<body class="bg-[#060913] text-slate-100 min-h-screen flex flex-col">
  <header class="sticky top-0 z-40 w-full border-b border-slate-800/80 bg-[#080c1a]/95 backdrop-blur">
    <div class="max-w-[1600px] mx-auto px-3 sm:px-6 py-3 sm:py-3.5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3 lg:gap-4">
      <a href="/index.html" class="flex items-center sm:items-start gap-2.5 min-w-0">
        <img src="/assets/match-data-badge.png" alt="Match Data Pro" class="w-10 h-10 sm:w-11 sm:h-11 rounded-full object-cover border-2 border-emerald-400/80 shadow-[0_0_14px_rgba(16,185,129,0.45)] shrink-0">
        <div class="flex flex-col">
          <span class="text-base sm:text-lg font-extrabold tracking-tight text-white leading-tight break-words">AI Futbol &amp; İstatistik Analiz Bülteni</span>
          <span class="text-[11px] sm:text-xs text-slate-400 font-medium leading-snug break-words">Poisson Gol Modeli • Beklenen Gol (xG) &amp; İstatistiksel Olasılık Analizi</span>
        </div>
      </a>
      <nav class="grid grid-cols-3 sm:flex sm:flex-wrap items-center lg:justify-end gap-1.5 w-full lg:w-auto">
{nav_block}
      </nav>
    </div>
  </header>

  <main class="max-w-6xl w-full mx-auto px-4 py-6 flex-1 space-y-6">
    <nav aria-label="Breadcrumb" class="text-xs text-slate-400 flex items-center gap-2 flex-wrap">
      {breadcrumb_html}
    </nav>
{main_html}
  </main>

  <footer id="site-legal-footer" class="border-t border-slate-800/80 bg-[#080c1a]/90 mt-8">
    <div class="max-w-[1600px] mx-auto px-4 py-5 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-400">
      <div class="text-center sm:text-left">
        <span>(c) 2026 Futbol Analiz AI</span>
        <span class="hidden md:inline text-slate-600 mx-1.5">|</span>
        <span class="block md:inline text-[11px] text-slate-500">Yalnızca istatistiksel bilgilendirme amaçlıdır, bahis hizmeti sunulmaz.</span>
      </div>
      <nav aria-label="Yasal Sayfalar" class="flex flex-wrap items-center justify-center gap-x-2.5 gap-y-1.5 font-medium">
        <a href="/gizlilik-kvkk.html" class="hover:text-emerald-300 transition">Gizlilik &amp; KVKK</a>
        <span class="text-slate-700">|</span>
        <a href="/cerez-politikasi.html" class="hover:text-emerald-300 transition">Çerez Politikası</a>
        <span class="text-slate-700">|</span>
        <a href="/kullanim-kosullari.html" class="hover:text-emerald-300 transition">Kullanım Koşulları</a>
        <span class="text-slate-700">|</span>
        <a href="/yasal-uyari.html" class="hover:text-emerald-300 transition">Yasal Uyarı</a>
        <span class="text-slate-700">|</span>
        <a href="/iletisim.html" class="hover:text-emerald-300 transition">İletişim</a>
        <span class="text-slate-700">|</span>
        <button type="button" data-fa18-tab="conscious" class="hover:text-emerald-300 transition cursor-pointer">Bilinçli Kullanım</button>
        <span class="text-slate-700">|</span>
        <button type="button" data-fa18-tab="disclaimer" class="hover:text-emerald-300 transition cursor-pointer">Sorumluluk Reddi</button>
      </nav>
      <a href="https://x.com/MatchDataPro" target="_blank" rel="noopener noreferrer" aria-label="X / Twitter (@MatchDataPro)" title="X / Twitter (@MatchDataPro)" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-900/90 hover:bg-slate-800 text-slate-300 hover:text-white border border-slate-700/80 transition font-medium">
        <svg class="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/>
        </svg>
        <span>@MatchDataPro</span>
      </a>
    </div>
  </footer>

  <div id="fa18-legal-modal" class="fixed inset-0 z-50 hidden items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4" role="dialog" aria-modal="true">
    <div class="max-w-lg w-full rounded-2xl bg-slate-900 border border-slate-700/90 p-5 text-slate-200 shadow-2xl space-y-4">
      <div class="flex items-center justify-between border-b border-slate-800 pb-3">
        <h2 id="fa18-modal-title" class="text-sm font-extrabold text-white">Bilgilendirme</h2>
        <button type="button" id="fa18-modal-close" class="px-2.5 py-1 rounded-lg text-xs font-bold bg-slate-800 hover:bg-slate-700 text-slate-300 cursor-pointer">Kapat</button>
      </div>
      <div id="fa18-modal-body" class="text-xs text-slate-300 leading-relaxed space-y-2"></div>
    </div>
  </div>

  <script>
  (function () {{
    const modal = document.getElementById("fa18-legal-modal");
    const titleEl = document.getElementById("fa18-modal-title");
    const bodyEl = document.getElementById("fa18-modal-body");
    const closeBtn = document.getElementById("fa18-modal-close");
    if (!modal || !titleEl || !bodyEl || !closeBtn) return;

    const contents = {{
      conscious: {{
        title: "Bilinçli Kullanım",
        html: "<p>Futbol Analiz AI üzerindeki veriler tarihsel maç istatistikleri ve olasılık modellerine dayanır.</p><p>İstatistiksel olasılıklar kesin sonuç garantisi taşımaz; analizleri bilgilendirme amacıyla değerlendirin.</p>"
      }},
      disclaimer: {{
        title: "Sorumluluk Reddi",
        html: "<p>Bu platform yalnızca istatistiksel analiz ve bilgilendirme amaçlıdır; bahis hizmeti sunulmaz veya finansal/yatırım tavsiyesi verilmez.</p><p>Veri sağlayıcılardan kaynaklanan gecikme veya eksikliklerden platform sorumlu tutulamaz.</p>"
      }}
    }};

    function openModal(tabKey) {{
      const item = contents[tabKey] || contents.disclaimer;
      titleEl.textContent = item.title;
      bodyEl.innerHTML = item.html;
      modal.classList.remove("hidden");
      modal.classList.add("flex");
    }}

    function closeModal() {{
      modal.classList.add("hidden");
      modal.classList.remove("flex");
    }}

    document.querySelectorAll("[data-fa18-tab]").forEach((btn) => {{
      btn.addEventListener("click", function () {{
        openModal(btn.getAttribute("data-fa18-tab") || "disclaimer");
      }});
    }});

    closeBtn.addEventListener("click", closeModal);
    modal.addEventListener("click", function (ev) {{
      if (ev.target === modal) closeModal();
    }});
  }})();
  </script>
</body>
</html>
"""


def render_form_badges(form_str: str) -> str:
    if not form_str:
        return '<span class="text-xs text-slate-500">—</span>'
    parts = [p.strip().upper() for p in re.split(r"[-,\s]+", str(form_str)) if p.strip()]
    if not parts:
        return '<span class="text-xs text-slate-500">—</span>'
    out = []
    for ch in parts[-5:]:
        if ch in ("G", "W"):
            cls = "bg-emerald-500/20 text-emerald-300 border-emerald-500/40"
            lbl = "G"
        elif ch in ("B", "D"):
            cls = "bg-amber-500/20 text-amber-300 border-amber-500/40"
            lbl = "B"
        elif ch in ("M", "L"):
            cls = "bg-rose-500/20 text-rose-300 border-rose-500/40"
            lbl = "M"
        else:
            cls = "bg-slate-800 text-slate-300 border-slate-700"
            lbl = html.escape(ch)
        out.append(f'<span class="inline-flex items-center justify-center w-5 h-5 rounded text-[10px] font-extrabold border {cls}">{lbl}</span>')
    return "".join(out)


def render_split_row(label: str, d: dict | None, highlight: bool = False) -> str:
    d = d or {}
    row_cls = "bg-slate-900/80 font-semibold border-t border-slate-800" if highlight else "border-t border-slate-800/70"
    av = d.get("AV")
    try:
        av_val = int(float(av))
        av_str = f"+{av_val}" if av_val > 0 else str(av_val)
    except (TypeError, ValueError):
        av_str = "—"
    mbp = d.get("mbp", d.get("puan_ort"))
    return (
        f'<tr class="{row_cls}">'
        f'<td class="py-2 px-2.5 text-left text-slate-200">{html.escape(label)}</td>'
        f'<td class="py-2 px-1.5 text-center text-slate-300">{fmt_num(d.get("O"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-emerald-300">{fmt_num(d.get("G"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-amber-300">{fmt_num(d.get("B"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-rose-300">{fmt_num(d.get("M"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-slate-200">{fmt_num(d.get("AG"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-slate-200">{fmt_num(d.get("YG"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-sky-300">{av_str}</td>'
        f'<td class="py-2 px-2 text-center text-emerald-300">{fmt_num(mbp, "", 2)}</td>'
        f'<td class="py-2 px-2.5 text-right">{render_form_badges(d.get("form", ""))}</td>'
        f"</tr>"
    )


def render_team_comp_card(t: dict) -> str:
    lig = html.escape(str(t.get("lig") or "Lig"))
    ulke = html.escape(str(t.get("ulke") or ""))
    sira = t.get("sira")
    sira_badge = (
        f'<span class="text-[11px] font-bold px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">#{int(sira)}. Sıra</span>'
        if isinstance(sira, (int, float)) and sira > 0
        else ""
    )
    av = t.get("AV")
    try:
        av_val = int(float(av))
        av_str = f"+{av_val}" if av_val > 0 else str(av_val)
    except (TypeError, ValueError):
        av_str = "—"

    recent_rows = []
    for m in (t.get("son_maclar") or [])[:6]:
        tarih = html.escape(str(m.get("tarih") or "—"))
        rakip = html.escape(str(m.get("rakip") or "—"))
        yer_tag = "İç Saha" if m.get("yer") == "E" else "Deplasman"
        skor = str(m.get("skor") or "—")
        skor_cls = "text-amber-300 text-xs" if skor == "Yaklaşan" else "text-emerald-300"
        recent_rows.append(
            f'<tr class="border-t border-slate-800/70">'
            f'<td class="py-2 text-slate-400">{tarih}</td>'
            f'<td class="py-2 font-semibold text-slate-200">{rakip} <span class="text-[10px] ml-1 px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">{yer_tag}</span></td>'
            f'<td class="py-2 text-right font-bold {skor_cls}">{html.escape(skor)}</td>'
            f"</tr>"
        )
    recent_body = "".join(recent_rows) if recent_rows else (
        '<tr><td colspan="3" class="py-3 text-center text-slate-500">Son maç kaydı bulunmuyor.</td></tr>'
    )

    return f"""
    <section class="rounded-2xl bg-slate-900/75 border border-slate-800 p-4 sm:p-6">
      <div class="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <div class="flex flex-wrap items-center gap-2">
            <span class="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-sky-500/15 text-sky-300 border border-sky-500/30">{ulke} • {lig}</span>
            {sira_badge}
          </div>
          <h2 class="text-lg sm:text-xl font-extrabold text-white mt-1.5">{lig} Performansı</h2>
          <div class="flex items-center gap-1.5 mt-2">{render_form_badges(t.get("form", ""))}</div>
        </div>
        <div class="text-right">
          <div class="text-2xl font-extrabold text-emerald-400">{fmt_num(t.get("P"), "", 0)} <span class="text-xs font-semibold text-slate-400">Puan</span></div>
          <div class="text-xs text-slate-400 mt-0.5">{fmt_num(t.get("O"), "", 0)} Maç • {fmt_num(t.get("G"), "", 0)}G {fmt_num(t.get("B"), "", 0)}B {fmt_num(t.get("M"), "", 0)}M • AV: {av_str}</div>
        </div>
      </div>

      <div class="mt-4 rounded-xl bg-slate-950/90 border border-slate-800/80 overflow-x-auto">
        <table class="w-full text-xs">
          <thead>
            <tr class="text-[11px] text-slate-400 bg-slate-900/60">
              <th class="py-2 px-2.5 text-left font-semibold">Saha</th>
              <th class="py-2 px-1.5 text-center font-semibold">O</th>
              <th class="py-2 px-1.5 text-center font-semibold">G</th>
              <th class="py-2 px-1.5 text-center font-semibold">B</th>
              <th class="py-2 px-1.5 text-center font-semibold">M</th>
              <th class="py-2 px-1.5 text-center font-semibold">A</th>
              <th class="py-2 px-1.5 text-center font-semibold">Y</th>
              <th class="py-2 px-1.5 text-center font-semibold">AV</th>
              <th class="py-2 px-2 text-center font-semibold">MBP</th>
              <th class="py-2 px-2.5 text-right font-semibold">Son 5</th>
            </tr>
          </thead>
          <tbody>
            {render_split_row("Ev Sahibi", t.get("ic_saha"))}
            {render_split_row("Deplasman", t.get("deplasman"))}
            {render_split_row("Toplam", {
                "O": t.get("O"), "G": t.get("G"), "B": t.get("B"), "M": t.get("M"),
                "AG": t.get("AG"), "YG": t.get("YG"), "AV": t.get("AV"),
                "mbp": t.get("puan_ort"), "form": t.get("form")
            }, highlight=True)}
          </tbody>
        </table>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-4">
        <div class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-3">
          <div class="text-[11px] text-slate-400">Maç Başı Atılan Gol</div>
          <div class="text-lg font-extrabold text-emerald-300 mt-0.5">{fmt_num(t.get("mac_basi_gol"), "", 2)}</div>
          <div class="text-[11px] text-slate-500">Toplam: {fmt_num(t.get("AG"), "", 0)} gol • xG: {fmt_num(t.get("ort_xg"), "", 2)}</div>
        </div>
        <div class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-3">
          <div class="text-[11px] text-slate-400">Maç Başı Yenilen Gol</div>
          <div class="text-lg font-extrabold text-rose-300 mt-0.5">{fmt_num(t.get("mac_basi_yenilen"), "", 2)}</div>
          <div class="text-[11px] text-slate-500">Toplam: {fmt_num(t.get("YG"), "", 0)} gol • xGA: {fmt_num(t.get("ort_xga"), "", 2)}</div>
        </div>
        <div class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-3">
          <div class="text-[11px] text-slate-400">Puan Ortalaması</div>
          <div class="text-lg font-extrabold text-sky-300 mt-0.5">{fmt_num(t.get("puan_ort"), "", 2)}</div>
          <div class="text-[11px] text-slate-500">Galibiyet: %{fmt_num(t.get("galibiyet_yuzde"), "", 1)}</div>
        </div>
      </div>

      <div class="grid grid-cols-2 sm:grid-cols-5 gap-2.5 mt-3">
        <div class="rounded-xl bg-slate-900/70 border border-slate-800 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">2.5 Üst Oranı</div>
          <div class="text-sm font-extrabold text-emerald-300 mt-0.5">{fmt_num(t.get("yuzde_25_ust"), "%", 1)}</div>
        </div>
        <div class="rounded-xl bg-slate-900/70 border border-slate-800 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">KG Var Oranı</div>
          <div class="text-sm font-extrabold text-sky-300 mt-0.5">{fmt_num(t.get("yuzde_kg_var"), "%", 1)}</div>
        </div>
        <div class="rounded-xl bg-slate-900/70 border border-slate-800 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">İY 0.5 Üst</div>
          <div class="text-sm font-extrabold text-amber-300 mt-0.5">{fmt_num(t.get("yuzde_iy05_ust"), "%", 1)}</div>
        </div>
        <div class="rounded-xl bg-slate-900/70 border border-slate-800 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">Ort. Korner</div>
          <div class="text-sm font-extrabold text-slate-100 mt-0.5">{fmt_num(t.get("ort_korner"), "", 1)}</div>
        </div>
        <div class="rounded-xl bg-slate-900/70 border border-slate-800 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">Ort. Sarı Kart</div>
          <div class="text-sm font-extrabold text-yellow-300 mt-0.5">{fmt_num(t.get("ort_kart"), "", 1)}</div>
        </div>
      </div>

      <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5 mt-3">
        <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">Topla Oynama</div>
          <div class="text-sm font-bold text-indigo-300 mt-0.5">{fmt_num(t.get("ort_topla_oynama"), "%", 1)}</div>
        </div>
        <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">Ort. Şut</div>
          <div class="text-sm font-bold text-slate-200 mt-0.5">{fmt_num(t.get("ort_sut"), "", 1)}</div>
        </div>
        <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">İsabetli Şut</div>
          <div class="text-sm font-bold text-slate-200 mt-0.5">{fmt_num(t.get("ort_isabetli_sut"), "", 1)}</div>
        </div>
        <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">Ort. Faul</div>
          <div class="text-sm font-bold text-slate-200 mt-0.5">{fmt_num(t.get("ort_faul"), "", 1)}</div>
        </div>
      </div>

      <div class="mt-4 rounded-xl bg-slate-950/90 border border-slate-800/80 p-3.5">
        <h3 class="text-xs font-bold uppercase tracking-wider text-slate-300 mb-2">Son Maçlar</h3>
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <tbody>{recent_body}</tbody>
          </table>
        </div>
      </div>
    </section>
    """


def build_team_html(team_name: str, slug: str, comps: list[dict], updated_str: str) -> str:
    comps.sort(key=lambda r: (0 if "super" in slugify_tr(r.get("lig", "")) else 1, str(r.get("lig", ""))))
    primary = comps[0]
    canonical_url = f"{BASE_URL}/takimlar/{slug}"
    logo_url = str(primary.get("logo") or f"{BASE_URL}/assets/match-data-badge.png")
    primary_league = str(primary.get("lig") or "Kulvar").strip()
    primary_country = str(primary.get("ulke") or "").strip()
    badge_txt = f"{primary_country} ? {primary_league}" if primary_country else primary_league
    lig_summary = ", ".join(f"{r.get('lig')} ({r.get('P')} puan, {r.get('O')} ma?)" for r in comps)
    title = f"{team_name} ?statistikleri, Puan Durumu ve Son Ma?lar | Futbol Analiz AI"
    description = (
        f"{team_name} g?ncel istatistikleri, puan durumu, i? saha ve deplasman performans?; "
        f"gol, xG, korner, kart ve 2.5 ?st / KG var verileri Futbol Analiz AI'de."
    )
    breadcrumb = (
        '<a href="/index.html" class="hover:text-emerald-300 transition">Ana Sayfa</a>'
        '<span>/</span>'
        '<a href="/takimlar.html" class="hover:text-emerald-300 transition">Tak?mlar</a>'
        '<span>/</span>'
        f'<span class="text-slate-200 font-semibold">{html.escape(team_name)}</span>'
    )
    cards_html = "\n".join(render_team_comp_card(r) for r in comps)
    upd_line = (
        f'Son veri g?ncellemesi: <span class="text-slate-200 font-semibold">{html.escape(updated_str)}</span>.'
        if updated_str
        else ""
    )
    main_html = f"""
    <div class="rounded-2xl bg-gradient-to-br from-slate-900 via-[#0d152b] to-slate-900 border border-slate-800 p-5 sm:p-6 flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-center gap-4">
        <img src="{html.escape(logo_url)}" alt="{html.escape(team_name)} logosu" class="w-14 h-14 object-contain rounded-xl bg-slate-950/90 p-2 border border-slate-800 shrink-0" />
        <div>
          <div class="flex flex-wrap items-center gap-2">
            <span class="text-[11px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">{html.escape(badge_txt)}</span>
            <span class="text-[11px] text-slate-400">{html.escape(lig_summary)}</span>
          </div>
          <h1 class="text-2xl sm:text-3xl font-extrabold text-white mt-1.5">{html.escape(team_name)} ?statistikleri, Puan Durumu ve Form</h1>
          <p class="text-xs sm:text-sm text-slate-300 mt-1">G?ncel kulvar istatistikleri, i? saha/deplasman k?r?l?m? ve ma? metrikleri tek ekranda.</p>
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <a href="/takimlar.html" class="px-3.5 py-2 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 font-bold border border-emerald-500/40 transition">T?m Tak?mlar</a>
        <a href="/ligler.html" class="px-3.5 py-2 rounded-xl bg-slate-900/90 hover:bg-slate-800 text-slate-200 font-bold border border-slate-700/80 transition">T?m Ligler</a>
      </div>
    </div>

    <p class="text-xs sm:text-sm text-slate-300 leading-relaxed">
      Bu sayfa <strong>{html.escape(team_name)}</strong> tak?m?n?n g?ncel sezon ve kulvar istatistiklerini; i? saha ve deplasman k?r?l?mlar?n?,
      ma? ba?? at?lan/yenilen gol ortalamalar?n?, xG/xGA verilerini, korner ve kart ortalamalar?n? ile 2.5 ?st, KG var ve ?Y 0.5 ?st istatistiklerini sunar.
      {upd_line}
    </p>

    <section class="space-y-3">
      <h2 class="text-lg font-extrabold text-white">Kulvar ?statistikleri ve Puan Durumu</h2>
      <div class="space-y-4">
        {cards_html}
      </div>
    </section>
    """
    schema_obj = {
        "@context": "https://schema.org",
        "@type": "SportsTeam",
        "name": team_name,
        "sport": "Football",
        "url": canonical_url,
        "logo": logo_url,
    }
    return shell_layout(
        title=title,
        description=description,
        canonical_url=canonical_url,
        active_nav="takimlar",
        breadcrumb_html=breadcrumb,
        main_html=main_html,
        schema_obj=schema_obj,
    )


def render_standings_groups(gruplar: list[dict], team_slug_map: dict[str, str]) -> str:
    if not gruplar:
        return '<div class="rounded-2xl bg-slate-900/70 border border-slate-800 p-4 text-xs text-slate-400">Bu kulvar için güncel puan tablosu bulunmuyor.</div>'

    blocks = []
    for g in gruplar:
        grup_adi = html.escape(str(g.get("grup_adi") or "Puan Durumu"))
        tablo = g.get("tablo") or []
        if not tablo:
            continue
        rows_html = []
        for idx, row in enumerate(tablo, start=1):
            sira_val = row.get("sira", idx)
            takim_ad = str(row.get("takim") or "").strip()
            t_slug = team_slug_map.get(slugify_tr(takim_ad))
            takim_cell = (
                f'<a href="/takimlar/{t_slug}.html" class="font-bold text-slate-100 hover:text-emerald-300 transition">{html.escape(takim_ad)}</a>'
                if t_slug
                else f'<span class="font-bold text-slate-100">{html.escape(takim_ad)}</span>'
            )
            av = row.get("AV")
            try:
                av_i = int(float(av))
                av_s = f"+{av_i}" if av_i > 0 else str(av_i)
            except (TypeError, ValueError):
                av_s = "—"
            rows_html.append(
                f'<tr class="border-t border-slate-800/70 hover:bg-slate-900/50">'
                f'<td class="py-2 px-2.5 text-center font-bold text-slate-400">{fmt_num(sira_val, "", 0)}</td>'
                f'<td class="py-2 px-2.5 text-left">{takim_cell}</td>'
                f'<td class="py-2 px-1.5 text-center text-slate-300">{fmt_num(row.get("O"), "", 0)}</td>'
                f'<td class="py-2 px-1.5 text-center text-emerald-300">{fmt_num(row.get("G"), "", 0)}</td>'
                f'<td class="py-2 px-1.5 text-center text-amber-300">{fmt_num(row.get("B"), "", 0)}</td>'
                f'<td class="py-2 px-1.5 text-center text-rose-300">{fmt_num(row.get("M"), "", 0)}</td>'
                f'<td class="py-2 px-1.5 text-center text-slate-200">{fmt_num(row.get("AG"), "", 0)}</td>'
                f'<td class="py-2 px-1.5 text-center text-slate-200">{fmt_num(row.get("YG"), "", 0)}</td>'
                f'<td class="py-2 px-1.5 text-center text-sky-300">{av_s}</td>'
                f'<td class="py-2 px-2.5 text-right font-extrabold text-emerald-400">{fmt_num(row.get("P"), "", 0)}</td>'
                f"</tr>"
            )
        blocks.append(f"""
        <div class="rounded-2xl bg-slate-900/75 border border-slate-800 overflow-hidden">
          <div class="px-4 py-3 bg-slate-900/90 border-b border-slate-800 flex items-center justify-between">
            <h3 class="text-sm font-extrabold text-white">{grup_adi}</h3>
            <span class="text-[11px] text-slate-400">{len(rows_html)} Takım</span>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-xs">
              <thead>
                <tr class="text-[11px] text-slate-400 bg-slate-950/60">
                  <th class="py-2 px-2.5 text-center font-semibold">#</th>
                  <th class="py-2 px-2.5 text-left font-semibold">Takım</th>
                  <th class="py-2 px-1.5 text-center font-semibold">O</th>
                  <th class="py-2 px-1.5 text-center font-semibold">G</th>
                  <th class="py-2 px-1.5 text-center font-semibold">B</th>
                  <th class="py-2 px-1.5 text-center font-semibold">M</th>
                  <th class="py-2 px-1.5 text-center font-semibold">A</th>
                  <th class="py-2 px-1.5 text-center font-semibold">Y</th>
                  <th class="py-2 px-1.5 text-center font-semibold">AV</th>
                  <th class="py-2 px-2.5 text-right font-semibold">P</th>
                </tr>
              </thead>
              <tbody>{"".join(rows_html)}</tbody>
            </table>
          </div>
        </div>
        """)
    return "\n".join(blocks) if blocks else '<div class="rounded-2xl bg-slate-900/70 border border-slate-800 p-4 text-xs text-slate-400">Bu kulvar için puan tablosu bulunmuyor.</div>'


def render_match_table(matches: list[dict], is_result: bool, team_slug_map: dict[str, str], empty_msg: str) -> str:
    if not matches:
        return f'<div class="rounded-2xl bg-slate-900/75 border border-slate-800 p-4 text-xs text-slate-400">{html.escape(empty_msg)}</div>'

    rows = []
    for m in matches[:40]:
        dt_str = html.escape(format_dt(m.get("tarih_saat") or m.get("tarih") or ""))
        ev_ad = str(m.get("ev_ad") or m.get("home") or "—").strip()
        dep_ad = str(m.get("dep_ad") or m.get("away") or "—").strip()

        ev_slug = team_slug_map.get(slugify_tr(ev_ad))
        dep_slug = team_slug_map.get(slugify_tr(dep_ad))

        ev_html = (
            f'<a href="/takimlar/{ev_slug}.html" class="font-semibold text-slate-100 hover:text-emerald-300 transition">{html.escape(ev_ad)}</a>'
            if ev_slug
            else f'<span class="font-semibold text-slate-100">{html.escape(ev_ad)}</span>'
        )
        dep_html = (
            f'<a href="/takimlar/{dep_slug}.html" class="font-semibold text-slate-100 hover:text-emerald-300 transition">{html.escape(dep_ad)}</a>'
            if dep_slug
            else f'<span class="font-semibold text-slate-100">{html.escape(dep_ad)}</span>'
        )

        if is_result:
            hs = m.get("ev_skor", m.get("hg", ""))
            as_ = m.get("dep_skor", m.get("ag", ""))
            iy = str(m.get("iy_skor") or "").strip()
            iy_span = f' <span class="text-[10px] text-slate-400 font-normal">(İY {html.escape(iy)})</span>' if iy else ""
            center_cell = f'<span class="px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-extrabold">{html.escape(str(hs))} - {html.escape(str(as_))}</span>{iy_span}'
        else:
            durum_m = html.escape(str(m.get("durum_metin") or "Planlandı"))
            center_cell = f'<span class="px-2 py-0.5 rounded-md bg-sky-500/15 text-sky-300 border border-sky-500/30 font-bold text-[11px]">{durum_m}</span>'

        rows.append(
            f'<tr class="border-t border-slate-800/70">'
            f'<td class="py-2.5 px-3 text-slate-400 whitespace-nowrap">{dt_str or "—"}</td>'
            f'<td class="py-2.5 px-3 text-right">{ev_html}</td>'
            f'<td class="py-2.5 px-2 text-center whitespace-nowrap">{center_cell}</td>'
            f'<td class="py-2.5 px-3 text-left">{dep_html}</td>'
            f"</tr>"
        )

    return f"""
    <div class="rounded-2xl bg-slate-900/75 border border-slate-800 overflow-x-auto">
      <table class="w-full text-xs">
        <thead>
          <tr class="text-[11px] text-slate-400 bg-slate-900/90">
            <th class="py-2 px-3 text-left font-semibold">Tarih / Saat</th>
            <th class="py-2 px-3 text-right font-semibold">Ev Sahibi</th>
            <th class="py-2 px-2 text-center font-semibold">Skor / Durum</th>
            <th class="py-2 px-3 text-left font-semibold">Deplasman</th>
          </tr>
        </thead>
        <tbody>{"".join(rows)}</tbody>
      </table>
    </div>
    """


def _pick_metric(rec: dict, keys: tuple[str, ...]) -> float | None:
    for k in keys:
        if k in rec and rec[k] not in (None, "", "-"):
            try:
                s = str(rec[k]).replace("%", "").replace(",", ".").strip()
                val = float(s)
                if val > 1.0 and any(t in k for t in ("ust", "kg", "iy", "galibiyet", "beraberlik", "oran", "pct")):
                    return val / 100.0
                return val
            except ValueError:
                continue
    return None


def _fmt_pct(ratio: float | None) -> str:
    if ratio is None:
        return "?"
    pct = ratio * 100.0 if ratio <= 1.0 else ratio
    return f"%{pct:.1f}"


def _fmt_num(val: float | None, decimals: int = 2) -> str:
    if val is None:
        return "?"
    return f"{val:.{decimals}f}"


def build_league_html(
    sport_key: str,
    l_slug: str,
    standings_entry: dict,
    fixture_matches: list[dict],
    espn_past_matches: list[dict],
    team_slug_map: dict[str, str],
    updated_str: str,
    league_team_recs: list[dict] | None = None,
    all_leagues_nav: list[tuple[str, str, str]] | None = None,
) -> str:
    lig_info = (standings_entry or {}).get("lig_bilgisi") or {}
    tr_country, tr_league = TR_LEAGUE_LABELS.get(sport_key, ("", ""))
    raw_name = str(lig_info.get("name") or lig_info.get("short_name") or "").strip()
    display_league = tr_league or raw_name or l_slug.replace("-", " ").title()
    display_country = tr_country or "Avrupa"
    season_raw = str(lig_info.get("season") or "").strip()
    season_txt = html.escape(season_raw)

    upcoming = sorted(
        [m for m in fixture_matches if str(m.get("durum") or "").lower() != "post"],
        key=lambda m: (m.get("ts") or 9999999999, str(m.get("tarih_saat") or "")),
    )
    past_from_fix = [m for m in fixture_matches if str(m.get("durum") or "").lower() == "post"]
    past_combined = past_from_fix if past_from_fix else espn_past_matches
    past_combined = sorted(
        past_combined,
        key=lambda m: (-(m.get("ts") or 0), str(m.get("tarih_saat") or "")),
        reverse=True,
    )

    canonical_url = f"{BASE_URL}/ligler/{l_slug}"
    title = f"{display_league} Puan Durumu, Fikst?r ve Ma? Sonu?lar? | Futbol Analiz AI"
    description = (
        f"{display_league} puan durumu, yakla?an fikst?r ve son ma? sonu?lar?. "
        f"G?ncel s?ralama, averaj ve ma? istatistikleri Futbol Analiz AI'de."
    )
    breadcrumb = (
        '<a href="/index.html" class="hover:text-emerald-300 transition">Ana Sayfa</a>'
        '<span>/</span>'
        '<a href="/ligler.html" class="hover:text-emerald-300 transition">Ligler</a>'
        '<span>/</span>'
        f'<span class="text-slate-200 font-semibold">{html.escape(display_league)}</span>'
    )

    # Puan tablosundan takim sayisi, lider ve temel mac metrikleri
    gruplar = (standings_entry or {}).get("gruplar") or []
    rows_flat = []
    for g in gruplar:
        for r in (g.get("tablo") or []):
            if isinstance(r, dict):
                rows_flat.append(r)

    team_count_val = len(rows_flat) if rows_flat else len(league_team_recs or [])
    leader_name = str(rows_flat[0].get("takim") or "?").strip() if rows_flat else "?"
    leader_slug = team_slug_map.get(slugify_tr(leader_name), slugify_tr(leader_name))

    tot_o = sum(int(r.get("O") or 0) for r in rows_flat)
    tot_ag = sum(int(r.get("AG") or r.get("A") or 0) for r in rows_flat)
    tot_g = sum(int(r.get("G") or 0) for r in rows_flat)
    tot_b = sum(int(r.get("B") or 0) for r in rows_flat)
    tot_m = sum(int(r.get("M") or 0) for r in rows_flat)

    # Her mac iki takim tablosuna yansir; toplam mac sayisi = tot_o / 2
    match_slots = tot_o / 2.0
    avg_goals_str = f"{(tot_ag / match_slots):.2f}" if match_slots > 0 and tot_ag > 0 else "?"

    recs = [r for r in (league_team_recs or []) if isinstance(r, dict)]
    def _avg_metric(keys: tuple[str, ...]) -> float | None:
        vals = [v for r in recs for v in [_pick_metric(r, keys)] if v is not None]
        return (sum(vals) / len(vals)) if vals else None

    over25_str = _fmt_pct(_avg_metric(("over25", "ust_2_5", "2_5_ust", "btts_over25_25")))
    btts_str = _fmt_pct(_avg_metric(("btts", "kg_var", "kg", "gg")))
    ht05_str = _fmt_pct(_avg_metric(("ht_over05", "iy_0_5_ust", "iy05_ust")))
    over35_str = _fmt_pct(_avg_metric(("over35", "ust_3_5", "3_5_ust")))
    corners_str = _fmt_num(_avg_metric(("korner_ort", "ort_korner", "corners_avg")), 1)
    cards_str = _fmt_num(_avg_metric(("sari_kart_ort", "ort_sari_kart", "cards_avg")), 1)

    if tot_o > 0:
        home_win_str = f"%{((tot_g / tot_o) * 100.0):.1f}"
        draw_str = f"%{((tot_b / tot_o) * 100.0):.1f}"
        away_win_str = f"%{((tot_m / tot_o) * 100.0):.1f}"
    else:
        home_win_str = draw_str = away_win_str = "?"

    # Sol sutun lig secici ve kralliklar
    nav_options = []
    for item_slug, item_name, _item_country in (all_leagues_nav or []):
        sel = " selected" if item_slug == l_slug else ""
        nav_options.append(f'<option value="/ligler/{html.escape(item_slug)}.html"{sel}>{html.escape(item_name)}</option>')
    league_select_html = (
        '<select id="leagueQuickSelect" onchange="if(this.value)window.location.href=this.value;" '
        'class="w-full rounded-xl bg-[#0b1021] border border-slate-800 px-3 py-2.5 text-xs font-bold text-slate-100 focus:outline-none focus:border-emerald-400">'
        + "".join(nav_options)
        + "</select>"
    )

    scorers = (standings_entry or {}).get("gol_kralligi") or (standings_entry or {}).get("scorers") or []
    assists = (standings_entry or {}).get("asist_kralligi") or (standings_entry or {}).get("assists") or []

    def _render_leaders(items: list, metric_label: str) -> str:
        if not isinstance(items, list) or not items:
            return (
                '<div class="rounded-xl bg-[#0b1021]/90 border border-slate-800/80 p-3.5 text-xs text-slate-400">'
                'Bu lig i?in g?ncel oyuncu istatistik kayd? bulunmuyor.'
                '</div>'
            )
        out = []
        for idx, p_item in enumerate(items[:10], start=1):
            if not isinstance(p_item, dict):
                continue
            p_name = html.escape(str(p_item.get("oyuncu") or p_item.get("player") or p_item.get("isim") or "Oyuncu"))
            p_team = html.escape(str(p_item.get("takim") or p_item.get("team") or ""))
            p_val = html.escape(str(p_item.get("gol") or p_item.get("asist") or p_item.get("deger") or p_item.get("sayi") or "0"))
            out.append(
                f'<div class="flex items-center justify-between gap-2 rounded-xl bg-[#0b1021]/95 border border-slate-800/80 px-3 py-2.5">'
                f'<div class="flex items-center gap-2.5 min-w-0">'
                f'<span class="text-[11px] font-bold text-slate-500 w-4 shrink-0">{idx}</span>'
                f'<div class="min-w-0">'
                f'<div class="text-xs font-bold text-slate-100 truncate">{p_name}</div>'
                f'<div class="text-[11px] text-slate-400 truncate">{p_team}</div>'
                f'</div></div>'
                f'<span class="text-sm font-extrabold text-emerald-400 shrink-0" title="{html.escape(metric_label)}">{p_val}</span>'
                f'</div>'
            )
        return "\n".join(out) if out else '<div class="text-xs text-slate-400">Kay?t yok.</div>'

    scorers_html = _render_leaders(scorers, "Gol")
    assists_html = _render_leaders(assists, "Asist")

    # Sag sutun takim kadro profili / lider ozet paneli
    featured_row = rows_flat[0] if rows_flat else {}
    feat_name = str(featured_row.get("takim") or leader_name or display_league).strip()
    feat_slug = team_slug_map.get(slugify_tr(feat_name), slugify_tr(feat_name))
    feat_code = "".join(ch for ch in feat_name.upper() if ch.isalpha())[:3] or "L?G"
    squad_list = (standings_entry or {}).get("kadro") or (standings_entry or {}).get("squad") or []
    if isinstance(squad_list, list) and squad_list:
        sq_items = []
        for pl in squad_list[:20]:
            if not isinstance(pl, dict):
                continue
            pl_no = html.escape(str(pl.get("forma_no") or pl.get("numara") or "?"))
            pl_nm = html.escape(str(pl.get("ad") or pl.get("oyuncu") or pl.get("name") or "Oyuncu"))
            pl_nat = html.escape(str(pl.get("uyruk") or pl.get("nationality") or ""))
            pl_age = html.escape(str(pl.get("yas") or pl.get("age") or ""))
            age_txt = f"{pl_age} ya?" if pl_age else ""
            sq_items.append(
                f'<div class="flex items-center justify-between gap-2 rounded-xl bg-[#0b1021]/95 border border-slate-800/80 px-3 py-2">'
                f'<div class="flex items-center gap-2.5 min-w-0">'
                f'<span class="w-7 h-7 rounded-lg bg-slate-900 border border-slate-700/80 flex items-center justify-center text-[11px] font-extrabold text-slate-200 shrink-0">{pl_no}</span>'
                f'<div class="min-w-0">'
                f'<div class="text-xs font-bold text-slate-100 truncate">{pl_nm}</div>'
                f'<div class="text-[11px] text-slate-400 truncate">{pl_nat}</div>'
                f'</div></div>'
                f'<span class="text-[11px] font-semibold text-slate-400 shrink-0">{age_txt}</span>'
                f'</div>'
            )
        right_panel_body = (
            f'<div class="rounded-xl bg-[#0b1021] border border-slate-800/80 px-3.5 py-2.5 flex items-center justify-between text-xs">'
            f'<span class="text-slate-400">Kay?tl? Oyuncu: <strong class="text-white">{len(squad_list)}</strong></span>'
            f'<span class="text-slate-400">K?sa Kod: <strong class="text-emerald-400">{html.escape(feat_code)}</strong></span>'
            f'</div>'
            + '<div class="space-y-2 max-h-[540px] overflow-y-auto pr-1">'
            + "\n".join(sq_items)
            + "</div>"
        )
    else:
        f_o = html.escape(str(featured_row.get("O") or "?"))
        f_g = html.escape(str(featured_row.get("G") or "?"))
        f_b = html.escape(str(featured_row.get("B") or "?"))
        f_m = html.escape(str(featured_row.get("M") or "?"))
        f_av = html.escape(str(featured_row.get("AV") or "?"))
        f_p = html.escape(str(featured_row.get("P") or "?"))
        right_panel_body = (
            f'<div class="rounded-xl bg-[#0b1021] border border-slate-800/80 px-3.5 py-2.5 flex items-center justify-between text-xs">'
            f'<span class="text-slate-400">Zirve / ?ne ??kan Tak?m</span>'
            f'<span class="text-slate-400">K?sa Kod: <strong class="text-emerald-400">{html.escape(feat_code)}</strong></span>'
            f'</div>'
            f'<div class="grid grid-cols-3 gap-2 text-center">'
            f'<div class="rounded-xl bg-[#0b1021] border border-slate-800/80 p-2.5"><div class="text-[10px] text-slate-400">O / G-B-M</div><div class="text-xs font-extrabold text-white mt-1">{f_o} ? {f_g}-{f_b}-{f_m}</div></div>'
            f'<div class="rounded-xl bg-[#0b1021] border border-slate-800/80 p-2.5"><div class="text-[10px] text-slate-400">AVERAJ</div><div class="text-xs font-extrabold text-sky-400 mt-1">{f_av}</div></div>'
            f'<div class="rounded-xl bg-[#0b1021] border border-slate-800/80 p-2.5"><div class="text-[10px] text-slate-400">PUAN</div><div class="text-sm font-extrabold text-emerald-400 mt-0.5">{f_p}</div></div>'
            f'</div>'
            f'<div class="rounded-xl bg-[#0b1021]/80 border border-slate-800/80 p-3 text-xs text-slate-400 leading-relaxed">'
            f'Bu lig i?in ayr? oyuncu kadro listesi yay?nlanmad???nda ?ne ??kan tak?m?n g?ncel puan tablosu ?zeti g?sterilir.'
            f'</div>'
            f'<a href="/takimlar/{html.escape(feat_slug)}.html" class="block w-full text-center py-2.5 px-3 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 font-bold text-xs border border-emerald-500/40 transition">'
            f'{html.escape(feat_name)} ?statistik Sayfas?n? A?</a>'
        )

    standings_html = render_standings_groups(gruplar, team_slug_map)
    fixtures_html = render_match_table(upcoming, is_result=False, team_slug_map=team_slug_map, empty_msg="Bu lig i?in planlanm?? yakla?an ma? bulunmuyor.")
    results_html = render_match_table(past_combined, is_result=True, team_slug_map=team_slug_map, empty_msg="Bu lig i?in tamamlanm?? ma? sonucu bulunmuyor.")

    upd_badge = f"Son g?ncelleme: {html.escape(updated_str)}" if updated_str else ""

    main_html = f"""
    <div class="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
      <!-- SOL SUTUN: LIG FILTRE VE KRALLIKLAR -->
      <aside class="xl:col-span-3 rounded-2xl bg-[#0b1021]/95 border border-slate-800/90 p-4 space-y-4">
        <div class="space-y-2.5">
          <input id="leagueSideSearch" type="text" oninput="filterLeagueSideItems(this.value)"
                 placeholder="?lke, lig veya tak?m ara..."
                 class="w-full rounded-xl bg-[#070b17] border border-slate-800 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-400" />
          {league_select_html}
        </div>

        <div class="space-y-3">
          <div class="text-[11px] font-extrabold uppercase tracking-wider text-slate-400">L?G KRALLIKLARI</div>
          <div class="grid grid-cols-2 gap-2">
            <button type="button" id="tabBtnScorers" onclick="switchLeaderTab('scorers')"
                    class="py-2 px-2.5 rounded-xl text-xs font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/40 transition">
              Gol Krall???
            </button>
            <button type="button" id="tabBtnAssists" onclick="switchLeaderTab('assists')"
                    class="py-2 px-2.5 rounded-xl text-xs font-bold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition">
              Asist
            </button>
          </div>
          <div id="leaderPanelScorers" class="space-y-2">
            {scorers_html}
          </div>
          <div id="leaderPanelAssists" class="space-y-2 hidden">
            {assists_html}
          </div>
        </div>
      </aside>

      <!-- ORTA SUTUN: LIG METRIK KARTLARI VE PUAN/FIKSTUR/SONUCLAR -->
      <section class="xl:col-span-6 space-y-4">
        <div class="rounded-2xl bg-[#0b1021]/95 border border-slate-800/90 p-5 space-y-4">
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-[11px] font-bold px-2.5 py-0.5 rounded-md bg-slate-800 text-slate-200">{html.escape(display_country)}</span>
                <span class="text-[11px] font-bold px-2.5 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">L?G</span>
                {f'<span class="text-xs text-slate-400">{season_txt}</span>' if season_txt else ''}
              </div>
              <h1 class="text-2xl sm:text-3xl font-extrabold text-white mt-2">{html.escape(display_league)}</h1>
              <p class="text-xs text-slate-400 mt-1">{html.escape(display_league)} puan durumu, fikst?r, ma? sonu?lar? ve istatistikleri. {upd_badge}</p>
            </div>
            <a href="/index.html" class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-slate-200 font-bold text-xs border border-slate-700/80 transition shrink-0">
              Ma? B?lteni
            </a>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">TAKIM SAYISI</div>
              <div class="text-lg font-extrabold text-sky-400 mt-1">{team_count_val or "?"}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">MA? BA?I GOL</div>
              <div class="text-lg font-extrabold text-amber-400 mt-1">{avg_goals_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">L?DER / Z?RVE</div>
              <a href="/takimlar/{html.escape(leader_slug)}.html" class="block text-base font-extrabold text-emerald-400 hover:underline truncate mt-1">{html.escape(leader_name)}</a>
            </div>

            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">2.5 ?ST</div>
              <div class="text-lg font-extrabold text-amber-400 mt-1">{over25_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">KG VAR</div>
              <div class="text-lg font-extrabold text-sky-400 mt-1">{btts_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">?Y 0.5 ?ST</div>
              <div class="text-lg font-extrabold text-emerald-400 mt-1">{ht05_str}</div>
            </div>

            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">3.5 ?ST</div>
              <div class="text-lg font-extrabold text-amber-400 mt-1">{over35_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">ORT. KORNER</div>
              <div class="text-lg font-extrabold text-purple-400 mt-1">{corners_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">ORT. SARI KART</div>
              <div class="text-lg font-extrabold text-rose-400 mt-1">{cards_str}</div>
            </div>

            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">EV GAL?B?YET</div>
              <div class="text-lg font-extrabold text-emerald-400 mt-1">{home_win_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">BERABERL?K</div>
              <div class="text-lg font-extrabold text-amber-400 mt-1">{draw_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">DEP. GAL?B?YET</div>
              <div class="text-lg font-extrabold text-sky-400 mt-1">{away_win_str}</div>
            </div>
          </div>
        </div>

        <div class="rounded-2xl bg-[#0b1021]/95 border border-slate-800/90 p-2 grid grid-cols-3 gap-2">
          <button type="button" id="leagueTabStandings" onclick="switchLeagueSubTab('standings')"
                  class="py-2.5 px-3 rounded-xl text-xs font-extrabold bg-indigo-500/20 text-indigo-200 border border-indigo-400/50 transition">
            Puan Durumu
          </button>
          <button type="button" id="leagueTabFixtures" onclick="switchLeagueSubTab('fixtures')"
                  class="py-2.5 px-3 rounded-xl text-xs font-extrabold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition">
            Fikst?r ({len(upcoming)})
          </button>
          <button type="button" id="leagueTabResults" onclick="switchLeagueSubTab('results')"
                  class="py-2.5 px-3 rounded-xl text-xs font-extrabold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition">
            Sonu?lar ({len(past_combined)})
          </button>
        </div>

        <div id="leagueSubStandings" class="space-y-4">
          {standings_html}
        </div>
        <div id="leagueSubFixtures" class="space-y-4 hidden">
          {fixtures_html}
        </div>
        <div id="leagueSubResults" class="space-y-4 hidden">
          {results_html}
        </div>
      </section>

      <!-- SAG SUTUN: TAKIM KADRO PROFILI -->
      <aside class="xl:col-span-3 rounded-2xl bg-[#0b1021]/95 border border-slate-800/90 p-4 space-y-4">
        <div class="flex items-center gap-3">
          <div class="w-11 h-11 rounded-xl bg-slate-900 border border-slate-700/80 flex items-center justify-center text-sm font-extrabold text-amber-400 shrink-0">
            {html.escape(feat_code)}
          </div>
          <div class="min-w-0">
            <div class="text-base font-extrabold text-white truncate">{html.escape(feat_name)}</div>
            <div class="text-xs text-slate-400 truncate">Tak?m Kadro Profili</div>
          </div>
        </div>
        {right_panel_body}
      </aside>
    </div>

    <script>
      function switchLeaderTab(mode) {{
        var sPanel = document.getElementById("leaderPanelScorers");
        var aPanel = document.getElementById("leaderPanelAssists");
        var sBtn = document.getElementById("tabBtnScorers");
        var aBtn = document.getElementById("tabBtnAssists");
        var isS = mode === "scorers";
        if (sPanel) sPanel.classList.toggle("hidden", !isS);
        if (aPanel) aPanel.classList.toggle("hidden", isS);
        if (sBtn) {{
          sBtn.className = isS
            ? "py-2 px-2.5 rounded-xl text-xs font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/40 transition"
            : "py-2 px-2.5 rounded-xl text-xs font-bold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition";
        }}
        if (aBtn) {{
          aBtn.className = !isS
            ? "py-2 px-2.5 rounded-xl text-xs font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/40 transition"
            : "py-2 px-2.5 rounded-xl text-xs font-bold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition";
        }}
      }}
      function switchLeagueSubTab(tab) {{
        var panels = {{
          standings: document.getElementById("leagueSubStandings"),
          fixtures: document.getElementById("leagueSubFixtures"),
          results: document.getElementById("leagueSubResults")
        }};
        var btns = {{
          standings: document.getElementById("leagueTabStandings"),
          fixtures: document.getElementById("leagueTabFixtures"),
          results: document.getElementById("leagueTabResults")
        }};
        Object.keys(panels).forEach(function(k) {{
          if (panels[k]) panels[k].classList.toggle("hidden", k !== tab);
          if (btns[k]) {{
            btns[k].className = (k === tab)
              ? "py-2.5 px-3 rounded-xl text-xs font-extrabold bg-indigo-500/20 text-indigo-200 border border-indigo-400/50 transition"
              : "py-2.5 px-3 rounded-xl text-xs font-extrabold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition";
          }}
        }});
      }}
      function filterLeagueSideItems(q) {{
        var term = (q || "").toLowerCase().trim();
        var sel = document.getElementById("leagueQuickSelect");
        if (!sel) return;
        for (var i = 0; i < sel.options.length; i++) {{
          var txt = (sel.options[i].text || "").toLowerCase();
          sel.options[i].hidden = term.length > 0 && txt.indexOf(term) === -1;
        }}
      }}
    </script>
    """

    schema_obj = {
        "@context": "https://schema.org",
        "@type": "SportsLeague",
        "name": display_league,
        "sport": "Football",
        "url": canonical_url,
    }
    return shell_layout(
        title=title,
        description=description,
        canonical_url=canonical_url,
        active_nav="ligler",
        breadcrumb_html=breadcrumb,
        main_html=main_html,
        schema_obj=schema_obj,
    )


def update_sitemap(new_locs: list[str]) -> int:
    if not SITEMAP_FILE.exists():
        return 0
    ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ET.register_namespace("", ns)
    tree = ET.parse(SITEMAP_FILE)
    root = tree.getroot()
    existing = {el.text.strip() for el in root.findall(f"{{{ns}}}url/{{{ns}}}loc") if el.text}
    today = datetime.now().strftime("%Y-%m-%d")
    added = 0
    for loc in new_locs:
        if loc not in existing:
            u = ET.SubElement(root, f"{{{ns}}}url")
            ET.SubElement(u, f"{{{ns}}}loc").text = loc
            ET.SubElement(u, f"{{{ns}}}lastmod").text = today
            ET.SubElement(u, f"{{{ns}}}changefreq").text = "daily"
            ET.SubElement(u, f"{{{ns}}}priority").text = "0.8"
            existing.add(loc)
            added += 1
    if added > 0:
        ET.indent(tree, space="  ")
        tree.write(SITEMAP_FILE, encoding="utf-8", xml_declaration=True)
        txt = SITEMAP_FILE.read_text(encoding="utf-8")
        if txt.startswith("<?xml version='1.0' encoding='utf-8'?>"):
            SITEMAP_FILE.write_text(
                txt.replace("<?xml version='1.0' encoding='utf-8'?>", '<?xml version="1.0" encoding="UTF-8"?>', 1),
                encoding="utf-8",
            )
    return added



ALLOWED_COUNTRIES = {
    "england", "ingiltere",
    "spain", "ispanya",
    "france", "fransa",
    "germany", "almanya",
    "turkey", "turkiye",
    "italy", "italya",
    "netherlands", "hollanda",
    "portugal", "portekiz",
    "belgium", "belcika",
    "scotland", "iskocya",
    "austria", "avusturya",
    "switzerland", "isvicre",
    "greece", "yunanistan",
    "croatia", "hirvatistan",
    "czechia", "czech republic", "cekya",
    "poland", "polonya",
    "denmark", "danimarka",
    "norway", "norvec",
    "sweden", "isvec",
    "uefa", "uefa avrupa kupalari", "avrupa", "europe"
}

def main() -> None:
    stats_raw = json.loads(STATS_FILE.read_text(encoding="utf-8")) if STATS_FILE.exists() else {}
    stats_meta = stats_raw.get("meta", {}) if isinstance(stats_raw, dict) else {}
    team_records = stats_raw.get("takimlar", []) if isinstance(stats_raw, dict) else []

    standings_raw = json.loads(STANDINGS_FILE.read_text(encoding="utf-8")) if STANDINGS_FILE.exists() else {}
    standings_meta = standings_raw.get("meta", {}) if isinstance(standings_raw, dict) else {}
    standings_ligler = standings_raw.get("ligler", {}) if isinstance(standings_raw, dict) else {}

    fixtures_raw = json.loads(FIXTURES_FILE.read_text(encoding="utf-8")) if FIXTURES_FILE.exists() else {}
    fixtures_ligler = fixtures_raw.get("ligler", {}) if isinstance(fixtures_raw, dict) else {}

    espn_raw = json.loads(ESPN_PAST_FILE.read_text(encoding="utf-8")) if ESPN_PAST_FILE.exists() else {}
    espn_maclar = espn_raw.get("maclar", {}) if isinstance(espn_raw, dict) else {}

    raw_upd = (
        standings_meta.get("updated_at")
        or stats_meta.get("guncelleme")
        or stats_meta.get("updated_at")
        or ""
    )
    updated_str = format_dt(str(raw_upd))

    target_keys = sorted(
        {k for k in set(standings_ligler.keys()) | set(fixtures_ligler.keys()) if is_target_league(k)}
    )

    teams_by_slug: dict[str, list[dict]] = {}
    team_names_by_slug: dict[str, str] = {}
    allowed_league_slugs = {league_slug(k) for k in target_keys}

    filtered_team_records = []
    for rec in team_records:
        if not isinstance(rec, dict):
            continue
        kat_low = str(rec.get("kategori") or "").lower()
        if "kad" in kat_low or "women" in kat_low:
            continue

        t_name = str(rec.get("takim") or "").strip()
        t_slug = slugify_tr(t_name)
        if not t_slug:
            continue

        u_raw = str(rec.get("ulke") or "").strip()
        u_slug = slugify_tr(u_raw)
        lig_val = str(rec.get("lig") or "").strip()
        lig_slug = slugify_tr(lig_val)

        if t_slug in {
            "england", "spain", "france", "germany", "turkey", "turkiye",
            "italy", "netherlands", "portugal", "belgium", "scotland",
            "austria", "switzerland", "greece", "croatia", "czechia",
            "poland", "denmark", "norway", "sweden"
        } and not lig_val:
            continue

        if "fenerbah" in t_slug:
            filtered_team_records.append(rec)
            continue

        if u_slug and u_slug not in ALLOWED_COUNTRIES:
            continue

        excluded_team_league = any(
            bad in lig_slug for bad in ("women", "kad", "cup", "pokal", "trophy", "qualif", "u21", "u19", "youth")
        )
        if lig_slug and excluded_team_league:
            continue

        filtered_team_records.append(rec)
    team_records = filtered_team_records
    league_tokens = (
        "super-lig",
        "premier-league",
        "championship",
        "la-liga",
        "laliga",
        "segunda",
        "ligue-1",
        "ligue-one",
        "ligue-2",
        "ligue-two",
        "bundesliga",
        "serie-a",
        "serie-b",
        "eredivisie",
        "primeira-liga",
        "liga-portugal",
        "pro-league",
        "first-div",
        "premiership",
        "super-league",
        "superleague",
        "hnl",
        "ekstraklasa",
        "superliga",
        "eliteserien",
        "allsvenskan",
        "superettan",
        "champions-league",
        "champs-league",
        "europa-league",
        "conference-league",
    )




    for rec in team_records:
        if not isinstance(rec, dict) or rec.get("kategori") == "Kadınlar":
            continue
        t_name = str(rec.get("takim") or "").strip()
        if not t_name:
            continue
        t_slug = slugify_tr(t_name)
        if not t_slug:
            continue
        rec_lig_slug = slugify_tr(str(rec.get("lig") or ""))
        if "fenerbah" not in t_slug and not any(al in rec_lig_slug or rec_lig_slug in al for al in allowed_league_slugs if al):
            continue
        teams_by_slug.setdefault(t_slug, []).append(rec)
        if t_slug not in team_names_by_slug:
            team_names_by_slug[t_slug] = t_name

    team_slug_map: dict[str, str] = {k: k for k in teams_by_slug}
    for k in target_keys:
        for grp in ((standings_ligler.get(k) or {}).get("gruplar") or []):
            for row in (grp.get("tablo") or []):
                t_ad = str(row.get("takim") or "").strip()
                if t_ad:
                    s = slugify_tr(t_ad)
                    if s in teams_by_slug:
                        team_slug_map[s] = s

    TEAMS_DIR.mkdir(parents=True, exist_ok=True)
    LEAGUES_DIR.mkdir(parents=True, exist_ok=True)

    sitemap_locs: list[str] = []
    team_count = 0
    for t_slug, comps in sorted(teams_by_slug.items()):
        html_str = build_team_html(team_names_by_slug[t_slug], t_slug, comps, updated_str)
        (TEAMS_DIR / f"{t_slug}.html").write_text(html_str, encoding="utf-8")
        sitemap_locs.append(f"{BASE_URL}/takimlar/{t_slug}")
        team_count += 1

    espn_by_key: dict[str, list[dict]] = {}
    if isinstance(espn_maclar, dict):
        for m in espn_maclar.values():
            if not isinstance(m, dict):
                continue
            sk = str(m.get("sport_key") or "").strip()
            if sk in target_keys:
                espn_by_key.setdefault(sk, []).append(m)

    all_leagues_nav: list[tuple[str, str, str]] = []
    for k in target_keys:
        s_slug = league_slug(k)
        if not s_slug:
            continue
        s_entry = standings_ligler.get(k) or {}
        s_info = s_entry.get("lig_bilgisi") or {}
        tr_c, tr_l = TR_LEAGUE_LABELS.get(k, ("", ""))
        d_l = tr_l or str(s_info.get("name") or s_info.get("short_name") or "").strip() or s_slug.replace("-", " ").title()
        all_leagues_nav.append((s_slug, d_l, tr_c))
    all_leagues_nav.sort(key=lambda x: x[1].lower())

    league_count = 0
    for k in target_keys:
        l_slug = league_slug(k)
        if not l_slug:
            continue
        l_team_recs = [
            rec for comps in teams_by_slug.values() for rec in comps
            if isinstance(rec, dict) and (
                league_slug(str(rec.get("lig") or "")) == l_slug
                or l_slug in slugify_tr(str(rec.get("lig") or ""))
                or slugify_tr(str(rec.get("lig") or "")) in l_slug
            )
        ]
        l_html = build_league_html(
            sport_key=k,
            l_slug=l_slug,
            standings_entry=standings_ligler.get(k) or {},
            fixture_matches=fixtures_ligler.get(k) or [],
            espn_past_matches=espn_by_key.get(k) or [],
            team_slug_map=team_slug_map,
            updated_str=updated_str,
            league_team_recs=l_team_recs,
            all_leagues_nav=all_leagues_nav,
        )
        (LEAGUES_DIR / f"{l_slug}.html").write_text(l_html, encoding="utf-8")
        sitemap_locs.append(f"{BASE_URL}/ligler/{l_slug}")
        league_count += 1

    added_urls = update_sitemap(sitemap_locs)
    print(f"Uretilen lig sayfasi: {league_count} | Uretilen takim sayfasi: {team_count} | sitemap yeni URL: {added_urls}")


if __name__ == "__main__":
    main()
