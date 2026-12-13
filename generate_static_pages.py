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
    badge_txt = f"{primary_country} • {primary_league}" if primary_country else primary_league
    lig_summary = ", ".join(f"{r.get('lig')} ({r.get('P')} puan, {r.get('O')} ma?)" for r in comps)
    title = f"{team_name} İstatistikleri, Puan Durumu ve Son Maçlar | Futbol Analiz AI"
    description = (
        f"{team_name} güncel istatistikleri, puan durumu, iç saha ve deplasman performans?; "
        f"gol, xG, korner, kart ve 2.5 Üst / KG var verileri Futbol Analiz AI'de."
    )
    breadcrumb = (
        '<a href="/index.html" class="hover:text-emerald-300 transition">Ana Sayfa</a>'
        '<span>/</span>'
        '<a href="/takimlar.html" class="hover:text-emerald-300 transition">Takımlar</a>'
        '<span>/</span>'
        f'<span class="text-slate-200 font-semibold">{html.escape(team_name)}</span>'
    )
    cards_html = "\n".join(render_team_comp_card(r) for r in comps)
    upd_line = (
        f'Son veri güncellemesi: <span class="text-slate-200 font-semibold">{html.escape(updated_str)}</span>.'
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
          <h1 class="text-2xl sm:text-3xl font-extrabold text-white mt-1.5">{html.escape(team_name)} İstatistikleri, Puan Durumu ve Form</h1>
          <p class="text-xs sm:text-sm text-slate-300 mt-1">Güncel kulvar istatistikleri, iç saha/deplasman kırılımı ve ma? metrikleri tek ekranda.</p>
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <a href="/takimlar.html" class="px-3.5 py-2 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 font-bold border border-emerald-500/40 transition">Tüm Takımlar</a>
        <a href="/ligler.html" class="px-3.5 py-2 rounded-xl bg-slate-900/90 hover:bg-slate-800 text-slate-200 font-bold border border-slate-700/80 transition">Tüm Ligler</a>
      </div>
    </div>

    <p class="text-xs sm:text-sm text-slate-300 leading-relaxed">
      Bu sayfa <strong>{html.escape(team_name)}</strong> takım?n?n güncel sezon ve kulvar istatistiklerini; iç saha ve deplasman kırılımlar?n?,
      ma? başı atılan/yenilen gol ortalamalar?n?, xG/xGA verilerini, korner ve kart ortalamalar?n? ile 2.5 Üst, KG var ve İY 0.5 Üst istatistiklerini sunar.
      {upd_line}
    </p>

    <section class="space-y-3">
      <h2 class="text-lg font-extrabold text-white">Kulvar İstatistikleri ve Puan Durumu</h2>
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



STATUS_TR_MAP = {
    "scheduled": "Planland\u0131",
    "pre": "Planland\u0131",
    "not_started": "Planland\u0131",
    "in_progress": "Canl\u0131",
    "live": "Canl\u0131",
    "ht": "\u0130lk Yar\u0131",
    "halftime": "Devre Aras\u0131",
    "final": "Tamamland\u0131",
    "post": "Tamamland\u0131",
    "full_time": "Tamamland\u0131",
    "ft": "Tamamland\u0131",
    "postponed": "Ertelendi",
    "canceled": "\u0130ptal Edildi",
    "cancelled": "\u0130ptal Edildi",
    "suspended": "Ask\u0131da",
    "abandoned": "Yar\u0131da Kald\u0131",
}

def _translate_status_tr(raw_status: object) -> str:
    s = str(raw_status or "").strip()
    if not s:
        return "Planland\u0131"
    key = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
    return STATUS_TR_MAP.get(key, s)

def _clean_group_title_tr(raw_title: object, fallback_league: str = "") -> str:
    t = str(raw_title or "").strip()
    if not t:
        return fallback_league or "Puan Durumu"
    t = re.sub(r"^\d{4}[-/]\d{2,4}\s+", "", t).strip()
    t = re.sub(r"^2\.\s*German\s+Bundesliga$", "2. Bundesliga", t, flags=re.I)
    t = re.sub(r"^German\s+Bundesliga$", "Bundesliga", t, flags=re.I)
    for k_sl, (_c_s, l_s) in LEAGUE_TR_BY_SLUG.items():
        if t.lower() == k_sl.replace("-", " ") or t.lower() == l_s.lower():
            return l_s
    return t or (fallback_league or "Puan Durumu")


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
        if k in rec and rec[k] not in (None, "", "-", "—"):
            try:
                s = str(rec[k]).replace("%", "").replace(",", ".").strip()
                val = float(s)
                return val
            except ValueError:
                continue
    return None


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "—"
    pct = val * 100.0 if 0.0 < val <= 1.0 else val
    return f"%{pct:.1f}"


def _fmt_num(val: float | None, decimals: int = 2) -> str:
    if val is None:
        return "—"
    return f"{val:.{decimals}f}"



LEAGUE_TR_BY_SLUG = {
    'austria-bundesliga': ('Avusturya', 'Bundesliga'),
    'belgium-first-div': ('Belçika', 'Pro League'),
    'denmark-superliga': ('Danimarka', 'Superliga'),
    'england-championship': ('İngiltere', 'Championship'),
    'england-premier-league': ('İngiltere', 'Premier League'),
    'france-ligue-one': ('Fransa', 'Ligue 1'),
    'france-ligue-two': ('Fransa', 'Ligue 2'),
    'germany-bundesliga': ('Almanya', 'Bundesliga'),
    'germany-bundesliga2': ('Almanya', '2. Bundesliga'),
    'greece-super-league': ('Yunanistan', 'Super League'),
    'italy-serie-a': ('İtalya', 'Serie A'),
    'italy-serie-b': ('İtalya', 'Serie B'),
    'netherlands-eredivisie': ('Hollanda', 'Eredivisie'),
    'norway-eliteserien': ('Norveç', 'Eliteserien'),
    'poland-ekstraklasa': ('Polonya', 'Ekstraklasa'),
    'portugal-primeira-liga': ('Portekiz', 'Primeira Liga'),
    'soccer-austria-bundesliga': ('Avusturya', 'Bundesliga'),
    'soccer-belgium-first-div': ('Belçika', 'Pro League'),
    'soccer-denmark-superliga': ('Danimarka', 'Superliga'),
    'soccer-england-championship': ('İngiltere', 'Championship'),
    'soccer-england-premier-league': ('İngiltere', 'Premier League'),
    'soccer-france-ligue-one': ('Fransa', 'Ligue 1'),
    'soccer-france-ligue-two': ('Fransa', 'Ligue 2'),
    'soccer-germany-bundesliga': ('Almanya', 'Bundesliga'),
    'soccer-germany-bundesliga2': ('Almanya', '2. Bundesliga'),
    'soccer-greece-super-league': ('Yunanistan', 'Super League'),
    'soccer-italy-serie-a': ('İtalya', 'Serie A'),
    'soccer-italy-serie-b': ('İtalya', 'Serie B'),
    'soccer-netherlands-eredivisie': ('Hollanda', 'Eredivisie'),
    'soccer-norway-eliteserien': ('Norveç', 'Eliteserien'),
    'soccer-poland-ekstraklasa': ('Polonya', 'Ekstraklasa'),
    'soccer-portugal-primeira-liga': ('Portekiz', 'Primeira Liga'),
    'soccer-spain-la-liga': ('İspanya', 'La Liga'),
    'soccer-spain-segunda-division': ('İspanya', 'La Liga 2'),
    'soccer-sweden-allsvenskan': ('İsveç', 'Allsvenskan'),
    'soccer-sweden-superettan': ('İsveç', 'Superettan'),
    'soccer-switzerland-superleague': ('İsviçre', 'Super League'),
    'soccer-turkey-1-lig': ('Türkiye', '1. Lig'),
    'soccer-turkey-super-league': ('Türkiye', 'Süper Lig'),
    'soccer-uefa-champs-league': ('UEFA', 'Şampiyonlar Ligi'),
    'soccer-uefa-europa-conference-league': ('UEFA', 'Konferans Ligi'),
    'soccer-uefa-europa-league': ('UEFA', 'Avrupa Ligi'),
    'spain-la-liga': ('İspanya', 'La Liga'),
    'spain-segunda-division': ('İspanya', 'La Liga 2'),
    'sweden-allsvenskan': ('İsveç', 'Allsvenskan'),
    'sweden-superettan': ('İsveç', 'Superettan'),
    'switzerland-superleague': ('İsviçre', 'Super League'),
    'turkey-1-lig': ('Türkiye', '1. Lig'),
    'turkey-super-league': ('Türkiye', 'Süper Lig'),
    'uefa-champs-league': ('UEFA', 'Şampiyonlar Ligi'),
    'uefa-europa-conference-league': ('UEFA', 'Konferans Ligi'),
    'uefa-europa-league': ('UEFA', 'Avrupa Ligi'),
}

def _resolve_tr_league_name(l_slug: str, sport_key: str = "", raw_name: str = "", tr_country: str = "", tr_league: str = "") -> tuple[str, str]:
    if tr_league:
        return (tr_country or "Avrupa", tr_league)
    for cand in (
        l_slug,
        sport_key.replace("_", "-"),
        sport_key.replace("soccer_", "").replace("_", "-"),
    ):
        if cand in LEAGUE_TR_BY_SLUG:
            c_m, l_m = LEAGUE_TR_BY_SLUG[cand]
            return (tr_country or c_m or "Avrupa", l_m)
    clean_raw = re.sub(r"^\d{4}[-/]\d{2,4}\s+", "", str(raw_name or "")).strip()
    clean_raw = re.sub(r"^German\s+Bundesliga$", "Bundesliga", clean_raw, flags=re.I)
    clean_raw = re.sub(r"^2\.\s*German\s+Bundesliga$", "2. Bundesliga", clean_raw, flags=re.I)
    return (tr_country or "Avrupa", clean_raw or l_slug.replace("-", " ").title())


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
    _c_raw, _l_raw = TR_LEAGUE_LABELS.get(sport_key, ("", ""))
    raw_name = str(lig_info.get("name") or lig_info.get("short_name") or "").strip()
    display_country, display_league = _resolve_tr_league_name(
        l_slug, sport_key=sport_key, raw_name=raw_name, tr_country=_c_raw, tr_league=_l_raw
    )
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
    title = f"{display_league} Puan Durumu, Fikst\u00fcr ve Ma\u00e7 Sonu\u00e7lar\u0131 | Futbol Analiz AI"
    description = (
        f"{display_league} puan durumu, yakla\u015fan fikst\u00fcr ve son ma\u00e7 sonu\u00e7lar\u0131. "
        f"G\u00fcncel s\u0131ralama, averaj ve ma\u00e7 istatistikleri Futbol Analiz AI'de."
    )
    breadcrumb = (
        '<a href="/index.html" class="hover:text-emerald-300 transition">Ana Sayfa</a>'
        '<span>/</span>'
        '<a href="/ligler.html" class="hover:text-emerald-300 transition">Ligler</a>'
        '<span>/</span>'
        f'<span class="text-slate-200 font-semibold">{html.escape(display_league)}</span>'
    )

    gruplar = (standings_entry or {}).get("gruplar") or []
    rows_flat = [
        r for g in gruplar for r in (g.get("tablo") or []) if isinstance(r, dict)
    ]
    recs = [r for r in (league_team_recs or []) if isinstance(r, dict)]

    team_count_val = len(rows_flat) if rows_flat else len(recs)
    leader_name = str(rows_flat[0].get("takim") or "—").strip() if rows_flat else "—"
    leader_slug = team_slug_map.get(slugify_tr(leader_name), slugify_tr(leader_name))

    tot_o = sum(int(r.get("O") or 0) for r in rows_flat)
    tot_ag = sum(int(r.get("AG") or r.get("A") or 0) for r in rows_flat)
    match_slots = tot_o / 2.0

    def _avg_metric(keys: tuple[str, ...]) -> float | None:
        vals = [v for r in recs for v in [_pick_metric(r, keys)] if v is not None]
        return (sum(vals) / len(vals)) if vals else None

    mbg_val = _avg_metric(("mac_basi_gol",))
    if mbg_val is not None:
        avg_goals_str = f"{mbg_val:.2f}"
    elif match_slots > 0 and tot_ag > 0:
        avg_goals_str = f"{(tot_ag / match_slots):.2f}"
    else:
        avg_goals_str = "—"

    over25_str = _fmt_pct(_avg_metric(("yuzde_25_ust", "over25", "ust_2_5")))
    btts_str = _fmt_pct(_avg_metric(("yuzde_kg_var", "btts", "kg_var")))
    ht05_str = _fmt_pct(_avg_metric(("yuzde_iy05_ust", "ht_over05", "iy_0_5_ust")))
    over35_str = _fmt_pct(_avg_metric(("yuzde_35_ust", "over35", "ust_3_5")))
    corners_str = _fmt_num(_avg_metric(("ort_korner", "korner_ort")), 1)
    cards_str = _fmt_num(_avg_metric(("ort_kart", "ort_sari_kart", "sari_kart_ort")), 1)

    home_win_avg = _avg_metric(("galibiyet_yuzde",))
    if home_win_avg is not None:
        home_win_str = _fmt_pct(home_win_avg)
    elif tot_o > 0:
        tot_g = sum(int(r.get("G") or 0) for r in rows_flat)
        home_win_str = f"%{((tot_g / tot_o) * 100.0):.1f}"
    else:
        home_win_str = "—"

    if tot_o > 0:
        tot_b = sum(int(r.get("B") or 0) for r in rows_flat)
        tot_m = sum(int(r.get("M") or 0) for r in rows_flat)
        draw_str = f"%{((tot_b / tot_o) * 100.0):.1f}"
        away_win_str = f"%{((tot_m / tot_o) * 100.0):.1f}"
    else:
        draw_str = away_win_str = "—"

    nav_options = []
    for item_slug, item_name, _item_country in (all_leagues_nav or []):
        sel = " selected" if item_slug == l_slug else ""
        nav_options.append(f'<option value="/ligler/{html.escape(item_slug)}.html"{sel}>{html.escape(item_name)}</option>')
    league_select_html = (
        '<select id="leagueQuickSelect" onchange="if(this.value)window.location.href=this.value;" '
        'class="w-full rounded-xl bg-[#070b17] border border-slate-800 px-3 py-2.5 text-xs font-bold text-slate-100 focus:outline-none focus:border-emerald-400">'
        + "".join(nav_options)
        + "</select>"
    )

    top_attackers = sorted(
        recs,
        key=lambda r: (
            _pick_metric(r, ("mac_basi_gol", "yuzde_25_ust", "P")) or 0.0,
            float(r.get("AG") or 0),
        ),
        reverse=True,
    )[:8]

    def _render_royalty_box(entry: dict) -> str:
        goals = (entry or {}).get("gol_kralligi")
        assists = (entry or {}).get("asist_kralligi")
        g_rows = [x for x in goals if isinstance(x, dict)] if isinstance(goals, list) else []
        a_rows = [x for x in assists if isinstance(x, dict)] if isinstance(assists, list) else []

        def _items_html(rows_list: list, mode_key: str) -> str:
            if not rows_list:
                return '<div class="text-[11px] text-slate-500 text-center py-3">Bu kategori i\u00e7in veri yok.</div>'
            val_cls = "text-sky-400" if mode_key == "ASSISTS" else "text-emerald-400"
            out_items = []
            for idx, r in enumerate(rows_list[:10]):
                sira_val = html.escape(str(r.get("sira") or (idx + 1)))
                logo_url = str(r.get("takim_logo") or "").strip()
                logo_html = (
                    f'<img src="{html.escape(logo_url)}" class="w-4 h-4 object-contain shrink-0" onerror="this.onerror=null;this.src=\'https://a.espncdn.com/i/teamlogos/soccer/500/default-team-logo-500.png\'">'
                    if logo_url else ""
                )
                oyuncu_txt = html.escape(str(r.get("oyuncu") or "-"))
                takim_txt = html.escape(str(r.get("takim") or "-"))
                deger_txt = html.escape(str(r.get("deger") if r.get("deger") is not None else ""))
                out_items.append(
                    f'<div class="flex items-center justify-between gap-2 py-1.5 px-2 rounded-lg bg-slate-950/60 border border-slate-800/60">'
                    f'<div class="flex items-center gap-2 min-w-0">'
                    f'<span class="text-[10px] font-mono text-slate-500 w-3.5 text-center">{sira_val}</span>'
                    f'{logo_html}'
                    f'<div class="min-w-0">'
                    f'<div class="text-[11px] font-semibold text-slate-100 truncate">{oyuncu_txt}</div>'
                    f'<div class="text-[10px] text-slate-400 truncate">{takim_txt}</div>'
                    f'</div></div>'
                    f'<span class="text-xs font-extrabold font-mono {val_cls} shrink-0">{deger_txt}</span>'
                    f'</div>'
                )
            return "\n".join(out_items)
        g_html = _items_html(g_rows, "GOALS")
        a_html = _items_html(a_rows, "ASSISTS")
        return (
            '<div id="sidebar-leaders-card" class="mt-3">'
            '<div class="flex items-center justify-between mb-2">'
            '<span class="text-[11px] font-bold uppercase tracking-wider text-slate-300">Lig Krall\u0131klar\u0131</span>'
            '</div>'
            '<div class="flex items-center gap-1 bg-slate-950/80 p-1 rounded-xl border border-slate-800/80 mb-2">'
            '<button type="button" id="tabBtnScorers" onclick="window.switchLeaderTab(\'GOALS\')" class="flex-1 py-1.5 px-2 rounded-lg text-[11px] font-bold bg-emerald-500/15 border border-emerald-500/40 text-emerald-300">\U0001f947 Gol Krall\u0131\u011f\u0131</button>'
            '<button type="button" id="tabBtnAssists" onclick="window.switchLeaderTab(\'ASSISTS\')" class="flex-1 py-1.5 px-2 rounded-lg text-[11px] font-semibold border border-transparent text-slate-400 hover:text-slate-200">\U0001f3af Asist</button>'
            '</div>'
            '<div id="leaderPanelScorers" class="space-y-1.5 max-h-[360px] overflow-y-auto pr-0.5">'
            f'{g_html}'
            '</div>'
            '<div id="leaderPanelAssists" class="space-y-1.5 max-h-[360px] overflow-y-auto pr-0.5 hidden">'
            f'{a_html}'
            '</div>'
            '</div>'
        )

    royalty_box_html = _render_royalty_box(standings_entry)
    def _render_right_stat_list(mode: str) -> str:
        if not top_attackers:
            return (
                '<div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3 text-xs text-slate-400">'
                'Bu lig i\u00e7in tak\u0131m istatistik kayd\u0131 bulunmuyor.'
                '</div>'
            )
        out = []
        for idx, tr_item in enumerate(top_attackers, start=1):
            t_nm = str(tr_item.get("takim") or "Tak\u0131m").strip()
            t_sl = team_slug_map.get(slugify_tr(t_nm), slugify_tr(t_nm))
            t_lg = display_league
            if mode == "goals":
                val_raw = _pick_metric(tr_item, ("mac_basi_gol",))
                val_txt = f"{val_raw:.2f} G/M" if val_raw is not None else "\u2014"
            else:
                val_raw = _pick_metric(tr_item, ("yuzde_25_ust", "yuzde_kg_var"))
                val_txt = _fmt_pct(val_raw)
            out.append(
                f'<a href="/takimlar/{html.escape(t_sl)}.html" '
                f'class="flex items-center justify-between gap-2 rounded-xl bg-[#070b17] hover:bg-slate-900/90 border border-slate-800/80 px-3 py-2.5 transition">'
                f'<div class="flex items-center gap-2.5 min-w-0">'
                f'<span class="text-[11px] font-bold text-slate-500 w-4 shrink-0">{idx}</span>'
                f'<div class="min-w-0">'
                f'<div class="text-xs font-bold text-slate-100 truncate">{html.escape(t_nm)}</div>'
                f'<div class="text-[11px] text-slate-400 truncate">{html.escape(t_lg)}</div>'
                f'</div></div>'
                f'<span class="text-xs font-extrabold text-emerald-400 shrink-0">{html.escape(val_txt)}</span>'
                f'</a>'
            )
        return "\n".join(out)

    right_goals_html = _render_right_stat_list("goals")
    right_assists_html = _render_right_stat_list("assists")

    standings_html = f'<div class="overflow-x-auto">{render_standings_groups(gruplar, team_slug_map)}</div>'
    fixtures_html = f'<div class="overflow-x-auto">{render_match_table(upcoming, is_result=False, team_slug_map=team_slug_map, empty_msg="Bu lig i\u00e7in planlanm\u0131\u015f yakla\u015fan ma\u00e7 bulunmuyor.")}</div>'
    results_html = f'<div class="overflow-x-auto">{render_match_table(past_combined, is_result=True, team_slug_map=team_slug_map, empty_msg="Bu lig i\u00e7in tamamlanm\u0131\u015f ma\u00e7 sonucu bulunmuyor.")}</div>'

    upd_badge = f"Son g\u00fcncelleme: {html.escape(updated_str)}" if updated_str else ""

    main_html = f"""
    <div class="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
      <!-- SOL SUTUN: LIG FILTRE VE TAKIM PERFORMANS SIRASI -->
      <aside class="xl:col-span-3 min-w-0 rounded-2xl bg-[#0b1021]/95 border border-slate-800/90 p-4 space-y-4">
        <div class="space-y-2.5">
          <input id="leagueSideSearch" type="text" oninput="filterLeagueSideItems(this.value)"
                 placeholder="\u00dclke, lig veya tak\u0131m ara..."
                 class="w-full rounded-xl bg-[#070b17] border border-slate-800 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-400" />
          {league_select_html}
        </div>

        {royalty_box_html}
          </div>
        </div>

      </aside>

      <!-- ORTA SUTUN: LIG METRIK KARTLARI VE PUAN/FIKSTUR/SONUCLAR -->
      <section class="xl:col-span-6 min-w-0 space-y-4">
        <div class="rounded-2xl bg-[#0b1021]/95 border border-slate-800/90 p-5 space-y-4">
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div class="min-w-0">
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-[11px] font-bold px-2.5 py-0.5 rounded-md bg-slate-800 text-slate-200">{html.escape(display_country)}</span>
                <span class="text-[11px] font-bold px-2.5 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">L\u0130G</span>
                {f'<span class="text-xs text-slate-400">{season_txt}</span>' if season_txt else ''}
              </div>
              <h1 class="text-2xl sm:text-3xl font-extrabold text-white mt-2">{html.escape(display_league)}</h1>
              <p class="text-xs text-slate-400 mt-1">{html.escape(display_league)} puan durumu, fikst\u00fcr, ma\u00e7 sonu\u00e7lar\u0131 ve istatistikleri. {upd_badge}</p>
            </div>
            <a href="/index.html" class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-slate-200 font-bold text-xs border border-slate-700/80 transition shrink-0">
              Ma\u00e7 B\u00fclteni
            </a>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">TAKIM SAYISI</div>
              <div class="text-lg font-extrabold text-sky-400 mt-1">{team_count_val or "—"}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">MA\u00c7 BA\u015eI GOL</div>
              <div class="text-lg font-extrabold text-amber-400 mt-1">{avg_goals_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">L\u0130DER / Z\u0130RVE</div>
              <a href="/takimlar/{html.escape(leader_slug)}.html" class="block text-base font-extrabold text-emerald-400 hover:underline truncate mt-1">{html.escape(leader_name)}</a>
            </div>

            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">2.5 \u00dcST</div>
              <div class="text-lg font-extrabold text-amber-400 mt-1">{over25_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">KG VAR</div>
              <div class="text-lg font-extrabold text-sky-400 mt-1">{btts_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">\u0130Y 0.5 \u00dcST</div>
              <div class="text-lg font-extrabold text-emerald-400 mt-1">{ht05_str}</div>
            </div>

            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">3.5 \u00dcST</div>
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
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">EV GAL\u0130B\u0130YET</div>
              <div class="text-lg font-extrabold text-emerald-400 mt-1">{home_win_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">BERABERL\u0130K</div>
              <div class="text-lg font-extrabold text-amber-400 mt-1">{draw_str}</div>
            </div>
            <div class="rounded-xl bg-[#070b17] border border-slate-800/80 p-3.5 text-center">
              <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">DEP. GAL\u0130B\u0130YET</div>
              <div class="text-lg font-extrabold text-sky-400 mt-1">{away_win_str}</div>
            </div>
          </div>
        </div>

        <div class="rounded-2xl bg-[#0b1021]/95 border border-slate-800/90 p-3 space-y-3">
          <div class="grid grid-cols-3 gap-2">
            <button type="button" id="leagueTabStandings" onclick="switchLeagueSubTab('standings')"
                    class="py-2.5 px-3 rounded-xl text-xs font-extrabold bg-indigo-500/20 text-indigo-200 border border-indigo-400/50 transition">
              Puan Durumu
            </button>
            <button type="button" id="leagueTabFixtures" onclick="switchLeagueSubTab('fixtures')"
                    class="py-2.5 px-3 rounded-xl text-xs font-extrabold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition">
              Fikst\u00fcr ({len(upcoming)})
            </button>
            <button type="button" id="leagueTabResults" onclick="switchLeagueSubTab('results')"
                    class="py-2.5 px-3 rounded-xl text-xs font-extrabold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition">
              Sonu\u00e7lar ({len(past_combined)})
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
        </div>
      </section>

      <!-- SAG SUTUN: LIG ISTATISTIK LIDERLERI -->
      <aside class="xl:col-span-3 min-w-0 rounded-2xl bg-[#0b1021]/95 border border-slate-800/90 p-4 space-y-3">
        <div class="text-[11px] font-extrabold uppercase tracking-wider text-slate-400">L\u0130G \u0130STAT\u0130ST\u0130K L\u0130DERLER\u0130</div>
        <div class="grid grid-cols-2 gap-2">
          <button type="button" id="rightTabBtnGoals" onclick="switchRightStatTab('goals')"
                  class="py-2 px-2.5 rounded-xl text-xs font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/40 transition">
            Gol Krall\u0131\u011f\u0131
          </button>
          <button type="button" id="rightTabBtnAssists" onclick="switchRightStatTab('assists')"
                  class="py-2 px-2.5 rounded-xl text-xs font-bold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition">
            Asist
          </button>
        </div>
        <div id="rightPanelGoals" class="space-y-2">
          {right_goals_html}
        </div>
        <div id="rightPanelAssists" class="space-y-2 hidden">
          {right_assists_html}
        </div>
      </aside>


    </div>

    <script>
      function switchLeaderTab(mode) {{
        var sPanel = document.getElementById("leaderPanelScorers");
        var aPanel = document.getElementById("leaderPanelAssists");
        var sBtn = document.getElementById("tabBtnScorers");
        var aBtn = document.getElementById("tabBtnAssists");
        var isS = (mode === "scorers" || mode === "GOALS");
        if (sPanel) sPanel.classList.toggle("hidden", !isS);
        if (aPanel) aPanel.classList.toggle("hidden", isS);
        if (sBtn) {{
          sBtn.className = isS
            ? "flex-1 py-1.5 px-2 rounded-lg text-[11px] font-bold bg-emerald-500/15 border border-emerald-500/40 text-emerald-300"
            : "flex-1 py-1.5 px-2 rounded-lg text-[11px] font-semibold border border-transparent text-slate-400 hover:text-slate-200";
        }}
        if (aBtn) {{
          aBtn.className = !isS
            ? "flex-1 py-1.5 px-2 rounded-lg text-[11px] font-bold bg-sky-500/15 border border-sky-500/40 text-sky-300"
            : "flex-1 py-1.5 px-2 rounded-lg text-[11px] font-semibold border border-transparent text-slate-400 hover:text-slate-200";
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
      function switchRightStatTab(mode) {{
        var gPanel = document.getElementById("rightPanelGoals");
        var aPanel = document.getElementById("rightPanelAssists");
        var gBtn = document.getElementById("rightTabBtnGoals");
        var aBtn = document.getElementById("rightTabBtnAssists");
        var isG = mode === "goals";
        if (gPanel) gPanel.classList.toggle("hidden", !isG);
        if (aPanel) aPanel.classList.toggle("hidden", isG);
        if (gBtn) {{
          gBtn.className = isG
            ? "py-2 px-2.5 rounded-xl text-xs font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/40 transition"
            : "py-2 px-2.5 rounded-xl text-xs font-bold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition";
        }}
        if (aBtn) {{
          aBtn.className = !isG
            ? "py-2 px-2.5 rounded-xl text-xs font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/40 transition"
            : "py-2 px-2.5 rounded-xl text-xs font-bold bg-[#070b17] text-slate-300 border border-slate-800 hover:border-slate-700 transition";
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
        entry_obj = standings_ligler.get(k) or {}
        league_table_teams = {
            slugify_tr(str(r.get("takim") or ""))
            for g in (entry_obj.get("gruplar") or [])
            if isinstance(g, dict)
            for r in (g.get("tablo") or [])
            if isinstance(r, dict) and str(r.get("takim") or "").strip()
        }
        tr_c_chk, tr_l_chk = TR_LEAGUE_LABELS.get(k, ("", ""))
        valid_lig_slugs = {
            s for s in (
                l_slug,
                slugify_tr(k.replace("soccer_", "").replace("_", "-")),
                slugify_tr(tr_l_chk),
            ) if s
        }
        l_team_recs = []
        seen_team_slugs = set()
        for t_sl, comps in teams_by_slug.items():
            for rec in comps:
                if not isinstance(rec, dict):
                    continue
                rec_sk = str(rec.get("sport_key") or "").strip()
                rec_l_slug = league_slug(str(rec.get("lig") or ""))
                in_exact_sport = bool(rec_sk and rec_sk == k)
                in_exact_league = bool(rec_l_slug and rec_l_slug in valid_lig_slugs)
                in_standings_table = bool(t_sl in league_table_teams)
                if in_exact_sport or (in_exact_league and (in_standings_table or not league_table_teams)):
                    if t_sl not in seen_team_slugs:
                        seen_team_slugs.add(t_sl)
                        l_team_recs.append(rec)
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
        # (LEAGUES_DIR / f"{l_slug}.html").write_text(l_html, encoding="utf-8")
        # sitemap_locs.append(f"{BASE_URL}/ligler/{l_slug}")
        league_count += 1

    added_urls = update_sitemap(sitemap_locs)
    print(f"Uretilen lig sayfasi: {league_count} | Uretilen takim sayfasi: {team_count} | sitemap yeni URL: {added_urls}")


if __name__ == "__main__":
    main()
