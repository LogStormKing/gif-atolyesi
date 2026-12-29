"""Onaylanmış setlerle karşılaştırma: kullanıcının beğendiği anları uygulama kendisi buluyor mu?

    .venv\\Scripts\\python testler\\onayli_kiyas.py nomad_worker r906_wonder_miku

Setler klasörünü yalnız okur; çalışma kaydı geçici klasöre yazılır ve sonda silinir.
Her onaylı GIF'in orta karesi videoda aranır, sonra o sahnede aday olup olmadığına bakılır.
"""
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from atolye import ayar, isler, proje, video  # noqa: E402

ADIM = 12                         # videoda kaç karede bir aransın
W = 160


def orta_kare(g):
    c, K = cv2.VideoCapture(str(g)), []
    while True:
        tamam, f = c.read()
        if not tamam:
            return K[len(K) // 2] if K else None
        K.append(f)


def yerini_bul(g, F, H):
    """(benzerlik, kare no)"""
    f = orta_kare(g)
    if f is None:
        return 0, 0
    h, w = f.shape[:2]
    en = (0.0, 0)
    for o in np.linspace(.35, 1, 11):
        tw = int(W * o) if w > h * 1.3 else int(min(W, H) * o)
        th = int(tw * h / w)
        if th > H or tw > W or th < 16:
            continue
        t = cv2.resize(f, (tw, th), interpolation=cv2.INTER_AREA)
        for i, x in enumerate(F):
            if x.std() > 6:
                m = float(cv2.matchTemplate(x, t, cv2.TM_CCOEFF_NORMED).max())
                en = max(en, (m, i * ADIM))
    return en


def kiyasla(yer, gecici):
    ad = yer.name
    v = next((x for x in sorted((yer / "kaynak").iterdir()) if x.suffix.lower() in ayar.VIDEO_UZANTI - {".gif"}), None)
    if not v:
        return print(f"\n{ad}: kaynak video yok")
    kok = gecici / ad
    (kok / "Yapılacak").mkdir(parents=True)
    A = ayar.Ayar(kok / "veri")
    A.guncelle({"sablon_klasoru": str(kok)})
    D = proje.Depo(A.veri)
    isci = isler.Isci(A, D)
    p, t0 = D.ekle(v), time.time()
    j = isci.isler[isci.ekle("cozumle", p["id"])]
    while j["durum"] in ("bekliyor", "calisiyor"):
        time.sleep(.1)
    if j["durum"] != "bitti":
        return print(f"\n{ad}: çözümlenemedi, {j['hata']}")
    sure, b = time.time() - t0, p["bilgi"]
    H = round(W * b["boy"] / b["en"] / 2) * 2
    F = [f.copy() for f in video.vekil_kareler(D.klasor(p["id"]) / "vekil.mp4", 0, None, W, H, ADIM)]
    G = [(tur, g) for tur in ("pp", "banner") for g in sorted((yer / tur).glob("*.gif"))]
    cv2.setNumThreads(1)
    with ThreadPoolExecutor(8) as ex:
        Y = list(ex.map(lambda x: yerini_bul(x[1], F, H), G))
    say, yok, disi = {"secili": 0, "aday": 0}, [], []
    for (tur, g), (m, k) in zip(G, Y):
        if m < .62:
            disi.append(g.stem)
            continue
        s = next((s for s in p["sahneler"] if s[0] - 12 <= k <= s[1] + 12), None)
        X = [a for a in p["adaylar"] if a["tur"] == tur and (
            a["bas"] - 20 <= k <= a["son"] + 20 or s and a["bas"] < s[1] and a["son"] > s[0])]
        if X:
            say["secili" if any(a["secili"] for a in X) else "aday"] += 1
        else:
            yok.append(f"{g.stem} ({k / 30:.1f}. sn)")
    n = sum(say.values()) + len(yok)
    sec = sum(a["secili"] for a in p["adaylar"])
    print(f"\n{ad}: {b['en']}x{b['boy']}, {b['sure']:.0f} sn video, {sure:.0f} sn'de çözümlendi, {len(p['adaylar'])} aday, {sec} işaretli")
    print(f"  onaylı {n} GIF: {say['secili']} işaretli gelmiş, {say['aday']} yalnız aday, {len(yok)} yok")
    if yok:
        print("  yok:", ", ".join(yok))
    if disi:
        print("  videoda eşleşmedi (montaj ya da başka kaynak):", ", ".join(disi))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    setler = ayar.KOK.parent / "Setler"
    adlar = sys.argv[1:] or [d.name for d in sorted(setler.iterdir()) if (d / "kaynak").is_dir()]
    gecici = Path(tempfile.mkdtemp(prefix="atolye_kiyas_"))
    try:
        for ad in adlar:
            kiyasla(setler / ad, gecici)
    finally:
        shutil.rmtree(gecici, ignore_errors=True)
