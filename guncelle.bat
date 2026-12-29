@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/3] Bulten, skorlar ve arsiv guncelleniyor...
python tam_otomatik_bulten.py
echo [2/3] Haberler guncelleniyor...
python haber_toplayici.py
echo [2.5/3] Editor masasi guncelleniyor...
python generate_editor_vitrin.py
echo [3/3] GitHub'a gonderiliyor...
git add sitemap.xml editor_bulten.json editor.html api_futbol_katalogu.json gunluk_bulten.json gecmis_analizler.json lig_fiksturleri.json lig_puan_durumlari.json lig_istatistikleri.json takim_istatistikleri.json espn_gecmis_istatistikler.json tahmin_kaydi.json tahmin_raporu.json canli_veri.json takim_kadrolari.json haberler.json cache_meta.json
git commit -m "chore: manuel bulten, skor ve haber guncellemesi"
git pull --rebase origin main
git push origin main
echo Tamamlandi!
pause
