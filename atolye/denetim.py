"""Üretilen GIF'in kendi kareleri üzerinden kusur denetimi."""
import cv2
import numpy as np

from . import dongu, sahne, uret, yuz


def yuz_yeri(f):
    """Karedeki en belirgin yüzün merkezi (0-1) ya da None."""
    s = yuz.kare_bul(cv2.resize(f, (320, 320), interpolation=cv2.INTER_AREA))
    return yuz.merkez(max(s, key=lambda s: s["g"] * (s["yuz"][3] - s["yuz"][1]))["yuz"]) if s else None


def montaj_denetle(a, C):
    """Montajda kesmeler bilerek serttir; yalnız her sahnede karakterin ortada olup olmadığına bakılır."""
    if a["tur"] != "pp" or not yuz.durum():
        return []
    U, bas = [], 0
    for x in uret.parcalari(a):
        n = len(uret.adimlari(x))
        m = [m for m in (yuz_yeri(C[min(len(C) - 1, bas + n * k // 4)]) for k in (1, 2, 3)) if m] if x.get("yuz") else []
        if len(m) > 1 and abs(np.median([v[0] for v in m]) - .5) > .1:
            U.append(x["ad"])
        bas += n
    return [f"Yüz ortada değil: {', '.join(U)}."] if U else []


def denetle(a, C, bilgi, ayar, sinirlar=()):
    """Kullanıcıya gösterilecek uyarı listesi (boşsa sorun bulunmadı). sinirlar: videodaki sahne başlangıçları."""
    U = []
    if bilgi["mb"] > ayar["azami_mb"]:
        U.append(f"Dosya {bilgi['mb']} MB, sınırın üstünde.")
    if bilgi["fps"] < 15 or bilgi["en"] < C.shape[2]:
        U.append(f"Sığsın diye küçültüldü ({bilgi['en']}×{bilgi['boy']}, {bilgi['fps']} fps). Süreyi kısaltmak kaliteyi artırır.")
    if a.get("parcalar"):
        return U + montaj_denetle(a, C)
    q = sahne.tanim(C, 28, 28 if a["tur"] == "pp" else 10)
    n = len(q)
    ard = np.abs(q[1:] - q[:-1]).mean(1)
    if any(a["bas"] + 1 < s < a["son"] - 1 for s in sinirlar):
        U.append("Klibin içinden sahne sınırı geçiyor.")
    elif n >= 30:
        # kenarda 1-4 karelik sızıntı: içerideki en sert hareketten belirgin büyük bir atlama
        ic = max(6.0, float(np.percentile(ard[6:-6], 99)))
        for k in range(4):
            if ard[k] > 2.2 * ic and ard[k] > 18:
                U.append(f"Baştaki {k + 1} kare sahnenin kalanına benzemiyor.")
                break
        for k in range(4):
            if a["mod"] != "gecis" and ard[-1 - k] > 2.2 * ic and ard[-1 - k] > 18:
                U.append(f"Sondaki {k + 1} kare sahnenin kalanına benzemiyor.")
                break
    # düz tekrarda poz atlaması klibin kendi atlamalarından büyükse göze batar
    t = dongu.tanim(C, C.shape[2] / C.shape[1])
    dik = float(dongu.fark(t[-1:], t[:1])[0])
    if a["mod"] in ("loop", "duz") and dik > 8 and dik > 1.35 * float(np.percentile(dongu.fark(t[1:], t[:-1]), 98)):
        U.append("Başa dönüş sert olabilir; yumuşak geçişi dene.")
    if a["tur"] == "pp" and a.get("yuz") and yuz.durum():
        ix = np.linspace(0, n - 1, 6).astype(int)
        M = []
        for i in ix:
            M.append(yuz_yeri(C[i]))
        var = [m for m in M if m]
        if len(var) < 3:
            U.append("Karelerin çoğunda yüz seçilemedi.")
        else:
            dx = float(np.median([m[0] for m in var])) - .5
            if abs(dx) > .07:
                U.append(f"Yüz ortada değil (%{abs(dx) * 100:.0f} {'sağda' if dx > 0 else 'solda'}).")
            if M[-1] is None and M[-2] is None:
                U.append("Son karelerde karakter görünmüyor.")
    return U
