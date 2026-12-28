import pathlib

_TEAM_ABBR_RULES = [
    (r"\bf\.?\s*bah[cç]e\b", "Fenerbahçe"),
    (r"\bsar[ıi][-\s]?lacivert\w*\b", "Fenerbahçe"),
    (r"\bg\.?\s*saray\b", "Galatasaray"),
    (r"\bsar[ıi][-\s]?k[ıi]rm[ıi]z[ıi]\w*\b", "Galatasaray"),
    (r"\bcimbom\b", "Galatasaray"),
    (r"\bkara\s+kartal\b", "Beşiktaş"),
    (r"\bbordo[-\s]?mavi\w*\b", "Trabzonspor"),
    (r"\bb\.?\s*[sş]ehir\b", "Başakşehir"),
    (r"\bk\.?\s*pa[sş]a\b", "Kasımpaşa"),
    (r"\bg\.?\s*birli[gğ]i\b", "Gençlerbirliği"),
    (r"\b[cç]\.?\s*rizespor\b", "Çaykur Rizespor"),
    (r"\ba\.?\s*demirspor\b", "Adana Demirspor"),
]

def _expand_team_abbrs(text):
    out = str(text or "")
    for pat, full_name in _TEAM_ABBR_RULES:
        if re.search(pat, out, flags=re.IGNORECASE):
            out += " " + full_name
    return out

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
    {"name": "Fotomaç Son 24 Saat", "url": "https://www.fotomac.com.tr/rss/son24saat.xml", "default_cat": None},
    {"name": "Fotomaç Süper Lig", "url": "https://www.fotomac.com.tr/rss/superlig.xml", "default_cat": "superlig"},
    {"name": "Hürriyet Spor Arena", "url": "https://www.hurriyet.com.tr/rss/spor", "default_cat": None},
    {"name": "Habertürk Spor", "url": "https://www.haberturk.com/rss/spor.xml", "default_cat": None},
    {"name": "Sabah Spor", "url": "https://www.sabah.com.tr/rss/spor.xml", "default_cat": None},
    {"name": "Fotomaç Şampiyonlar Ligi", "url": "https://www.fotomac.com.tr/rss/sampiyonlarligi.xml", "default_cat": "avrupa"},
    {"name": "Fotomaç Avrupa Ligi", "url": "https://www.fotomac.com.tr/rss/avrupaligi.xml", "default_cat": "avrupa"},
    {"name": "Fotomaç Basketbol", "url": "https://www.fotomac.com.tr/rss/basketbol.xml", "default_cat": "basketbol"},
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

def _is_radar_match_expired(tarih_saat_str: str) -> bool:
    s = str(tarih_saat_str or "").strip()
    if not s:
        return False
    try:
        from datetime import datetime, timezone, timedelta
        tr_tz = timezone(timedelta(hours=3))
        now_tr = datetime.now(tr_tz)
        clean = s.replace("T", " ").replace("Z", "+00:00")
        if "+" in clean[10:] or "-" in clean[10:]:
            dt = datetime.fromisoformat(clean).astimezone(tr_tz)
        else:
            dt = datetime.strptime(clean[:16], "%Y-%m-%d %H:%M").replace(tzinfo=tr_tz)
        return dt <= now_tr
    except Exception:
        return False


SPAM_AD_KEYWORDS = (
    "misli", "nesine", "bilyoner", "tuttur", "iddaa", "olaybet", "bets10", "mobilbahis",
    "g?n?n t?yolar?", "gunun tuyolari", "bahis keyfi", "banko kupon", "canl? bahis",
    "canli bahis", "canl? yay?n ile misli", "canl? sohbet ile misli",
    "deneme bonusu", "yat?r?m bonusu", "yatirim bonusu", "sponsorlu",
    "advertorial", "ilan i?erik", "ilan icerik"
)

def is_spam_or_ad(title="", summary="", url="", image=""):
    blob = f"{title} {summary} {url} {image}".lower()
    return any(k in blob for k in SPAM_AD_KEYWORDS)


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

from urllib.parse import parse_qs, unquote, urlparse

BAD_IMAGE_TOKENS = (
    "1x1", "pixel", "sprite", "logo", "avatar", "placeholder",
    "default", "blank", "spacer", "icon", "banner_ad", "doubleclick",
)
FALLBACK_IMAGE_COUNT = 0

def unwrap_proxy_image_url(url: str) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        q = parse_qs(parsed.query)
        for key in ("u", "url", "src", "img"):
            if key in q and q[key]:
                candidate = unquote(q[key][0]).strip()
                if candidate.startswith(("http://", "https://")):
                    return candidate
    except Exception:
        pass
    return url.strip()

def is_valid_news_image(url: str, title: str = "", cat_key: str = "") -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    low = url.lower()
    if low.startswith("data:") or low.endswith(".svg"):
        return False
    if any(tok in low for tok in BAD_IMAGE_TOKENS):
        return False
    if cat_key in ("diger", "basketbol") and any(
        club in low for club in ("galatasaray", "fenerbahce", "besiktas", "trabzonspor")
    ):
        return False
    return True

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
            if is_spam_or_ad(title, desc, link):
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
            img_url = unwrap_proxy_image_url(extract_image(item))
            if not is_valid_news_image(img_url, title, cat_key):
                global FALLBACK_IMAGE_COUNT
                FALLBACK_IMAGE_COUNT += 1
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



def _norm_team_key(name):
    s = str(name or "").lower().strip()
    s = re.sub(r"\b(fc|cf|afc|sc|ac|as|fk|sk|sv|tsv|vfb|vfl|1\.|1846|1899|1904|1907|1905|1903|women|kad\u0131n)\b", " ", s)
    s = re.sub(r"[^a-z0-9\u00c0-\u017f]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def build_team_logo_map(base_dir):
    exact_map = {}
    norm_map = {}

    def put(name, url):
        raw = str(name or "").strip().lower()
        u = str(url or "").strip()
        if not raw or not u or not u.startswith("http"):
            return
        if raw not in exact_map:
            exact_map[raw] = u
        nk = _norm_team_key(raw)
        if nk and len(nk) >= 3 and nk not in norm_map:
            norm_map[nk] = u

    sources = (
        "canli_veri.json",
        "lig_fiksturleri.json",
        "lig_istatistikleri.json",
        "lig_puan_durumlari.json",
        "takim_istatistikleri.json",
        "takim_kadrolari.json",
        "gunluk_bulten.json",
    )
    for fn in sources:
        fp = base_dir / fn
        if not fp.exists():
            continue
        try:
            obj = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        stack = [obj]
        while stack:
            cur = stack.pop()
            if isinstance(cur, dict):
                ev_n = cur.get("ev_sahibi") or cur.get("home")
                dep_n = cur.get("deplasman") or cur.get("away")
                ev_id = str(cur.get("ev_id") or "").strip()
                dep_id = str(cur.get("dep_id") or "").strip()
                ev_l = cur.get("ev_logo") or cur.get("home_logo") or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{ev_id}.png" if ev_id.isdigit() else "")
                dep_l = cur.get("dep_logo") or cur.get("away_logo") or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{dep_id}.png" if dep_id.isdigit() else "")
                if ev_n and ev_l:
                    put(ev_n, ev_l)
                if dep_n and dep_l:
                    put(dep_n, dep_l)
                t_n = cur.get("takim") or cur.get("takim_adi") or cur.get("name") or cur.get("team_name")
                t_id = str(cur.get("id") or cur.get("team_id") or cur.get("espn_id") or "").strip()
                t_l = cur.get("takim_logo") or cur.get("logo") or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{t_id}.png" if t_id.isdigit() else "")
                if t_n and t_l:
                    put(t_n, t_l)
                for v in cur.values():
                    if isinstance(v, (dict, list)):
                        stack.append(v)
            elif isinstance(cur, list):
                stack.extend(cur)
    return exact_map, norm_map


def lookup_team_logo(name, exact_map, norm_map):
    raw = str(name or "").strip().lower()
    if not raw:
        return ""
    if raw in exact_map:
        return exact_map[raw]
    nk = _norm_team_key(raw)
    return norm_map.get(nk, "")


def build_model_radar_articles(now_dt, now_ts):
    bulten_path = pathlib.Path(__file__).resolve().parent / "gunluk_bulten.json"
    if not bulten_path.exists():
        return []
    try:
        raw = json.loads(bulten_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    maclar = raw.get("maclar") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    if not isinstance(maclar, list):
        return []

    exact_logo_map, norm_logo_map = build_team_logo_map(bulten_path.parent)
    radar = []
    for idx, m in enumerate(maclar):
        if not isinstance(m, dict):
            continue
        ev = str(m.get("ev_sahibi") or "").strip()
        dep = str(m.get("deplasman") or "").strip()
        if not ev or not dep:
            continue
        if _is_radar_match_expired(m.get("tarih_saat") or ""):
            continue
        analiz = m.get("analiz") if isinstance(m.get("analiz"), dict) else {}
        probs = analiz.get("probabilities") if isinstance(analiz.get("probabilities"), dict) else {}
        odds = analiz.get("odds") if isinstance(analiz.get("odds"), dict) else {}
        h_xg = analiz.get("home_xg")
        a_xg = analiz.get("away_xg")
        tot_xg = analiz.get("toplam_xg")
        if tot_xg is None and isinstance(h_xg, (int, float)) and isinstance(a_xg, (int, float)) and (h_xg > 0 or a_xg > 0):
            tot_xg = round(float(h_xg) + float(a_xg), 2)

        ms1 = probs.get("MS1") if probs.get("MS1") is not None else analiz.get("ms1_olasilik")
        msx = probs.get("MSX") if probs.get("MSX") is not None else analiz.get("msx_olasilik")
        ms2 = probs.get("MS2") if probs.get("MS2") is not None else analiz.get("ms2_olasilik")
        o15 = probs.get("Over_1_5")
        o25 = probs.get("Over_2_5") if probs.get("Over_2_5") is not None else analiz.get("ust_25_olasilik")
        o35 = probs.get("Over_3_5")
        kg = probs.get("KG_Var") if probs.get("KG_Var") is not None else analiz.get("kg_var_olasilik")
        iy05 = probs.get("IY_0_5_Ust")
        iy15 = probs.get("IY_1_5_Ust")
        iy_kg = probs.get("IY_KG_Var")

        celiski = str(analiz.get("celiski_durumu") or analiz.get("celiski") or "").strip()
        has_celiski = bool(celiski and celiski.lower() not in ("yok", "none", "null", "false"))

        score = 0
        parts = []
        if has_celiski:
            score += 3
            parts.append(f"Oran-model ayr\u0131\u015fmas\u0131: {celiski}")
        if isinstance(tot_xg, (int, float)) and tot_xg >= 3.1:
            score += 2
            parts.append(f"Toplam xG {float(tot_xg):.2f}")
        if isinstance(ms1, (int, float)) and ms1 >= 62:
            score += 1
            parts.append(f"MS1 olas\u0131l\u0131\u011f\u0131 %{float(ms1):.1f}")
        elif isinstance(ms2, (int, float)) and ms2 >= 62:
            score += 1
            parts.append(f"MS2 olas\u0131l\u0131\u011f\u0131 %{float(ms2):.1f}")
        if isinstance(o25, (int, float)) and o25 >= 65:
            score += 1
            parts.append(f"2.5 \u00dcst olas\u0131l\u0131\u011f\u0131 %{float(o25):.1f}")
        if isinstance(kg, (int, float)) and kg >= 65:
            score += 1
            parts.append(f"KG Var olas\u0131l\u0131\u011f\u0131 %{float(kg):.1f}")

        if score < 2 or not parts:
            continue

        lig = str(m.get("lig") or "Futbol").strip()
        cat_key, cat_label = classify_news(f"{lig} {ev} {dep}", " ".join(parts), "avrupa")
        pool = FALLBACK_IMAGES.get(cat_key, FALLBACK_IMAGES["superlig"])
        img_url = pool[idx % len(pool)]
        title = f"Analiz Radar\u0131: {ev} - {dep} ({lig})"
        summary = f"Do\u011frulanm\u0131\u015f model verileri: {', '.join(parts)}."
        ts = now_ts - idx
        ai_not = str(m.get("ai_yorum") or analiz.get("ai_yorum") or "").strip()
        sys_pick = analiz.get("system_pick") if isinstance(analiz.get("system_pick"), dict) else {}
        alt_pick = analiz.get("alt_pick") if isinstance(analiz.get("alt_pick"), dict) else {}

        radar.append((score, {
            "id": abs(hash(f"radar_{ev}_{dep}_{m.get('tarih_saat', '')}")) % 10**10,
            "title": title,
            "summary": summary,
            "category": cat_key,
            "category_label": cat_label,
            "image": img_url,
            "teams": [t for t in (ev, dep) if t],
            "source": "Model Analiz Radar\u0131",
            "url": "#mac-analiz",
            "is_radar": True,
            "match_analysis": {
                "ev": ev,
                "dep": dep,
                "ev_logo": str(m.get("ev_logo") or m.get("home_logo") or lookup_team_logo(ev, exact_logo_map, norm_logo_map) or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{m.get('ev_id')}.png" if m.get("ev_id") else "")).strip(),
                "dep_logo": str(m.get("dep_logo") or m.get("away_logo") or lookup_team_logo(dep, exact_logo_map, norm_logo_map) or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{m.get('dep_id')}.png" if m.get("dep_id") else "")).strip(),
                "lig": lig,
                "tarih_saat": str(m.get("tarih_saat") or "").strip(),
                "ev_form": str(m.get("ev_form") or "").strip(),
                "dep_form": str(m.get("dep_form") or "").strip(),
                "home_xg": h_xg,
                "away_xg": a_xg,
                "toplam_xg": tot_xg,
                "ht_home_xg": analiz.get("ht_home_xg"),
                "ht_away_xg": analiz.get("ht_away_xg"),
                "ms1": ms1,
                "msx": msx,
                "ms2": ms2,
                "ust_15": o15,
                "ust_25": o25,
                "ust_35": o35,
                "kg_var": kg,
                "iy_1": probs.get("IY_1"),
                "iy_x": probs.get("IY_X"),
                "iy_2": probs.get("IY_2"),
                "iy_05_ust": iy05,
                "iy_15_ust": iy15,
                "iy_kg_var": iy_kg,
                "korner": analiz.get("expected_corners"),
                "ev_korner": analiz.get("home_expected_corners"),
                "dep_korner": analiz.get("away_expected_corners"),
                "iy_korner": analiz.get("iy_expected_corners"),
                "kart": analiz.get("expected_cards"),
                "ev_kart": analiz.get("home_expected_cards"),
                "dep_kart": analiz.get("away_expected_cards"),
                "oran_1": odds.get("MS1"),
                "oran_x": odds.get("MSX"),
                "oran_2": odds.get("MS2"),
                "oran_o25": odds.get("Over_2_5"),
                "oran_u25": odds.get("Under_2_5"),
                "system_pick": f"{sys_pick.get('label')} (%{sys_pick.get('prob')})" if sys_pick.get("label") else "",
                "alt_pick": f"{alt_pick.get('label')} (%{alt_pick.get('prob')})" if alt_pick.get("label") else "",
                "sinyaller": parts,
                "ai_yorum": ai_not,
            },
            "published_at": now_dt.isoformat(),
            "timestamp": ts,
        }))

    radar.sort(key=lambda x: (-x[0], x[1]["title"]))
    return [item for _, item in radar[:6]]


SITEMAP_SOURCES = [
    {"name": "TRT Spor", "url": "https://www.trtspor.com.tr/sitemap_haber.xml", "default_cat": None},
]

def fetch_sitemap_news(src, now_ts):
    items = []
    skipped_old = 0
    ns = {
        "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
        "news": "http://www.google.com/schemas/sitemap-news/0.9",
        "image": "http://www.google.com/schemas/sitemap-image/1.1",
    }
    req = urllib.request.Request(
        src["url"],
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FutbolAnalizAI/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        for idx, url_el in enumerate(root.findall(".//sm:url", ns)[:25]):
            link = clean_html(url_el.findtext("sm:loc", namespaces=ns))
            title = clean_html(url_el.findtext("news:news/news:title", namespaces=ns))
            pub_raw = clean_html(url_el.findtext("news:news/news:publication_date", namespaces=ns))
            img_url = clean_html(url_el.findtext("image:image/image:loc", namespaces=ns))
            if not title or len(title) < 12 or not link:
                continue
            if is_spam_or_ad(title, "", link, img_url):
                continue
            dt = None
            if pub_raw:
                try:
                    clean_dt = pub_raw.replace("Z", "+00:00")
                    dt = datetime.fromisoformat(clean_dt).astimezone(timezone.utc)
                except Exception:
                    dt = parse_pub_date(pub_raw)
            if dt is None:
                continue
            age_sec = now_ts - int(dt.timestamp())
            if age_sec > MAX_AGE_SECONDS or age_sec < -3600:
                skipped_old += 1
                continue
            cat_key, cat_label = classify_news(title, link, src.get("default_cat"))
            img_url = unwrap_proxy_image_url(img_url)
            if not is_valid_news_image(img_url, title, cat_key):
                global FALLBACK_IMAGE_COUNT
                FALLBACK_IMAGE_COUNT += 1
                pool = FALLBACK_IMAGES.get(cat_key, FALLBACK_IMAGES["superlig"])
                img_url = pool[idx % len(pool)]
            teams = detect_teams(title, link, cat_key)
            items.append({
                "id": abs(hash(title)) % 10**10,
                "title": title,
                "summary": "Karsilasma oncesi kadro durumu, istatistiksel yansimalar ve guncel spor gelismeleri.",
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
        print(f"[UYARI] {src['name']} sitemap okunamadi: {e}")
    return items, skipped_old

def main():
    now_dt = datetime.now(timezone.utc)
    now_ts = int(now_dt.timestamp())
    raw_news = []
    for src in RSS_SOURCES:
        fetched, skipped_old = fetch_feed(src, now_ts)
        print(f"[OK] {src['name']}: {len(fetched)} guncel haber (7 gunden eski {skipped_old} elendi)")
        raw_news.extend(fetched)
    for src_sm in SITEMAP_SOURCES:
        fetched_sm, skipped_sm = fetch_sitemap_news(src_sm, now_ts)
        print(f"[OK] {src_sm['name']}: {len(fetched_sm)} guncel haber (7 gunden eski {skipped_sm} elendi)")
        raw_news.extend(fetched_sm)

    # Önce gerçek görseli olan ve en yeni haberleri öne al ki çift haberlerde fotoğraflı olan seçilsin
    raw_news.sort(key=lambda x: x["timestamp"], reverse=True)

    for _it in raw_news:
        _expanded = _expand_team_abbrs((_it.get("title") or "") + " " + (_it.get("summary") or ""))
        _tlist = list(_it.get("teams") or [])
        for _, _fn in _TEAM_ABBR_RULES:
            if _fn in _expanded and _fn not in _tlist:
                _tlist.append(_fn)
        _it["teams"] = _tlist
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
        if cat_counts.get(c, 0) >= (12 if c == 'basketbol' else 45):
            continue
        cat_counts[c] = cat_counts.get(c, 0) + 1
        balanced.append(item)
        if len(balanced) >= 120:
            break

    radar_articles = build_model_radar_articles(now_dt, now_ts)
    if radar_articles:
        balanced = radar_articles[:12] + balanced[:88]
        cat_counts = {}
        for item in balanced:
            c = item["category"]
            cat_counts[c] = cat_counts.get(c, 0) + 1

    payload = {
        "updated_at": now_dt.isoformat(),
        "total": len(balanced),
        "articles": balanced
    }
    with open("haberler.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"\nKategori dagilimi: {cat_counts} | fallback_images: {FALLBACK_IMAGE_COUNT}")
    print(f"Toplam {len(balanced)} benzersiz ve guncel spor haberi kaydedildi.")

if __name__ == "__main__":
    main()