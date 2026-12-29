"""Hazır setler: Setler klasöründeki (ve pp/banner alt klasörlü öbür klasörlerdeki) dosyaları bulur, eşleştirir. Yalnız okur."""
import hashlib
import re
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

UZANTI = {".gif", ".png", ".jpg", ".jpeg", ".webp"}
ATLA = {"kaynak", "mp4", "hepsi", "dikey_duvar_kagidi"}         # profilde kullanılmayan alt klasörler
DISI = {"Setler", "Yapılacak", "Profil_Presetleri", "GIF_Atolyesi"}
SONEK = {"pp", "banner", "loop", "loopsuz", "crossfade"}  # adın eşleştirmeye yaramayan parçaları


def kimlik(f: Path):
    return hashlib.sha1(str(f).lower().encode()).hexdigest()[:14]


def resim(f: Path):
    """İlk kare, BGR. Okunamazsa None."""
    try:
        ham = np.fromfile(f, np.uint8)
        return cv2.imdecode(ham, cv2.IMREAD_COLOR) if len(ham) else None
    except (OSError, cv2.error):
        return None


def en_boy(f: Path):
    """Boyut; GIF ve PNG'de yalnız dosyanın başı okunur."""
    with open(f, "rb") as d:
        b = d.read(26)
    if b[:4] == b"GIF8":
        return int.from_bytes(b[6:8], "little"), int.from_bytes(b[8:10], "little")
    if b[:4] == b"\x89PNG":
        return int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")
    r = resim(f)
    return (0, 0) if r is None else r.shape[1::-1]


def parcala(ad):
    return [x for x in re.split(r"[\W_]+", ad.lower()) if x]


def turu(f: Path, kok: Path):
    """Klasöründen, olmazsa adından, o da olmazsa boyutundan: 'pp', 'banner' ya da None."""
    ust = [x.lower() for x in f.relative_to(kok).parts[:-1]]
    for t in ("banner", "pp"):
        if t in ust or t in parcala(f.stem):
            return t
    en, boy = en_boy(f)
    return None if not en or not boy or boy > 1.4 * en else "banner" if en > 1.9 * boy else "pp"


def sozcukler(f: Path, kok: Path):
    """Eşleştirmede bakılan sözcükler, sırasıyla: alt klasör adları ve dosya adı."""
    return [x for y in (*f.relative_to(kok).parts[:-1], f.stem) for x in parcala(y) if x not in SONEK]


def klasorler(sablon: Path):
    """[(görünen ad, klasör)]: önce Setler'dekiler."""
    def alt(d):
        try:
            return sorted((x for x in d.iterdir() if x.is_dir()), key=lambda x: x.name.lower())
        except OSError:
            return []
    L = [(d.name, d) for d in alt(sablon / "Setler")]
    for d in alt(sablon):
        if d.name not in DISI and not d.name.startswith("."):
            L += [(str(x.relative_to(sablon)).replace("\\", "/"), x) for x in (d, *alt(d)) if (x / "pp").is_dir() and (x / "banner").is_dir()]
    return L


def dosyalar(kok: Path):
    """{'pp': [yol], 'banner': [yol]}"""
    R = {"pp": [], "banner": []}
    ic = {x for x in kok.iterdir() if x.is_dir()} if (kok / "pp").is_dir() and (kok / "banner").is_dir() else None
    for f in sorted(kok.rglob("*"), key=lambda f: str(f).lower()):
        yer = f.relative_to(kok).parts
        if f.suffix.lower() not in UZANTI or f.name.lower().startswith("onizleme") or ATLA & {x.lower() for x in yer[:-1]} or not f.is_file():
            continue
        if ic is not None and yer[0].lower() not in ("pp", "banner"):       # Femme/tenor gibi, kendi başına set olan alt klasör
            continue
        try:
            t = turu(f, kok) if f.stat().st_size else None
        except OSError:
            continue
        if t:
            R[t].append(f)
    return R


def eslestir(PP, BN, kok: Path):
    """Her pp'ye adı en çok benzeyen banner: [banner sırası ya da None]."""
    if not BN:
        return [None] * len(PP)
    P, B = [[[x[:5] for x in sozcukler(f, kok)] for f in L] for L in (PP, BN)]      # Türkçe ekler ayırmasın: cerceve, cerceveler
    ortak = set(P[0]).intersection(*P, *B) if P else set()                  # her adda geçen sözcük (setin adı) ayırt etmez
    kac = Counter(x for b in B for x in set(b))
    yuk = lambda S: sum(1 / kac.get(x, 1) for x in S - ortak)               # az bannerda geçen sözcük daha belirleyici
    alt = lambda f: [x.lower() for x in f.relative_to(kok).parts[:-1] if x.lower() not in ("pp", "banner")]
    R = []
    for i, p in enumerate(P):
        yan, yer = set(zip(p, p[1:])), alt(PP[i])
        puan = [(alt(BN[j]) == yer, yuk(set(p) & set(b)) / max(1e-9, yuk(set(p) | set(b))), len(yan & set(zip(b, b[1:])))) for j, b in enumerate(B)]
        en = max(puan)
        ay = [j for j, x in enumerate(puan) if x == en]
        R.append(ay[0] if en[1] else ay[i % len(ay)])                       # hiç benzeyeni yoksa sırayla dağıtılır
    return R


def preset_adi(f: Path, kok: Path, ad):
    s = " ".join(dict.fromkeys(sozcukler(f, kok))) or " ".join(parcala(ad))
    return s[:1].upper() + s[1:]


def kucuk(f: Path, yuk=144):
    """İlk karenin küçük JPEG'i."""
    r = resim(f)
    if r is None:
        raise ValueError("Resim okunamadı.")
    en = max(8, round(r.shape[1] * yuk / r.shape[0]))
    return cv2.imencode(".jpg", cv2.resize(r, (min(en, 4 * yuk), yuk), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()
