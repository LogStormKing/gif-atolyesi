"""Dosya işleri: Yapılacak, Setler, rehber, Geri Dönüşüm Kutusu."""
import ctypes
import re
import shutil
import time
import unicodedata
from pathlib import Path

from .ayar import VIDEO_UZANTI, hata_metni, yerine_koy

ARA_DOSYA = re.compile(r"^\.|\.f\d+(-\w+)?\.\w+$|\.temp\.\w+$", re.I)      # indirme programlarının birleştirmeden önceki parçaları
YASAK_AD = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def slug(ad: str, uzun=48) -> str:
    """'All I Want (feat. X) [abc].mp4' -> 'all_i_want'"""
    a = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", ad)
    b = re.sub(r"[\(\[【「（].*?[\)\]】」）]", " ", a)
    b = b if re.search(r"\w", b) else a
    b = b.translate(str.maketrans("ıİşŞğĞçÇöÖüÜ", "iIsSgGcCoOuU"))
    b = unicodedata.normalize("NFKD", b).encode("ascii", "ignore").decode().lower()
    b = re.sub(r"['’`]", "", b)
    b = re.sub(r"[^a-z0-9]+", "_", b).strip("_")
    b = re.sub(r"_(official|music|video|mv|lyrics?|hd|4k|1080p|audio)(?=_|$)", "", b).strip("_")
    if len(b) > uzun:
        b = b[:uzun].rsplit("_", 1)[0]
    if not b or b in YASAK_AD:
        b = f"video_{b}".strip("_")
    return b


def onek(s: str) -> str:
    """Dosya adlarının başındaki kısa ad."""
    p, r = s.split("_"), ""
    for x in p:
        if r and len(r) + len(x) > 20:
            break
        r = f"{r}_{x}".strip("_")
    return r[:24]


def temiz_ad(ad: str, uzun=40) -> str:
    return slug(ad + ".xx", uzun) if re.search(r"[A-Za-z0-9ğüşöçıİĞÜŞÖÇ]", ad or "") else ""


def essiz(yol: Path) -> Path:
    """Var olanın üstüne yazmamak için boş bir ad."""
    if not yol.exists():
        return yol
    for i in range(2, 10000):
        y = yol.with_name(f"{yol.stem}_{i}{yol.suffix}")
        if not y.exists():
            return y
    raise OSError("Boş ad bulunamadı")


def icinde(yol: Path, kok: Path) -> bool:
    try:
        return Path(yol).resolve().is_relative_to(Path(kok).resolve())
    except OSError:
        return False


def cope_at(yol: Path):
    """Geri Dönüşüm Kutusu'na taşır; kutu yoksa Windows kalıcı silmeden önce sorar."""
    yol = Path(yol).resolve()
    if not yol.exists():
        return

    class OP(ctypes.Structure):
        _fields_ = [("hwnd", ctypes.c_void_p), ("wFunc", ctypes.c_uint), ("pFrom", ctypes.c_wchar_p),
                    ("pTo", ctypes.c_wchar_p), ("fFlags", ctypes.c_ushort), ("iptal", ctypes.c_int),
                    ("map", ctypes.c_void_p), ("baslik", ctypes.c_wchar_p)]
    # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI | WANTNUKEWARNING
    op = OP(None, 3, str(yol) + "\0", None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, 0, None, None)
    k = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if k or op.iptal or yol.exists():
        raise OSError(f"Geri Dönüşüm Kutusu'na taşınamadı: {yol.name}. Dosya başka bir programda açık olabilir.")


def gelen_videolar(klasor: Path):
    """Yapılacak klasörünün kökündeki videolar (üretilen GIF'ler alt klasörde olduğundan karışmaz)."""
    try:
        L = [p for p in klasor.iterdir() if p.suffix.lower() in VIDEO_UZANTI - {".gif"} and not ARA_DOSYA.search(p.name) and p.is_file()]
    except OSError:
        return []
    return sorted(L, key=lambda p: p.name.lower())


def rehber_guncelle(rehber: Path, yedek: Path, ad: str, pp: int, banner: int, boylar, kaynak_var: bool):
    """OKU_BENI.md'deki 'Videodan kesilen setler' tablosuna satır ekler ya da günceller."""
    if not rehber.exists():
        return False
    ham = rehber.read_bytes()
    metin = ham.decode("utf-8-sig")
    L = metin.split("\n")                               # satır sonu karışıksa da her satır kendininkini korur
    try:
        b = next(i for i, x in enumerate(L) if x.startswith("## Videodan kesilen setler"))
        t = next(i for i in range(b, len(L)) if re.match(r"\|\s*Set\s*\|", L[i]))
    except StopIteration:
        return False
    son = t + 2
    while son < len(L) and L[son].startswith("|"):
        son += 1
    no = "" if kaynak_var else " (kaynak video saklanmadı)"
    satir = f"| {ad}{no} | {pp} ({boylar[0]}×{boylar[0]}) | {banner} ({boylar[1]}×{boylar[2]}) |" + ("\r" if L[t].endswith("\r") else "")
    adi = lambda x: re.split(r"[\s|(]+", x.strip("| "))[0]
    for i in range(t + 2, son):
        if adi(L[i]) == ad:
            h = L[i].split("|")                         # kullanıcının notlarını koru, yalnız sayıları yenile
            if len(h) >= 5:
                h[2] = re.sub(r"\d+", str(pp), h[2], count=1)
                h[3] = re.sub(r"\d+", str(banner), h[3], count=1)
                L[i] = "|".join(h)
            else:
                L[i] = satir
            break
    else:
        yer = next((i for i in range(t + 2, son) if adi(L[i]).lower() > ad), son)
        if yer == len(L):                               # tablo dosyanın son satırında bitiyor
            L[-1] += "\r" if satir.endswith("\r") else ""
            satir = satir.rstrip("\r")
        L.insert(yer, satir)
    yedek.mkdir(parents=True, exist_ok=True)
    (yedek / f"OKU_BENI_{time.strftime('%Y%m%d_%H%M%S')}.md").write_bytes(ham)
    for e in sorted(yedek.glob("OKU_BENI_*.md"))[:-20]:
        e.unlink(missing_ok=True)
    gec = rehber.with_suffix(".md.tmp")
    try:
        gec.write_bytes((b"\xef\xbb\xbf" if ham.startswith(b"\xef\xbb\xbf") else b"") + "\n".join(L).encode("utf-8"))
        yerine_koy(gec, rehber)
    finally:
        gec.unlink(missing_ok=True)
    return True


def rehbere_yaz(ayar, ad):
    """Setler/<ad> klasöründeki güncel sayıları rehbere işler."""
    hed = ayar.setler / ad
    say = {t: len(list((hed / t).glob("*.gif"))) if (hed / t).exists() else 0 for t in ("pp", "banner")}
    kay = hed / "kaynak"
    return rehber_guncelle(ayar.rehber, ayar.veri / "yedek", ad, say["pp"], say["banner"], (ayar["pp_boy"], ayar["banner_en"], ayar["banner_boy"]),
                           kay.exists() and any(kay.iterdir()))


def yarim_mi(f: Path):
    """Uygulama üretirken kapandıysa geride kalan boş ya da tamamlanmamış GIF."""
    try:
        return f.name.endswith(".yarim.gif") or f.stat().st_size == 0
    except OSError:
        return True


def gonder(ayar, p, islem, baskasinin=(), tasindi=lambda eski, yeni: None, ek=()):
    """Yapılacak/<set> içindeki GIF'leri Setler/<set>'e taşır, kaynak videoyu yerleştirir.

    baskasinin: aynı seti kullanan başka videoların GIF'leri. tasindi: her dosyadan sonra çağrılır;
    taşıma yarıda kesilirse bile kayıt nerede ne olduğunu bilir. ek: [(tür, yol)] başka yerde üretilmiş GIF'ler
    (şablon klasörü sonradan değiştiyse).
    """
    kay, hed = ayar.gelen / p["set"], ayar.setler / p["set"]
    dosya = {t: [f for f in sorted((kay / t).glob("*.gif")) if str(f) not in baskasinin and not yarim_mi(f)] for t in ("pp", "banner")}
    for t, f in ek:
        if Path(f).parent != kay / t and not yarim_mi(Path(f)):
            dosya[t].append(Path(f))
    if not any(dosya.values()):
        raise ValueError("Gönderilecek GIF yok. Önce üret.")
    tasinan = {}
    for t, L in dosya.items():
        for f in L:
            (hed / t).mkdir(parents=True, exist_ok=True)
            y = essiz(hed / t / f.name)
            shutil.move(str(f), str(y))
            if not y.exists():
                raise OSError(f"Taşınamadı: {f.name}")
            tasinan[f"{t}/{f.name}"] = str(y)
            tasindi(str(f), str(y))
    vid, uyari = Path(p["yol"]), ""
    try:
        if islem == "tasi" and vid.exists() and not icinde(vid, hed):
            (hed / "kaynak").mkdir(parents=True, exist_ok=True)
            y = essiz(hed / "kaynak" / f"{p['set']}{vid.suffix.lower()}")
            if icinde(vid, ayar.gelen):
                shutil.move(str(vid), str(y))
            else:                                       # başka klasördeki videoyu yerinden etme
                shutil.copy2(str(vid), str(y))
            p["yol"] = str(y)
        elif islem == "cop" and vid.exists():
            cope_at(vid)
    except OSError as e:
        uyari = f"GIF'ler taşındı ama video taşınamadı. {hata_metni(e)}"
    # yalnızca uygulamanın açtığı, artık boş olan set klasörü; Yapılacak'ın kendisi asla
    for d in [kay / "pp", kay / "banner", kay, *(x for _, f in ek for x in (Path(f).parent, Path(f).parent.parent) if p["set"] in x.parts[-2:])]:
        try:
            d.rmdir()
        except OSError:
            pass
    try:
        rehbere_yaz(ayar, p["set"])
    except (OSError, UnicodeError) as e:
        uyari = (uyari + f" Rehber güncellenemedi. {hata_metni(e)}").strip()
    return {"klasor": str(hed), "tasinan": tasinan, "adet": {t: len(L) for t, L in dosya.items()}, "uyari": uyari}
