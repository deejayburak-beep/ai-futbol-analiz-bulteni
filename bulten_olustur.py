from datetime import datetime, timedelta




import json




import math




import os




import time




import urllib.error




import urllib.request




from pathlib import Path









INPUT_JSON = Path("gunluk_bulten.json")




OUTPUT_JSON = Path("gunluk_bulten.json")




TALIMAT_DOSYASI = Path("ai_talimat.txt")




ENV_DOSYASI = Path(".env")









GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"




GROQ_MODELS = [




    "qwen/qwen3.8-27b",




]




BATCH_SIZE = 4









RUSSIAN_CLUB_KEYWORDS = (




    "moscow", "moskva", "orenburg", "gazovik", "rodina", "zenit", "spartak",




    "cska", "krasnodar", "lokomotiv", "rostov", "rubin", "kazan", "akhmat",




    "grozny", "fakel", "voronezh", "ural", "yekaterinburg", "baltika",




    "kaliningrad", "sochi", "khimki", "krylia", "samara", "pari nn",




    "nizhny novgorod", "dynamo makhachkala", "akron", "tolyatti", "torpedo",




    "arsenal tula", "alania", "vladikavkaz", "yenisey", "krasnoyarsk",




    "neftekhimik", "shinnik", "yaroslavl", "ska-khabarovsk", "khabarovsk",




    "kamaz", "tyumen", "chernomorets", "novorossiysk", "sokol", "saratov",




    "rotor", "volgograd", "ufa", "chayka",




)














def fix_league_name(match: dict) -> str:




    ev = str(match.get("ev_sahibi", "")).lower()




    dep = str(match.get("deplasman", "")).lower()




    current_lig = str(match.get("lig", "")).strip()




    if any(kw in ev or kw in dep for kw in RUSSIAN_CLUB_KEYWORDS):




        return "Rusya Ligi"




    return current_lig or "Genel Lig"














def load_env_file() -> None:




    if not ENV_DOSYASI.exists():




        return




    for line in ENV_DOSYASI.read_text(encoding="utf-8").splitlines():




        line = line.strip()




        if not line or line.startswith("#") or "=" not in line:




            continue




        k, v = line.split("=", 1)




        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))














def load_custom_instructions() -> str:




    if TALIMAT_DOSYASI.exists():




        return TALIMAT_DOSYASI.read_text(encoding="utf-8").strip()




    return (




        "Sen kıdemli bir futbol veri analisti ve istatistiksel maç modelleme uzmanısın. "




        "Kartta zaten görünen yüzdeleri tek tek sıralamak yerine, verileri sentezleyerek maçın oyun senaryosunu "




        "(tempolu/açık oyun, tek taraflı baskı veya kontrollü/sert mücadele) 3-4 cümlelik akıcı tek paragrafta yorumla."




    )









def poisson_pmf(k: int, lam: float) -> float:

    return 0.0















def poisson_over(line_val: float, lam: float) -> float:

    return 0.0















def clamp_pct(val: float) -> float:




    return round(min(max(val, 0.1), 99.9), 1)














def compute_all_statistics(match: dict) -> dict:

    return {}















def fallback_commentary(match: dict, stats: dict) -> str:


    """Groq analizi henuz uretilmediginde uydurma olasılık/xG uretmeden sade bilgi notu dondurur."""


    ev = str((match or {}).get("ev_sahibi") or "Ev Sahibi").strip()


    dep = str((match or {}).get("deplasman") or "Deplasman").strip()


    lig = str((match or {}).get("lig") or "").strip()


    tarih = str((match or {}).get("tarih_saat") or "").strip()


    baslik = f"{ev} - {dep}".strip(" -")


    detay = " • ".join([p for p in (lig, tarih) if p])


    if detay:


        return f"{baslik} ({detay}) maçı için MatchDataProAI analizi bekleniyor."


    return f"{baslik} maçı için MatchDataProAI analizi bekleniyor."
















def extract_json_object(raw_text: str) -> dict:




    cleaned = (raw_text or "").strip()




    if not cleaned:




        return {}




    if "</think>" in cleaned:




        cleaned = cleaned.split("</think>")[-1].strip()




    elif cleaned.startswith("<think>"):




        return {}




    if cleaned.startswith("```"):




        cleaned = cleaned.strip("`")




        if cleaned.startswith("json"):




            cleaned = cleaned[4:].strip()




    start = cleaned.find("{")




    end = cleaned.rfind("}")




    if start == -1 or end == -1 or end <= start:




        return {}




    cleaned = cleaned[start : end + 1]




    try:




        parsed = json.loads(cleaned)




    except Exception:




        return {}




    return parsed if isinstance(parsed, dict) else {}



















def compute_iy_tempo_and_corner(analiz: dict, s: dict) -> dict:

    return {}















def generate_batch_groq(api_key: str, batch: list, custom_rules: str) -> dict:




    items = []




    for m in batch:
        analiz = m.get("analiz") if isinstance(m.get("analiz"), dict) else {}
        tam_ist = m.get("tam_istatistikler") if isinstance(m.get("tam_istatistikler"), dict) else {}
        item_payload = {
            "id": m["id"],
            "mac": f"{m.get('ev_sahibi', '')} - {m.get('deplasman', '')}",
            "lig": m.get("lig"),
            "tarih_saat": m.get("tarih_saat"),
        }
        merged_ham = {}
        for src in (tam_ist, analiz):
            if isinstance(src, dict):
                for k, v in src.items():
                    if v is not None and v != "" and v != []:
                        merged_ham[k] = v
        for extra_k in ("ev_form", "dep_form", "ev_sira", "dep_sira", "ev_puan", "dep_puan", "h2h"):
            ev_val = m.get(extra_k)
            if ev_val is not None and ev_val != "" and ev_val != []:
                merged_ham[extra_k] = ev_val
        if merged_ham:
            item_payload["ham_veri"] = merged_ham
        items.append(item_payload)



    prompt = (



        f"{custom_rules}\n\n"



        "GÖREV VE ANALİZ KURALLARI:\n"



        "- Yalnızca gönderilen maç verisine dayanarak analiz yap; veride olmayan uydurma istatistik veya olasılık üretme.\n"



        "- Her maç için yalnızca öne çıkan, yüksek olasılıklı bulduğun tahminleri seç; emin olmadığın veya öne çıkmayan hiçbir seçeneği ekleme.\n"



        "- Maç geneli/sonucu için öne çıkan seçimleri 'one_cikan_ms' listesine, ilk yarı için öne çıkan seçimleri 'one_cikan_iy' listesine koy; güçlü seçim yoksa boş liste [] bırak.\n"



        "- Her eleman için kısa ve net nesne kullan: {\"etiket\": \"MS 1\", \"olasilik\": \"%64\", \"not\": \"kısa gerekçe\"}\n\n"



        "ÇIKTI FORMATI (ZORUNLU):\n"



        "- Sadece geçerli bir JSON nesnesi döndür; anahtarlar maçların 'id' değerleri, değerler ise şu yapıda nesneler olsun:\n"



        "  {\"yorum\": \"3-4 cümlelik maç analizi\", \"one_cikan_ms\": [...], \"one_cikan_iy\": [...]}\n"



        "- JSON dışında hiçbir açıklama, markdown bloğu veya ek metin yazma.\n\n"



        f"ANALİZ EDİLECEK MAÇ VERİLERİ:\n{json.dumps(items, ensure_ascii=False)}\n"



    )








    for attempt in range(3):




        for model_name in GROQ_MODELS:




            body = json.dumps({




                "model": model_name,




                "messages": [{"role": "user", "content": prompt}],




                "temperature": 0.35,




                "max_tokens": 4096,




            }).encode("utf-8")









            req = urllib.request.Request(




                GROQ_API_URL,




                data=body,




                headers={




                    "Authorization": f"Bearer {api_key}",




                    "Content-Type": "application/json",




                    "Accept": "application/json",




                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",




                },




                method="POST",




            )




            try:




                with urllib.request.urlopen(req, timeout=60) as resp:




                    raw_body = resp.read().decode("utf-8", errors="ignore").strip()




                    if not raw_body:




                        print(f"[Uyarı] {model_name} boş yanıt döndürdü (deneme {attempt + 1}/3).")




                        time.sleep(4)




                        continue




                    data = json.loads(raw_body)




                    msg = ((data.get("choices") or [{}])[0].get("message") or {})




                    raw = msg.get("content") or ""




                    parsed = extract_json_object(raw)




                    if parsed:




                        return parsed




                    print(f"[Uyarı] {model_name} geçerli JSON yorum üretmedi (deneme {attempt + 1}/3).")




            except urllib.error.HTTPError as e:




                if e.code == 429:




                    print(f"[Bekleme] {model_name} hız sınırı, 10 sn bekleniyor...")




                    time.sleep(18)




                else:




                    err_body = e.read().decode("utf-8", errors="ignore")




                    print(f"[Uyarı] {model_name} HTTP {e.code}: {err_body[:120]}")




            except Exception as e:




                print(f"[Uyarı] {model_name} hata: {e}")









    return {}



















def save_bulletin_atomic(path: Path, data: list) -> None:




    tmp_path = path.with_suffix(path.suffix + ".tmp")




    with tmp_path.open("w", encoding="utf-8") as f:




        json.dump(data, f, ensure_ascii=False, indent=2)




    tmp_path.replace(path)














def _parse_groq_match_payload(raw_val, match_obj: dict) -> tuple[str, list, list]:




    """Groq ciktisindan yorum ile yalnizca one cikan MS ve IY tahminlerini ayiklar."""




    import json as _json




    import re as _re









    yorum = ""




    ms_picks = []




    iy_picks = []




    obj = None









    if isinstance(raw_val, dict):




        obj = raw_val




    elif isinstance(raw_val, str):




        s = raw_val.strip()




        if s:




            s_clean = _re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=_re.I).strip()




            try:




                parsed = _json.loads(s_clean)




                if isinstance(parsed, dict):




                    obj = parsed




            except Exception:




                m_json = _re.search(r"\{[\s\S]*\}", s_clean)




                if m_json:




                    try:




                        parsed = _json.loads(m_json.group(0))




                        if isinstance(parsed, dict):




                            obj = parsed




                    except Exception:




                        obj = None




            if obj is None:




                yorum = s









    if isinstance(obj, dict):




        for k in ("yorum", "ai_yorum", "analiz", "comment"):




            if isinstance(obj.get(k), str) and obj.get(k).strip():




                yorum = obj.get(k).strip()




                break




        if not yorum and isinstance(raw_val, str) and not raw_val.strip().startswith("{"):




            yorum = raw_val.strip()









        def _norm_picks(val):




            out = []




            if not isinstance(val, list):




                return out




            for item in val:




                if isinstance(item, str) and item.strip():




                    out.append({"etiket": item.strip()})




                elif isinstance(item, dict):




                    lbl = str(item.get("etiket") or item.get("tahmin") or item.get("secim") or item.get("label") or "").strip()




                    if lbl:




                        entry = {"etiket": lbl}




                        for pk in ("olasilik", "oran", "yuzde", "guven", "not"):




                            if item.get(pk) is not None and str(item.get(pk)).strip() != "":




                                entry[pk] = item.get(pk)




                        out.append(entry)




            return out









        for mk in ("one_cikan_ms", "ms_tahminler", "ms_secimler", "one_cikan_genel"):




            if mk in obj:




                ms_picks = _norm_picks(obj.get(mk))




                break









        for ik in ("one_cikan_iy", "iy_tahminler", "iy_secimler", "one_cikan_ilk_yari"):




            if ik in obj:




                iy_picks = _norm_picks(obj.get(ik))




                break









    return yorum, ms_picks, iy_picks









def has_live_ai(m: dict) -> bool:




    txt = (m.get("ai_yorum") or "").strip()
    return m.get("ai_durum") == "tamamlandi" and bool(txt) and txt != "MatchDataProAI analizi bekleniyor."



















def _archive_expired_matches(expired: list) -> None:




    if not expired:




        return




    arch_p = Path("gecmis_analizler.json")




    existing = []




    if arch_p.exists():




        try:




            existing = json.loads(arch_p.read_text(encoding="utf-8")) or []




        except Exception:




            existing = []




    merged = {}




    for row in existing + expired:




        key = str(row.get("id") or f"{row.get('ev_sahibi','')}_{row.get('deplasman','')}_{row.get('tarih_saat','')}")




        merged[key] = row




    ordered = sorted(merged.values(), key=lambda x: str(x.get("tarih_saat", "")), reverse=True)




    arch_p.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")









def _filter_24h_matches(items: list) -> list:




    cutoff = datetime.now() - timedelta(hours=24)




    out = []




    expired = []




    for row in items or []:




        raw_dt = str(row.get("tarih_saat", "")).strip()




        dt_obj = None




        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"):




            try:




                dt_obj = datetime.strptime(raw_dt[:16], fmt[:len(raw_dt[:16]) + (3 if "%S" in fmt else 0)])




                break




            except ValueError:




                continue




        if dt_obj is None or dt_obj > cutoff:




            out.append(row)




        else:




            expired.append(row)




    _archive_expired_matches(expired)




    return out









def main():




    load_env_file()




    if not INPUT_JSON.exists():




        print(f"Hata: {INPUT_JSON} bulunamadı!")




        return









    with INPUT_JSON.open("r", encoding="utf-8") as f:




        matches = json.load(f)









    custom_rules = load_custom_instructions()




    groq_key = os.getenv("GROQ_API_KEY")









    fixed_leagues = 0




    for m in matches:




        new_lig = fix_league_name(m)




        if new_lig != m.get("lig"):




            m["lig"] = new_lig




            fixed_leagues += 1













    if fixed_leagues:




        print(f"Bilgi: {fixed_leagues} maçın lig adı 'Rusya Ligi' olarak düzeltildi.")









    for m in matches:




        if not (m.get("ai_yorum") or "").strip():




            m["ai_yorum"] = fallback_commentary(m, m.get("tam_istatistikler", {}))




        m.setdefault("ai_durum", "bekliyor")









    save_bulletin_atomic(OUTPUT_JSON, matches)









    if groq_key:




        total_batches = math.ceil(len(matches) / BATCH_SIZE)




        pending_total = sum(1 for m in matches if not has_live_ai(m))




        print(f"Groq AI Modu Aktif ({GROQ_MODELS[0]}): {len(matches)} maç ({pending_total} analiz bekliyor), {total_batches} pakette işlenecek.")




        for b_idx in range(total_batches):




            batch = matches[b_idx * BATCH_SIZE : (b_idx + 1) * BATCH_SIZE]




            pending_batch = [m for m in batch if not has_live_ai(m)]




            if not pending_batch:




                print(f"Paket [{b_idx + 1}/{total_batches}] zaten tamamlanmış (atlandı).")




                continue




            ai_map = generate_batch_groq(groq_key, pending_batch, custom_rules)




            live_count = 0




            for m in pending_batch:




                raw_ai = ai_map.get(m["id"])




                yorum_txt, ms_picks, iy_picks = _parse_groq_match_payload(raw_ai, m)




                if yorum_txt:




                    m["ai_yorum"] = yorum_txt




                    m["one_cikan_ms"] = ms_picks




                    m["one_cikan_iy"] = iy_picks




                    m["ai_durum"] = "tamamlandi"




                    live_count += 1




                else:




                    m["ai_yorum"] = fallback_commentary(m, m.get("tam_istatistikler", {}))




                    m["one_cikan_ms"] = []




                    m["one_cikan_iy"] = []




                    m["ai_durum"] = "bekliyor"




            save_bulletin_atomic(OUTPUT_JSON, matches)




            print(f"Paket [{b_idx + 1}/{total_batches}] kaydedildi ({live_count}/{len(pending_batch)} canlı AI yorumu).")




            time.sleep(3.0)




    else:




        save_bulletin_atomic(OUTPUT_JSON, matches)









    print(f"Tamamlandı! Tüm analizler '{OUTPUT_JSON}' dosyasına kaydedildi.")














if __name__ == "__main__":




    main()




