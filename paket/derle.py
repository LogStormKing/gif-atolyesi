"""Kurulum exe'sini derler.

Modelleri ve ffmpeg'i indirip doğrular, PyInstaller ile Python'u da içine alan klasörü çıkarır, Inno Setup ile tek dosya yapar.
Normalde GitHub'da çalışır (.github/workflows/kurulum.yml). Elle: pip install -r gereksinim.txt -r paket/gereksinim.txt,
sonra python paket/derle.py. --kurulumsuz verilirse yalnız klasör çıkar, Inno Setup gerekmez.
"""
import hashlib
import importlib.metadata
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

BURA = Path(__file__).resolve().parent
KOK = BURA.parent
YAPI = BURA / "yapi"
CIKTI = YAPI / "dist" / "GIF Atolyesi"
sys.path.insert(0, str(KOK))
import araclar_kur  # noqa: E402
from atolye import SURUM  # noqa: E402

FFMPEG = "9.1"
FFMPEG_ADRES = f"https://github.com/GyanD/codexffmpeg/releases/download/{FFMPEG}/ffmpeg-{FFMPEG}-full_build-shared.zip"
FFMPEG_OZET = "d010a19b78d5eae62dca8d4c7f195acd56dae8ed6fb85f72821edd9437da2898"
VC = re.compile(r"(msvcp|vcruntime|concrt|vcomp|mfc)\d+", re.I)


def ffmpeg():
    """Çalıştırılabilirler ve kitaplıkları; oynatıcı ve geliştirme dosyaları alınmaz."""
    z = YAPI / f"ffmpeg-{FFMPEG}.zip"
    if not z.exists() or araclar_kur.ozet(z) != FFMPEG_OZET:
        print("ffmpeg indiriliyor...", flush=True)
        g = z.with_suffix(".yarim")
        with urllib.request.urlopen(FFMPEG_ADRES, timeout=60) as r, open(g, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        if araclar_kur.ozet(g) != FFMPEG_OZET:
            g.unlink()
            sys.exit("ffmpeg doğrulanamadı.")
        g.replace(z)
    hed, lis = CIKTI / "_internal" / "araclar", CIKTI / "lisanslar" / "ffmpeg"
    hed.mkdir(parents=True), lis.mkdir(parents=True)
    with zipfile.ZipFile(z) as a:
        for x in a.namelist():
            p = Path(x)
            if p.parent.name == "bin" and p.name != "ffplay.exe" and p.suffix in (".exe", ".dll"):
                (hed / p.name).write_bytes(a.read(x))
            elif len(p.parts) == 2 and p.name.split(".")[0] in ("LICENSE", "README"):
                (lis / f"{p.stem}.txt").write_bytes(a.read(x))


def lisanslar():
    """Pakete giren her kitaplığın kendi lisans metni yanında gitsin."""
    hed = CIKTI / "lisanslar"
    shutil.copy(KOK / "LICENSE", hed / "GIF Atolyesi.txt")
    shutil.copy(BURA / "LISANSLAR.txt", hed / "OKU.txt")
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", hed / "Python.txt")
    for ad in ("numpy", "opencv-python", "onnxruntime-directml", "pywebview", "pythonnet", "clr_loader", "cffi", "pycparser", "bottle",
               "proxy_tools", "typing_extensions"):
        d = importlib.metadata.distribution(ad)
        L = [f for f in d.files or [] if re.search(r"licen[sc]e|thirdparty|notice|copying", f.name, re.I) and f.suffix not in (".py", ".pyc")]
        for f in L:
            y = hed / ad / f.name
            y.parent.mkdir(exist_ok=True)
            shutil.copy(d.locate_file(f), y)
        if not L:
            (hed / f"{ad}.txt").write_text(f"{ad} {d.version}\nLicense: {d.metadata.get('License-Expression') or d.metadata.get('License')}\n"
                                           f"{d.metadata.get('Home-page') or ''}\n", encoding="utf-8")


def bagimliliklar():
    """Başka bilgisayarda "DLL bulunamadı" çıkmasın: her dosyanın istediği ya pakette ya da her Windows'ta olmalı.

    Visual C++ kitaplıkları burada da kurulu olduğu için çalıştırıp denemek eksiği göstermez.
    """
    import pefile
    D = [f for f in CIKTI.rglob("*") if f.suffix.lower() in (".exe", ".dll", ".pyd")]
    var, sis, eksik = {f.name.lower() for f in D}, Path(os.environ["SystemRoot"]) / "System32", set()
    for f in D:
        with pefile.PE(f, fast_load=True) as p:
            p.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
            for i in getattr(p, "DIRECTORY_ENTRY_IMPORT", []):
                ad = i.dll.decode().lower()
                if ad not in var and not ad.startswith("api-ms-") and (VC.match(ad) or not (sis / ad).exists()):
                    eksik.add(f"{f.name} -> {ad}")
    if eksik:
        sys.exit("Pakette eksik kitaplık var:\n" + "\n".join(sorted(eksik)))
    print(f"{len(D)} dosyanın bağımlılıkları tamam.")


def inno():
    for y in (os.environ.get("ISCC"), shutil.which("iscc"), *(Path(os.environ.get(k, "")) / "Inno Setup 6" / "ISCC.exe" for k in ("ProgramFiles(x86)", "ProgramFiles"))):
        if y and Path(y).is_file():
            return str(y)
    sys.exit("Inno Setup 6 bulunamadı.")


def main():
    YAPI.mkdir(exist_ok=True)
    araclar_kur.modeller()
    subprocess.run([sys.executable, "-m", "PyInstaller", str(BURA / "atolye.spec"), "--noconfirm", "--log-level", "WARN",
                    "--distpath", str(YAPI / "dist"), "--workpath", str(YAPI / "ara")], check=True)
    ffmpeg()
    lisanslar()
    bagimliliklar()
    print(f"Klasör: {sum(f.stat().st_size for f in CIKTI.rglob('*') if f.is_file()) / 1e6:.0f} MB")
    if "--kurulumsuz" in sys.argv:
        return
    subprocess.run([inno(), "/Qp", f"/DSurum={SURUM}", f"/DKaynak={CIKTI}", f"/O{YAPI}", str(BURA / "kurulum.iss")], check=True)
    k = YAPI / "GIF_Atolyesi_Kurulum.exe"
    print(f"{k} {k.stat().st_size / 1e6:.0f} MB sha256 {hashlib.sha256(k.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
