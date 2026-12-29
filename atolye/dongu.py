"""Döngü arama ve GIF kurgusu.

plan() hem önizlemenin hem tam kalite üretimin tek kaynağıdır; ikisi asla farklı kurgulanmaz.
"""
import cv2
import numpy as np

from . import ritim
from .ayar import KARE_HIZI as FH

MODLAR = ("loop", "gecis", "bumerang", "duz")


BLOK = 4 * 4 * 3


def tanim(kareler, oran):
    """Kırpılmış kareler -> karşılaştırma vektörleri (~1600 piksel, 4x4 bloklar art arda)."""
    bw = max(2, int(round((100 * oran) ** .5)))
    bh = max(2, int(round(100 / bw)))
    q = np.empty((len(kareler), bw * bh * BLOK), np.float32)
    for i, f in enumerate(kareler):
        g = cv2.resize(f, (bw * 4, bh * 4), interpolation=cv2.INTER_AREA)
        q[i] = g.reshape(bh, 4, bw, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1)
    return q


def fark(x, y):
    """Kare çiftlerinin farkı (0-255). Geniş kadrajda küçük karakterin sıçraması ortalamada kaybolmasın
    diye en çok değişen bloklar da sayılır."""
    R = np.empty(len(x), np.float32)
    for i in range(0, len(x), 32):                     # işlemci önbelleğine sığan parçalar: 2 kat hızlı
        d = x[i:i + 32] - y[i:i + 32]
        b = np.abs(d, out=d).reshape(len(d), -1, BLOK).mean(2)
        R[i:i + 32] = np.maximum(b.mean(1), .15 * np.partition(b, -2, axis=1)[:, -2:].mean(1))
    return R


def uzunluk_puani(sn, ideal=3.2):
    """0-1: ideal civarı ve üstü 1, kısaldıkça düşer, çok uzarsa hafif düşer."""
    alt = ideal * .78
    if sn < alt:
        return max(0.0, sn / alt) ** 1.2
    return 1.0 if sn <= ideal * 2 else max(.6, 1 - (sn - ideal * 2) * .05)


def dikis_haritasi(q, L, d=None):
    """Her başlangıç s için [s, s+L) döngüsünün dikiş maliyeti.

    Yalnız tek kare değil, dikişin iki yanındaki kareler de karşılaştırılır; yoksa poz tutar ama
    hareketin yönü ters döner. d: önceden hesaplandıysa her s için q[s+L] ile q[s] farkı.
    """
    n = len(q)
    d = fark(q[L:], q[:n - L]) if d is None else d
    C = np.full((3, n - L + 1), np.nan, np.float32)
    C[0, 1:] = d                                       # son kare ile baştan bir önceki
    C[1, :n - L] = d                                   # sondan sonraki ile ilk
    C[2, :max(0, n - L - 1)] = d[1:]
    return .5 * ort(C) + .5 * np.fmax.reduce(C)


def ort(C):
    """Sütun ortalaması; hiç ölçüm yoksa nan (uyarısız)."""
    v = np.isfinite(C)
    n = v.sum(0)
    return np.where(n, np.where(v, C, 0).sum(0) / np.maximum(n, 1), np.nan)


def ritim_haritasi(q, L, onsel, d=None, uzak=(*range(-13, -1), *range(2, 13))):
    """Dikişten biraz uzaktaki kareler: pozlar tutsa da vuruş kısalırsa döngü tökezler.

    Sahne kenarında karşılaştıracak kare azsa sonuç şans eseri sıfır çıkabilir; onsel bunu dengeler.
    """
    n = len(q)
    d = fark(q[L:], q[:n - L]) if d is None else d
    C = np.full((len(uzak), n - L + 1), np.nan, np.float32)
    for r, k in zip(C, uzak):
        a, b = max(0, -k), min(n - L + 1, n - L - k)    # s + k, d içinde olmalı
        if b > a:
            r[a:b] = d[a + k:b + k]
    v = np.isfinite(C)
    return (np.where(v, C, 0).sum(0) + 5 * onsel) / (v.sum(0) + 5)


def ara(q, enaz=.8, encok=8.0, ideal=3.2, yasak=(), agirlik=None, adet=3, aralik=None, vurus=None):
    """En iyi döngüler: [{'bas','son','dikis','puan'}], q dizisine göreli.

    yasak: içinden geçilmeyecek kareler. agirlik: kare başına 0-1 uygunluk (yüz var mı vb.).
    aralik: (bas_min, bas_max, son_min, son_max) ile sınırlama. vurus: müzik vuruşunun kaç kare sürdüğü;
    birbirine yakın döngülerden vuruşa oturanı öne geçer.
    """
    n = len(q)
    Lmin, Lmax = max(6, int(enaz * FH)), min(n - 1, int(encok * FH))
    if Lmax < Lmin:
        return []
    top = np.concatenate([[0], np.cumsum(agirlik if agirlik is not None else np.ones(n))])
    yk = np.zeros(n + 1)
    for y in yasak:
        if 0 < y < n:
            yk[y] = 1
    yk = np.cumsum(yk)                                 # yk[i] = i ve öncesindeki yasak sayısı
    ard = fark(q[1:], q[:-1])
    har = np.concatenate([[0], np.cumsum(ard)])
    genel = float(ard.mean()) + 1e-3
    R, H = [], []
    onsel = .5 * float(fark(q[n // 2:], q[:n - n // 2]).mean())
    adim = 1 if Lmax - Lmin < 260 and n < 700 else 2
    for L in range(Lmin, Lmax + 1, adim):
        d = fark(q[L:], q[:n - L])
        C = dikis_haritasi(q, L, d)
        s = np.arange(n - L + 1)
        uy = (top[s + L] - top[s]) / L
        hz = np.clip((har[s + L - 1] - har[s]) / (L - 1) / genel, 0, 1)     # hareketsiz parçayı seçme
        p = np.exp(-np.nan_to_num(C, nan=99.0) / 6.0) * (.35 + .65 * uzunluk_puani(L / FH, ideal)) * (.25 + .75 * uy) * (.55 + .45 * hz)
        if vurus and ritim.sapma(vurus, L) <= .75:
            p *= 1.06
        p[yk[s + L - 1] - yk[s] > 0] = -1
        if aralik:
            a0, a1, b0, b1 = aralik
            p[(s < a0) | (s > a1) | (s + L < b0) | (s + L > b1)] = -1
        H.append((L, C, p, ritim_haritasi(q, L, onsel, d)))
    # sürekli değişen arka plan (ışın, konfeti) her uzunluğa aynı farkı ekler; ondan fazlası ritim aksamasıdır
    gurultu = min(float(r.min()) for _, _, _, r in H)
    for L, C, p, r in H:
        p = np.where(p > 0, p * np.exp(-(r - gurultu) / 8.0), -1)
        for i in np.argsort(-p)[:3]:
            if p[i] > 0:
                R.append((float(p[i]), int(i), int(i + L), float(C[i])))
    R.sort(reverse=True)
    sec = []
    for p, a, b, c in R:
        if all(min(b, y["son"]) - max(a, y["bas"]) < .35 * min(b - a, y["son"] - y["bas"]) for y in sec):
            sec.append({"bas": a, "son": b, "dikis": round(c, 2), "puan": p})
            if len(sec) >= adet:
                break
    return sec


def vurusta(q, bas, son, vurus, enaz=18):
    """[bas, son) uzunluğuna yakın vuruş katlarının her biri için dikişi en az olan yer: [{'bas','son','dikis','kat'}]"""
    kucuk, R = int(np.ceil(enaz / vurus)), []                  # bundan azı göze takılma gibi gelir
    k0 = max(kucuk, round((son - bas) / vurus))
    for k in sorted({max(kucuk, k0 - 1), k0, k0 + 1}):
        L = round(k * vurus)
        if L >= len(q):
            continue
        C = np.nan_to_num(dikis_haritasi(q, L), nan=99.0)
        a, b = max(0, int(bas - vurus)), min(len(C), int(bas + vurus) + 1)
        if b > a:
            # dikişler eşitse kullanıcının seçtiği yere yakın kal
            i = a + int((C[a:b] + .03 * np.abs(np.arange(a, b) - bas)).argmin())
            R.append({"bas": i, "son": i + L, "dikis": round(float(C[i]), 2), "kat": k})
    return sorted(R, key=lambda r: abs(r["kat"] - k0))


def tipik_hareket(q):
    return float(fark(q[1:], q[:-1]).mean()) if len(q) > 1 else 0.0


def kusursuz_mu(dikis, tipik):
    """Dikişteki fark, zaten olan hareketten ayırt edilemiyorsa göz görmez."""
    return dikis <= max(3.2, min(8.0, .8 * tipik))


def kamera(kareler):
    """Sahne boyunca net kamera hareketi: (kayma, ölçek). Zıplama net kayma üretmez."""
    G = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in kareler[::5]]
    if len(G) < 3:
        return 0.0, 1.0
    h, w = G[0].shape
    M = np.eye(3)
    kota = 0
    for a, b in zip(G, G[1:]):
        p = cv2.goodFeaturesToTrack(a, 120, .02, 5)
        if p is None or len(p) < 12:
            continue
        r, st, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, winSize=(15, 15), maxLevel=2)
        m = st.ravel() == 1
        if m.sum() < 10:
            continue
        A, ic = cv2.estimateAffinePartial2D(p[m], r[m], method=cv2.RANSAC, ransacReprojThreshold=1.2)
        if A is None or ic.mean() < .4:
            continue
        kota += 1
        M = np.vstack([A, [0, 0, 1]]) @ M
    if kota < len(G) * .4:
        return 0.0, 1.0
    olcek = float(np.hypot(M[0, 0], M[1, 0]))
    m = M @ np.array([w / 2, h / 2, 1])
    return float(np.hypot(m[0] - w / 2, m[1] - h / 2) / w), olcek


def bitis_sec(uzunluk, dikis, tipik, suruklenme):
    """(mod, geçiş karesi) önerisi. suruklenme: kamera kayıyor ya da yakınlaşıyor mu."""
    if kusursuz_mu(dikis, tipik):
        return "loop", 0
    if dikis <= 14 or suruklenme:
        return "gecis", 7 if dikis <= 9 else 10
    if uzunluk <= 2.6 * FH:
        return "bumerang", 0
    return "gecis", 12


def plan(bas, son, mod, gecis=0, hiz=1.0, alt=0, ust=10 ** 9):
    """Çıktı kareleri: [(i, j, w)] -> kare = i*(1-w) + j*w. alt/ust: sahnenin dışına taşma sınırı."""
    n = son - bas
    A = [(i, i, 0.0) for i in range(bas, son)]
    if mod == "bumerang" and n > 2:
        A += [(i, i, 0.0) for i in range(son - 2, bas, -1)]
    elif mod == "gecis" and n > 4:
        g = max(1, min(int(gecis) or 8, n // 3))
        on, arka = min(g, bas - alt), min(g, ust - son)
        if on >= arka and on >= min(3, g):              # son kareler, baştan önceki karelere erir
            for k in range(on):
                w = (k + 1) / (on + 1)
                A[n - on + k] = (son - on + k, bas - on + k, w)
        elif arka >= min(3, g):                         # ilk kareler, sondan sonraki karelerden erir
            for k in range(arka):
                w = 1 - (k + 1) / (arka + 1)
                A[k] = (bas + k, son + k, w)
        else:                                           # dışarıda kare yok: aralığın içinden ye
            for k in range(g):
                w = (k + 1) / (g + 1)
                A[n - g + k] = (son - g + k, bas + k, w)
            A = A[g:]
    if hiz and abs(hiz - 1) > 1e-3:
        ad = max(2, int(round(len(A) / hiz)))
        A = [A[min(len(A) - 1, int(k * hiz))] for k in range(ad)]
    return A
