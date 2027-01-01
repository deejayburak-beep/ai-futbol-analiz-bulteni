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
LEAGUE_STATS_FILE = ROOT / "lig_istatistikleri.json"
SQUADS_FILE = ROOT / "takim_kadrolari.json"
NEWS_FILE = ROOT / "haberler.json"
ESPN_PAST_FILE = ROOT / "espn_gecmis_istatistikler.json"
SITEMAP_FILE = ROOT / "sitemap.xml"
TEAMS_DIR = ROOT / "takimlar"
LEAGUES_DIR = ROOT / "ligler"

EXCLUDED_KEY_SUBSTRINGS = (
    "women",
    "womens",
    "liga_f",
    "wsl",
    "nwsl",
    "qualifying",
    "qualification",
)

ALLOWED_KEY_SUBSTRINGS = (
    "epl",
    "efl_champ",
    "england_premier",
    "england_championship",
    "england_league1",
    "england_league2",
    "spain_la_liga",
    "spain_segunda_division",
    "france_ligue_one",
    "france_ligue_two",
    "germany_bundesliga",
    "germany_bundesliga2",
    "germany_liga3",
    "turkey_super_league",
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
    "spl",
    "scotland_premiership",
    "scotland_championship",
    "austria_bundesliga",
    "austria_2_liga",
    "switzerland_superleague",
    "switzerland_challenge_league",
    "greece_super_league",
    "greece_super_league_2",
    "croatia_hnl",
    "czech_liga",
    "poland_ekstraklasa",
    "denmark_superliga",
    "norway_eliteserien",
    "sweden_allsvenskan",
    "sweden_superettan",
    "finland_veikkausliiga",
    "league_of_ireland",
    "russia_premier_league",
    "usa_mls",
    "mexico_ligamx",
    "brazil_campeonato",
    "brazil_serie_b",
    "argentina_primera_division",
    "chile_campeonato",
    "saudi_arabia_pro_league",
    "japan_j_league",
    "korea_kleague1",
    "china_superleague",
    "australia_aleague",
    "uefa_champs_league",
    "uefa_europa_league",
    "uefa_europa_conference_league",
    "conmebol_copa_libertadores",
    "conmebol_copa_sudamericana",
    "concacaf_leagues_cup",
    "africa_cup_of_nations",
)

TR_LEAGUE_LABELS = {
    "soccer_turkey_super_league": ("Türkiye", "Süper Lig"),
    "soccer_turkey_1_lig": ("Türkiye", "1. Lig"),
    "soccer_england_premier_league": ("İngiltere", "Premier League"),
    "soccer_epl": ("İngiltere", "Premier League"),
    "soccer_efl_champ": ("İngiltere", "Championship"),
    "soccer_england_league1": ("İngiltere", "League One"),
    "soccer_england_league2": ("İngiltere", "League Two"),
    "soccer_germany_liga3": ("Almanya", "3. Liga"),
    "soccer_spl": ("İskoçya", "Premiership"),
    "soccer_finland_veikkausliiga": ("Finlandiya", "Veikkausliiga"),
    "soccer_league_of_ireland": ("İrlanda", "Premier Division"),
    "soccer_russia_premier_league": ("Rusya", "Premier League"),
    "soccer_usa_mls": ("ABD", "MLS"),
    "soccer_mexico_ligamx": ("Meksika", "Liga MX"),
    "soccer_brazil_campeonato": ("Brezilya", "Série A"),
    "soccer_brazil_serie_b": ("Brezilya", "Série B"),
    "soccer_argentina_primera_division": ("Arjantin", "Liga Profesional"),
    "soccer_chile_campeonato": ("Şili", "Primera División"),
    "soccer_saudi_arabia_pro_league": ("Suudi Arabistan", "Pro League"),
    "soccer_japan_j_league": ("Japonya", "J1 League"),
    "soccer_korea_kleague1": ("Güney Kore", "K League 1"),
    "soccer_china_superleague": ("Çin", "Super League"),
    "soccer_australia_aleague": ("Avustralya", "A-League"),
    "soccer_conmebol_copa_libertadores": ("CONMEBOL", "Copa Libertadores"),
    "soccer_conmebol_copa_sudamericana": ("CONMEBOL", "Copa Sudamericana"),
    "soccer_concacaf_leagues_cup": ("CONCACAF", "Leagues Cup"),
    "soccer_africa_cup_of_nations": ("CAF", "Afrika Uluslar Kupası"),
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


def plain_seo_text(val: str) -> str:
    s = html.unescape(str(val or ""))
    return s.replace("&amp;", "&").replace("&#x27;", "'").replace("&#39;", "'")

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


MAJOR_INDEX_LEAGUE_SLUGS = {
    "turkey-super-league",
    "epl",
    "spain-la-liga",
    "italy-serie-a",
    "germany-bundesliga",
    "france-ligue-one",
    "netherlands-eredivisie",
    "portugal-primeira-liga",
    "uefa-champs-league",
    "uefa-europa-league",
    "uefa-europa-conference-league",
}


def shell_layout(
    *,
    title: str,
    description: str,
    canonical_url: str,
    active_nav: str,
    breadcrumb_html: str,
    main_html: str,
    schema_obj: dict,
    allow_index_and_ads: bool = True,
) -> str:
    nav_items = [
        ("bulten", "/", "⚽ Bülten"),
        ("ligler", "/ligler", "🏆 Ligler"),
        ("canli", "/canli", '🔴 Canlı <span id="nav-live-count" class="px-1 py-0.2 rounded-full bg-emerald-400 text-slate-950 text-[10px] font-extrabold leading-tight">0</span>'),
        ("analizler", "/analizler", "📋 Analizler"),
        ("editor", "/editor", "✍️ Editör"),
        ("takimlar", "/takimlar", "📊 Takımlar"),
        ("haberler", "/haberler", "📰 Haberler"),
        ("mac-ozetleri", "/mac-ozetleri", "🎬 Maç Özetleri"),
        ("oran-analiz", "/oran-analiz", "📈 Oran Analiz"),
        ("asistan", "/asistan", "🤖 Asistan"),
        ("rehber", "/rehber", "📘 Rehber"),
    ]
    nav_links = []
    for key, href, label in nav_items:
        is_act = key == active_nav
        cls = (
            "inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold "
            "border border-emerald-500/70 bg-emerald-500/15 text-emerald-300 whitespace-nowrap shrink-0"
            if is_act
            else "inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold "
            "border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white whitespace-nowrap shrink-0"
        )
        nav_links.append(f'      <a href="{href}" class="{cls}">{label}</a>')
    nav_links.append('''      <!-- NBA_NAV_START -->
      <a href="/nba/" class="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold border border-orange-500/40 bg-orange-500/10 text-orange-300 hover:bg-orange-500/20 hover:text-orange-200 transition whitespace-nowrap shrink-0">
        <img src="/nba/assets/nba-logo.png" alt="NBA" class="h-3.5 w-auto object-contain shrink-0" />
        <span>NBA</span>
      </a>
      <!-- NBA_NAV_END -->''')

    schema_json = json.dumps(schema_obj, ensure_ascii=False, indent=2)
    nav_block = "\n".join(nav_links)

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
  <!-- Google tag (gtag.js) -->
  <script async src="https://www.googletagmanager.com/gtag/js?id=G-0FR348YKV5"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', 'G-0FR348YKV5');
  </script>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{plain_seo_text(title)}</title>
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
  <meta name="description" content="{plain_seo_text(description)}" />
  <meta name="robots" content="{'index, follow' if allow_index_and_ads else 'noindex, follow'}" />
  <link rel="canonical" href="{canonical_url}" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="AI Futbol & İstatistik Analiz Bülteni" />
  <meta property="og:title" content="{plain_seo_text(title)}" />
  <meta property="og:description" content="{plain_seo_text(description)}" />
  <meta property="og:url" content="{canonical_url}" />
  <meta property="og:image" content="{BASE_URL}/assets/match-data-banner.jpg" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{plain_seo_text(title)}" />
  <meta name="twitter:description" content="{plain_seo_text(description)}" />
  <meta name="twitter:image" content="{BASE_URL}/assets/match-data-banner.jpg" />
  <script type="application/ld+json">
{schema_json}
  </script>
{('  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4757385801340260" crossorigin="anonymous"></script>' + chr(10)) if allow_index_and_ads else ''}</head>
<body class="bg-[#020617] text-slate-100 min-h-screen flex flex-col">
<header class="sticky top-0 z-40 w-full border-b border-slate-800/80 bg-[#080c1a]/95 backdrop-blur">
    <!-- NEW_YEAR_2027_BANNER_START -->
    <div id="ny2027-banner" class="relative w-full border-b border-emerald-500/25 bg-gradient-to-r from-[#0b172a] via-[#0f2922] to-[#0b172a] text-slate-100">
      <div class="max-w-7xl mx-auto px-3 sm:px-4 py-2.5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div class="flex items-center justify-center gap-1.5 flex-1 text-center leading-snug">
          <span aria-hidden="true">🎄</span>
          <span><strong class="text-amber-300 font-extrabold">Mutlu Yıllar!</strong> 2027 yılının tüm <strong class="text-emerald-300 font-bold">Sporseverlere</strong> sağlık, mutluluk ve bol şans getirmesini dileriz.</span>
          <span aria-hidden="true">✨</span>
        </div>
        <button type="button" onclick="try{{localStorage.setItem('ny2027_closed','1')}}catch(e){{}};document.getElementById('ny2027-banner').style.display='none'" aria-label="Yeni yıl mesajını kapat" class="shrink-0 inline-flex items-center justify-center w-5 h-5 rounded-md text-slate-400 hover:text-white hover:bg-white/10 transition text-sm leading-none">×</button>
      </div>
      <script>try{{if(localStorage.getItem('ny2027_closed')==='1'){{document.getElementById('ny2027-banner').style.display='none';}}}}catch(e){{}}</script>
    </div>
    <!-- NEW_YEAR_2027_BANNER_END -->
    <div class="max-w-7xl mx-auto px-3 sm:px-4 py-2.5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
      <a href="/" class="flex items-center gap-2.5 min-w-0 shrink-0">
        <span class="relative inline-flex shrink-0"><!-- NY2027_SANTA_HAT --><img src="/assets/match-data-badge.png" alt="Match Data Pro" class="w-10 h-10 rounded-full object-cover border-2 border-emerald-400/80 shadow-[0_0_14px_rgba(16,185,129,0.45)] shrink-0"><svg viewBox="0 0 64 48" aria-hidden="true" class="pointer-events-none absolute -top-3.5 -left-2.5 w-8 h-6 -rotate-12 drop-shadow-[0_2px_4px_rgba(0,0,0,0.65)]"><path d="M12 34 C16 14, 34 6, 52 14 C44 18, 41 24, 42 34 Z" fill="#dc2626"/><path d="M48 13 C54 14, 57 19, 55 23" fill="none" stroke="#dc2626" stroke-width="5" stroke-linecap="round"/><circle cx="56" cy="24" r="5" fill="#f8fafc"/><rect x="8" y="31" width="37" height="8" rx="4" fill="#f8fafc"/></svg></span>
        <div class="flex flex-col min-w-0">
          <span class="text-base sm:text-lg font-extrabold tracking-tight text-white leading-tight whitespace-nowrap">AI Futbol & İstatistik Analiz Bülteni</span>
          <span class="text-[11px] sm:text-xs text-slate-400 font-medium leading-snug whitespace-nowrap">Poisson Gol Modeli • Beklenen Gol (xG) & İstatistiksel Olasılık Analizi</span>
        </div>
      </a>
      <nav aria-label="Ana Menü" class="flex flex-wrap items-center justify-start lg:justify-end gap-1.5 w-full lg:w-auto">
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
    <div class="max-w-7xl mx-auto px-4 py-5 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-400">
      <div class="text-center sm:text-left">
        <span>(c) 2026 Futbol Analiz AI</span>
        <span class="hidden md:inline text-slate-600 mx-1.5">|</span>
        <span class="block md:inline text-[11px] text-slate-500">Yalnızca istatistiksel bilgilendirme amaçlıdır, bahis hizmeti sunulmaz.</span>
      </div>
      <nav aria-label="Yasal Sayfalar" class="flex flex-wrap items-center justify-center gap-x-2.5 gap-y-1.5 font-medium">
        <a href="/hakkimizda" class="hover:text-emerald-300 transition">Hakkımızda</a>
        <span class="text-slate-700">|</span>
        <a href="/rehber" class="hover:text-emerald-300 transition">Analiz Rehberi</a>
        <span class="text-slate-700">|</span>
        <a href="/gizlilik-kvkk" class="hover:text-emerald-300 transition">Gizlilik & KVKK</a>
        <span class="text-slate-700">|</span>
        <a href="/cerez-politikasi" class="hover:text-emerald-300 transition">Çerez Politikası</a>
        <span class="text-slate-700">|</span>
        <a href="/kullanim-kosullari" class="hover:text-emerald-300 transition">Kullanım Koşulları</a>
        <span class="text-slate-700">|</span>
        <a href="/yasal-uyari" class="hover:text-emerald-300 transition">Yasal Uyarı</a>
        <span class="text-slate-700">|</span>
        <a href="/iletisim" class="hover:text-emerald-300 transition">İletişim</a>
      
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
      <p class="mt-2 text-[11px] text-slate-500">Saha verilerinden yeşil sahaya uzanan bu yolculukta, <strong class="text-slate-400">Burak</strong> ile <strong class="text-slate-400">Gemini</strong> ortaklığında tasarlandı. ⚽</p>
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
<script src="/shared-core.js"></script>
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
        f'<td class="py-2 px-2.5 text-left text-slate-200 whitespace-nowrap">{html.escape(label)}</td>'
        f'<td class="py-2 px-1.5 text-center text-slate-300">{fmt_num(d.get("O"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-emerald-300">{fmt_num(d.get("G"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-amber-300">{fmt_num(d.get("B"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-rose-300">{fmt_num(d.get("M"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-slate-200">{fmt_num(d.get("AG"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-slate-200">{fmt_num(d.get("YG"), "", 0)}</td>'
        f'<td class="py-2 px-1.5 text-center text-sky-300">{av_str}</td>'
        f'<td class="py-2 px-2 text-center text-emerald-300">{fmt_num(mbp, "", 2)}</td>'
        f'<td class="py-2 px-2.5 text-right whitespace-nowrap"><div class="inline-flex items-center justify-end gap-1 flex-nowrap">{render_form_badges(d.get("form", ""))}</div></td>'
        f"</tr>"
    )


_ENRICH_CACHE: dict | None = None


def _get_enrichment_ctx() -> dict:
    global _ENRICH_CACHE
    if _ENRICH_CACHE is not None:
        return _ENRICH_CACHE

    stats_raw = json.loads(STATS_FILE.read_text(encoding="utf-8")) if STATS_FILE.exists() else {}
    team_records = stats_raw.get("takimlar", []) if isinstance(stats_raw, dict) else []

    standings_raw = json.loads(STANDINGS_FILE.read_text(encoding="utf-8")) if STANDINGS_FILE.exists() else {}
    standings_ligler = standings_raw.get("ligler", {}) if isinstance(standings_raw, dict) else {}

    fixtures_raw = json.loads(FIXTURES_FILE.read_text(encoding="utf-8")) if FIXTURES_FILE.exists() else {}
    fixtures_ligler = (fixtures_raw.get("fiksturler") or fixtures_raw.get("ligler") or {}) if isinstance(fixtures_raw, dict) else {}

    lstats_raw = json.loads(LEAGUE_STATS_FILE.read_text(encoding="utf-8")) if LEAGUE_STATS_FILE.exists() else {}
    lstats_ligler = lstats_raw.get("ligler", {}) if isinstance(lstats_raw, dict) else {}

    squads_raw = json.loads(SQUADS_FILE.read_text(encoding="utf-8")) if SQUADS_FILE.exists() else {}
    squads_ligler = squads_raw.get("lig_takimlari", {}) if isinstance(squads_raw, dict) else {}

    news_raw = json.loads(NEWS_FILE.read_text(encoding="utf-8")) if NEWS_FILE.exists() else {}
    articles = news_raw.get("articles", []) if isinstance(news_raw, dict) else []

    target_keys = sorted(
        {k for k in set(standings_ligler.keys()) | set(fixtures_ligler.keys()) if is_target_league(k)}
    )
    allowed_league_slugs = {league_slug(k) for k in target_keys if league_slug(k)}

    team_slug_map: dict[str, str] = {}
    for rec in team_records:
        if not isinstance(rec, dict):
            continue
        kat_low = str(rec.get("kategori") or "").lower()
        if "kad" in kat_low or "women" in kat_low:
            continue
        t_name = str(rec.get("takim") or "").strip()
        t_sl = slugify_tr(t_name)
        if t_sl:
            team_slug_map[t_sl] = t_sl

    squad_by_key_id: dict[tuple[str, str], list[dict]] = {}
    squad_by_slug: dict[str, list[dict]] = {}
    for sk, teams_dict in squads_ligler.items():
        if not isinstance(teams_dict, dict):
            continue
        for tid, t_obj in teams_dict.items():
            if not isinstance(t_obj, dict):
                continue
            kadro = t_obj.get("kadro") or []
            if not kadro:
                continue
            squad_by_key_id[(str(sk), str(tid))] = kadro
            t_ad_sl = slugify_tr(str(t_obj.get("ad") or ""))
            if t_ad_sl and (t_ad_sl not in squad_by_slug or len(kadro) > len(squad_by_slug[t_ad_sl])):
                squad_by_slug[t_ad_sl] = kadro

    upcoming_by_slug: dict[str, list[dict]] = {}
    seen_up: set[tuple[str, str, str]] = set()
    for sk in target_keys:
        _, tr_l = TR_LEAGUE_LABELS.get(sk, ("", ""))
        lig_lbl = tr_l or sk
        l_sl = league_slug(sk)
        for m in (fixtures_ligler.get(sk) or []):
            if not isinstance(m, dict):
                continue
            durum = str(m.get("durum") or "").lower()
            if durum in ("post", "ms", "finished", "ft"):
                continue
            tarih_s = str(m.get("tarih_saat") or "").strip()
            ev_ad = str(m.get("ev_ad") or "").strip()
            dep_ad = str(m.get("dep_ad") or "").strip()
            if not ev_ad or not dep_ad:
                continue
            ev_sl = slugify_tr(ev_ad)
            dep_sl = slugify_tr(dep_ad)
            if ev_sl:
                uk = (ev_sl, tarih_s[:10], dep_sl)
                if uk not in seen_up:
                    seen_up.add(uk)
                    upcoming_by_slug.setdefault(ev_sl, []).append({
                        "tarih": tarih_s,
                        "rakip": dep_ad,
                        "yer": "E",
                        "lig": lig_lbl,
                        "lig_slug": l_sl if l_sl in allowed_league_slugs else "",
                    })
            if dep_sl:
                uk = (dep_sl, tarih_s[:10], ev_sl)
                if uk not in seen_up:
                    seen_up.add(uk)
                    upcoming_by_slug.setdefault(dep_sl, []).append({
                        "tarih": tarih_s,
                        "rakip": ev_ad,
                        "yer": "D",
                        "lig": lig_lbl,
                        "lig_slug": l_sl if l_sl in allowed_league_slugs else "",
                    })

    for sl_k in upcoming_by_slug:
        upcoming_by_slug[sl_k].sort(key=lambda x: x.get("tarih") or "9999")

    _ENRICH_CACHE = {
        "team_slug_map": team_slug_map,
        "allowed_league_slugs": allowed_league_slugs,
        "league_stats": lstats_ligler,
        "squad_by_key_id": squad_by_key_id,
        "squad_by_slug": squad_by_slug,
        "upcoming_by_slug": upcoming_by_slug,
        "articles": articles,
    }
    return _ENRICH_CACHE


def _team_link_html(
    name: str,
    team_slug_map: dict[str, str],
    css_cls: str = "hover:text-emerald-300 underline decoration-slate-700 underline-offset-2 transition",
) -> str:
    clean_name = str(name or "").strip()
    if not clean_name:
        return "—"
    sl = slugify_tr(clean_name)
    if sl and sl in team_slug_map:
        return f'<a href="/takimlar/{team_slug_map[sl]}" class="{css_cls}">{html.escape(clean_name)}</a>'
    return html.escape(clean_name)


def _trend_bar_item(label: str, val, bar_cls: str = "bg-emerald-400", text_cls: str = "text-emerald-300") -> str:
    try:
        num = float(val)
        pct = max(0.0, min(100.0, num))
        val_txt = f"%{num:.1f}"
    except (TypeError, ValueError):
        pct = 0.0
        val_txt = "—"
    return (
        f'<div class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-2.5">'
        f'<div class="flex items-center justify-between text-[11px] mb-1.5">'
        f'<span class="text-slate-400 font-medium">{html.escape(label)}</span>'
        f'<span class="font-extrabold {text_cls}">{val_txt}</span>'
        f'</div>'
        f'<div class="w-full h-1.5 rounded-full bg-slate-800 overflow-hidden">'
        f'<div class="h-full rounded-full {bar_cls}" style="width:{pct:.1f}%"></div>'
        f'</div>'
        f'</div>'
    )


def render_team_comp_card(t: dict, ctx: dict | None = None) -> str:
    ctx = ctx or _get_enrichment_ctx()
    team_slug_map = ctx.get("team_slug_map") or {}
    allowed_league_slugs = ctx.get("allowed_league_slugs") or set()

    lig_raw = str(t.get("lig") or "Lig")
    lig = html.escape(lig_raw)
    ulke = html.escape(str(t.get("ulke") or ""))
    sk = str(t.get("sport_key") or "").strip()
    l_slug = league_slug(sk) if sk else league_slug(lig_raw)
    lig_badge_html = (
        f'<a href="/ligler/{l_slug}" class="inline-flex items-center gap-1 text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-sky-500/15 hover:bg-sky-500/25 text-sky-300 border border-sky-500/30 transition">{ulke} • {lig} ↗</a>'
        if l_slug and l_slug in allowed_league_slugs
        else f'<span class="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-sky-500/15 text-sky-300 border border-sky-500/30">{ulke} • {lig}</span>'
    )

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
        rakip_html = _team_link_html(str(m.get("rakip") or "—"), team_slug_map)
        yer_tag = "İç Saha" if m.get("yer") == "E" else "Deplasman"
        skor = str(m.get("skor") or "—")
        skor_cls = "text-amber-300 text-xs" if skor == "Yaklaşan" else "text-emerald-300"
        recent_rows.append(
            f'<tr class="border-t border-slate-800/70">'
            f'<td class="py-2 text-slate-400">{tarih}</td>'
            f'<td class="py-2 font-semibold text-slate-200">{rakip_html} <span class="text-[10px] ml-1 px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">{yer_tag}</span></td>'
            f'<td class="py-2 text-right font-bold {skor_cls}">{html.escape(skor)}</td>'
            f"</tr>"
        )
    recent_body = "".join(recent_rows) if recent_rows else (
        '<tr><td colspan="3" class="py-3 text-center text-slate-500">Son maç kaydı bulunmuyor.</td></tr>'
    )

    trend_bars = "".join([
        _trend_bar_item("1.5 Üst Oranı", t.get("yuzde_15_ust"), "bg-emerald-400", "text-emerald-300"),
        _trend_bar_item("2.5 Üst Oranı", t.get("yuzde_25_ust"), "bg-emerald-500", "text-emerald-300"),
        _trend_bar_item("2.5 Alt Oranı", t.get("yuzde_25_alt"), "bg-sky-400", "text-sky-300"),
        _trend_bar_item("3.5 Üst Oranı", t.get("yuzde_35_ust"), "bg-teal-400", "text-teal-300"),
        _trend_bar_item("KG Var Oranı", t.get("yuzde_kg_var"), "bg-indigo-400", "text-indigo-300"),
        _trend_bar_item("KG + 2.5 Üst", t.get("yuzde_kg_25_ust"), "bg-violet-400", "text-violet-300"),
        _trend_bar_item("Gol Yememe (CS)", t.get("yuzde_gol_yememe"), "bg-cyan-400", "text-cyan-300"),
        _trend_bar_item("Gol Atamama", t.get("yuzde_gol_atamama"), "bg-rose-400", "text-rose-300"),
        _trend_bar_item("İY 0.5 Üst", t.get("yuzde_iy05_ust"), "bg-amber-400", "text-amber-300"),
        _trend_bar_item("İY 1.5 Üst", t.get("yuzde_iy15_ust"), "bg-orange-400", "text-orange-300"),
    ])

    ic_s = t.get("ic_saha") if isinstance(t.get("ic_saha"), dict) else None
    dep_s = t.get("deplasman") if isinstance(t.get("deplasman"), dict) else None
    s5_s = t.get("son5_ozet") if isinstance(t.get("son5_ozet"), dict) else None
    iy_pay = t.get("iy_gol_payi")
    try:
        iy_pay_val = float(iy_pay) if iy_pay is not None else None
    except (TypeError, ValueError):
        iy_pay_val = None

    ev_ana = f'{fmt_num(ic_s.get("ag_ort"), "", 2)} / {fmt_num(ic_s.get("yg_ort"), "", 2)}' if ic_s else "—"
    ev_alt = f'2.5Ü: %{fmt_num(ic_s.get("u25_yuzde"), "", 1)} • KG: %{fmt_num(ic_s.get("kg_yuzde"), "", 1)}' if ic_s else "Veri bekleniyor"
    dep_ana = f'{fmt_num(dep_s.get("ag_ort"), "", 2)} / {fmt_num(dep_s.get("yg_ort"), "", 2)}' if dep_s else "—"
    dep_alt = f'2.5Ü: %{fmt_num(dep_s.get("u25_yuzde"), "", 1)} • KG: %{fmt_num(dep_s.get("kg_yuzde"), "", 1)}' if dep_s else "Veri bekleniyor"
    iy_ana = f'%{iy_pay_val:.1f} / %{(100.0 - iy_pay_val):.1f}' if iy_pay_val is not None else "—"
    iy_alt = (
        f'İY Ort: {fmt_num(t.get("iy_mac_basi_gol"), "", 2)} attı / {fmt_num(t.get("iy_mac_basi_yenilen"), "", 2)} yedi'
        if t.get("iy_mac_basi_gol") is not None else "Devre verisi bekleniyor"
    )
    s5_ana = f'{fmt_num(s5_s.get("ag_ort"), "", 2)} - {fmt_num(s5_s.get("yg_ort"), "", 2)} ({fmt_num(s5_s.get("mbp"), "", 2)} MBP)' if s5_s else "—"
    s5_alt = f'2.5Ü: %{fmt_num(s5_s.get("u25_yuzde"), "", 1)} • KG: %{fmt_num(s5_s.get("kg_yuzde"), "", 1)}' if s5_s else "Son 5 maç verisi yok"

    return f"""
    <section class="rounded-2xl bg-slate-900/75 border border-slate-800 p-4 sm:p-6">
      <div class="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <div class="flex flex-wrap items-center gap-2">
            {lig_badge_html}
            {sira_badge}
          </div>
          <h2 class="text-lg sm:text-xl font-extrabold text-white mt-1.5">{lig} Performansı</h2>
          <div class="flex items-center gap-1.5 mt-2">{render_form_badges(t.get("form", ""))}</div>
        </div>
        <div class="text-left sm:text-right">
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
              <th class="py-2 px-2.5 text-right font-semibold whitespace-nowrap">Son 5</th>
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

      <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5 mt-3">
        <div class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">Ev Gol / Yenilen Ort.</div>
          <div class="text-xs font-bold text-emerald-300 mt-0.5">{ev_ana}</div>
          <div class="text-[10px] text-slate-500 mt-0.5">{ev_alt}</div>
        </div>
        <div class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">Dep Gol / Yenilen Ort.</div>
          <div class="text-xs font-bold text-amber-300 mt-0.5">{dep_ana}</div>
          <div class="text-[10px] text-slate-500 mt-0.5">{dep_alt}</div>
        </div>
        <div class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">Devre Gol Payı (İY / 2Y)</div>
          <div class="text-xs font-bold text-sky-300 mt-0.5">{iy_ana}</div>
          <div class="text-[10px] text-slate-500 mt-0.5">{iy_alt}</div>
        </div>
        <div class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-2.5 text-center">
          <div class="text-[10px] text-slate-400">Son 5 Maç Form İvmesi</div>
          <div class="text-xs font-bold text-slate-100 mt-0.5">{s5_ana}</div>
          <div class="text-[10px] text-slate-500 mt-0.5">{s5_alt}</div>
        </div>
      </div>

      <div class="mt-4">
        <h3 class="text-xs font-bold uppercase tracking-wider text-slate-300 mb-2">Gol ve Karşılıklı Gol Trendleri</h3>
        <div class="grid grid-cols-2 sm:grid-cols-5 gap-2">
          {trend_bars}
        </div>
      </div>

      <div class="mt-4">
        <h3 class="text-xs font-bold uppercase tracking-wider text-slate-300 mb-2">Maç İçi Oyun ve Disiplin Metrikleri (Maç Başı Ort.)</h3>
        <div class="grid grid-cols-2 sm:grid-cols-5 gap-2">
          <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
            <div class="text-[10px] text-slate-400">Topla Oynama</div>
            <div class="text-sm font-bold text-indigo-300 mt-0.5">{fmt_num(t.get("ort_topla_oynama"), "%", 1)}</div>
          </div>
          <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
            <div class="text-[10px] text-slate-400">Toplam Şut</div>
            <div class="text-sm font-bold text-slate-200 mt-0.5">{fmt_num(t.get("ort_sut"), "", 1)}</div>
          </div>
          <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
            <div class="text-[10px] text-slate-400">İsabetli Şut</div>
            <div class="text-sm font-bold text-emerald-300 mt-0.5">{fmt_num(t.get("ort_isabetli_sut"), "", 1)}</div>
          </div>
          <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
            <div class="text-[10px] text-slate-400">Ort. Korner</div>
            <div class="text-sm font-bold text-sky-300 mt-0.5">{fmt_num(t.get("ort_korner"), "", 1)}</div>
          </div>
          <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
            <div class="text-[10px] text-slate-400">Ort. Sarı Kart</div>
            <div class="text-sm font-bold text-yellow-300 mt-0.5">{fmt_num(t.get("ort_kart"), "", 1)}</div>
          </div>
          <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
            <div class="text-[10px] text-slate-400">Ort. Faul</div>
            <div class="text-sm font-bold text-slate-200 mt-0.5">{fmt_num(t.get("ort_faul"), "", 1)}</div>
          </div>
          <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
            <div class="text-[10px] text-slate-400">Ort. Ofsayt</div>
            <div class="text-sm font-bold text-slate-200 mt-0.5">{fmt_num(t.get("ort_ofsayt"), "", 1)}</div>
          </div>
          <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
            <div class="text-[10px] text-slate-400">Kaleci Kurtarışı</div>
            <div class="text-sm font-bold text-slate-200 mt-0.5">{fmt_num(t.get("ort_kurtaris"), "", 1)}</div>
          </div>
          <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
            <div class="text-[10px] text-slate-400">Maç Başı Pas</div>
            <div class="text-sm font-bold text-slate-200 mt-0.5">{fmt_num(t.get("ort_pas"), "", 0)}</div>
          </div>
          <div class="rounded-xl bg-slate-950 border border-slate-800 p-2.5 text-center">
            <div class="text-[10px] text-slate-400">Kırmızı Kart</div>
            <div class="text-sm font-bold text-rose-300 mt-0.5">{fmt_num(t.get("ort_kirmizi_kart"), "", 2)}</div>
          </div>
        </div>
      </div>

      <div class="mt-4 rounded-xl bg-slate-950/90 border border-slate-800/80 p-2.5">
        <h3 class="text-xs font-bold uppercase tracking-wider text-slate-300 mb-2">Son Maçlar</h3>
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <tbody>{recent_body}</tbody>
          </table>
        </div>
      </div>
    </section>
    """


def _translate_pos_tr(pos_raw: str) -> tuple[str, int]:
    low = str(pos_raw or "").strip().lower()
    if "goal" in low or low == "g":
        return ("Kaleci", 0)
    if "def" in low or low == "d":
        return ("Defans", 1)
    if "mid" in low or low == "m":
        return ("Orta Saha", 2)
    if "forw" in low or "att" in low or low == "f":
        return ("Forvet", 3)
    return ("Diğer", 4)


_TEAM_XG_TREND_CACHE = None

def _build_team_xg_and_market_section(team_name: str, slug: str) -> str:
    global _TEAM_XG_TREND_CACHE
    if _TEAM_XG_TREND_CACHE is None:
        by_slug = {}
        rows = []
        for src_name, only_done in (("gecmis_analizler.json", False), ("gunluk_bulten.json", True)):
            sp = ROOT / src_name
            if not sp.exists():
                continue
            try:
                raw = json.loads(sp.read_text(encoding="utf-8"))
                part = raw.get("maclar", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
                for item in part:
                    if not isinstance(item, dict):
                        continue
                    if only_done:
                        st = str(item.get("durum") or "").strip().lower()
                        has_sc = item.get("ev_skor") not in (None, "") and item.get("dep_skor") not in (None, "")
                        if st not in ("post", "ms", "finished", "ft") and not has_sc:
                            continue
                    rows.append(item)
            except Exception:
                pass
        if rows:
            try:
                dedup = {}
                for r in rows:
                    k = (
                        str(r.get("tarih_saat") or "")[:10],
                        slugify_tr(str(r.get("ev_sahibi") or "")),
                        slugify_tr(str(r.get("deplasman") or "")),
                    )
                    if k[1] and k[2]:
                        dedup[k] = r
                rows_sorted = sorted(dedup.values(), key=lambda x: str(x.get("tarih_saat") or ""))
                for r in rows_sorted:
                    if not isinstance(r, dict):
                        continue
                    ev_name = str(r.get("ev_sahibi") or "").strip()
                    dep_name = str(r.get("deplasman") or "").strip()
                    ev_sl = slugify_tr(ev_name)
                    dep_sl = slugify_tr(dep_name)
                    if not ev_sl or not dep_sl:
                        continue
                    an = r.get("analiz") if isinstance(r.get("analiz"), dict) else {}
                    probs = an.get("probabilities") if isinstance(an.get("probabilities"), dict) else {}
                    h_xg = float(an.get("home_xg") or 0)
                    a_xg = float(an.get("away_xg") or 0)
                    if h_xg <= 0 and a_xg <= 0:
                        continue

                    ev_s_raw = r.get("ev_skor")
                    dep_s_raw = r.get("dep_skor")
                    has_score = (
                        ev_s_raw is not None and dep_s_raw is not None
                        and str(ev_s_raw).strip() != "" and str(dep_s_raw).strip() != ""
                    )
                    hg = ag = 0
                    if has_score:
                        try:
                            hg = int(float(str(ev_s_raw).strip()))
                            ag = int(float(str(dep_s_raw).strip()))
                        except Exception:
                            has_score = False

                    dt_short = str(r.get("tarih_saat") or "")[:10]
                    for side, t_sl, opp_name, xg_for, xg_ag in (
                        ("E", ev_sl, dep_name, h_xg, a_xg),
                        ("D", dep_sl, ev_name, a_xg, h_xg),
                    ):
                        rec = by_slug.setdefault(t_sl, {"matches": [], "markets": {}})
                        score_lbl = f"{hg}-{ag}" if has_score else "—"
                        rec["matches"].append({
                            "dt": dt_short,
                            "opp": opp_name,
                            "side": side,
                            "xg": round(xg_for, 2),
                            "xga": round(xg_ag, 2),
                            "score": score_lbl,
                        })
                        if has_score and probs:
                            ms1 = float(probs.get("MS1") or 0)
                            msx = float(probs.get("MSX") or 0)
                            ms2 = float(probs.get("MS2") or 0)
                            o15 = float(probs.get("Over_1_5") or 0)
                            o25 = float(probs.get("Over_2_5") or 0)
                            u25 = float(probs.get("Under_2_5") or 0)
                            kg = float(probs.get("KG_Var") or 0)

                            win_p = ms1 if side == "E" else ms2
                            win_hit = (hg > ag) if side == "E" else (ag > hg)
                            dc_p = (ms1 + msx) if side == "E" else (ms2 + msx)
                            dc_hit = (hg >= ag) if side == "E" else (ag >= hg)

                            checks = [
                                ("Takım Galibiyeti", win_p, win_hit),
                                ("Yenilmezlik (1X / X2)", dc_p, dc_hit),
                                ("1.5 Üst", o15, (hg + ag) >= 2),
                                ("2.5 Üst", o25, (hg + ag) >= 3),
                                ("2.5 Alt", u25, (hg + ag) <= 2),
                                ("KG Var", kg, (hg >= 1 and ag >= 1)),
                            ]
                            for m_lbl, prob_v, is_hit in checks:
                                if prob_v >= 55.0:
                                    mb = rec["markets"].setdefault(m_lbl, {"tot": 0, "hit": 0})
                                    mb["tot"] += 1
                                    if is_hit:
                                        mb["hit"] += 1
            except Exception:
                pass
        _TEAM_XG_TREND_CACHE = by_slug

    t_data = _TEAM_XG_TREND_CACHE.get(slug) or _TEAM_XG_TREND_CACHE.get(slugify_tr(team_name))
    if not t_data or len(t_data.get("matches") or []) < 2:
        return ""

    recent = t_data["matches"][-8:]
    avg_xg = sum(m["xg"] for m in recent) / len(recent)
    avg_xga = sum(m["xga"] for m in recent) / len(recent)
    max_val = max([2.5] + [max(m["xg"], m["xga"]) for m in recent])

    best_badge = ""
    valid_mkts = [
        (lbl, v["hit"], v["tot"], (v["hit"] / v["tot"]) * 100.0)
        for lbl, v in (t_data.get("markets") or {}).items()
        if v["tot"] >= 2
    ]
    if valid_mkts:
        valid_mkts.sort(key=lambda x: (-x[3], -x[2]))
        b_lbl, b_hit, b_tot, b_pct = valid_mkts[0]
        best_badge = (
            f'<div class="inline-flex items-center gap-1.5 px-3 py-1 rounded-xl bg-emerald-500/15 border border-emerald-500/40 text-xs font-bold text-emerald-200">'
            f'<span class="h-2 w-2 rounded-full bg-emerald-400"></span>'
            f'<span>En Yüksek Başarı Yakalanan Pazar: <strong class="text-white">{html.escape(b_lbl)}</strong> • %{b_pct:.1f} ({b_hit}/{b_tot})</span>'
            f'</div>'
        )

    bars_html = []
    for m in recent:
        h_for = max(8, int(round((m["xg"] / max_val) * 64)))
        h_ag = max(8, int(round((m["xga"] / max_val) * 64)))
        opp_short = html.escape(m["opp"][:14])
        opp_full = html.escape(f'{m["dt"]} vs {m["opp"]} ({m["side"]}) • Skor: {m["score"]} | Üretilen xG: {m["xg"]:.2f} - Yenen xGA: {m["xga"]:.2f}')
        bars_html.append(
            f'<div title="{opp_full}" class="flex-1 min-w-[68px] rounded-xl bg-slate-950/90 border border-slate-800/80 p-2 flex flex-col justify-between gap-1.5">'
            f'<div class="flex items-center justify-between text-[10px] text-slate-400">'
            f'<span class="font-mono">{html.escape(m["dt"][5:])}</span>'
            f'<span class="px-1 rounded bg-slate-800 text-slate-300 font-bold">{html.escape(m["score"])}</span>'
            f'</div>'
            f'<div class="h-20 flex items-end justify-center gap-2 pt-2 border-b border-slate-800/70 pb-1">'
            f'<div class="flex flex-col items-center gap-0.5">'
            f'<span class="text-[9px] font-bold text-emerald-300">{m["xg"]:.2f}</span>'
            f'<div style="height:{h_for}px" class="w-3.5 rounded-t bg-gradient-to-t from-emerald-600 to-emerald-400"></div>'
            f'</div>'
            f'<div class="flex flex-col items-center gap-0.5">'
            f'<span class="text-[9px] font-bold text-rose-300">{m["xga"]:.2f}</span>'
            f'<div style="height:{h_ag}px" class="w-3.5 rounded-t bg-gradient-to-t from-rose-600 to-rose-400"></div>'
            f'</div>'
            f'</div>'
            f'<div class="text-[10px] font-semibold text-slate-200 truncate text-center">{opp_short}</div>'
            f'</div>'
        )

    return f"""
    <section class="rounded-2xl bg-gradient-to-br from-slate-900/90 via-[#0d162c] to-slate-900/90 border border-slate-800 p-4 sm:p-6 space-y-3.5">
      <div class="flex flex-wrap items-center justify-between gap-2.5">
        <div>
          <h2 class="text-lg font-extrabold text-white">{html.escape(team_name)} Son Maçlar xG vs xGA Trendi</h2>
          <p class="text-xs text-slate-400 mt-0.5">Son {len(recent)} analizli maçta ortalama <span class="text-emerald-300 font-bold">{avg_xg:.2f} xG</span> üretim vs <span class="text-rose-300 font-bold">{avg_xga:.2f} xGA</span> beklentisi</p>
        </div>
        {best_badge}
      </div>
      <div class="flex items-center gap-4 text-[11px] text-slate-300">
        <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-emerald-400"></span>Üretilen xG</span>
        <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-rose-400"></span>Yenen xGA</span>
      </div>
      <div class="flex gap-2 overflow-x-auto pb-1">
        {"".join(bars_html)}
      </div>
    </section>
    """


def build_team_html(team_name: str, slug: str, comps: list[dict], updated_str: str, extra_ctx: dict | None = None) -> str:
    ctx = extra_ctx or _get_enrichment_ctx()
    team_slug_map = ctx.get("team_slug_map") or {}
    allowed_league_slugs = ctx.get("allowed_league_slugs") or set()

    comps.sort(key=lambda r: (0 if "super" in slugify_tr(r.get("lig", "")) else 1, str(r.get("lig", ""))))
    primary = comps[0]
    canonical_url = f"{BASE_URL}/takimlar/{slug}"
    logo_url = str(primary.get("logo") or f"{BASE_URL}/assets/match-data-badge.png")
    primary_league = str(primary.get("lig") or "Kulvar").strip()
    primary_country = str(primary.get("ulke") or "").strip()
    primary_sk = str(primary.get("sport_key") or "").strip()
    primary_l_slug = league_slug(primary_sk) if primary_sk else league_slug(primary_league)
    badge_txt = f"{primary_country} • {primary_league}" if primary_country else primary_league
    lig_summary = ", ".join(f"{r.get('lig')} ({r.get('P')} puan, {r.get('O')} maç)" for r in comps)

    u25_txt = fmt_num(primary.get("yuzde_25_ust"), "%", 1)
    kg_txt = fmt_num(primary.get("yuzde_kg_var"), "%", 1)
    title = f"{team_name} Puan Durumu ({primary_league}) — Kadro, Fikstür ve İstatistikler | Futbol Analiz AI"
    description = (
        f"{team_name} 2026-27 güncel istatistikleri ({primary_league}: {fmt_num(primary.get('P'), '', 0)} puan), "
        f"kadro listesi, yaklaşan fikstür, 2.5 Üst ({u25_txt}), KG Var ({kg_txt}), xG, korner ve kart analizleri."
    )
    breadcrumb = (
        '<a href="/" class="hover:text-emerald-300 transition">Ana Sayfa</a>'
        '<span>/</span>'
        '<a href="/takimlar" class="hover:text-emerald-300 transition">Takımlar</a>'
        '<span>/</span>'
        f'<span class="text-slate-200 font-semibold">{html.escape(team_name)}</span>'
    )
    cards_html = "\n".join(render_team_comp_card(r, ctx=ctx) for r in comps)
    upd_line = (
        f'Son veri güncellemesi: <span class="text-slate-200 font-semibold">{html.escape(updated_str)}</span>.'
        if updated_str
        else ""
    )

    upcoming_list = (ctx.get("upcoming_by_slug") or {}).get(slug, [])[:6]
    up_rows = []
    for um in upcoming_list:
        u_tarih = html.escape(str(um.get("tarih") or "—"))
        u_rakip_html = _team_link_html(str(um.get("rakip") or "—"), team_slug_map)
        u_yer = "İç Saha" if um.get("yer") == "E" else "Deplasman"
        u_lig = html.escape(str(um.get("lig") or ""))
        up_rows.append(
            f'<tr class="border-t border-slate-800/70">'
            f'<td class="py-2 px-2 text-slate-400 whitespace-nowrap">{u_tarih}</td>'
            f'<td class="py-2 px-2 font-semibold text-slate-200">{u_rakip_html} <span class="text-[10px] ml-1 px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">{u_yer}</span></td>'
            f'<td class="py-2 px-2 text-right text-[11px] text-sky-300">{u_lig}</td>'
            f'</tr>'
        )
    up_body = "".join(up_rows) if up_rows else (
        '<tr><td colspan="3" class="py-3 text-center text-slate-500">Takvimde planlanmış yaklaşan resmi maç bulunmuyor.</td></tr>'
    )

    squad_players = []
    for c in comps:
        c_sk = str(c.get("sport_key") or "").strip()
        c_tid = str(c.get("team_id") or "").strip()
        if c_sk and c_tid and (c_sk, c_tid) in (ctx.get("squad_by_key_id") or {}):
            squad_players = ctx["squad_by_key_id"][(c_sk, c_tid)]
            break
    if not squad_players:
        squad_players = (ctx.get("squad_by_slug") or {}).get(slug, [])

    sorted_squad = sorted(
        [pl for pl in squad_players if isinstance(pl, dict) and pl.get("ad")],
        key=lambda pl: (_translate_pos_tr(pl.get("mevki") or pl.get("mevki_kisa") or "")[1], str(pl.get("ad") or "")),
    )
    squad_rows = []
    for pl in sorted_squad[:35]:
        p_no = html.escape(str(pl.get("forma_no") or "—"))
        p_ad = html.escape(str(pl.get("ad") or "—"))
        p_pos_tr, _ = _translate_pos_tr(pl.get("mevki") or pl.get("mevki_kisa") or "")
        p_yas = html.escape(str(pl.get("yas") or "—"))
        p_uyruk = html.escape(str(pl.get("uyruk") or "—"))
        squad_rows.append(
            f'<tr class="border-t border-slate-800/70">'
            f'<td class="py-2 px-2 text-slate-400 font-mono">{p_no}</td>'
            f'<td class="py-2 px-2 font-semibold text-slate-100">{p_ad}</td>'
            f'<td class="py-2 px-2 text-xs text-emerald-300">{html.escape(p_pos_tr)}</td>'
            f'<td class="py-2 px-2 text-center text-slate-300">{p_yas}</td>'
            f'<td class="py-2 px-2 text-right text-slate-400">{p_uyruk}</td>'
            f'</tr>'
        )
    squad_body = "".join(squad_rows) if squad_rows else (
        '<tr><td colspan="5" class="py-3 text-center text-slate-500">Bu takım için güncel kadro listesi henüz senkronize edilmedi.</td></tr>'
    )

    matched_news = []
    name_low = team_name.lower()
    slug_words = [w for w in slug.split("-") if len(w) >= 4]
    for art in (ctx.get("articles") or []):
        if not isinstance(art, dict):
            continue
        teams_field = str(art.get("teams") or "").lower()
        title_field = str(art.get("title") or "").lower()
        if name_low in teams_field or name_low in title_field or (slug_words and all(w in slugify_tr(title_field) for w in slug_words[:2])):
            matched_news.append(art)
        if len(matched_news) >= 4:
            break

    if matched_news:
        news_cards = []
        for art in matched_news:
            n_title = html.escape(str(art.get("title") or ""))
            n_sum = html.escape(str(art.get("summary") or "")[:160])
            n_src = html.escape(str(art.get("source") or "Spor Haberleri"))
            n_dt = html.escape(format_dt(str(art.get("published_at") or "")))
            news_cards.append(
                f'<article class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-2.5">'
                f'<div class="flex items-center justify-between text-[11px] text-slate-400 mb-1">'
                f'<span class="text-emerald-300 font-semibold">{n_src}</span>'
                f'<span>{n_dt}</span>'
                f'</div>'
                f'<h3 class="text-sm font-bold text-white leading-snug">{n_title}</h3>'
                f'<p class="text-xs text-slate-400 mt-1 leading-relaxed">{n_sum}...</p>'
                f'</article>'
            )
        news_grid_html = f'<div class="grid grid-cols-1 md:grid-cols-2 gap-3">{"".join(news_cards)}</div>'
    else:
        news_grid_html = (
            f'<div class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-4 text-xs text-slate-400">'
            f'{html.escape(team_name)} ile ilgili güncel gelişmeler ve maç önü haberleri için '
            f'<a href="/haberler" class="text-emerald-300 font-semibold underline">Spor Haberleri</a> sayfasını takip edebilirsiniz.'
            f'</div>'
        )

    faq_pairs = [
        (
            f"{team_name} bu sezon ligde kaçıncı sırada ve kaç puanı var?",
            f"{team_name}, {primary_league} kulvarında oynadığı {fmt_num(primary.get('O'), '', 0)} maçta "
            f"{fmt_num(primary.get('G'), '', 0)} galibiyet, {fmt_num(primary.get('B'), '', 0)} beraberlik ve "
            f"{fmt_num(primary.get('M'), '', 0)} mağlubiyet alarak {fmt_num(primary.get('P'), '', 0)} puanla "
            f"{fmt_num(primary.get('sira'), '.', 0)} sırada yer almaktadır."
        ),
        (
            f"{team_name} maçlarının 2.5 Üst ve KG Var yüzdesi kaç?",
            f"{team_name} karşılaşmalarının %{fmt_num(primary.get('yuzde_25_ust'), '', 1)} oranı 2.5 Üst, "
            f"%{fmt_num(primary.get('yuzde_15_ust'), '', 1)} oranı 1.5 Üst ve %{fmt_num(primary.get('yuzde_kg_var'), '', 1)} oranı "
            f"Karşılıklı Gol Var (KG Var) olarak sonuçlanmıştır."
        ),
        (
            f"{team_name} maç başına ortalama kaç gol atıyor ve xG değeri nedir?",
            f"{team_name} maç başına ortalama {fmt_num(primary.get('mac_basi_gol'), '', 2)} gol atıp "
            f"{fmt_num(primary.get('mac_basi_yenilen'), '', 2)} gol yemektedir. Beklenen gol (xG) ortalaması "
            f"{fmt_num(primary.get('ort_xg'), '', 2)}, beklenen yenilen gol (xGA) ortalaması ise {fmt_num(primary.get('ort_xga'), '', 2)} seviyesindedir."
        ),
        (
            f"{team_name} maç başına ortalama kaç korner kullanıyor ve kaç kart görüyor?",
            f"{team_name} maç başına ortalama {fmt_num(primary.get('ort_korner'), '', 1)} korner kullanırken "
            f"ortalama {fmt_num(primary.get('ort_kart'), '', 1)} sarı kart görmektedir."
        ),
    ]
    faq_cards = []
    faq_schema_entities = []
    for q_txt, a_txt in faq_pairs:
        faq_cards.append(
            f'<div class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-2.5">'
            f'<h3 class="text-xs sm:text-sm font-bold text-white">{html.escape(q_txt)}</h3>'
            f'<p class="text-xs text-slate-300 mt-1.5 leading-relaxed">{html.escape(a_txt)}</p>'
            f'</div>'
        )
        faq_schema_entities.append({
            "@type": "Question",
            "name": q_txt,
            "acceptedAnswer": {"@type": "Answer", "text": a_txt},
        })

    lig_cta_btn = (
        f'<a href="/ligler/{primary_l_slug}" class="px-3.5 py-2 rounded-xl bg-sky-500/15 hover:bg-sky-500/25 text-sky-300 font-bold border border-sky-500/40 transition">{html.escape(primary_league)} Puan Durumu</a>'
        if primary_l_slug and primary_l_slug in allowed_league_slugs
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
          <h1 class="text-2xl sm:text-3xl font-extrabold text-white mt-1.5">{html.escape(team_name)} İstatistikleri, Kadro, Fikstür ve Puan Durumu</h1>
          <p class="text-xs sm:text-sm text-slate-300 mt-1">Güncel kulvar istatistikleri, gol/KG yüzdeleri, takım kadrosu, yaklaşan maç takvimi ve maç metrikleri tek ekranda.</p>
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2 text-xs">
        {lig_cta_btn}
        <a href="/takimlar" class="px-3.5 py-2 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 font-bold border border-emerald-500/40 transition">Tüm Takımlar</a>
        <a href="/ligler" class="px-3.5 py-2 rounded-xl bg-slate-900/90 hover:bg-slate-800 text-slate-200 font-bold border border-slate-700/80 transition">Tüm Ligler</a>
      </div>
    </div>

    <p class="text-xs sm:text-sm text-slate-300 leading-relaxed">
      Bu sayfa <strong>{html.escape(team_name)}</strong> takımının güncel sezon ve kulvar istatistiklerini; iç saha ve deplasman kırılımlarını,
      maç başı atılan/yenilen gol ortalamalarını, xG/xGA verilerini, korner, kart, şut ve pas ortalamaları ile 1.5/2.5/3.5 Üst, KG var ve kadro bilgilerini sunar.
      {upd_line}
    </p>

    {_build_team_xg_and_market_section(team_name, slug)}

    <section class="space-y-3">
      <h2 class="text-lg font-extrabold text-white">Kulvar İstatistikleri, Puan ve Form Durumu</h2>
      <div class="space-y-4">
        {cards_html}
      </div>
    </section>

    <section class="rounded-2xl bg-slate-900/75 border border-slate-800 p-4 sm:p-6 space-y-3">
      <h2 class="text-lg font-extrabold text-white">{html.escape(team_name)} Yaklaşan Fikstür ve Maç Takvimi</h2>
      <div class="rounded-xl bg-slate-950/90 border border-slate-800/80 overflow-x-auto">
        <table class="w-full text-xs">
          <thead>
            <tr class="text-[11px] text-slate-400 bg-slate-900/60">
              <th class="py-2 px-2 text-left font-semibold">Tarih / Saat</th>
              <th class="py-2 px-2 text-left font-semibold">Rakip &amp; Saha</th>
              <th class="py-2 px-2 text-right font-semibold">Kulvar</th>
            </tr>
          </thead>
          <tbody>{up_body}</tbody>
        </table>
      </div>
    </section>

    <section class="rounded-2xl bg-slate-900/75 border border-slate-800 p-4 sm:p-6 space-y-3">
      <div class="flex items-center justify-between gap-2">
        <h2 class="text-lg font-extrabold text-white">{html.escape(team_name)} Güncel Takım Kadrosu ({len(sorted_squad)} Oyuncu)</h2>
        <span class="text-[11px] text-slate-400">Mevki Sıralı Liste</span>
      </div>
      <div class="rounded-xl bg-slate-950/90 border border-slate-800/80 overflow-x-auto">
        <table class="w-full text-xs">
          <thead>
            <tr class="text-[11px] text-slate-400 bg-slate-900/60">
              <th class="py-2 px-2 text-left font-semibold">No</th>
              <th class="py-2 px-2 text-left font-semibold">Oyuncu</th>
              <th class="py-2 px-2 text-left font-semibold">Mevki</th>
              <th class="py-2 px-2 text-center font-semibold">Yaş</th>
              <th class="py-2 px-2 text-right font-semibold">Uyruk</th>
            </tr>
          </thead>
          <tbody>{squad_body}</tbody>
        </table>
      </div>
    </section>

    <section class="rounded-2xl bg-slate-900/75 border border-slate-800 p-4 sm:p-6 space-y-3">
      <h2 class="text-lg font-extrabold text-white">{html.escape(team_name)} Haberleri ve Son Gelişmeler</h2>
      <div id="team-live-news-box" data-team="{html.escape(team_name)}" data-slug="{html.escape(slug)}">{news_grid_html}</div>
    </section>
    <script>
    (function(){{
      var box = document.getElementById("team-live-news-box");
      if (!box) return;
      var teamName = (box.getAttribute("data-team") || "").trim();
      var slugStr = (box.getAttribute("data-slug") || "").trim();
      function trLow(s){{
        return String(s || "")
          .replace(/\u0130/g, "i").replace(/I/g, "\u0131").toLowerCase();
      }}
      function trSlug(s){{
        return trLow(s)
          .replace(/\u011f/g, "g").replace(/\u00fc/g, "u").replace(/\u015f/g, "s")
          .replace(/\u0131/g, "i").replace(/\u00f6/g, "o").replace(/\u00e7/g, "c")
          .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
      }}
      function esc(s){{
        return String(s || "").replace(/[&<>'"]/g, function(ch){{
          return "&#" + ch.charCodeAt(0) + ";";
        }});
      }}
      function fmtDt(iso){{
        if (!iso) return "";
        var d = new Date(iso);
        if (isNaN(d.getTime())) return String(iso).slice(0, 16);
        var pad = function(n){{ return n < 10 ? "0" + n : "" + n; }};
        return pad(d.getDate()) + "." + pad(d.getMonth() + 1) + "." + d.getFullYear() + " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
      }}
      var nameSlug = trSlug(teamName);
      var slugWords = slugStr.split("-").filter(function(w){{ return w.length >= 3; }}).slice(0, 2);
      var bucket = Math.floor(Date.now() / 60000);
      fetch("/api/haberler?type=football&t=" + bucket)
        .then(function(r){{ return r && r.ok ? r.json() : null; }})
        .then(function(data){{
          if (!data) return;
          var list = Array.isArray(data) ? data : (data.haberler || data.articles || data.items || []);
          if (!Array.isArray(list) || !list.length) return;
          var matched = [];
          for (var i = 0; i < list.length; i++) {{
            var art = list[i];
            if (!art || typeof art !== "object") continue;
            var teamsRaw = Array.isArray(art.teams) ? art.teams.join(" ") : (art.teams || "");
            var teamsSlug = trSlug(teamsRaw);
            var titleSlug = trSlug(art.title || "");
            var ok = (nameSlug && (teamsSlug.indexOf(nameSlug) !== -1 || titleSlug.indexOf(nameSlug) !== -1)) ||
                     (slugWords.length > 0 && slugWords.every(function(w){{ return teamsSlug.indexOf(w) !== -1 || titleSlug.indexOf(w) !== -1; }}));
            if (ok) {{
              matched.push(art);
              if (matched.length >= 4) break;
            }}
          }}
          if (!matched.length) return;
          var existingArticles = Array.prototype.slice.call(box.querySelectorAll("article"));
          var liveTitles = matched.map(function(a){{ return trSlug(a.title || ""); }});
          var cards = matched.map(function(art){{
            var src = esc(art.source || "Spor Haberleri");
            var dt = esc(fmtDt(art.published_at || ""));
            var title = esc(art.title || "");
            var sum = esc(String(art.summary || "").slice(0, 160));
            return '<article class="rounded-xl bg-slate-950/90 border border-slate-800/80 p-2.5">' +
              '<div class="flex items-center justify-between text-[11px] text-slate-400 mb-1">' +
              '<span class="text-emerald-300 font-semibold">' + src + '</span>' +
              '<span>' + dt + '</span></div>' +
              '<h3 class="text-sm font-bold text-white leading-snug">' + title + '</h3>' +
              '<p class="text-xs text-slate-400 mt-1 leading-relaxed">' + sum + '...</p>' +
              '</article>';
          }}).join("");
          var extra = [];
          for (var j = 0; j < existingArticles.length && (matched.length + extra.length) < 4; j++) {{
            var h3 = existingArticles[j].querySelector("h3");
            var oldSlug = trSlug(h3 ? h3.textContent : "");
            if (oldSlug && liveTitles.indexOf(oldSlug) === -1) {{
              extra.push(existingArticles[j].outerHTML);
            }}
          }}
          box.innerHTML = '<div class="grid grid-cols-1 md:grid-cols-2 gap-3">' + cards + extra.join("") + '</div>';
        }})
        .catch(function(){{}});
    }})();
    </script>

    <section class="rounded-2xl bg-slate-900/75 border border-slate-800 p-4 sm:p-6 space-y-3">
      <h2 class="text-lg font-extrabold text-white">{html.escape(team_name)} İstatistikleri Hakkında Sıkça Sorulan Sorular</h2>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
        {"".join(faq_cards)}
      </div>
    </section>

    <section id="team-highlights-section" data-team-slug="{html.escape(slug)}" data-team-name="{html.escape(team_name)}" class="hidden rounded-2xl border border-slate-800/90 bg-slate-900/75 p-3.5 sm:p-4 space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span class="inline-flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-rose-300 bg-rose-500/10 border border-rose-500/30 px-2 py-0.5 rounded-full">TRT SPOR Geniş Özetler</span>
          <h2 class="text-base sm:text-lg font-extrabold text-white mt-1">{html.escape(team_name)} Avrupa Kupası Maç Özetleri</h2>
        </div>
        <a href="/mac-ozetleri" class="text-xs font-bold text-sky-400 hover:text-sky-300">Tüm Özetler (222) →</a>
      </div>
      <div id="team-highlights-grid" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3"></div>
    </section>
    <script>
    (function(){{
      function initTeamHighlights() {{
        var sec = document.getElementById('team-highlights-section');
        var grid = document.getElementById('team-highlights-grid');
        if (!sec || !grid) return;
        var slug = (sec.getAttribute('data-team-slug') || '').toLowerCase();
        var rawName = sec.getAttribute('data-team-name') || '';

        function norm(s) {{
          return (s || '').toLowerCase()
            .replace(/\u0131/g,'i').replace(/\u0130/g,'i').replace(/i\u0307/g,'i')
            .replace(/\u015f/g,'s').replace(/\u011f/g,'g')
            .replace(/\u00fc/g,'u').replace(/\u00f6/g,'o').replace(/\u00e7/g,'c')
            .replace(/\u00f8/g,'o').replace(/\u00e4/g,'a').replace(/\u00e9/g,'e')
            .replace(/\u00e1/g,'a').replace(/\u00f3/g,'o').replace(/\u017e/g,'z').replace(/\u00f1/g,'n')
            .replace(/[^a-z0-9]+/g, ' ').trim();
        }}

        var ALIASES = {{
          'internazionale': ['inter'],
          'red-star-belgrade': ['kizilyildiz', 'red star'],
          'bayern-munich': ['bayern munih', 'bayern'],
          'f-c-k-benhavn': ['kopenhag', 'kobenhavn', 'copenhagen'],
          'union-st-gilloise': ['u s gilloise', 'union sg', 'st gilloise'],
          'istanbul-basaksehir': ['basaksehir'],
          'borussia-dortmund': ['dortmund'],
          'borussia-monchengladbach': ['monchengladbach'],
          'bayer-leverkusen': ['leverkusen'],
          'eintracht-frankfurt': ['frankfurt'],
          'vfb-stuttgart': ['stuttgart'],
          'fc-cologne': ['koln', 'cologne'],
          '1-fc-union-berlin': ['union berlin'],
          '1-fc-heidenheim-1846': ['heidenheim'],
          'atl-tico-madrid': ['atletico', 'atletico madrid'],
          'athletic-club': ['athletic bilbao', 'bilbao'],
          'paris-saint-germain': ['psg', 'paris sg', 'paris saint germain'],
          'ac-milan': ['milan'],
          'psv-eindhoven': ['psv'],
          'ajax-amsterdam': ['ajax'],
          'feyenoord-rotterdam': ['feyenoord'],
          'sporting-cp': ['sporting', 'sporting lizbon'],
          'vit-ria-de-guimaraes': ['guimaraes', 'vitoria'],
          'kairat-almaty': ['kairat'],
          'kups-kuopio': ['kups'],
          'kauno-zalgiris': ['zalgiris'],
          'mj-llby-aif': ['mjallby'],
          'bk-h-cken': ['hacken'],
          'malmo-ff': ['malmo'],
          'bodo-glimt': ['bodo glimt', 'bodo'],
          'lincoln-red-imps': ['lincoln'],
          'slavia-prague': ['slavia prag', 'slavia prague'],
          'sparta-prague': ['sparta prag', 'sparta prague'],
          'viktoria-plzen': ['plzen', 'viktoria plzen'],
          'olympiacos': ['olympiakos', 'olympiacos'],
          'aek-athens': ['aek', 'aek atina'],
          'nk-celje': ['celje'],
          'borac-banja-luka': ['borac'],
          'jagiellonia-bialystok': ['jagiellonia'],
          'universitatea-craiova': ['craiova'],
          'omonia-nicosia': ['omonia'],
          'ararat-armenia': ['ararat'],
          'sabah-fk': ['sabah'],
          'iberia-1999': ['iberia'],
          'riga-fc': ['riga'],
          'tottenham-hotspur': ['tottenham'],
          'manchester-city': ['manchester city', 'man city'],
          'manchester-united': ['manchester united', 'man utd'],
          'newcastle-united': ['newcastle'],
          'west-ham-united': ['west ham'],
          'nottingham-forest': ['nottingham', 'nottingham forest'],
          'brighton-hove-albion': ['brighton'],
          'wolverhampton-wanderers': ['wolves', 'wolverhampton'],
          'leicester-city': ['leicester'],
          'real-sociedad': ['real sociedad', 'sociedad'],
          'real-betis': ['real betis', 'betis'],
          'celta-vigo': ['celta vigo', 'celta'],
          'rayo-vallecano': ['rayo vallecano', 'vallecano'],
          'stade-rennais': ['rennes', 'rennais'],
          'as-monaco': ['monaco'],
          'lyon': ['lyon'],
          'marseille': ['marsilya', 'marseille'],
          'as-roma': ['roma'],
          'lazio': ['lazio'],
          'club-brugge': ['club brugge', 'brugge'],
          'cercle-brugge-ksv': ['cercle brugge'],
          'kaa-gent': ['gent'],
          'racing-genk': ['genk'],
          'sk-sturm-graz': ['sturm graz'],
          'rb-salzburg': ['salzburg'],
          'lask-linz': ['lask'],
          'rapid-vienna': ['rapid wien', 'rapid viyana'],
          'fc-basel': ['basel'],
          'fc-lugano': ['lugano'],
          'fc-zurich': ['zurich', 'zurih']
        }};

        var targets = [norm(rawName), norm(slug.replace(/-/g, ' '))];
        if (ALIASES[slug]) {{
          ALIASES[slug].forEach(function(a){{ targets.push(norm(a)); }});
        }}
        targets = targets.filter(function(v, i, arr){{ return v && arr.indexOf(v) === i; }});

        function matchesTeam(title) {{
          var normTitle = ' ' + norm(title) + ' ';
          for (var i = 0; i < targets.length; i++) {{
            var t = targets[i];
            if (t && normTitle.indexOf(' ' + t + ' ') !== -1) return true;
          }}
          return false;
        }}

        function render(data) {{
          if (!data || !data.categories) return false;
          var list = [];
          ['ucl', 'uel', 'uecl'].forEach(function(catKey) {{
            var cat = data.categories[catKey];
            if (!cat || !Array.isArray(cat.videos)) return;
            cat.videos.forEach(function(v) {{
              var vid = v && (v.video_id || v.id); if (vid && v.title && matchesTeam(v.title)) {{
                list.push({{
                  id: vid,
                  title: v.title,
                  thumb: v.thumbnail || ('https://i.ytimg.com/vi/' + vid + '/hqdefault.jpg'),
                  label: cat.label || cat.name || ''
                }});
              }}
            }});
          }});
          if (!list.length) return false;

          grid.innerHTML = list.slice(0, 6).map(function(v) {{
            var safeTitle = String(v.title).replace(/&/g,'&').replace(/</g,'<').replace(/>/g,'>').replace(/"/g,'"');
            return '<article class="rounded-xl border border-slate-800 bg-slate-950/90 overflow-hidden flex flex-col">' +
              '<div class="relative aspect-video bg-black cursor-pointer group" data-vid="' + v.id + '" data-vtitle="' + safeTitle + '">' +
                '<img src="' + v.thumb + '" alt="' + safeTitle + '" loading="lazy" class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300">' +
                '<div class="absolute inset-0 bg-black/35 group-hover:bg-black/20 flex items-center justify-center transition-colors">' +
                  '<span class="w-11 h-11 rounded-full bg-rose-600/95 text-white flex items-center justify-center shadow-lg text-sm pl-0.5">▶<\\/span>' +
                '<\\/div>' +
                '<span class="absolute top-2 left-2 text-[10px] font-bold px-2 py-0.5 rounded bg-slate-950/85 text-slate-200 border border-slate-700/80">' + v.label + '<\\/span>' +
              '<\\/div>' +
              '<div class="p-2.5">' +
                '<h3 class="text-xs font-bold text-slate-100 leading-snug line-clamp-2">' + safeTitle + '<\\/h3>' +
              '<\\/div>' +
            '<\\/article>';
          }}).join('');

          grid.querySelectorAll('[data-vid]').forEach(function(box) {{
            box.addEventListener('click', function() {{
              var vid = box.getAttribute('data-vid');
              var vt = box.getAttribute('data-vtitle') || 'Mac Ozeti';
              box.innerHTML = '<iframe class="w-full h-full" src="https://www.youtube-nocookie.com/embed/' + vid + '?autoplay=1&rel=0" title="' + vt + '" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen><\\/iframe>';
            }});
          }});

          sec.classList.remove('hidden');
          sec.style.display = 'block';
          return true;
        }}

        function loadHighlights() {{
          var urls = ['/mac_ozetleri.json', '/api/haberler?type=highlights'];
          var idx = 0;
          function next() {{
            if (idx >= urls.length) return;
            var u = urls[idx++];
            fetch(u)
              .then(function(r) {{ if (!r.ok) throw new Error(r.status); return r.json(); }})
              .then(function(d) {{
                if (!render(d)) next();
              }})
              .catch(function() {{ next(); }});
          }}
          next();
        }}
        loadHighlights();
      }}
      if (document.readyState === 'loading') {{
        document.addEventListener('DOMContentLoaded', initTeamHighlights);
      }} else {{
        initTeamHighlights();
      }}
    }})();
    </script>

    """
    schema_obj = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "SportsTeam",
                "name": team_name,
                "sport": "Football",
                "url": canonical_url,
                "logo": logo_url,
                "memberOf": {
                    "@type": "SportsOrganization",
                    "name": primary_league,
                },
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Ana Sayfa", "item": f"{BASE_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": "Takımlar", "item": f"{BASE_URL}/takimlar"},
                    {"@type": "ListItem", "position": 3, "name": team_name, "item": canonical_url},
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": faq_schema_entities,
            },
        ],
    }
    is_major_team = any(
        league_slug(str(r.get("sport_key") or "")) in MAJOR_INDEX_LEAGUE_SLUGS and int(r.get("O") or 0) >= 5
        for r in comps
    )
    return shell_layout(
        title=title,
        description=description,
        canonical_url=canonical_url,
        active_nav="takimlar",
        breadcrumb_html=breadcrumb,
        main_html=main_html,
        schema_obj=schema_obj,
        allow_index_and_ads=is_major_team,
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
                f'<a href="/takimlar/{t_slug}" class="font-bold text-slate-100 hover:text-emerald-300 transition">{html.escape(takim_ad)}</a>'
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
            f'<a href="/takimlar/{ev_slug}" class="font-semibold text-slate-100 hover:text-emerald-300 transition">{html.escape(ev_ad)}</a>'
            if ev_slug
            else f'<span class="font-semibold text-slate-100">{html.escape(ev_ad)}</span>'
        )
        dep_html = (
            f'<a href="/takimlar/{dep_slug}" class="font-semibold text-slate-100 hover:text-emerald-300 transition">{html.escape(dep_ad)}</a>'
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


LEAGUE_STANDARD_TEMPLATE = ROOT / "templates" / "lig_sayfasi_sablon.html"
_LEAGUE_TEMPLATE_CACHE: str | None = None


_LEAGUE_MODEL_STATS_CACHE = None

def _build_league_model_badge(sport_key: str, league_title: str) -> str:
    global _LEAGUE_MODEL_STATS_CACHE
    if _LEAGUE_MODEL_STATS_CACHE is None:
        stats_by_sk = {}
        stats_by_name = {}
        ga_path = ROOT / "gecmis_analizler.json"
        if ga_path.exists():
            try:
                raw = json.loads(ga_path.read_text(encoding="utf-8"))
                rows = raw.get("maclar", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
                for r in rows:
                    if not isinstance(r, dict):
                        continue
                    ev_s_raw = r.get("ev_skor")
                    dep_s_raw = r.get("dep_skor")
                    if ev_s_raw is None or dep_s_raw is None or str(ev_s_raw).strip() == "" or str(dep_s_raw).strip() == "":
                        continue
                    try:
                        hg = int(float(str(ev_s_raw).strip()))
                        ag = int(float(str(dep_s_raw).strip()))
                    except Exception:
                        continue
                    an = r.get("analiz") if isinstance(r.get("analiz"), dict) else {}
                    probs = an.get("probabilities") if isinstance(an.get("probabilities"), dict) else {}
                    if not probs:
                        continue

                    ms1 = float(probs.get("MS1") or 0)
                    msx = float(probs.get("MSX") or 0)
                    ms2 = float(probs.get("MS2") or 0)
                    o15 = float(probs.get("Over_1_5") or 0)
                    o25 = float(probs.get("Over_2_5") or 0)
                    u25 = float(probs.get("Under_2_5") or 0)
                    kg = float(probs.get("KG_Var") or 0)

                    candidates = [
                        ("MS1", ms1, hg > ag),
                        ("MS2", ms2, ag > hg),
                        ("1X Çifte Şans", ms1 + msx, hg >= ag),
                        ("X2 Çifte Şans", ms2 + msx, ag >= hg),
                        ("1.5 Üst", o15, (hg + ag) >= 2),
                        ("2.5 Üst", o25, (hg + ag) >= 3),
                        ("2.5 Alt", u25, (hg + ag) <= 2),
                        ("KG Var", kg, (hg >= 1 and ag >= 1)),
                    ]
                    best_lbl, best_p, best_hit = max(candidates, key=lambda x: x[1])
                    if best_p <= 0:
                        continue

                    sk = str(r.get("sport_key") or "").strip()
                    ln = str(r.get("lig") or "").strip().lower()
                    for bucket_map, key in ((stats_by_sk, sk), (stats_by_name, ln)):
                        if not key:
                            continue
                        rec = bucket_map.setdefault(key, {"tot": 0, "hit": 0, "u25_tot": 0, "u25_hit": 0, "kg_tot": 0, "kg_hit": 0})
                        rec["tot"] += 1
                        if best_hit:
                            rec["hit"] += 1
                        if o25 >= 58:
                            rec["u25_tot"] += 1
                            if (hg + ag) >= 3:
                                rec["u25_hit"] += 1
                        if kg >= 58:
                            rec["kg_tot"] += 1
                            if hg >= 1 and ag >= 1:
                                rec["kg_hit"] += 1
            except Exception:
                pass
        _LEAGUE_MODEL_STATS_CACHE = (stats_by_sk, stats_by_name)

    by_sk, by_name = _LEAGUE_MODEL_STATS_CACHE
    rec = by_sk.get(sport_key) or by_name.get(str(league_title or "").strip().lower())
    if not rec or rec["tot"] < 3:
        return ""

    pct = (rec["hit"] / rec["tot"]) * 100.0
    extra_chips = []
    if rec["u25_tot"] >= 3:
        u25_pct = (rec["u25_hit"] / rec["u25_tot"]) * 100.0
        extra_chips.append(f'<span class="px-2 py-0.5 rounded-md bg-slate-900/90 border border-slate-700/80 text-sky-300 font-semibold">2.5 Üst: %{u25_pct:.1f} ({rec["u25_hit"]}/{rec["u25_tot"]})</span>')
    if rec["kg_tot"] >= 3:
        kg_pct = (rec["kg_hit"] / rec["kg_tot"]) * 100.0
        extra_chips.append(f'<span class="px-2 py-0.5 rounded-md bg-slate-900/90 border border-slate-700/80 text-amber-300 font-semibold">KG Var: %{kg_pct:.1f} ({rec["kg_hit"]}/{rec["kg_tot"]})</span>')

    return (
        f'<div class="mb-3 rounded-xl border border-emerald-500/30 bg-gradient-to-r from-[#0d162c] via-[#0f1b33] to-[#0b1224] px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">'
        f'<div class="flex items-center gap-2 flex-wrap">'
        f'<span class="inline-flex items-center gap-1.5 font-extrabold text-emerald-300"><span class="h-2 w-2 rounded-full bg-emerald-400"></span>Doğrulanmış Lig Model Karnesi:</span>'
        f'<span class="px-2 py-0.5 rounded-md bg-emerald-500/15 border border-emerald-500/40 text-emerald-200 font-bold">En Güçlü Tercih %{pct:.1f} ({rec["hit"]}/{rec["tot"]} Maç)</span>'
        f'{"".join(extra_chips)}'
        f'</div>'
        f'<a href="/#past" class="text-[11px] font-semibold text-slate-400 hover:text-emerald-300 transition">Tüm 736 Maç Karnesi →</a>'
        f'</div>'
    )


def _load_league_standard_template() -> str:
    global _LEAGUE_TEMPLATE_CACHE
    if _LEAGUE_TEMPLATE_CACHE is None:
        if not LEAGUE_STANDARD_TEMPLATE.exists():
            raise FileNotFoundError(f"Standart lig sablonu bulunamadi: {LEAGUE_STANDARD_TEMPLATE}")
        _LEAGUE_TEMPLATE_CACHE = LEAGUE_STANDARD_TEMPLATE.read_text(encoding="utf-8")
    return _LEAGUE_TEMPLATE_CACHE


def _validate_standard_league_html(doc: str, l_slug: str, tokens: tuple[str, ...]) -> None:
    unresolved = [tok for tok in tokens if tok in doc]
    if unresolved:
        raise RuntimeError(f"[{l_slug}] Standart lig sablonunda cozulmemis yer tutucular kaldi: {unresolved}")
    required_markers = (
        'id="league-standard-standings-style"',
        'id="mobile-league-drawers-script"',
        "height: 540px !important;",
        'id="side-top-search-card"',
        'id="side-other-leagues-card"',
        'id="side-faq-card"',
        'id="ssr-league-seo-hub"',
        'class="ssr-hub-tab-btn',
        'application/ld+json',
    )
    missing = [m for m in required_markers if m not in doc]
    if missing:
        raise RuntimeError(f"[{l_slug}] Standart lig sayfa yapisi eksik: {missing}")


def build_league_html(
    sport_key: str,
    l_slug: str,
    standings_entry: dict,
    fixture_matches: list,
    espn_past_matches: list,
    team_slug_map: dict,
    updated_str: str,
    league_team_recs: list,
    all_leagues_nav: list,
) -> str:
    tr_country, tr_league = TR_LEAGUE_LABELS.get(sport_key, ("", ""))
    lig_info = (standings_entry or {}).get("lig_bilgisi") or {}
    country_label = tr_country or str(lig_info.get("country") or "").strip()
    league_label = tr_league or str(lig_info.get("name") or lig_info.get("short_name") or "").strip() or l_slug.replace("-", " ").title()
    full_title_prefix = f"{country_label} {league_label}".strip() if country_label and country_label.lower() not in league_label.lower() else league_label

    if l_slug == "uefa-europa-conference-league":
        page_title = "UEFA Konferans Ligi (Avrupa Konferans Ligi) Canlı Puan Durumu ve Fikstür | Futbol Analiz AI"
    else:
        page_title = f"{full_title_prefix} Canlı Puan Durumu, Fikstür ve İstatistikler | Futbol Analiz AI"
    country_lig_alias = f"{country_label} Ligi ({full_title_prefix})" if country_label and country_label != "UEFA" else full_title_prefix
    page_desc = (
        f"{country_lig_alias} 2026-27 güncel puan durumu, fikstür, maç sonuçları, gol krallığı, asist liderleri, "
        f"2.5 Üst, KG Var, korner ve kart istatistikleri ile takım kadro profilleri."
    )
    canonical_url = f"{BASE_URL}/ligler/{l_slug}"

    ctx = _get_enrichment_ctx()
    l_stat_obj = (ctx.get("league_stats") or {}).get(sport_key) or {}
    l_ozet = l_stat_obj.get("ozet") or {}
    gol_krallari = (l_stat_obj.get("gol_kralligi") or [])[:10]

    sorted_l_teams = sorted(
        league_team_recs or [],
        key=lambda r: (int(r.get("sira") or 999), -(r.get("P") or 0), -(r.get("AV") or 0), str(r.get("takim") or "")),
    )
    team_comp_rows = []
    team_comp_mob_gen = []
    team_comp_mob_gol = []
    team_comp_mob_misc = []
    for idx_t, tr in enumerate(sorted_l_teams, 1):
        t_link = _team_link_html(
            str(tr.get("takim") or "—"),
            team_slug_map,
            css_cls="font-semibold text-slate-100 hover:text-emerald-300 transition",
        )
        t_link_mob = _team_link_html(
            str(tr.get("takim") or "—"),
            team_slug_map,
            css_cls="block truncate font-semibold text-slate-100 hover:text-emerald-300 transition",
        )
        rank_str = html.escape(str(tr.get("sira") or idx_t))
        o_str = fmt_num(tr.get("O"), "", 0)
        p_str = fmt_num(tr.get("P"), "", 0)
        xg_str = fmt_num(tr.get("ort_xg"), "", 2)
        xga_str = fmt_num(tr.get("ort_xga"), "", 2)
        u25_str = fmt_num(tr.get("yuzde_25_ust"), "%", 1)
        kg_str = fmt_num(tr.get("yuzde_kg_var"), "%", 1)
        iy05_str = fmt_num(tr.get("yuzde_iy05_ust"), "%", 1)
        korner_str = fmt_num(tr.get("ort_korner"), "", 1)
        kart_str = fmt_num(tr.get("ort_kart"), "", 1)
        top_str = fmt_num(tr.get("ort_topla_oynama"), "%", 1)

        team_comp_rows.append(
            f'<tr class="border-t border-slate-800/70 hover:bg-slate-900/50 transition">'
            f'<td class="py-2.5 px-3 text-slate-400 font-mono">{rank_str}</td>'
            f'<td class="py-2.5 px-3">{t_link}</td>'
            f'<td class="py-2.5 px-2 text-center text-slate-300">{o_str}</td>'
            f'<td class="py-2.5 px-2 text-center font-bold text-emerald-300">{p_str}</td>'
            f'<td class="py-2.5 px-2 text-center text-slate-200">{xg_str}</td>'
            f'<td class="py-2.5 px-2 text-center text-slate-300">{xga_str}</td>'
            f'<td class="py-2.5 px-2 text-center text-emerald-300 font-semibold">{u25_str}</td>'
            f'<td class="py-2.5 px-2 text-center text-sky-300 font-semibold">{kg_str}</td>'
            f'<td class="py-2.5 px-2 text-center text-amber-300">{iy05_str}</td>'
            f'<td class="py-2.5 px-2 text-center text-slate-200">{korner_str}</td>'
            f'<td class="py-2.5 px-2 text-center text-yellow-300">{kart_str}</td>'
            f'<td class="py-2.5 px-3 text-right text-indigo-300">{top_str}</td>'
            f'</tr>'
        )

        team_comp_mob_gen.append(
            f'<tr class="border-t border-slate-800/70">'
            f'<td class="py-2 px-1.5 text-slate-400 font-mono">{rank_str}</td>'
            f'<td class="py-2 px-1.5">{t_link_mob}</td>'
            f'<td class="py-2 px-0.5 text-center text-slate-300">{o_str}</td>'
            f'<td class="py-2 px-0.5 text-center font-bold text-emerald-300">{p_str}</td>'
            f'<td class="py-2 px-0.5 text-center text-slate-200">{xg_str}</td>'
            f'<td class="py-2 px-1.5 text-right text-slate-300">{xga_str}</td>'
            f'</tr>'
        )
        team_comp_mob_gol.append(
            f'<tr class="border-t border-slate-800/70">'
            f'<td class="py-2 px-1.5 text-slate-400 font-mono">{rank_str}</td>'
            f'<td class="py-2 px-1.5">{t_link_mob}</td>'
            f'<td class="py-2 px-0.5 text-center text-emerald-300 font-semibold">{u25_str}</td>'
            f'<td class="py-2 px-0.5 text-center text-sky-300 font-semibold">{kg_str}</td>'
            f'<td class="py-2 px-1.5 text-right text-amber-300">{iy05_str}</td>'
            f'</tr>'
        )
        team_comp_mob_misc.append(
            f'<tr class="border-t border-slate-800/70">'
            f'<td class="py-2 px-1.5 text-slate-400 font-mono">{rank_str}</td>'
            f'<td class="py-2 px-1.5">{t_link_mob}</td>'
            f'<td class="py-2 px-0.5 text-center text-slate-200">{korner_str}</td>'
            f'<td class="py-2 px-0.5 text-center text-yellow-300">{kart_str}</td>'
            f'<td class="py-2 px-1.5 text-right text-indigo-300">{top_str}</td>'
            f'</tr>'
        )

    team_comp_body = "".join(team_comp_rows) if team_comp_rows else (
        '<tr><td colspan="12" class="py-4 text-center text-slate-500">Takım istatistikleri yükleniyor.</td></tr>'
    )
    team_comp_mob_gen_body = "".join(team_comp_mob_gen) if team_comp_mob_gen else (
        '<tr><td colspan="6" class="py-4 text-center text-slate-500">Takım istatistikleri yükleniyor.</td></tr>'
    )
    team_comp_mob_gol_body = "".join(team_comp_mob_gol) if team_comp_mob_gol else (
        '<tr><td colspan="5" class="py-4 text-center text-slate-500">Takım istatistikleri yükleniyor.</td></tr>'
    )
    team_comp_mob_misc_body = "".join(team_comp_mob_misc) if team_comp_mob_misc else (
        '<tr><td colspan="5" class="py-4 text-center text-slate-500">Takım istatistikleri yükleniyor.</td></tr>'
    )

    standings_rows = []
    for grp in ((standings_entry or {}).get("gruplar") or []):
        if isinstance(grp, dict):
            standings_rows.extend([r for r in (grp.get("tablo") or []) if isinstance(r, dict)])
    standings_rows.sort(key=lambda r: (int(r.get("sira") or 999), -(r.get("P") or 0), -(r.get("AV") or 0)))

    if standings_rows:
        top_team_txt = f"{standings_rows[0].get('takim')} ({fmt_num(standings_rows[0].get('P'), '', 0)} puan)"
    elif sorted_l_teams:
        top_team_txt = f"{sorted_l_teams[0].get('takim')} ({fmt_num(sorted_l_teams[0].get('P'), '', 0)} puan)"
    else:
        top_team_txt = "güncel lider"
    top_scorer_txt = (
        f"{gol_krallari[0].get('oyuncu')} ({gol_krallari[0].get('takim')} - {gol_krallari[0].get('deger')} gol)"
        if gol_krallari
        else "güncel gol krallığı tablosunda yer alan oyuncular"
    )
    league_faqs = [
        (
            f"{full_title_prefix} maç başı gol ortalaması ve 2.5 Üst oranı kaç?",
            f"{full_title_prefix} sezonunda oynanan {fmt_num(l_ozet.get('mac_sayisi'), '', 0)} maçta maç başına ortalama "
            f"{fmt_num(l_ozet.get('mac_basi_gol'), '', 2)} gol atılmış; maçların %{fmt_num(l_ozet.get('yuzde_25_ust'), '', 1)} "
            f"oranı 2.5 Üst, %{fmt_num(l_ozet.get('yuzde_kg_var'), '', 1)} oranı ise KG Var tamamlanmıştır."
        ),
        (
            f"{full_title_prefix} puan durumunda lider kim ve ev sahibi galibiyet oranı nedir?",
            f"{full_title_prefix} puan durumunda {top_team_txt} zirvede yer alırken, lig genelinde ev sahibi takımların "
            f"galibiyet oranı %{fmt_num(l_ozet.get('ev_galibiyet_yuzde'), '', 1)}, deplasman galibiyet oranı ise "
            f"%{fmt_num(l_ozet.get('dep_galibiyet_yuzde'), '', 1)} olarak ölçülmüştür."
        ),
        (
            f"{full_title_prefix} gol krallığında kim önde?",
            f"{full_title_prefix} gol krallığı yarışında {top_scorer_txt} ilk sırada bulunmaktadır."
        ),
        (
            f"{full_title_prefix} ortalama korner ve kart sayısı kaç?",
            f"{full_title_prefix} karşılaşmalarında maç başına ortalama {fmt_num(l_ozet.get('ort_korner'), '', 1)} korner "
            f"kullanılmakta ve ortalama {fmt_num(l_ozet.get('ort_kart'), '', 1)} sarı kart gösterilmektedir."
        ),
    ]
    l_faq_cards = []
    l_faq_entities = []
    for fq, fa in league_faqs:
        l_faq_cards.append(
            f'<div class="rounded-xl bg-slate-950/75 border border-slate-800/80 p-2">'
            f'<h3 class="text-xs font-bold text-white leading-snug">{html.escape(fq)}</h3>'
            f'<p class="text-[11px] text-slate-300 mt-1 leading-relaxed">{html.escape(fa)}</p>'
            f'</div>'
        )
        l_faq_entities.append({
            "@type": "Question",
            "name": fq,
            "acceptedAnswer": {"@type": "Answer", "text": fa},
        })

    other_leagues_chips = "".join(
        f'<a href="/ligler/{html.escape(nav_sl)}" title="{html.escape((nav_c + " " + nav_l).strip())}" class="block truncate px-2 py-1.5 rounded-lg text-[11px] font-semibold '
        f'{"bg-emerald-500/20 text-emerald-300 border border-emerald-500/40" if nav_sl == l_slug else "bg-slate-950/80 text-slate-300 hover:text-white border border-slate-800"} transition">'
        f'{html.escape((nav_c + " " + nav_l).strip())}</a>'
        for nav_sl, nav_l, nav_c in (all_leagues_nav or [])
    )

    ld_obj = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "SportsOrganization",
                "name": full_title_prefix,
                "sport": "Football",
                "url": canonical_url,
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Ana Sayfa", "item": f"{BASE_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": "Ligler", "item": f"{BASE_URL}/ligler"},
                    {"@type": "ListItem", "position": 3, "name": full_title_prefix, "item": canonical_url},
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": l_faq_entities,
            },
        ],
    }
    ld_tag = f'<script type="application/ld+json">{json.dumps(ld_obj, ensure_ascii=False)}</script>'

    replacements = {
        "{{PAGE_TITLE}}": html.escape(page_title),
        "{{PAGE_DESC}}": html.escape(page_desc),
        "{{CANONICAL_URL}}": html.escape(canonical_url),
        "{{SPORT_KEY}}": sport_key,
        "{{FULL_TITLE_PREFIX}}": html.escape(full_title_prefix),
        "{{LEAGUE_MODEL_BADGE}}": _build_league_model_badge(sport_key, full_title_prefix),
        "{{OTHER_LEAGUES_CHIPS}}": other_leagues_chips,
        "{{FAQ_CARDS}}": "".join(l_faq_cards),
        "{{UPDATED_STR}}": html.escape(updated_str),
        "{{TEAM_COMP_MOB_GEN_BODY}}": team_comp_mob_gen_body,
        "{{TEAM_COMP_MOB_GOL_BODY}}": team_comp_mob_gol_body,
        "{{TEAM_COMP_MOB_MISC_BODY}}": team_comp_mob_misc_body,
        "{{TEAM_COMP_DESKTOP_BODY}}": team_comp_body,
        "{{JSON_LD_TAG}}": ld_tag,
    }

    doc = _load_league_standard_template()
    for token, val in replacements.items():
        doc = doc.replace(token, val)

    _validate_standard_league_html(doc, l_slug, tuple(replacements.keys()))
    if l_slug not in MAJOR_INDEX_LEAGUE_SLUGS:
        doc = re.sub(
            r'\s*<script[^>]*pagead2\.googlesyndication\.com/pagead/js/adsbygoogle\.js[^>]*></script>\s*',
            '\n',
            doc,
            flags=re.I,
        )
        if re.search(r'<meta[^>]+name=["\']robots["\']', doc, re.I):
            doc = re.sub(
                r'<meta[^>]+name=["\']robots["\'][^>]*>',
                '<meta name="robots" content="noindex, follow" />',
                doc,
                count=1,
                flags=re.I,
            )
        else:
            doc = re.sub(
                r'(<meta[^>]+name=["\']viewport["\'][^>]*>)',
                r'\1\n  <meta name="robots" content="noindex, follow" />',
                doc,
                count=1,
                flags=re.I,
            )
    return doc

def _normalize_html_for_diff(content: str, current_ts: str = "") -> str:
    norm = re.sub(
        r"((?:Son\s+(?:veri\s+)?)?[Gg]üncelleme(?:si)?:\s*<span[^>]*>)[^<]*(</span>)",
        r"\1__TS__\2",
        content,
    )
    if current_ts:
        norm = norm.replace(html.escape(current_ts), "__TS__")
    return norm


def update_sitemap(new_locs: list[str], changed_locs: set[str] | None = None) -> int:
    from tam_otomatik_bulten import update_sitemap_xml
    update_sitemap_xml()
    return 0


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
    "uefa", "uefa-avrupa-kupalari", "uefa avrupa kupalari", "avrupa", "europe"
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
        rec_sk = str(rec.get("sport_key") or "").strip()
        rec_lig_slug = slugify_tr(str(rec.get("lig") or ""))
        in_target_sk = bool(rec_sk and rec_sk in target_keys)
        in_allowed_slug = any(al in rec_lig_slug or rec_lig_slug in al for al in allowed_league_slugs if al)
        if "fenerbah" not in t_slug and not in_target_sk and not in_allowed_slug:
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
    changed_locs: set[str] = set()
    team_count = 0
    for t_slug, comps in sorted(teams_by_slug.items()):
        html_str = build_team_html(team_names_by_slug[t_slug], t_slug, comps, updated_str)
        team_file = TEAMS_DIR / f"{t_slug}.html"
        loc_url = f"{BASE_URL}/takimlar/{t_slug}"
        if team_file.exists():
            old_html = team_file.read_text(encoding="utf-8", errors="replace")
            is_changed = _normalize_html_for_diff(html_str, updated_str) != _normalize_html_for_diff(old_html)
        else:
            is_changed = True
        if is_changed:
            team_file.write_text(html_str, encoding="utf-8")
            changed_locs.add(loc_url)
        sitemap_locs.append(loc_url)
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
                if rec_sk:
                    matched = (rec_sk == k)
                else:
                    rec_l_slug = league_slug(str(rec.get("lig") or ""))
                    matched = bool(rec_l_slug in valid_lig_slugs and t_sl in league_table_teams)
                if matched and t_sl not in seen_team_slugs:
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
        league_file = LEAGUES_DIR / f"{l_slug}.html"
        loc_url = f"{BASE_URL}/ligler/{l_slug}"
        if league_file.exists():
            old_l_html = league_file.read_text(encoding="utf-8", errors="replace")
            is_l_changed = _normalize_html_for_diff(l_html, updated_str) != _normalize_html_for_diff(old_l_html)
        else:
            is_l_changed = True
        if is_l_changed:
            league_file.write_text(l_html, encoding="utf-8")
            changed_locs.add(loc_url)
        sitemap_locs.append(loc_url)
        league_count += 1

    added_urls = update_sitemap(sitemap_locs, changed_locs=changed_locs)
    ligler_html = ROOT / "ligler.html"
    if ligler_html.exists():
        all_slugs = sorted(p.stem for p in LEAGUES_DIR.glob("*.html"))
        slug_json = json.dumps(all_slugs, ensure_ascii=False)
        l_txt = ligler_html.read_text(encoding="utf-8")
        new_l_txt, n_sub = re.subn(
            r"window\.__STATIC_LEAGUE_SLUGS = new Set\(\[[^\]]*\]\)",
            f"window.__STATIC_LEAGUE_SLUGS = new Set({slug_json})",
            l_txt,
            count=1
        )
        if n_sub and new_l_txt != l_txt:
            ligler_html.write_text(new_l_txt, encoding="utf-8")
    print(f"Uretilen lig sayfasi: {league_count} | Uretilen takim sayfasi: {team_count} | degisen sayfa: {len(changed_locs)} | sitemap yeni URL: {added_urls}")


if __name__ == "__main__":
    main()
