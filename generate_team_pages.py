import json
import re
from pathlib import Path

from generate_static_pages import BASE_URL, build_team_html, format_dt, slugify_tr, update_sitemap

ROOT = Path(".")
STATS_FILE = ROOT / "takim_istatistikleri.json"
OUT_DIR = ROOT / "takimlar"
SITEMAP_FILE = ROOT / "sitemap.xml"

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


def main() -> None:
    raw = json.loads(STATS_FILE.read_text(encoding="utf-8"))
    meta = raw.get("meta", {}) if isinstance(raw, dict) else {}
    records = raw.get("takimlar", []) if isinstance(raw, dict) else raw
    raw_updated = str(meta.get("guncelleme") or meta.get("updated_at") or meta.get("tarih") or "").strip()
    updated_str = format_dt(raw_updated)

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
    changed_locs = set()
    for slug in sorted(grouped.keys()):
        rows = grouped[slug]
        raw_name = str(rows[0].get("takim") or slug).strip()
        display_name = DISPLAY_NAMES_TR.get(slug, raw_name)
        html_out = build_team_html(display_name, slug, rows, updated_str)
        target = OUT_DIR / f"{slug}.html"
        prev = target.read_text(encoding="utf-8") if target.exists() else None
        if prev != html_out:
            target.write_text(html_out, encoding="utf-8")
            changed_locs.add(f"{BASE_URL}/takimlar/{slug}")
        generated.append(slug)

    existing_dynamic = set()
    if SITEMAP_FILE.exists():
        sm_txt = SITEMAP_FILE.read_text(encoding="utf-8", errors="replace")
        for u in re.findall(r"<loc>(.*?)</loc>", sm_txt):
            if "/takimlar/" in u or "/ligler/" in u:
                existing_dynamic.add(u.strip())

    super_lig_locs = {f"{BASE_URL}/takimlar/{slug}" for slug in generated}
    merged_locs = sorted(existing_dynamic | super_lig_locs)
    added = update_sitemap(merged_locs, changed_locs=changed_locs)

    print(f"Uretilen Super Lig takim sayfasi sayisi: {len(generated)} | Sitemap yeni: {added}")
    print(", ".join(generated))


if __name__ == "__main__":
    main()
