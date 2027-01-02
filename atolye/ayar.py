"""Yollar ve kullanıcı ayarları."""
import ctypes
import errno
import json
import math
import os
import shutil
import sys
import threading
import time
import uuid
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
PAKET = bool(getattr(sys, "frozen", False))         # kurulum exe'siyle kurulmuş sürüm
ONAR = "Uygulamayı yeniden kur." if PAKET else "kur.bat'ı çalıştır."


def _videolar() -> Path:
    """Kullanıcının Videolar klasörü; başka diske taşınmış olabileceği için Windows'a sorulur."""
    yer = ctypes.c_wchar_p()
    kim = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID("18989b1d-99b5-455b-841c-ab7c74e4ddfc").bytes_le)
    try:
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(kim), 0, None, ctypes.byref(yer)) == 0 and yer.value:
            return Path(yer.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(yer)
    return Path.home() / "Videos"


def yerler(paket=PAKET):
    """(kayıt klasörü, şablon klasörü). Kurulu sürümde program klasörü güncellemede silinip yazılır, kullanıcının dosyası orada durmaz."""
    if not paket:
        return KOK / "veri", KOK.parent
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "GIF Atolyesi", _videolar() / "GIF Atölyesi"


VERI, SABLON = yerler()
VARSAYILAN = {
    "pp_boy": 480,
    "banner_en": 1020,
    "banner_boy": 360,
    "azami_mb": 9.8,
    "fps": 30,
    "ideal_sn": 3.2,
    "azami_sn": 8.0,
    "otomatik_cozumle": True,
    "klasor_izle": True,
    "kaynak_islem": "tasi",       # tasi | birak | cop
    "netlik": "hizli",            # kapali | hizli | guclu
    "sablon_klasoru": "",         # boşsa SABLON
}
SINIR = {
    "pp_boy": (128, 1024), "banner_en": (300, 1500), "banner_boy": (100, 600),
    "azami_mb": (1.0, 50.0), "fps": (10, 30), "ideal_sn": (1.0, 10.0), "azami_sn": (2.0, 20.0),
}
KARE_HIZI = 30                    # çözümleme ızgarası; bütün kare numaraları buna göre
VIDEO_UZANTI = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".flv", ".wmv", ".ts", ".gif"}


def yerine_koy(gecici, hedef, sure=6.0):
    """gecici dosyayı hedefin yerine koyar; hedef o an okunuyorsa kısa süre bekleyip yeniden dener."""
    son = time.time() + sure
    while True:
        try:
            return os.replace(gecici, hedef)
        except PermissionError:
            if time.time() > son:
                raise
            time.sleep(.15)


def atomik_yaz(yol: Path, metin: str):
    """Yarıda kesilirse eski dosya bozulmasın diye önce yana yazar."""
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(f"{yol.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        gecici.write_text(metin, encoding="utf-8")
        yerine_koy(gecici, yol)
    except BaseException:
        gecici.unlink(missing_ok=True)
        raise


def oku(yol: Path) -> str:
    """Metin dosyası; virüs tarayıcısı ya da yedekleme o an okuyorsa kısa süre bekler."""
    for kalan in range(15, -1, -1):
        try:
            return Path(yol).read_text(encoding="utf-8")
        except PermissionError:
            if not kalan:
                raise
            time.sleep(.2)


def hata_metni(e) -> str:
    """Kullanıcıya gösterilecek hata; Windows'un İngilizce iletileri sade Türkçeye çevrilir."""
    if isinstance(e, MemoryError):
        return "Bellek yetmedi. Başka programları kapatıp yeniden dene."
    if isinstance(e, OSError) and e.errno is not None:
        ad = Path(e.filename).name if isinstance(e.filename, (str, os.PathLike)) and e.filename else ""
        if e.errno == errno.ENOSPC or getattr(e, "winerror", None) in (39, 112):
            return "Diskte yer kalmadı. Biraz yer açıp yeniden dene."
        if isinstance(e, PermissionError):
            return f"Dosya kullanımda ya da yazma izni yok{': ' + ad if ad else ''}. Başka programda açıksa kapat."
        if isinstance(e, FileNotFoundError):
            return f"Dosya bulunamadı{': ' + ad if ad else ''}."
    return str(e).strip("'\"") or type(e).__name__


def yer_var_mi(yol, mb=300):
    """Uzun iş yarıda kalmasın diye baştan bakılır."""
    if shutil.disk_usage(yol).free < mb * 1e6:
        raise OSError(errno.ENOSPC, "disk dolu")


class Ayar:
    def __init__(self, veri: Path | None = None):
        self.veri = Path(veri) if veri else VERI
        self.veri.mkdir(parents=True, exist_ok=True)
        self.dosya = self.veri / "ayarlar.json"
        self.d, self.klasor_yok = dict(VARSAYILAN), False
        try:
            self.guncelle(json.loads(oku(self.dosya)), kaydet=False)
        except (OSError, ValueError, AttributeError):
            pass

    def __getitem__(self, k):
        return self.d[k]

    def guncelle(self, yeni: dict, kaydet=True):
        d, yok = dict(self.d), self.klasor_yok      # biri reddedilirse hiçbiri uygulanmasın
        for k, v in yeni.items():
            if k not in VARSAYILAN:
                continue
            eski = VARSAYILAN[k]
            try:
                if isinstance(eski, bool):
                    v = bool(v)
                elif k in SINIR:
                    a, b = SINIR[k]
                    if not math.isfinite(float(v)):
                        continue
                    v = type(eski)(min(max(float(v), a), b))
                    if k in ("pp_boy", "banner_en", "banner_boy"):
                        v -= v % 2
                elif k == "kaynak_islem":
                    if v not in ("tasi", "birak", "cop"):
                        continue
                elif k == "netlik":
                    if v not in ("kapali", "hizli", "guclu"):
                        continue
                elif k == "sablon_klasoru":
                    v = str(v).strip().strip('"')
                    yok = bool(v) and not (Path(v).is_absolute() and Path(v).is_dir())
                    if yok and kaydet:
                        raise ValueError(f"Klasör bulunamadı: {v}")
            except TypeError:
                continue
            except ValueError as e:
                if k == "sablon_klasoru" and kaydet:
                    raise
                continue
            d[k] = v
        if kaydet:
            atomik_yaz(self.dosya, json.dumps(d, ensure_ascii=False, indent=1))
        self.d, self.klasor_yok = d, yok

    # --- yollar -----------------------------------------------------------
    @property
    def sablon(self) -> Path:
        # açılışta klasör yerinde değilse (disk takılı değil) o oturumda varsayılan kullanılır, ayar silinmez
        return Path(self.d["sablon_klasoru"]) if self.d["sablon_klasoru"] and not self.klasor_yok else SABLON

    @property
    def gelen(self) -> Path:
        return self.sablon / "Yapılacak"

    @property
    def setler(self) -> Path:
        return self.sablon / "Setler"

    @property
    def rehber(self) -> Path:
        return self.sablon / "OKU_BENI.md"


_arac = {}


def arac(ad: str) -> str:
    """ffmpeg/ffprobe yolu. Aramak uzun sürdüğü için bulunan yer akılda tutulur."""
    if ad not in _arac or not os.path.exists(_arac[ad]):
        _arac[ad] = _arac_bul(ad)
    return _arac[ad]


def _arac_bul(ad):
    yerel = KOK / "araclar" / f"{ad}.exe"
    if yerel.exists():
        return str(yerel)
    yol = shutil.which(ad)
    if not yol:
        # pencere uygulamasında PATH eksik olabilir
        kok = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet"
        for p in [kok / "Links" / f"{ad}.exe", *sorted((kok / "Packages").glob(f"*FFmpeg*/*/bin/{ad}.exe"))]:
            if p.exists():
                yol = str(p)
                break
    if not yol:
        raise RuntimeError(f"{ad} bulunamadı. {ONAR}")
    return yol
