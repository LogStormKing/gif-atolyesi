"""Equicord ProfileSets için preset dosyası yazar.

Var olan preset dosyaları yalnız okunur. İsim, tema rengi, süs gibi kişisel alanlar en yeni presetten kopyalanır;
böylece preset uygulanınca profilin geri kalanı değişmez.
"""
import base64
import json
import time
from pathlib import Path

from .ayar import yerine_koy

KLASOR = "Profil_Presetleri"
AZAMI = 250_000_000               # eklenti çok büyük dosyada zorlanıyor; aşılınca ikinci dosyaya geçilir
KENDI = ("name", "timestamp", "avatarDataUrl", "bannerDataUrl")


def ilk_kayit(f: Path):
    """Yüzlerce MB'lık listenin tamamını okumadan ilk kaydı."""
    coz = json.JSONDecoder()
    with open(f, "rb") as d:
        b = b""
        while True:
            p = d.read(16 << 20)
            b += p
            t = b.decode("utf-8-sig", "ignore").lstrip()
            if not t.startswith("["):
                raise ValueError("preset listesi değil")
            try:
                x, _ = coz.raw_decode(t[1:].lstrip())
            except ValueError:
                if not p or len(b) > 200_000_000:
                    raise
                continue
            if not isinstance(x, dict) or "avatarDataUrl" not in x:
                raise ValueError("preset listesi değil")
            return x


def sablon(kok: Path):
    """En yeni presetin kişisel alanları; hiç preset yoksa boş."""
    L = [*kok.glob("profile-presets-*.json"), *(kok / KLASOR).glob("*.json")]
    for f in sorted(L, key=lambda f: -f.stat().st_mtime):
        try:
            x = {k: v for k, v in ilk_kayit(f).items() if k not in KENDI}
        except (OSError, ValueError):
            continue
        if x:                                           # boşsa kişisel alanı olan bir eskisine bakılır
            return x
    return {}


def veri_url(yol: Path):
    b = yol.read_bytes()
    tur = "gif" if b[:4] == b"GIF8" else "png" if b[:4] == b"\x89PNG" else "webp" if b[8:12] == b"WEBP" else "jpeg"
    return f"data:image/{tur};base64,{base64.b64encode(b).decode()}"


def yaz(kok: Path, ad, L):
    """L: [(preset adı, pp yolu ya da None, banner yolu ya da None)]. Dönen: yazılan dosyalar ve kişisel alan kopyalandı mı."""
    ek, hed = sablon(kok), kok / KLASOR
    hed.mkdir(parents=True, exist_ok=True)
    simdi, D, f, n = int(time.time() * 1000), [], None, 0
    try:
        for i, (isim, pp, bn) in enumerate(L):
            x = {"name": isim, "timestamp": simdi + i, "avatarDataUrl": pp and veri_url(pp), "bannerDataUrl": bn and veri_url(bn)}
            b = json.dumps({**{k: v for k, v in x.items() if v is not None}, **ek}, ensure_ascii=False).encode()
            if f and n + len(b) > AZAMI:
                f.write(b"]")
                f.close()
                f = None
            if not f:
                y, no = hed / f"{ad}.json", 2
                while y.exists() or y in D:
                    y, no = hed / f"{ad}_{no}.json", no + 1
                f, n = open(y.with_suffix(".yarim"), "wb"), 0
                D.append(y)
            f.write((b"," if n else b"[") + b)
            n += len(b) + 1
        if f:
            f.write(b"]")
            f.close()
        for y in D:                                     # hepsi tamamlanınca adlarını alırlar; yarım dosya eklentide hata verir
            yerine_koy(y.with_suffix(".yarim"), y)
    finally:
        if f:
            f.close()
        for y in D:
            y.with_suffix(".yarim").unlink(missing_ok=True)
    return D, bool(ek)
