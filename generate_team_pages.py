import html
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(".")
STATS_FILE = ROOT / "takim_istatistikleri.json"
OUT_DIR = ROOT / "takimlar"
BASE_URL = "https://futbolanalizai.com"

def slugify_tr(text: str) -> str:
    s = str(text or "").strip().lower().replace("\u0307", "")
    tr_map = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u"})
    s = s.translate(tr_map)
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")

def format_updated_at(raw_dt: str) -> str:
    s = str(raw_dt or "").strip()
    if not s:
        return ""
    try:
        iso_s = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_s)
        return dt.strftime("%d.%m.%Y %H:%M")
    except ValueError:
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

def render_form_badges(form_str: str) -> str:
    if not form_str:
        return '<span class="text-xs text-slate-500">Form verisi yok</span>'
    parts = [p.strip().upper() for p in re.split(r"[-,\s]+", str(form_str)) if p.strip()]
    if not parts:
        return '<span class="text-xs text-slate-500">Form verisi yok</span>'
    badges = []
    for ch in parts[-5:]:
        if ch in ("G", "W"):
            cls = "bg-emerald-500/20 text-emerald-300 border-emerald-500/40"
            label = "G"
        elif ch in ("B", "D"):
            cls = "bg-amber-500/20 text-amber-300 border-amber-500/40"
            label = "B"
        elif ch in ("M", "L"):
            cls = "bg-rose-500/20 text-rose-300 border-rose-500/40"
            label = "M"
        else:
            cls = "bg-slate-800 text-slate-300 border-slate-700"
            label = html.escape(ch)
        badges.append(
            f'<span class="inline-flex items-center justify-center w-6 h-6 rounded-md text-[11px] font-extrabold border {cls}">{label}</span>'
        )
    return "".join(badges)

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

def render_competition_card(t: dict) -> str:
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

    recent_rows_html = []
    for m in (t.get("son_maclar") or [])[:6]:
        tarih = html.escape(str(m.get("tarih") or "—"))
        rakip = html.escape(str(m.get("rakip") or "—"))
        yer_tag = "İç Saha" if m.get("yer") == "E" else "Deplasman"
        skor = str(m.get("skor") or "—")
        skor_cls = "text-amber-300 text-xs" if skor == "Yaklaşan" else "text-emerald-300"
        recent_rows_html.append(
            f'<tr class="border-t border-slate-800/70">'
            f'<td class="py-2 text-slate-400">{tarih}</td>'
            f'<td class="py-2 font-semibold text-slate-200">{rakip} <span class="text-[10px] ml-1 px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">{yer_tag}</span></td>'
            f'<td class="py-2 text-right font-bold {skor_cls}">{html.escape(skor)}</td>'
            f"</tr>"
        )
    recent_body = "".join(recent_rows_html) if recent_rows_html else (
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

DISPLAY_NAMES_TR = {
    "alanyaspor": "Alanyaspor",
    "amed-sfk": "Amed SFK",
    "besiktas": "Beşiktaş",
    "caykur-rizespor": "Çaykur Rizespor",
    "corum-fk": "Çorum FK",
    "erzurum-bb": "Erzurum BB",
    "eyupspor": "Eyüpspor",
    "fenerbahce": "Fenerbahçe",
    "galatasaray": "Galatasaray",
    "gaziantep-fk": "Gaziantep FK",
    "genclerbirligi": "Gençlerbirliği",
    "goztepe": "Göztepe",
    "istanbul-basaksehir": "İstanbul Başakşehir",
    "kasimpasa": "Kasımpaşa",
    "kocaelispor": "Kocaelispor",
    "konyaspor": "Konyaspor",
    "samsunspor": "Samsunspor",
    "trabzonspor": "Trabzonspor",
}

def build_team_page(team_name: str, slug: str, team_records: list[dict], updated_at: str) -> str:
    team_records = sorted(
        team_records,
        key=lambda r: (0 if "super" in slugify_tr(r.get("lig", "")) else 1, str(r.get("lig", ""))),
    )
    primary = team_records[0]
    canonical_url = f"{BASE_URL}/takimlar/{slug}"
    logo_url = str(primary.get("logo") or f"{BASE_URL}/assets/match-data-badge.png")
    formatted_dt = format_updated_at(updated_at)

    ulke_str = str(primary.get("ulke") or "Türkiye").strip().upper()
    lig_str = str(primary.get("lig") or "Süper Lig").strip().upper()
    top_badge = f"{ulke_str} • {lig_str}" if ulke_str else lig_str

    lig_summary = ", ".join(f"{r.get('lig')} ({r.get('P')} puan, {r.get('O')} maç)" for r in team_records)
    meta_desc = (
        f"{team_name} istatistikleri, puan durumu, iç saha ve deplasman performansı, "
        f"maç başı gol, xG, korner, sarı kart ve 2.5 üst / KG var oranları: {lig_summary}."
    )
    title_text = f"{team_name} İstatistikleri, Puan ve Form Durumu | Futbol Analiz AI"
    cards_html = "\n".join(render_competition_card(r) for r in team_records)

    schema_obj = {
        "@context": "https://schema.org",
        "@type": "SportsTeam",
        "name": team_name,
        "sport": "Football",
        "url": canonical_url,
        "logo": logo_url,
        "memberOf": [
            {"@type": "SportsOrganization", "name": str(r.get("lig") or "")}
            for r in team_records
            if r.get("lig")
        ],
    }
    schema_json = json.dumps(schema_obj, ensure_ascii=False, indent=2)

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title_text)}</title>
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
  <meta name="description" content="{html.escape(meta_desc)}" />
  <link rel="canonical" href="{canonical_url}" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="AI Futbol & İstatistik Analiz Bülteni" />
  <meta property="og:title" content="{html.escape(title_text)}" />
  <meta property="og:description" content="{html.escape(meta_desc)}" />
  <meta property="og:url" content="{canonical_url}" />
  <meta property="og:image" content="{BASE_URL}/assets/match-data-banner.jpg" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{html.escape(title_text)}" />
  <meta name="twitter:description" content="{html.escape(meta_desc)}" />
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
          <span class="text-base sm:text-lg font-extrabold tracking-tight text-white leading-tight break-words">AI Futbol & İstatistik Analiz Bülteni</span>
          <span class="text-[11px] sm:text-xs text-slate-400 font-medium leading-snug break-words">Poisson Gol Modeli • Beklenen Gol (xG) & İstatistiksel Olasılık Analizi</span>
        </div>
      </a>
      <nav class="grid grid-cols-3 sm:flex sm:flex-wrap items-center lg:justify-end gap-1.5 w-full lg:w-auto">
        <a href="/index.html" class="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white transition whitespace-nowrap shrink-0">⚽ Maç Bülteni</a>
        <a href="/ligler.html" class="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white transition whitespace-nowrap shrink-0">🏆 Ligler</a>
        <a href="/canli.html" class="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white transition whitespace-nowrap shrink-0">🔴 Canlı</a>
        <a href="/takimlar.html" class="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-bold border border-emerald-500/70 bg-emerald-500/15 text-emerald-300 transition whitespace-nowrap shrink-0">📊 Takımlar</a>
        <a href="/haberler.html" class="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white transition whitespace-nowrap shrink-0">📰 Haberler</a>
        <a href="/asistan.html" class="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white transition whitespace-nowrap shrink-0">🤖 AI Asistan</a>
      </nav>
    </div>
  </header>

  <main class="max-w-[1600px] w-full mx-auto px-3 sm:px-6 py-6 flex-1 space-y-6">
    <nav aria-label="Breadcrumb" class="text-xs text-slate-400 flex items-center gap-2">
      <a href="/index.html" class="hover:text-emerald-300 transition">Ana Sayfa</a>
      <span>/</span>
      <a href="/takimlar.html" class="hover:text-emerald-300 transition">Takımlar</a>
      <span>/</span>
      <span class="text-slate-200 font-semibold">{html.escape(team_name)}</span>
    </nav>

    <div class="rounded-2xl bg-gradient-to-br from-slate-900 via-[#0d152b] to-slate-900 border border-slate-800 p-5 sm:p-6 flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-center gap-4">
        <img src="{html.escape(logo_url)}" alt="{html.escape(team_name)} logosu" class="w-16 h-16 object-contain rounded-2xl bg-slate-950 p-2 border border-slate-800" />
        <div>
          <div class="flex flex-wrap items-center gap-2">
            <span class="text-[11px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">{html.escape(top_badge)}</span>
            <span class="text-xs text-slate-300 font-medium">{html.escape(lig_summary)}</span>
          </div>
          <h1 class="text-2xl sm:text-3xl font-extrabold text-white mt-1.5">{html.escape(team_name)} İstatistikleri, Puan ve Form Durumu</h1>
          <p class="text-xs sm:text-sm text-slate-300 mt-1">Güncel kulvar istatistikleri, iç saha/deplasman kırılımı ve maç metrikleri tek ekranda.</p>
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <a href="/takimlar.html" class="px-3.5 py-2 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 font-bold border border-emerald-500/40 transition">Tüm Takımlar</a>
        <a href="/ligler.html" class="px-3.5 py-2 rounded-xl bg-slate-900/90 hover:bg-slate-800 text-slate-200 font-bold border border-slate-700/80 transition">Tüm Ligler</a>
      </div>
    </div>

    <p class="text-xs sm:text-sm text-slate-300 leading-relaxed">
      Bu sayfa <strong>{html.escape(team_name)}</strong> takımının güncel sezon ve kulvar istatistiklerini; iç saha ve deplasman kırılımlarını,
      maç başı atılan/yenilen gol ortalamalarını, xG/xGA verilerini, korner ve kart ortalamalarını ile 2.5 üst, KG var ve İY 0.5 üst istatistiklerini bir arada sunar.
      {f'Son veri güncellemesi: <span class="text-slate-200 font-semibold">{html.escape(formatted_dt)}</span>.' if formatted_dt else ''}
    </p>

    <div class="space-y-4">
      <h2 class="text-lg sm:text-xl font-extrabold text-white">Kulvar İstatistikleri, Puan ve Form Durumu</h2>
      <div class="space-y-6">
        {cards_html}
      </div>
    </div>
  </main>

  <footer id="site-legal-footer" class="border-t border-slate-800/80 bg-[#080c1a]/90 mt-8">
    <div class="max-w-7xl mx-auto px-4 py-5 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-400">
      <div class="text-center sm:text-left">
        <span>(c) 2026 Futbol Analiz AI</span>
        <span class="hidden md:inline text-slate-600 mx-1.5">|</span>
        <span class="block md:inline text-[11px] text-slate-500">Yalnızca istatistiksel bilgilendirme amaçlıdır, bahis hizmeti sunulmaz.</span>
      </div>
      <nav aria-label="Yasal Sayfalar" class="flex flex-wrap items-center justify-center gap-x-2.5 gap-y-1.5 font-medium">
        <a href="/gizlilik-kvkk.html" class="hover:text-emerald-300 transition">Gizlilik & KVKK</a>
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

def main() -> None:
    raw = json.loads(STATS_FILE.read_text(encoding="utf-8"))
    meta = raw.get("meta", {}) if isinstance(raw, dict) else {}
    records = raw.get("takimlar", []) if isinstance(raw, dict) else raw
    updated_at = str(meta.get("guncelleme") or meta.get("updated_at") or meta.get("tarih") or "").strip()

    super_lig_rows = [
        r for r in records
        if isinstance(r, dict)
        and str(r.get("ulke") or "").strip().lower() in ("turkiye", "türkiye")
        and "super" in slugify_tr(str(r.get("lig") or ""))
    ]

    grouped: dict[str, list[dict]] = {}
    for r in super_lig_rows:
        slug = slugify_tr(str(r.get("takim") or ""))
        if slug:
            grouped.setdefault(slug, []).append(r)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    generated = []
    for slug in sorted(grouped.keys()):
        rows = grouped[slug]
        raw_name = str(rows[0].get("takim") or slug).strip()
        display_name = DISPLAY_NAMES_TR.get(slug, raw_name)
        html_out = build_team_page(display_name, slug, rows, updated_at)
        target = OUT_DIR / f"{slug}.html"
        target.write_text(html_out, encoding="utf-8")
        generated.append(slug)

    print(f"Uretilen Super Lig takim sayfasi sayisi: {len(generated)}")
    print(", ".join(generated))

if __name__ == "__main__":
    main()
