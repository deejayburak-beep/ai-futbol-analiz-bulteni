@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/2] Bulten, skorlar ve arsiv guncelleniyor...
python tam_otomatik_bulten.py
echo [2/2] GitHub'a gonderiliyor...
git add gunluk_bulten.json gecmis_analizler.json lig_fiksturleri.json lig_puan_durumlari.json
git commit -m "chore: manuel bulten ve skor guncellemesi"
git pull --rebase origin main
git push
echo Tamamlandi!
pause

python haber_toplayici.py
