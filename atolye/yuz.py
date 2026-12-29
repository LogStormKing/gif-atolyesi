"""Anime yüzü ve kafası bulma (ONNX), sahne içinde kişilere ayırma ve takip yolu."""
import threading

import cv2
import numpy as np

from . import ekrankarti
from .ayar import KARE_HIZI, KOK

ADIM = 6                          # saniyede 5 örnek
MODEL = KOK / "modeller"
_kilit = threading.Lock()
_oturum = None


def _yukle():
    """Modelleri bir kez açar; yoksa ya da açılamazsa None döner."""
    global _oturum
    with _kilit:
        if _oturum is not None:
            return _oturum or None
        try:
            _oturum = {ad: ekrankarti.Model(MODEL / f"{ad}.onnx", (384, 640)) for ad in ("yuz", "kafa")}     # en sık boy: 16:9
        except Exception as e:          # model yoksa uygulama yine çalışmalı
            _oturum = {}
            print("Yüz modeli açılamadı:", e)
        return _oturum or None


def durum(yukle=True):
    """Yüz modeli nerede çalışıyor: 'Dml', 'CUDA', 'CPU'; yoksa None. yukle=False iken beklemez, 'bekliyor' dönebilir."""
    o = _yukle() if yukle else _oturum
    return "bekliyor" if o is None and not yukle else o["yuz"].saglayici if o else None


def _nms(k, p, esik=0.5):
    sira, tut = np.argsort(-p), []
    alan = (k[:, 2] - k[:, 0]) * (k[:, 3] - k[:, 1])
    while len(sira):
        i, d = sira[0], sira[1:]
        tut.append(i)
        x0, y0 = np.maximum(k[i, :2], k[d, :2]).T
        x1, y1 = np.minimum(k[i, 2:], k[d, 2:]).T
        kes = np.clip(x1 - x0, 0, None) * np.clip(y1 - y0, 0, None)
        sira = d[kes / (alan[i] + alan[d] - kes + 1e-6) < esik]
    return tut


def bul(kare, ad, esik):
    """[(x0, y0, x1, y1, güven)] kare pikselinde."""
    o = _yukle()
    if not o:
        return []
    h, w = kare.shape[:2]
    H, W = -(-h // 32) * 32, -(-w // 32) * 32
    g = np.full((H, W, 3), 114, np.uint8)
    g[:h, :w] = kare
    x = (g[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255)
    c = o[ad](x)
    p = c[4:].max(0)
    m = p > esik
    if not m.any():
        return []
    k, p = c[:4, m].T, p[m]
    k = np.concatenate([k[:, :2] - k[:, 2:] / 2, k[:, :2] + k[:, 2:] / 2], 1)
    k[:, [0, 2]] = k[:, [0, 2]].clip(0, w)
    k[:, [1, 3]] = k[:, [1, 3]].clip(0, h)
    return [(*map(float, k[i]), float(p[i])) for i in _nms(k, p)]


def kare_bul(kare):
    """Yüzleri kafalarıyla eşler: [{'yuz': kutu, 'kafa': kutu, 'g': güven}] 0-1 arası."""
    h, w = kare.shape[:2]
    Y = bul(kare, "yuz", 0.30)
    K = bul(kare, "kafa", 0.35)
    boy = np.array([w, h, w, h], np.float32)
    S, kul = [], set()
    for y in Y:
        ya = (y[2] - y[0]) * (y[3] - y[1])
        en, eni = 0, None
        for i, k in enumerate(K):
            ix = max(0, min(y[2], k[2]) - max(y[0], k[0])) * max(0, min(y[3], k[3]) - max(y[1], k[1]))
            if i not in kul and ix / (ya + 1e-6) > max(.6, en):
                en, eni = ix / (ya + 1e-6), i
        if eni is None:
            yw, yh = y[2] - y[0], y[3] - y[1]
            k = (max(0, y[0] - .45 * yw), max(0, y[1] - .8 * yh), min(w, y[2] + .45 * yw), min(h, y[3] + .15 * yh))
        else:
            kul.add(eni)
            k = K[eni][:4]
        S.append({"yuz": (np.array(y[:4]) / boy).tolist(), "kafa": (np.array(k) / boy).tolist(), "g": y[4]})
    # yüzü görünmeyen (yan/arka) ama kesin kafa
    for i, k in enumerate(K):
        if i not in kul and k[4] > .6:
            kw, kh = k[2] - k[0], k[3] - k[1]
            y = (k[0] + .22 * kw, k[1] + .42 * kh, k[2] - .22 * kw, k[3] - .06 * kh)
            S.append({"yuz": (np.array(y) / boy).tolist(), "kafa": (np.array(k[:4]) / boy).tolist(), "g": k[4] * .6})
    return S


def merkez(k):
    return (k[0] + k[2]) / 2, (k[1] + k[3]) / 2


def kisiler(bulgu, a, b):
    """Sahnedeki bulguları kişilere ayırır.

    bulgu: {kare: [kare_bul çıktısı]}. Dönen: büyükten küçüğe
    [{'k': [(kare, yuz, kafa, g)], 'devam': oran, 'alan': .., 'g': ..}]
    """
    ornek = [i for i in sorted(bulgu) if a <= i < b]
    iz = []
    for i in ornek:
        bos = list(iz)
        for s in sorted(bulgu[i], key=lambda s: -s["g"]):
            mx, my = merkez(s["yuz"])
            bh = s["yuz"][3] - s["yuz"][1]
            en, sec = 1e9, None
            for t in bos:
                j, y, _, _ = t[-1]
                px, py = merkez(y)
                ph = y[3] - y[1]
                u = np.hypot((mx - px) * 1.6, my - py) / max(bh, ph, .02)
                oran = max(bh, ph) / max(min(bh, ph), 1e-3)
                if u < 1.3 + .25 * min(6, (i - j) / ADIM) and oran < 2.2 and u < en:
                    en, sec = u, t
            if sec is None:
                iz.append([(i, s["yuz"], s["kafa"], s["g"])])
            else:
                sec.append((i, s["yuz"], s["kafa"], s["g"]))
                bos = [t for t in bos if t is not sec]
    R = []
    for t in iz:
        devam = len(t) / max(1, len(ornek))
        if devam < .3 or (len(t) < 2 and len(ornek) > 3):
            continue
        yz = np.array([x[1] for x in t])
        R.append({"k": t, "devam": devam, "g": float(np.mean([x[3] for x in t])),
                  "boy": float(np.median(yz[:, 3] - yz[:, 1])),
                  "alan": float(np.median((yz[:, 2] - yz[:, 0]) * (yz[:, 3] - yz[:, 1])))})
    # kenardaki minik figürler ana karakterin önüne geçmesin
    R.sort(key=lambda r: -(r["alan"] ** .5) * r["devam"] * (.5 + r["g"]))
    return R


def kafa_resmi(kare, s):
    """Kafanın 24x24'lük küçük resmi: iki karede aynı çizim mi diye bakmak için."""
    h, w = kare.shape[:2]
    x0, y0, x1, y1 = (int(v * o) for v, o in zip(s["kafa"], (w, h, w, h)))
    p = kare[max(0, y0):max(y0 + 2, y1), max(0, x0):max(x0 + 2, x1)]
    return cv2.resize(p, (24, 24), interpolation=cv2.INTER_AREA) if p.size else None


def ayni_yer(s, t, yer=.8, boy=1.6):
    (ax, ay), (bx, by) = merkez(s["yuz"]), merkez(t["yuz"])
    ha, hb = s["yuz"][3] - s["yuz"][1], t["yuz"][3] - t["yuz"][1]
    return np.hypot((ax - bx) * 1.6, ay - by) <= yer * max(ha, hb) and max(ha, hb) <= boy * min(ha, hb)


def baska_renk(s, t, esik=16):
    """Saçı, teni belirgin başka renkte mi? Aynı kalıptan çizilmiş karakterleri ayırır."""
    if s.get("r") is None or t.get("r") is None:
        return False
    a, b = (cv2.cvtColor(x["r"].astype(np.float32) / 255, cv2.COLOR_BGR2LAB).reshape(-1, 3) for x in (s, t))
    if max(np.percentile(x[:, 0], 5) for x in (a, b)) > 60:     # koyu çizgiler de silinmiş: başka karakter değil, renkli parlama
        return False
    return float(np.hypot(*(a[:, 1:].mean(0) - b[:, 1:].mean(0)))) > esik


def ayni_kafa(s, t):
    """Aynı yerde, aynı büyüklükte ve aynı çizim mi? (arka plan değişse de)"""
    if not ayni_yer(s, t, .5, 1.35) or s.get("r") is None or t.get("r") is None:
        return False
    a, b = (x["r"].astype(np.float32).reshape(-1, 3) for x in (s, t))
    if np.abs(a.mean(0) - b.mean(0)).max() > 45:
        return False
    a, b = a - a.mean(0), b - b.mean(0)
    return float((a * b).sum() / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-6)) > .55 and not baska_renk(s, t)


def akislar(S, bulgu, n, enaz=30):
    """Karakter yerinde dururken arkası hızla değişen bölümler: [(bas, son)].

    Her arka plan değişimi kesim sayıldığından buralardan sahne çıkmaz. Yalnız sahnelerin arasında kalan boşluklara
    bakılır; uçlar örnek karelerin üstünde kaldığı için komşu sahne sızmaz. Yüz her örnekte yerinde olmalı; çizimin
    tutmadığı en çok iki örneğe (parlama, önünden geçen yazı) izin verilir; yerine başka karakter gelmişse akış biter.
    """
    ben = lambda f, x, y: any(f(s, t) for s in bulgu[x] for t in bulgu[y])
    R = []
    for a, b in zip([0, *(s[1] for s in S)], [*(s[0] for s in S), n]):
        X = [i for i in sorted(bulgu) if a <= i < b and bulgu[i]]
        i = 0
        while i < len(X):
            tut, j = [i], i
            while j + 1 < len(X) and X[j + 1] - X[j] <= 2 * ADIM and X[j + 1] - X[tut[-1]] <= 3 * ADIM and ben(ayni_yer, X[j], X[j + 1]):
                j += 1
                if any(ben(ayni_kafa, X[t], X[j]) for t in tut if X[j] - X[t] <= 3 * ADIM):
                    tut.append(j)
                else:
                    fark = [baska_renk(s, t) for s in bulgu[X[tut[-1]]] for t in bulgu[X[j]] if ayni_yer(s, t)]
                    if fark and all(fark):
                        break
            if X[tut[-1]] - X[i] >= enaz:
                R.append((X[i], X[tut[-1]] + 1))
            i = tut[-1] + 1
    return R


def akis_kirp(a, b, bulgu, F, bas_esik=45, kare_esik=65):
    """Akışın ucuna komşu çekimden sızmış kareleri atar: (bas, son). F: [a, b) kareleri.

    Aynı karakter komşu çekimde de aynı yerde durabiliyor. Uçtaki ADIM kare içinde hem baş hem karenin tamamı birden değişiyorsa
    ucun ötesi atılır. Yalnız biri yetmez: arka plan akışta zaten hep değişir, başın önünden de yazı geçebilir.
    """
    X = [i for i in sorted(bulgu) if a <= i < b and bulgu[i]]
    if len(X) < 2 or len(F) < b - a:
        return a, b
    h, w = F[0].shape[:2]
    K = np.array([max(bulgu[i], key=lambda s: s["g"])["kafa"] for i in X]) * [w, h, w, h]

    def bas_yeri(i):
        x0, y0, x1, y1 = (int(max(0, np.interp(i, X, K[:, e]))) for e in range(4))
        return F[i - a][y0:max(y0 + 2, y1), x0:max(x0 + 2, x1)]

    def fark(p, q):
        p, q = (cv2.resize(cv2.GaussianBlur(x, (0, 0), 1), (16, 16), interpolation=cv2.INTER_AREA).astype(np.float32) for x in (p, q))
        return float(np.abs(p - q).mean())

    def ani(i):                                         # i ile i+1 arasında kesim var mı
        return fark(bas_yeri(i), bas_yeri(i + 1)) > bas_esik and fark(F[i - a], F[i - a + 1]) > kare_esik
    x = next((i + 1 for i in range(a + ADIM - 1, a - 1, -1) if ani(i)), a)
    y = next((i + 1 for i in range(b - 1 - ADIM, b - 1) if ani(i)), b)
    return x, y


def dilim(kisi, a, b):
    """Kişinin [a, b) içindeki örnekleri."""
    k = [x for x in kisi["k"] if a <= x[0] < b]
    return k or kisi["k"]


def yol(kisi, a, b, duzle=0.5):
    """[a, b) için yumuşatılmış yüz merkezi yolu, (b-a, 2). Ritimli zıplamayı izlemez."""
    k = kisi["k"]
    t = np.array([x[0] for x in k], np.float32)
    m = np.array([merkez(x[1]) for x in k], np.float32)
    n = np.arange(a, b)
    s = int(max(1, duzle * KARE_HIZI))
    x = np.arange(-3 * s, 3 * s + 1)
    c = np.exp(-.5 * (x / s) ** 2)
    c /= c.sum()
    out = np.empty((len(n), 2), np.float32)
    for e in range(2):
        v = np.interp(n, t, m[:, e])
        out[:, e] = np.convolve(np.pad(v, 3 * s, mode="edge"), c, "valid")
    return out
