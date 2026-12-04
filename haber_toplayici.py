import json
import re
import html
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

MAX_AGE_SECONDS = 7 * 24 * 3600  # En fazla 7 gunluk haberleri al

RSS_SOURCES = [
    {"name": "Anadolu Ajansı Spor", "url": "https://www.aa.com.tr/tr/rss/default?cat=spor", "default_cat": None},
    {"name": "Fotomaç Şampiyonlar Ligi", "url": "https://www.fotomac.com.tr/rss/sampiyonlarligi.xml", "default_cat": "avrupa"},
    {"name": "Fotomaç Avrupa Ligi", "url": "https://www.fotomac.com.tr/rss/avrupaligi.xml", "default_cat": "avrupa"},
    {"name": "Fotomaç İngiltere", "url": "https://www.fotomac.com.tr/rss/ingiltere.xml", "default_cat": "avrupa"},
    {"name": "Fotomaç İspanya", "url": "https://www.fotomac.com.tr/rss/ispanya.xml", "default_cat": "avrupa"},
    {"name": "Fotomaç İtalya", "url": "https://www.fotomac.com.tr/rss/italya.xml", "default_cat": "avrupa"},
    {"name": "Fotomaç Basketbol", "url": "https://www.fotomac.com.tr/rss/basketbol.xml", "default_cat": "basketbol"},
    {"name": "Sabah Spor", "url": "https://www.sabah.com.tr/rss/spor.xml", "default_cat": None},
    {"name": "Fotomaç", "url": "https://www.fotomac.com.tr/rss/son24saat.xml", "default_cat": None},
]

FALLBACK_IMAGES = {
    "superlig": [
        "https://images.unsplash.com/photo-1574629810360-7efbbe195018?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1508098682722-e99c43a406b2?auto=format&fit=crop&w=800&q=80"
    ],
    "kadro": [
        "https://images.unsplash.com/photo-1518604666860-9ed391f76460?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1522778119026-d647f0596c20?auto=format&fit=crop&w=800&q=80"
    ],
    "avrupa": [
        "https://images.unsplash.com/photo-1522778526097-ce0a22ceb253?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1431324155629-1a6deb1dec8d?auto=format&fit=crop&w=800&q=80"
    ],
    "transfer": [
        "https://images.unsplash.com/photo-1579952363873-27f3bade9f55?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1560272564-c83b66b1ad12?auto=format&fit=crop&w=800&q=80"
    ],
    "basketbol": [
        "https://images.unsplash.com/photo-1546519638-68e109498ffc?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1519861531473-9200262188bf?auto=format&fit=crop&w=800&q=80"
    ],
    "diger": [
        "https://images.unsplash.com/photo-1568605117036-5fe5e7bab0b7?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1612872087720-bb876e2e67d1?auto=format&fit=crop&w=800&q=80"
    ]
}

BASKETBOL_KEYWORDS = [
    "euroleague", "basketbol", "nba", "anadolu efes", "fenerbahçe beko", "beşiktaş fuzul",
    "karşıyaka basketbol", "galatasaray basketbol", "türk telekom", "bahçeşehir kolej",
    "eurocup", "fiba", "potada", "pota", "üçlük", "ribaund", "alperen şengün", "cedi osman",
    "furkan korkmaz", "ergin ataman", "sarunas jasikevicius", "obradovic"
]

DIGER_SPOR_KEYWORDS = [
    "voleybol", "sultanlar ligi", "efeler ligi", "filenin sultanları", "filenin efeleri",
    "vakıfbank", "eczacıbaşı", "tenis", "formula 1", "formula e", "f1", "ayhancan güven",
    "otomobil spor", "motor spor", "motorspor", "ralli", "rally", "motogp", "olimpiyat",
    "güreş", "boks", "atletizm", "yüzme", "bisiklet", "halter", "tekvando", "jimnastik"
]

TURKISH_DOMESTIC_KEYWORDS = [
    "süper lig", "1. lig", "2. lig", "3. lig", "tff", "galatasaray", "fenerbahçe",
    "beşiktaş", "trabzonspor", "başakşehir", "samsunspor", "göztepe", "adana demirspor",
    "konyaspor", "antalyaspor", "alanyaspor", "kasımpaşa", "sivasspor", "kayserispor",
    "eyüpspor", "bodrum fk", "hatayspor", "rizespor", "gaziantep fk", "a milli", "milli takım"
]

AVRUPA_KEYWORDS = [
    "şampiyonlar ligi", "avrupa ligi", "konferans ligi", "uefa", "fifa", "dünya kupası",
    "premier lig", "premier league", "laliga", "la liga", "serie a", "bundesliga", "ligue 1",
    "eredivisie", "liga portugal", "suudi pro lig", "mls",
    "real madrid", "barcelona", "atletico madrid", "manchester city", "manchester united",
    "liverpool", "arsenal", "chelsea", "tottenham", "aston villa", "newcastle",
    "bayern", "dortmund", "leverkusen", "leipzig", "juventus", "inter", "milan", "napoli", "roma",
    "psg", "paris saint-germain", "monaco", "marsilya", "benfica", "porto", "sporting", "ajax",
    "arda güler", "kenan yıldız", "hakan çalhanoğlu", "orkun kökçü", "ferdi kadıoğlu",
    "kerem aktürkoğlu", "merih demiral", "çağlar söyüncü", "zeki çelik", "altay bayındır",
    "guardiola", "ancelotti", "klopp", "slot", "arteta", "mourinho", "flick", "xabi alonso",
    "mbappe", "mbappé", "haaland", "bellingham", "vinicius", "yamal", "salah", "ronaldo", "messi"
]

TEAM_TAGS = [
    ("Galatasaray", ["galatasaray"]),
    ("Fenerbahçe", ["fenerbahce", "fenerbahçe"]),
    ("Beşiktaş", ["besiktas", "beşiktaş"]),
    ("Trabzonspor", ["trabzonspor"]),
    ("Başakşehir", ["basaksehir", "başakşehir"]),
    ("Samsunspor", ["samsunspor"]),
    ("Göztepe", ["goztepe", "göztepe"]),
    ("A Milli Takım", ["milli takim", "milli takım", "montella", "ay-yıldız"]),
    ("Real Madrid", ["real madrid", "arda güler"]),
    ("Barcelona", ["barcelona"]),
    ("Manchester City", ["manchester city"]),
    ("Manchester United", ["manchester united"]),
    ("Liverpool", ["liverpool"]),
    ("Arsenal", ["arsenal"]),
    ("Chelsea", ["chelsea"]),
    ("Bayern Münih", ["bayern"]),
    ("Juventus", ["juventus", "kenan yıldız"]),
    ("Inter", ["inter", "hakan çalhanoğlu"]),
    ("PSG", ["paris saint-germain", "psg"]),
    ("Benfica", ["benfica", "kerem aktürkoğlu", "orkun kökçü"]),
]

STOPWORDS = {"ve", "ile", "bir", "bu", "da", "de", "için", "son", "ilk", "yeni", "maçı", "maçına", "karşı", "olan", "olacak"}

def clean_html(raw_text):
    if not raw_text:
        return ""
    text = html.unescape(str(raw_text))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text

def extract_image(item):
    enc = item.find("enclosure")
    if enc is not None and enc.attrib.get("url"):
        u = enc.attrib["url"].strip()
        if u.startswith("http"):
            return u
    for elem in item.iter():
        tag = elem.tag.lower()
        if tag.endswith("content") or tag.endswith("thumbnail"):
            u = elem.attrib.get("url", "").strip()
            if u.startswith("http") and any(ext in u.lower() for ext in [".jpg", ".jpeg", ".png", ".webp", "image", "img", "haber"]):
                return u
    full_xml_text = ET.tostring(item, encoding="unicode")
    m = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', html.unescape(full_xml_text), re.I)
    if m:
        return m.group(1).strip()
    return ""

def classify_news(title, summary, default_cat=None):
    blob = f"{title} {summary}".lower()
    if default_cat == "basketbol" or any(k in blob for k in BASKETBOL_KEYWORDS):
        return "basketbol", "Basketbol"
    if any(k in blob for k in DIGER_SPOR_KEYWORDS):
        return "diger", "Diğer Sporlar"
    if any(k in blob for k in ["sakat", "ameliyat", "kadro dışı", "cezalı", "sarı kart", "kırmızı kart", "mr çekildi", "tedavi", "eksik"]):
        return "kadro", "Kadro Bilgileri"
    if any(k in blob for k in ["transfer", "bonservis", "sözleşme", "imza", "kiralık", "teknik direktör", "istifa", "görevden", "teklif"]):
        return "transfer", "Transfer & Teknik Direktör"
    if default_cat == "avrupa":
        return "avrupa", "Avrupa & Dünya Futbolu"
    if any(k in blob for k in TURKISH_DOMESTIC_KEYWORDS):
        return "superlig", "Süper Lig & Milli Takım"
    if any(k in blob for k in AVRUPA_KEYWORDS):
        return "avrupa", "Avrupa & Dünya Futbolu"
    return "superlig", "Süper Lig & Milli Takım"

def detect_teams(title, summary, cat_key):
    if cat_key in ("basketbol", "diger"):
        return []
    blob = f"{title} {summary}".lower()
    found = []
    for label, keys in TEAM_TAGS:
        if any(k in blob for k in keys):
            found.append(label)
    return found[:3]

def title_tokens(title):
    words = re.findall(r"[a-zçğıöşü0-9]+", title.lower())
    return {w[:6] for w in words if len(w) >= 3 and w not in STOPWORDS}

def is_duplicate(tokens, seen_token_sets):
    if not tokens:
        return False
    for prev in seen_token_sets:
        inter = len(tokens & prev)
        union = len(tokens | prev)
        if union > 0 and (inter / union) >= 0.50:
            return True
    return False

def parse_pub_date(date_str):
    if not date_str:
        return None
    try:
        dt = parsedate_to_datetime(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None

def fetch_feed(src, now_ts):
    items = []
    skipped_old = 0
    req = urllib.request.Request(
        src["url"],
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FutbolAnalizAI/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        for idx, item in enumerate(root.findall(".//item")[:25]):
            title = clean_html(item.findtext("title"))
            link = clean_html(item.findtext("link"))
            desc = clean_html(item.findtext("description"))
            pub_raw = clean_html(item.findtext("pubDate"))
            if not title or len(title) < 12:
                continue
            dt = parse_pub_date(pub_raw)
            if dt is None:
                continue
            age_sec = now_ts - int(dt.timestamp())
            if age_sec > MAX_AGE_SECONDS or age_sec < -3600:
                skipped_old += 1
                continue
            if len(desc) > 200:
                desc = desc[:197].rsplit(" ", 1)[0] + "..."
            cat_key, cat_label = classify_news(title, desc, src.get("default_cat"))
            img_url = extract_image(item)
            if not img_url:
                pool = FALLBACK_IMAGES.get(cat_key, FALLBACK_IMAGES["superlig"])
                img_url = pool[idx % len(pool)]
            teams = detect_teams(title, desc, cat_key)
            items.append({
                "id": abs(hash(title)) % 10**10,
                "title": title,
                "summary": desc or "Karşılaşma öncesi kadro durumu, istatistiksel yansımalar ve güncel spor gelişmeleri.",
                "category": cat_key,
                "category_label": cat_label,
                "image": img_url,
                "teams": teams,
                "source": src["name"],
                "url": link,
                "published_at": dt.isoformat(),
                "timestamp": int(dt.timestamp())
            })
    except Exception as e:
        print(f"[UYARI] {src['name']} okunamadi: {e}")
    return items, skipped_old

def main():
    now_dt = datetime.now(timezone.utc)
    now_ts = int(now_dt.timestamp())
    raw_news = []
    for src in RSS_SOURCES:
        fetched, skipped_old = fetch_feed(src, now_ts)
        print(f"[OK] {src['name']}: {len(fetched)} guncel haber (7 gunden eski {skipped_old} elendi)")
        raw_news.extend(fetched)

    # Önce gerçek görseli olan ve en yeni haberleri öne al ki çift haberlerde fotoğraflı olan seçilsin
    raw_news.sort(key=lambda x: (0 if "images.unsplash.com" in x["image"] else 1, x["timestamp"]), reverse=True)

    deduped = []
    seen_token_sets = []
    for n in raw_news:
        toks = title_tokens(n["title"])
        if is_duplicate(toks, seen_token_sets):
            continue
        seen_token_sets.append(toks)
        deduped.append(n)

    deduped.sort(key=lambda x: x["timestamp"], reverse=True)

    cat_counts = {}
    balanced = []
    for item in deduped:
        c = item["category"]
        if cat_counts.get(c, 0) >= 22:
            continue
        cat_counts[c] = cat_counts.get(c, 0) + 1
        balanced.append(item)
        if len(balanced) >= 60:
            break

    payload = {
        "updated_at": now_dt.isoformat(),
        "total": len(balanced),
        "articles": balanced
    }
    with open("haberler.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print("\nKategori dagilimi:", cat_counts)
    print(f"Toplam {len(balanced)} benzersiz ve guncel spor haberi kaydedildi.")

if __name__ == "__main__":
    main()