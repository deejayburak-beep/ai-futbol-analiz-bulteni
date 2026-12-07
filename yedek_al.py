import os, sys, zipfile
from datetime import datetime

def create_full_site_backup(include_git=True):
    proj_dir = os.path.dirname(os.path.abspath(__file__))
    backup_root = os.path.join(os.path.dirname(proj_dir), "mac-analiz-yedekler")
    os.makedirs(backup_root, exist_ok=True)

    now_tag = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder_path = os.path.join(backup_root, f"tam_site_yedek_{now_tag}")
    os.makedirs(folder_path, exist_ok=True)

    zip_path = os.path.join(folder_path, f"futbolanalizai-tam-yedek-{now_tag}.zip")
    skip_dirs = {"__pycache__", "node_modules", ".venv", "venv", "mac-analiz-yedekler"}
    if not include_git:
        skip_dirs.add(".git")

    file_count = 0
    total_bytes = 0

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        for root, dirs, files in os.walk(proj_dir):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for file in files:
                if file.endswith(".pyc") or file.endswith(".zip"):
                    continue
                full_p = os.path.join(root, file)
                rel_p = os.path.relpath(full_p, proj_dir)
                try:
                    sz = os.path.getsize(full_p)
                    zf.write(full_p, rel_p)
                    file_count += 1
                    total_bytes += sz
                except OSError:
                    continue

    size_mb = total_bytes / (1024 * 1024)
    print(f"Tam site yedegi hazir: {folder_path}")
    print(f"Arsiv dosyasi: {os.path.basename(zip_path)}")
    print(f"Paketlenen dosya sayisi: {file_count} | Ham boyut: {size_mb:.2f} MB | Git dahil: {include_git}")

if __name__ == "__main__":
    no_git = "--no-git" in sys.argv
    create_full_site_backup(include_git=not no_git)
