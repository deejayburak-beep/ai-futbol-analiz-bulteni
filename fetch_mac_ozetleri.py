import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
import yt_dlp

PLAYLISTS = {
    "ucl": {
        "name": "Şampiyonlar Ligi",
        "url": "https://www.youtube.com/playlist?list=PLQs_w-FaXbl0",
    },
    "uel": {
        "name": "Avrupa Ligi",
        "url": "https://www.youtube.com/playlist?list=PLOWxTUd8YsIs",
    },
    "uecl": {
        "name": "Konferans Ligi",
        "url": "https://www.youtube.com/playlist?list=PLFwIjFJS4so0",
    },
}

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}

def extract_playlist_id(url_or_id: str) -> str:
    m = re.search(r"[?&]list=([A-Za-z0-9_-]+)", url_or_id)
    return m.group(1) if m else url_or_id.strip()

def fetch_rss_dates(playlist_id: str) -> dict:
    rss_url = f"https://www.youtube.com/feeds/videos.xml?playlist_id={playlist_id}"
    req = urllib.request.Request(rss_url, headers={"User-Agent": "Mozilla/5.0"})
    dates = {}
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            root = ET.fromstring(resp.read())
        for entry in root.findall("atom:entry", NS):
            vid_el = entry.find("yt:videoId", NS)
            pub_el = entry.find("atom:published", NS)
            if vid_el is not None and pub_el is not None:
                dates[vid_el.text.strip()] = pub_el.text.strip()
    except Exception:
        pass
    return dates

def fetch_all_playlist_videos(playlist_id: str) -> list:
    rss_dates = fetch_rss_dates(playlist_id)
    playlist_url = f"https://www.youtube.com/playlist?list={playlist_id}"

    ydl_opts = {
        "extract_flat": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
    }

    videos = []
    seen = set()

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(playlist_url, download=False)
        entries = (info or {}).get("entries") or []
        for entry in entries:
            if not entry:
                continue
            vid = entry.get("id")
            title = (entry.get("title") or "").strip()
            if not vid or vid in seen:
                continue
            if title in ("[Deleted video]", "[Private video]", ""):
                continue
            seen.add(vid)
            videos.append({
                "video_id": vid,
                "title": title,
                "published": rss_dates.get(vid, ""),
                "embed_url": f"https://www.youtube-nocookie.com/embed/{vid}",
                "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            })

    # Yeniden eskiye siralama dogrulamasi
    dated = [v for v in videos if v["published"]]
    if len(dated) >= 2 and dated[0]["published"] < dated[-1]["published"]:
        videos.reverse()

    return videos

def main():
    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "categories": {},
    }
    for key, cfg in PLAYLISTS.items():
        pid = extract_playlist_id(cfg["url"])
        items = fetch_all_playlist_videos(pid)
        output["categories"][key] = {
            "name": cfg["name"],
            "playlist_id": pid,
            "count": len(items),
            "videos": items,
        }
        print(f"{cfg['name']}: {len(items)} video cekildi")

    with open("mac_ozetleri.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("KAYDEDILDI: mac_ozetleri.json")

if __name__ == "__main__":
    main()
