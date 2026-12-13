import html
import json
import re
from pathlib import Path

ROOT = Path(".")
STATS_FILE = ROOT / "takim_istatistikleri.json"
OUT_DIR = ROOT / "takimlar"
BASE_URL = "https://futbolanalizai.com"

def slugify_tr(text: str) -> str:
    s = str(text or "").strip().lower().replace("\u0307", "")
    tr_map = str.maketrans({"?": "c", "?": "g", "?": "i", "?": "o", "?": "s", "?": "u"})
    s = s.translate(tr_map)
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")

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

def build_fenerbahce_page(records: list[dict], updated_at: str) -> str:
    # Erkek ana kayıtları önceliklendir (Süper Lig + Şampiyonlar Ligi)
    fb_male = [
        r for r in records
        if "fenerbah" in slugify_tr(r.get("takim", "")) and r.get("kategori") != "Kadınlar"
    ]
    if not fb_male:
        fb_male = [r for r in records if "fenerbah" in slugify_tr(r.get("takim", ""))]
    if not fb_male:
        raise RuntimeError("Fenerbahce kaydi bulunamadi")

    # Süper Lig başta olacak şekilde sırala
    fb_male.sort(key=lambda r: (0 if "super" in slugify_tr(r.get("lig", "")) else 1, str(r.get("lig", ""))))
    primary = fb_male[0]
    team_name = "Fenerbahçe"
    slug = "fenerbahce"
    canonical_url = f"{BASE_URL}/takimlar/{slug}"
    logo_url = str(primary.get("logo") or f"{BASE_URL}/assets/match-data-badge.png")

    lig_summary = ", ".join(f"{r.get('lig')} ({r.get('P')} puan, {r.get('O')} maç)" for r in fb_male)
    meta_desc = (
        f"Fenerbahçe istatistikleri, puan durumu, iç saha ve deplasman performansı, "
        f"maç başı gol, xG, korner, sarı kart ve 2.5 üst / KG var oranları: {lig_summary}."
    )
    title_text = "Fenerbahçe İstatistikleri, Puan Durumu ve Maç Verileri | Futbol Analiz AI"

    cards_html = "\n".join(render_competition_card(r) for r in fb_male)

    schema_obj = {
        "@context": "https://schema.org",
        "@type": "SportsTeam",
        "name": team_name,
        "sport": "Football",
        "url": canonical_url,
        "logo": logo_url,
        "memberOf": [
            {"@type": "SportsOrganization", "name": str(r.get("lig") or "")}
            for r in fb_male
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
  <header class="sticky top-0 z-30 border-b border-slate-800/80 bg-[#080c1a]/90 backdrop-blur">
    <div class="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
      <a href="/" class="flex items-center gap-2.5 font-extrabold text-sm sm:text-base tracking-tight text-white">
        <span class="w-2.5 h-2.5 rounded-full bg-emerald-400"></span>
        <span>Futbol Analiz AI</span>
      </a>
      <nav class="flex items-center gap-1 sm:gap-2 text-xs font-semibold text-slate-300">
        <a href="/" class="px-2.5 py-1.5 rounded-lg hover:bg-slate-800/80 hover:text-white">Ana Sayfa</a>
        <a href="/canli" class="px-2.5 py-1.5 rounded-lg hover:bg-slate-800/80 hover:text-white">Canlı</a>
        <a href="/ligler" class="px-2.5 py-1.5 rounded-lg hover:bg-slate-800/80 hover:text-white">Ligler</a>
        <a href="/takimlar" class="px-2.5 py-1.5 rounded-lg bg-sky-500/15 text-sky-300 border border-sky-500/30">Takımlar</a>
        <a href="/haberler" class="px-2.5 py-1.5 rounded-lg hover:bg-slate-800/80 hover:text-white">Haberler</a>
        <a href="/asistan" class="px-2.5 py-1.5 rounded-lg hover:bg-slate-800/80 hover:text-white">Asistan</a>
      </nav>
    </div>
  </header>

  <main class="max-w-6xl w-full mx-auto px-4 py-6 flex-1 space-y-6">
    <nav aria-label="Breadcrumb" class="text-xs text-slate-400 flex items-center gap-2">
      <a href="/" class="hover:text-sky-300">Ana Sayfa</a>
      <span>/</span>
      <a href="/takimlar" class="hover:text-sky-300">Takımlar</a>
      <span>/</span>
      <span class="text-slate-200 font-semibold">{team_name}</span>
    </nav>

    <div class="rounded-2xl bg-gradient-to-br from-slate-900 via-[#0d152b] to-slate-900 border border-slate-800 p-5 sm:p-6 flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-center gap-4">
        <img src="{html.escape(logo_url)}" alt="{team_name} logosu" class="w-16 h-16 object-contain rounded-2xl bg-slate-950 p-2 border border-slate-800" />
        <div>
          <span class="text-[11px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">Takım İstatistik Sayfası</span>
          <h1 class="text-2xl sm:text-3xl font-extrabold text-white mt-1.5">{team_name} İstatistikleri</h1>
          <p class="text-xs sm:text-sm text-slate-300 mt-1">{html.escape(lig_summary)}</p>
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <a href="/takimlar?takim=Fenerbahce" class="px-3.5 py-2 rounded-xl bg-sky-500/20 hover:bg-sky-500/30 text-sky-200 font-semibold border border-sky-400/40">İnteraktif Takım & Karşılaştırma</a>
        <a href="/ligler" class="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold border border-slate-700">Tüm Ligler</a>
      </div>
    </div>

    <p class="text-xs sm:text-sm text-slate-300 leading-relaxed">
      Bu sayfa <strong>{team_name}</strong> takımının güncel sezon ve kulvar istatistiklerini; iç saha ve deplasman kırılımlarını,
      maç başı atılan/yenilen gol ortalamalarını, xG/xGA verilerini, korner ve kart ortalamalarını ile 2.5 üst, KG var ve İY 0.5 üst istatistiklerini bir arada sunar.
      {f'Son veri güncellemesi: <span class="text-slate-200 font-semibold">{html.escape(updated_at)}</span>.' if updated_at else ''}
    </p>

    <div class="space-y-6">
      {cards_html}
    </div>
  </main>

  <footer id="site-legal-footer" class="border-t border-slate-800/80 bg-[#080c1a]/90 mt-10">
    <div class="max-w-7xl mx-auto px-4 py-5 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-400">
      <div class="text-center sm:text-left">
        <span>(c) 2026 Futbol Analiz AI</span>
        <span class="hidden md:inline text-slate-600 mx-1.5">|</span>
        <span class="block md:inline text-[11px] text-slate-500">İstatistiksel analiz ve bilgilendirme amaçlıdır.</span>
      </div>
      <div class="flex flex-wrap items-center justify-center gap-3 text-[11px]">
        <a href="/gizlilik-kvkk" class="hover:text-slate-200">Gizlilik & KVKK</a>
        <a href="/kullanim-kosullari" class="hover:text-slate-200">Kullanım Koşulları</a>
        <a href="/cerez-politikasi" class="hover:text-slate-200">Çerez Politikası</a>
        <a href="/yasal-uyari" class="hover:text-slate-200">Yasal Uyarı</a>
        <a href="/iletisim" class="hover:text-slate-200">İletişim</a>
      </div>
    </div>
  </footer>
</body>
</html>
"""

def main() -> None:
    raw = json.loads(STATS_FILE.read_text(encoding="utf-8"))
    meta = raw.get("meta", {}) if isinstance(raw, dict) else {}
    records = raw.get("takimlar", []) if isinstance(raw, dict) else raw
    updated_at = str(meta.get("guncelleme") or meta.get("updated_at") or meta.get("tarih") or "").strip()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    html_out = build_fenerbahce_page(records, updated_at)
    target = OUT_DIR / "fenerbahce.html"
    target.write_text(html_out, encoding="utf-8")
    print(f"Olusturuldu: {target} ({len(html_out)} bayt)")

if __name__ == "__main__":
    main()
