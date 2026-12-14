#!/usr/bin/env python3
"""Degisen veya yeni uretilen URL'leri IndexNow (Bing, DuckDuckGo, Yandex) API'sine bildirir."""
import json
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

HOST = "futbolanalizai.com"
BASE_URL = f"https://{HOST}"
KEY = "fd7138699fd43faa6f9a47f66e455a5e"
KEY_LOCATION = f"{BASE_URL}/{KEY}.txt"
ENDPOINT = "https://api.indexnow.org/indexnow"


def get_changed_urls() -> list[str]:
    urls: set[str] = set()
    try:
        out = subprocess.check_output(
            ["git", "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        for line in out.splitlines():
            p = line.strip()
            if p == "index.html":
                urls.add(f"{BASE_URL}/")
            elif p.startswith("ligler/") and p.endswith(".html"):
                urls.add(f"{BASE_URL}/ligler/{Path(p).stem}")
            elif p.startswith("takimlar/") and p.endswith(".html"):
                urls.add(f"{BASE_URL}/takimlar/{Path(p).stem}")
            elif p in {"canli.html", "ligler.html", "takimlar.html", "haberler.html", "asistan.html"}:
                urls.add(f"{BASE_URL}/{Path(p).stem}")
    except Exception:
        pass
    return sorted(urls)


def get_all_sitemap_urls() -> list[str]:
    sm = Path("sitemap.xml")
    if not sm.exists():
        return [f"{BASE_URL}/"]
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    root = ET.parse(sm).getroot()
    return [
        (el.text or "").strip()
        for el in root.findall("sm:url/sm:loc", ns)
        if (el.text or "").strip().startswith(BASE_URL)
    ]


def submit_urls(url_list: list[str]) -> None:
    if not url_list:
        print("IndexNow: Bildirilecek yeni/degisen URL yok.")
        return
    payload = json.dumps(
        {
            "host": HOST,
            "key": KEY,
            "keyLocation": KEY_LOCATION,
            "urlList": url_list[:10000],
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT,
        data=payload,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "Mozilla/5.0 (compatible; IndexNowClient/1.0)",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        print(f"IndexNow HTTP {resp.status}: {len(url_list)} URL basariyla bildirildi.")


def main() -> None:
    if "--all" in sys.argv:
        urls = get_all_sitemap_urls()
    else:
        urls = get_changed_urls()
        if not urls:
            print("IndexNow: Son commit icinde degisen HTML sayfasi yok, atlandi.")
            return
    if "--wait" in sys.argv:
        time.sleep(35)
    submit_urls(urls)


if __name__ == "__main__":
    main()
