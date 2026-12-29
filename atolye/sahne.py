"""Sahne ayırma.

Elle çizim animasyonlarda karakter ritimle zıplar; ardışık kare farkı her zıplamada kesim sanılır.
Bu yüzden soru şudur: yeni kareler, son 1,6 saniyedeki HERHANGİ bir kareye benziyor mu?
Zıplama eski bir poza döner, gerçek kesim dönmez.
"""
import cv2
import numpy as np

GERI = 48          # 1,6 sn
ILERI = 7


def tanim(kareler, en=32, boy=18):
    """Küçük ve hafif bulanık kareler: ince titreşim değil, düzen karşılaştırılır."""
    b = np.empty((len(kareler), boy, en, 3), np.float32)
    for i, f in enumerate(kareler):
        b[i] = cv2.GaussianBlur(cv2.resize(f, (en, boy), interpolation=cv2.INTER_AREA), (3, 3), 0)
    return b.reshape(len(kareler), -1)


def gecikme(q, enc=GERI):
    """G[d, i] = kare i ile i-d arasındaki ortalama fark (tanımsızsa inf)."""
    n = len(q)
    G = np.full((enc + 1, n), np.inf, np.float32)
    for d in range(1, min(enc, n - 1) + 1):
        G[d, d:] = np.abs(q[d:] - q[:-d]).mean(1)
    return G


def yenilik(G, geri=GERI, ileri=ILERI):
    """Y[i] = i'den başlayan karelerin, i'den önceki karelere en iyi benzerliği (büyük = yeni sahne)."""
    n = G.shape[1]
    par = []
    for j in range(ileri):
        # kare i+j'nin [i-geri+j, i) içindeki en yakın karesi -> gecikme j+1..geri
        m = np.full(n, np.inf, np.float32)
        enk = G[j + 1:].min(0)
        m[:n - j] = enk[j:]
        par.append(m)
    par = np.stack(par)
    par[~np.isfinite(par)] = np.nan
    par[:, 0] = 0                                      # ilk karenin öncesi yok
    return np.nan_to_num(np.nanpercentile(par, 35, axis=0), nan=0.0)


def kamera_aciklar(F, x, y, adim=2):
    """F[x] karesi kaydırılıp ölçeklenince F[y] elde ediliyor mu? Ediliyorsa kesim değil, kamera hareketidir."""
    M, sira = np.eye(3), [*range(x, y, adim), y]
    for i, j in zip(sira, sira[1:]):
        a, b = (cv2.cvtColor(F[k], cv2.COLOR_BGR2GRAY) for k in (i, j))
        p = cv2.goodFeaturesToTrack(a, 150, .01, 4)
        if p is None or len(p) < 12:
            return False
        r, st, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, winSize=(17, 17), maxLevel=3)
        m = st.ravel() == 1
        if m.sum() < 10:
            return False
        A, ic = cv2.estimateAffinePartial2D(p[m], r[m], method=cv2.RANSAC, ransacReprojThreshold=1.5)
        if A is None or ic.sum() < .45 * len(p) or not .7 < np.hypot(A[0, 0], A[1, 0]) < 1.4:
            return False
        M = np.vstack([A, [0, 0, 1]]) @ M
    h, w = F[x].shape[:2]
    v = cv2.warpAffine(np.ones((h, w), np.float32), M[:2], (w, h)) > .99
    if v.mean() < .4:
        return False
    f, g = (cv2.GaussianBlur(F[k], (0, 0), 1.6).astype(np.float32) for k in (x, y))
    kalan = float(np.abs(cv2.warpAffine(f, M[:2], (w, h)) - g).mean(2)[v].mean())
    ham = float(np.abs(f - g).mean(2)[v].mean())
    dolu = float(np.median(np.abs(g[v] - np.median(g[v], 0))))      # düz fon her hizaya uyar, kanıt sayılmaz
    return kalan < .4 * ham and kalan < 11 and dolu > 6


def surekli_hareket(q, Y, ard, i, son, bas, esik):
    """[i, son] bölgesi kesim değil de hiç durmayan hareketin (kayan arka plan) bir dalgası mı?

    Gerçek kesimde yenilik çevresine göre sıçrar; burada çevresi de aynı yüksekliktedir, hareket hiç
    durmaz ve öncesiyle sonrasının renkleri aynıdır.
    """
    n = len(q)
    cevre = np.concatenate([Y[max(bas + 8, i - 36):i], Y[son + 1:son + 37]])
    if len(cevre) < 20 or Y[i:son + 1].max() > 1.5 * float(np.median(cevre)) + 2 or ard[max(1, i - 2):son + 4].max() > 1.05 * esik:
        return False
    x, z = max(bas + 2, i - 15), min(n, son + 16)
    hiz = np.array([ard[k:k + 5].max() for k in range(x, z - 4)])
    once, sonra = q[max(bas + 1, i - 6):i], q[son + 1:son + 7]
    if len(hiz) < 20 or not len(once) or not len(sonra):
        return False
    az, cok = np.percentile(hiz, 10), np.percentile(hiz, 90)
    o = np.linspace(0, 1, 40)
    renk = np.abs(np.quantile(once.reshape(-1, 3), o, 0) - np.quantile(sonra.reshape(-1, 3), o, 0)).mean()
    return bool(az >= .5 * cok and az > 2.5 and renk < 6)


def kesimler(q, F=None, ayrinti=False):
    """Sahne başlangıç kareleri (0 dahil). F: küçük kareler; verilirse kamera hareketi kesim sayılmaz.

    ayrinti: (kesimler, yenilik, eşik, uçlar) döner. uçlar: {kesim: yumuşak geçişin başladığı kare}.
    """
    n = len(q)
    if n < 12:
        return ([0], np.zeros(n), 17.0, {}) if ayrinti else [0]
    G = gecikme(q)
    Y = yenilik(G)
    ard = np.where(np.isfinite(G[1]), G[1], 0)
    # koyu/soluk videoda farklar küçüktür, eşiği videonun kontrastına uydur
    esik = float(np.clip(0.30 * float(np.median(q.std(1))), 8.0, 17.0))
    K, uc = [0], {}
    i = 1
    while i < n:
        if Y[i] > esik:
            son = i
            while son + 1 < n and Y[son + 1] > esik:
                son += 1
            a, b = max(1, i - 2), min(n, son + 4)
            if surekli_hareket(q, Y, ard, i, son, K[-1], esik):
                a = b
            ilk = True
            # uzun bölge birkaç art arda kesim içerebilir
            while a < b:
                c = a + int(np.argmax(ard[a:min(b, a + 12)] * (Y[a:min(b, a + 12)] > esik * .6)))
                if c - K[-1] >= 4:
                    x, y = (c - 1, min(n - 1, c + 2)) if ard[c] >= .9 * esik else (max(K[-1], i - 4), min(n - 1, son + 6))
                    hafif = ard[c] < 2.2 * esik and Y[c] < 1.9 * esik and y - x < 60
                    if F is None or not hafif or not kamera_aciklar(F, x, y):
                        K.append(c)
                        if ilk and c - i > 3:           # sert kesimde bölge en çok 2 kare önce başlar; daha erkense geçiştir
                            uc[c] = i + 2
                        ilk = False
                # hemen ardından daha sert bir kesim geliyorsa atlama: iki çekim tek sahne sanılır
                sert = [k for k in range(c + 5, min(b, c + 12)) if ard[k] >= max(2 * esik, 1.2 * ard[c]) and Y[k] > esik * .6]
                a = sert[0] if sert else max(c + 8, a + 12)
            i = son + 1
        else:
            i += 1
    K = sorted(set(K))
    return (K, Y, esik, uc) if ayrinti else K


def kirp_kenar(q, a, b, enc=12, hareketli=False, sicrama=0.0):
    """Sahne kenarındaki geçiş/sızıntı karelerini atar.

    Gövdeye (kenardan uzak kareler) hiç benzemeyen kenar kareleri sahneye ait değildir. hareketli: görüntü hiç
    durmuyorsa kenar kareleri gövdeden zaten uzaktır; o zaman gövdenin kendi içindeki aynı uzaklık ölçü alınır.
    sicrama: kısa sahnede kenar, gövdeyle arasında bu kadar ani bir değişim varsa atılır (yakınlaşma sızıntı değildir).
    """
    n = b - a
    if n < 12:
        return a, b
    enc = min(enc, n // 4)
    S = q[a:b]
    adim = max(1, (n - 2 * enc) // 60)
    govde = S[enc:n - enc][::adim]
    ic = np.abs(govde[:, None] - govde[None]).mean(2)
    np.fill_diagonal(ic, np.inf)
    taban = max(5.0, 2.2 * float(np.median(ic.min(1))) + 3.0)
    ara = np.abs(np.arange(len(govde))[:, None] - np.arange(len(govde))[None]) * adim

    def esik(uzak):
        if not hareketli:
            return taban
        x = np.where(ara >= uzak, ic, np.inf).min(1)
        x = x[np.isfinite(x)]
        return max(taban, min(14.0, 1.3 * float(np.median(x)) + 1.5)) if len(x) >= 6 else taban
    uz = lambda k: float(np.abs(govde - S[k]).mean(1).min())
    x = 0
    for k in range(enc):
        if uz(k) > esik(enc - k):
            x = k + 1
    y = n
    for k in range(n - 1, n - 1 - enc, -1):
        if uz(k) > esik(k - (n - 1 - enc)):
            y = k
    if n < 24 and sicrama:
        ard = np.abs(S[1:] - S[:-1]).mean(1)                    # ard[k] = kare k ile k+1 arası
        if x and ard[x - 1:enc].max() < sicrama:
            x = 0
        if y < n and ard[n - 1 - enc:y].max() < sicrama:
            y = n
    return a + x, a + y


def sahneler(q, enaz=15, F=None):
    """[(bas, son)] listesi; son hariç."""
    K, Y, esik, uc = kesimler(q, F, True)
    S = []
    for a, b in zip(K, K[1:] + [len(q)]):
        b = max(a, min(b, uc.get(b, b)))
        a, b = kirp_kenar(q, a, b, hareketli=b - a > 12 and float(np.median(Y[a + 6:b])) > .45 * esik, sicrama=.8 * esik)
        if b - a >= enaz:
            S.append((a, b))
    return S


def serit(kareler, tavan=0.22):
    """Siyah şeritleri bulur: içerik kutusu (x0, y0, x1, y1), 0-1 arası."""
    ornek = kareler[::max(1, len(kareler) // 200)]
    enk = ornek.max(3).max(0).astype(np.float32) if len(ornek) < 3 else np.percentile(ornek.max(3), 96, axis=0)
    h, w = enk.shape
    satir, sutun = enk.max(1) < 26, enk.max(0) < 26

    def uc(v, n):
        a = 0
        while a < n and v[a]:
            a += 1
        b = 0
        while b < n and v[n - 1 - b]:
            b += 1
        # yalnızca iki yanda dengeli şeritler: karanlık gökyüzü şerit değildir
        if a and b and max(a, b) <= n * tavan * 1.6 and abs(a - b) <= max(2, n * .03):
            return (a + .5) / n, 1 - (b + .5) / n
        return 0.0, 1.0
    y0, y1 = uc(satir, h)
    x0, x1 = uc(sutun, w)
    return [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]
