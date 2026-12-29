"""Sahnelerden pp ve banner adayları: kadraj, döngü, puan."""
import uuid

import cv2
import numpy as np

from . import dongu, sahne, yuz
from .ayar import KARE_HIZI as FH

AN_EN = 320                       # döngü aramada kullanılan kare genişliği
ENAZ_GENIS, AZAMI_GENIS_ONERI = 12, 30     # yüzde
BENZER = 3.0                      # küçük resimleri bundan az farklı iki adaydan yalnız iyisi işaretlenir


def yeni_id():
    return uuid.uuid4().hex[:10]


def oran(tur, ayar):
    return 1.0 if tur == "pp" else ayar["banner_en"] / ayar["banner_boy"]


def sigdir(x, y, w, h, alan):
    """Kutuyu oranını bozmadan alanın (x0, y0, x1, y1) içine sokar; çift sayılı piksel."""
    ax, ay, bx, by = alan
    k = min(1.0, (bx - ax) / w, (by - ay) / h)
    mx, my = x + w / 2, y + h / 2
    w, h = w * k, h * k
    x, y = min(max(mx - w / 2, ax), bx - w), min(max(my - h / 2, ay), by - h)
    return {"x": int(round(x)), "y": int(round(y)), "w": max(16, int(w) // 2 * 2), "h": max(16, int(h) // 2 * 2)}


def icerik(b, serit):
    return serit[0] * b["en"], serit[1] * b["boy"], serit[2] * b["en"], serit[3] * b["boy"]


def pp_istek(kisi, a, b_, b, ayar):
    """Kafanın daireye rahat sığacağı kare: (merkez x, merkez y, kenar). Videonun dışına taşabilir."""
    k = yuz.dilim(kisi, a, b_)
    Y = np.array([x[1] for x in k]) * np.array([b["en"], b["boy"]] * 2)
    K = np.array([x[2] for x in k]) * np.array([b["en"], b["boy"]] * 2)
    yx, yy = (Y[:, 0] + Y[:, 2]) / 2, (Y[:, 1] + Y[:, 3]) / 2
    kb = K[:, 3] - K[:, 1]
    ke = K[:, 2] - K[:, 0]
    # daire köşeleri yediği için kafadan geniş tutulur; zıplama payı eklenir
    sal = min(.35 * float(np.median(kb)), float(np.percentile(yy, 90) - np.percentile(yy, 10)))
    boy = max(1.24 * float(np.median(kb)) + sal, 1.16 * float(np.median(ke)), 2.3 * float(np.median(Y[:, 3] - Y[:, 1])))
    boy = max(boy, ayar["pp_boy"] * .45)
    return float(np.median(yx)), .5 * float(np.median((K[:, 1] + K[:, 3]) / 2)) + .5 * float(np.median(yy)), boy


def pp_kutu(kisi, a, b_, b, alan, ayar):
    mx, my, boy = pp_istek(kisi, a, b_, b, ayar)
    # yatay ortalama dikeyden önemli: yüz kenara yakınsa kutuyu taşırmak yerine küçült
    en_x = 2 * min(mx - alan[0], alan[2] - mx)
    if en_x < boy:
        boy = max(en_x, .72 * boy, ayar["pp_boy"] * .4)
    return sigdir(mx - boy / 2, my - boy / 2, boy, boy, alan)


def genis_oner(kisi, a, b_, b, kutu, ayar):
    """Kafa daireden taşıyor ve video daha geniş kesmeye yetmiyorsa kadraj yüzde kaç genişletilmeli; gerekmiyorsa 0."""
    g = round(100 * (pp_istek(kisi, a, b_, b, ayar)[2] / kutu["w"] - 1))
    return min(g, AZAMI_GENIS_ONERI) if g >= ENAZ_GENIS else 0


def banner_kutu(kisiler, a, b_, b, alan, orn, odak=None):
    w = alan[2] - alan[0]
    h = w / orn
    mx, my = (alan[0] + alan[2]) / 2, (alan[1] + alan[3]) / 2
    if kisiler:
        ana = kisiler[0]
        onemli = [p for p in kisiler if p["alan"] > .4 * ana["alan"]]
        K = np.array([np.median([x[2] for x in yuz.dilim(p, a, b_)], 0) for p in onemli]) * np.array([b["en"], b["boy"]] * 2)
        Y = np.array([np.median([x[1] for x in yuz.dilim(p, a, b_)], 0) for p in onemli]) * np.array([b["en"], b["boy"]] * 2)
        kb = float((K[0, 3] - K[0, 1]))
        if kb < .2 * h and len(onemli) == 1:            # karakter çok küçük kaldıysa biraz yakınlaş
            o = max(.62, kb / (.3 * h))
            w, h = w * o, h * o
        ust, alt = float(K[:, 1].min()), float(K[:, 3].max())
        if alt - ust < .92 * h:
            my = (ust + alt) / 2 + .06 * h              # kafa bandın biraz üstünde, gövde de görünsün
        else:
            # yakın plan: yüz bandın alt üçte ikisinde dursun (saç, kurdele ve yazılar üstte kalır)
            my = float(((Y[:, 1] + Y[:, 3]) / 2).mean()) - .14 * h
            my = max(my, float(Y[:, 3].max()) + .04 * h - h / 2)
            y0, y1 = float(Y[0, 1]), float(Y[0, 3])
            if y1 - y0 > 1.09 * h:                      # yüz banttan büyük, hepsi sığmaz: çene yerine gözler görünsün
                my = min(my, max(y0 + .12 * (y1 - y0) + h / 2, (y0 + y1) / 2))
        mx = float(((K[:, 0] + K[:, 2]) / 2).mean())
    elif odak:
        mx, my = odak
    return sigdir(mx - w / 2, my - h / 2, w, h, alan)


def odak_bul(P):
    """Yüz yoksa: hareket + renk doygunluğu + ayrıntı ağırlık merkezi (0-1)."""
    n = P[::max(1, len(P) // 24)]
    g = np.stack([cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in n]).astype(np.float32)
    har = np.abs(np.diff(g, axis=0)).mean(0) if len(g) > 1 else np.zeros_like(g[0])
    f = n[len(n) // 2]
    doy = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)[:, :, 1].astype(np.float32)
    ay = np.abs(cv2.Laplacian(g[len(g) // 2], cv2.CV_32F))
    e = sum(cv2.GaussianBlur(x, (0, 0), 9) / (x.mean() + 1) for x in (har, doy, ay))
    h, w = e.shape
    yy, xx = np.mgrid[0:h, 0:w]
    e = e * np.exp(-(((xx / w - .5) / .45) ** 2 + ((yy / h - .5) / .45) ** 2))
    e = np.where(e > np.percentile(e, 75), e, 0) + 1e-6
    return float((e * xx).sum() / e.sum() / w), float((e * yy).sum() / e.sum() / h)


def ic_kesim(q):
    """Kırpılmış alanda, sahne içinde ani ve geri dönmeyen değişimler (ifade değişimi, küçük kesim)."""
    n = len(q)
    if n < 30:
        return []
    G = sahne.gecikme(q)
    Y = sahne.yenilik(G)
    ard = np.where(np.isfinite(G[1]), G[1], 0)
    R, son = [], -99
    for i in range(4, n - 4):
        once = Y[max(1, i - 26):i - 3]
        taban = float(np.median(once)) if len(once) > 3 else 0
        if Y[i] > max(5.5, 2.4 * taban + 2) and i - son > 5:
            c = max(1, i - 2) + int(np.argmax(ard[max(1, i - 2):i + 6]))
            if ard[c] > 6:
                R.append(c)
                son = i
    return sorted(set(R))


def uygunluk(kisi, a, b_):
    """Kare başına 0-1: yüz var mı, kamera uzaklaşıp küçültmüş mü."""
    n = b_ - a
    u = np.zeros(n, np.float32)
    if not kisi:
        return np.ones(n, np.float32)
    enb = np.percentile([x[1][3] - x[1][1] for x in kisi["k"]], 80)
    for i, y, _, g in kisi["k"]:
        s = slice(max(0, i - a - yuz.ADIM // 2 - 1), max(0, i - a + yuz.ADIM // 2 + 2))
        u[s] = np.maximum(u[s], 1.0 if y[3] - y[1] > .7 * enb else .3)
    return u


def kayip(P, kisi, a, b_):
    """Karakterin kısa süre kaybolduğu kareler (boş sandalye, kararma): True dizisi.

    Yüz 5 karede bir aranır; arada kalan 2-4 karelik kayıpları yüz bölgesinin rengi ele verir.
    """
    n = b_ - a
    Y = np.zeros(n, bool)
    k = [x for x in kisi["k"] if a <= x[0] < b_]
    if len(k) < 3:
        return Y
    H, W = P.shape[1:3]
    t = np.array([x[0] - a for x in k])
    kut = np.stack([np.interp(np.arange(n), t, [x[1][e] for x in k]) for e in range(4)], 1)
    R = np.empty((n, 3), np.float32)
    for i, (x0, y0, x1, y1) in enumerate(kut):
        dx, dy = (x1 - x0) * .2, (y1 - y0) * .2
        p = P[i, int((y0 + dy) * H):max(int((y0 + dy) * H) + 2, int((y1 - dy) * H)),
              int((x0 + dx) * W):max(int((x0 + dx) * W) + 2, int((x1 - dx) * W))]
        R[i] = p.reshape(-1, 3).mean(0) if p.size else 0
    u = np.abs(R - np.median(R[t], 0)).max(1)
    kotu = u > max(26.0, 3.0 * float(np.median(u[t])) + 8)
    var = np.zeros(n, bool)
    var[t] = True
    i = 0
    while i < n:
        if not kotu[i]:
            i += 1
            continue
        j = i
        while j < n and kotu[j]:
            j += 1
        # yüz bulunmuşsa renk değişimi ışıktandır, kayıp değildir
        if not var[i:j].any() or (j - i <= 5 and var[i:j].sum() == 0):
            Y[i:j] = True
        i = j
    return Y


def kirpik(P, kutu, b, yolu=None):
    """AN_EN genişlikli karelerden kutuyu keser (takip yoluyla)."""
    o = P.shape[2] / b["en"]
    x, y, w, h = (kutu[k] * o for k in "xywh")
    W, H = P.shape[2], P.shape[1]
    w, h = max(4, int(round(w))), max(4, int(round(h)))
    if yolu is None:
        x, y = min(int(round(x)), W - w), min(int(round(y)), H - h)
        return P[:, max(0, y):y + h, max(0, x):x + w]
    m = np.median(yolu, 0)
    R = []
    for f, c in zip(P, yolu):
        xx = int(round(min(max(x + (c[0] - m[0]) * W, 0), max(0, W - w))))
        yy = int(round(min(max(y + (c[1] - m[1]) * H, 0), max(0, H - h))))
        R.append(f[yy:yy + h, xx:xx + w])
    return R


def netlik(P):
    g = cv2.cvtColor(P[len(P) // 2], cv2.COLOR_BGR2GRAY)
    return min(1.0, float(cv2.Laplacian(g, cv2.CV_32F).std()) / 22)


def puanla(tur, d, tipik, kisi, net, ayar, L):
    if d["mod"] == "gecis":                             # benzemeyen kareler birbirine erirken hayalet görünür
        m = .9 - .4 * min(1, d["dikis"] / 28)
    else:
        m = {"loop": 1.0, "bumerang": .68, "duz": .72}[d["mod"]]
    u = dongu.uzunluk_puani(L / FH, ayar["ideal_sn"])
    if d["mod"] == "loop":
        u = max(u, .45)                                 # kısa ama kusursuz döngü kabul
    p = .5 * m * (.4 + .6 * u)
    if kisi:
        b = min(1.0, kisi["boy"] / (.34 if tur == "pp" else .26))
        p += .22 * min(1, kisi["g"] / .75) * min(1, kisi["devam"] / .9) + .16 * b
    else:
        p += .06
    p += .12 * net
    if tipik < .16:                                     # neredeyse duran sahne
        p *= .6 + .4 * tipik / .16
    return int(round(100 * min(1, p)))


def sahne_adaylari(no, a, b_, P, bulgu, b, serit, ayar, yuzlu_video=True, parca="", vurus=None, akis=False):
    """[a, b_) sahnesi için aday listesi. P: sahnenin AN_EN genişlikli kareleri. parca: bölünmüş uzun sahnede ek ad.
    vurus: müzik vuruşunun kare olarak süresi (biliniyorsa). akis: karakter yerinde, arkası bilerek hızla değişiyor."""
    orta = P[len(P) // 2]
    if orta.mean() < 14 or orta.std() < 9 or (orta.mean() > 246 and orta.std() < 14):
        return []
    alan = icerik(b, serit)
    s2 = sahne.serit(P)                                 # yalnız bu sahnede şerit olabilir
    if (s2[2] - s2[0]) * (s2[3] - s2[1]) < .97:
        i2 = icerik(b, s2)
        alan = (max(alan[0], i2[0]), max(alan[1], i2[1]), min(alan[2], i2[2]), min(alan[3], i2[3]))
    kisi = yuz.kisiler(bulgu, a, b_)
    kay, olc = dongu.kamera(P)
    suruk = kay > .06 or abs(olc - 1) > .08
    isler = []
    if kisi:
        isler.append(("pp", kisi[0], ""))
        for j, k in enumerate(kisi[1:3], 2):
            if k["alan"] > .45 * kisi[0]["alan"] and k["devam"] > .6 and k["g"] > .45:
                isler.append(("pp", k, f"_kisi{j}"))
    elif not yuzlu_video:
        isler.append(("pp", None, ""))
    isler.append(("banner", kisi[0] if kisi else None, ""))
    odak = None if kisi else odak_bul(P)
    R = []
    for tur, k, ek in isler:
        def kutu_al(x, y):
            if tur == "banner":
                return banner_kutu(kisi, x, y, b, alan, oran(tur, ayar), odak and (odak[0] * b["en"], odak[1] * b["boy"]))
            if k:
                return pp_kutu(k, x, y, b, alan, ayar)
            z = min(alan[2] - alan[0], alan[3] - alan[1]) * .86
            return sigdir(odak[0] * b["en"] - z / 2, odak[1] * b["boy"] - z / 2, z, z, alan)
        kutu = kutu_al(a, b_)
        yolu, takip = None, False
        if tur == "pp" and k and len(k["k"]) >= 3:
            y = yuz.yol(k, a, b_)
            ac = np.ptp(y, 0) * [b["en"], b["boy"]]
            takip = bool(max(ac) > .13 * kutu["w"])
            yolu = y if takip else None
        q = dongu.tanim(kirpik(P, kutu, b, yolu), kutu["w"] / kutu["h"])
        yas = [] if akis else ic_kesim(sahne.tanim(kirpik(P, kutu, b, yolu), 24, 24 if tur == "pp" else 9))
        ag = uygunluk(k, a, b_)
        if k:
            yok = kayip(P, k, a, b_)
            ag[yok] = 0
            if yok.mean() < .5:
                yas = sorted(set(yas) | set(np.flatnonzero(yok).tolist()))
        if yolu is not None:                            # kenara dayanıp ortalanamayan kareler
            m = np.median(yolu, 0)
            gx = kutu["x"] + (yolu[:, 0] - m[0]) * b["en"]
            tasma = np.maximum(-gx, gx + kutu["w"] - b["en"])
            ag[tasma > .1 * kutu["w"]] *= .15
        adet = min(3, 1 + (b_ - a) // (9 * FH))
        D = dongu.ara(q, encok=ayar["azami_sn"], ideal=ayar["ideal_sn"], yasak=yas, agirlik=ag, adet=adet, vurus=vurus)
        tip = dongu.tipik_hareket(q)
        sec = []
        for d in D:
            d["mod"], d["gecis"] = dongu.bitis_sec(d["son"] - d["bas"], d["dikis"], tip, suruk)
            sec.append(d)
        # iyi döngü çıkmadıysa sahnenin en uygun uzun parçası
        uzunu = max([d["son"] - d["bas"] for d in sec if d["mod"] == "loop"], default=0)
        if uzunu < 1.1 * FH:
            sin = sorted({0, *yas, *(y + 1 for y in yas if ag[y] == 0), b_ - a})
            x, y = max(zip(sin, sin[1:]), key=lambda t: float(ag[t[0]:t[1]].sum()) + .01 * (t[1] - t[0]))
            hedef = int(min(ayar["azami_sn"], ayar["ideal_sn"] * 1.4) * FH)
            if y - x > hedef:                           # yüzün en sürekli göründüğü pencere
                c = np.convolve(ag[x:y], np.ones(hedef), "valid")
                x += int(np.argmax(c))
                y = x + hedef
            if y - x >= .5 * FH and not any(min(y, d["son"]) - max(x, d["bas"]) > .75 * max(y - x, d["son"] - d["bas"]) for d in sec):
                dk = float(dongu.fark(q[y - 1:y], q[x:x + 1])[0])
                m = ("bumerang", 0) if not suruk and y - x <= 2.6 * FH else ("gecis", 10)
                sec = [d for d in sec if d["mod"] == "loop"][:1]
                sec.append({"bas": x, "son": y, "dikis": round(dk, 2), "puan": .3, "mod": m[0], "gecis": m[1]})
        if akis:                                        # arka plan zaten kesmeyle değişiyor: geçiş ya da ileri-geri yakışmaz
            sec = [d for d in sec if d["mod"] == "loop"] or [{"bas": 0, "son": min(b_ - a, int(ayar["azami_sn"] * FH)), "mod": "duz", "gecis": 0,
                                                              "dikis": round(float(dongu.fark(q[-1:], q[:1])[0]), 2)}]
        # tek kadrajda birkaç poz ya da dans: sahnenin tamamı da güzel bir klip
        elif k and k["devam"] > .85 and not suruk and 1.8 * FH <= b_ - a <= ayar["azami_sn"] * FH and ag.mean() > .85:
            if not any(d["son"] - d["bas"] > min(2.2 * FH, .8 * (b_ - a)) for d in sec if d["mod"] != "bumerang"):
                dk = float(dongu.fark(q[-1:], q[:1])[0])
                enb = float(np.percentile(dongu.fark(q[1:], q[:-1]), 99))
                # içinde zaten bu kadar ani değişimler varsa başa dönüş de onlardan biri gibi durur
                sert = bool(yas) and dk <= 1.25 * enb
                sec.append({"bas": 0, "son": b_ - a, "dikis": round(dk, 2), "mod": "duz" if sert else "gecis",
                            "gecis": 0 if sert else 9, "tam": True})
        net, alan_ = netlik(P), [int(round(v)) for v in alan]
        for j, d in enumerate(sec):
            x, y = a + d["bas"], a + d["son"]
            if not takip and (k or tur == "banner"):
                kutu = kutu_al(x, y)                    # kadrajı seçilen parçaya göre yenile
            L = len(dongu.plan(x, y, d["mod"], d["gecis"], 1, a, b_))
            R.append({
                "id": yeni_id(), "tur": tur, "ad": f"sahne{no:02d}{parca}{ek}{'_tam' if d.get('tam') else '' if j == 0 else 'bcd'[j - 1]}",
                "sahne": no, "sinir": [a, b_], "bas": x, "son": y, "mod": d["mod"], "gecis": d["gecis"], "hiz": 1.0,
                "ayna": False, "kutu": dict(kutu), "takip": takip,
                "iz": [[i, *map(lambda v: round(v, 4), yuz.merkez(m_))] for i, m_, _, _ in k["k"]] if k else [],
                "dikis": d["dikis"], "tipik": round(tip, 2), "yuz": bool(k), "kamera": suruk,
                "puan": puanla(tur, d, tip, k, net, ayar, L), "secili": False, "elle": False, "genis": 0, "alan": alan_})
        # kafa daireye sığmıyorsa en iyisinin kenarı dolgulu, geniş bir eşi de sunulur
        if tur == "pp" and k and not akis:
            t = max((x for x in R if x["tur"] == tur and x["ad"].startswith(f"sahne{no:02d}{parca}{ek}")), key=lambda x: x["puan"], default=None)
            g = genis_oner(k, t["bas"], t["son"], b, t["kutu"], ayar) if t else 0
            if g:
                R.append({**t, "id": yeni_id(), "ad": t["ad"] + "_genis", "kutu": dict(t["kutu"]), "genis": g, "puan": max(0, t["puan"] - 1)})
    return R


def gorunurluk(bulgu, bas, son, kutu, b):
    """[bas, son) içindeki yüz örneklerinin kaçında kadrajda yüz var (0-1); örnek yoksa 1."""
    ornek = [i for i in bulgu if bas <= i < son]

    def var(s):
        x, y = merkez_px(s["yuz"], b)
        return kutu["x"] <= x <= kutu["x"] + kutu["w"] and kutu["y"] <= y <= kutu["y"] + kutu["h"]
    return sum(any(var(s) for s in bulgu[i]) for i in ornek) / len(ornek) if ornek else 1.0


def merkez_px(k, b):
    x, y = yuz.merkez(k)
    return x * b["en"], y * b["boy"]


def birlesikler(S, q, A, ayar, bulgu=None, b=None):
    """Araya giren parlama ya da yazı yüzünden bölünmüş çekimleri tek klip olarak da sunar (işaretsiz).

    Art arda iki sahne aynı kadraja dönüyorsa büyük olasılıkla tek çekimdir. S: sahneler, q: sahne.tanim.
    bulgu: yüz bulguları; aradaki boşlukta karakter uzun süre görünmüyorsa klip sunulmaz.
    """
    en, G = ayar["azami_sn"] * FH, []
    for i, (a, c) in enumerate(S):
        if G and i:
            x, y = S[i - 1]
            if a - y <= 24 and c - S[G[-1][0]][0] <= en:
                if float(np.abs(q[max(x, y - 30):y, None] - q[None, a:min(c, a + 30)]).mean(2).min()) <= 12:
                    G[-1].append(i)
                    continue
        G.append([i])
    R = []
    for g in G:
        a, c = S[g[0]][0], S[g[-1]][1]
        if len(g) < 2 or c - a < 1.8 * FH:
            continue
        for tur in ("pp", "banner"):
            X = [x for x in A if x["tur"] == tur and x["sahne"] - 1 in g and "_kisi" not in x["ad"] and (x["yuz"] or tur == "banner")]
            if not X:
                continue
            t = max(X, key=lambda x: x["puan"])
            # uçlardan en benzer iki kare: başa dönüş yumuşak olsun
            pay = max(1, (c - a) // 5)
            d = np.abs(q[a:a + pay, None] - q[None, c - pay:c]).mean(2)
            d = d + .12 * (np.arange(pay)[:, None] + np.arange(pay)[None, ::-1])
            s, e = np.unravel_index(int(d.argmin()), d.shape)
            if bulgu and t["yuz"] and gorunurluk(bulgu, a + int(s), c - pay + int(e) + 1, t["kutu"], b) < .75:
                continue
            R.append({**t, "id": yeni_id(), "ad": f"sahne{g[0] + 1:02d}_birlesik", "sahne": g[0] + 1, "sinir": [a, c],
                      "bas": a + int(s), "son": c - pay + int(e) + 1, "mod": "gecis", "gecis": 8, "takip": False,
                      "kutu": dict(t["kutu"]), "puan": int(min(60, t["puan"] - 5)), "secili": False, "birlesik": True})
    return R


def onerileri_isaretle(A, P_orta):
    """İyi puanlıları işaretler; neredeyse aynı görünenlerden yalnız en iyisini.

    P_orta: {aday: baş, orta ve son karenin küçük resimleri}. Üçü de tutmalı: aynı pozla başlayan iki sahne farklı sürebilir.
    """
    gor, genis = {"pp": [], "banner": []}, [x for x in A if x.get("genis")]
    for x in sorted((x for x in A if not x.get("genis")), key=lambda x: -x["puan"]):
        v = P_orta.get(x["id"])
        x["benzer"] = bool(v is not None and any(np.abs(v - u).reshape(len(v), -1).mean(1).max() < BENZER for u in gor[x["tur"]]))
        x["secili"] = x["puan"] >= (69 if x["yuz"] else 80) and not x["benzer"]
        if v is not None:
            gor[x["tur"]].append(v)
    for t in [x for x in A if x["ad"].endswith("_tam")]:
        ayni = [x for x in A if x["tur"] == t["tur"] and x is not t and x["sinir"] == t["sinir"]]
        if any(x["secili"] and x["mod"] == "loop" and x["son"] - x["bas"] > 1.7 * FH for x in ayni):
            t["secili"] = False                         # uzunca kusursuz döngü varken tamamı fazladan
        elif t["secili"] or t["puan"] >= 69:
            t["secili"] = True
            for x in ayni:
                if x["mod"] != "loop" and "_kisi" not in x["ad"]:
                    x["secili"] = False
    for g in genis:                                     # geniş eş, aslıyla birlikte işaretlenir
        g["benzer"], g["secili"] = False, any(x["secili"] for x in A if x["tur"] == g["tur"] and x["sahne"] == g["sahne"] and x["ad"] + "_genis" == g["ad"])


def kimlik_devret(eski, yeni):
    """Yeniden çözümlemede aynı ana denk gelen aday eski kimliğini alır.

    Böylece üretilmiş GIF'i ona bağlı kalır: yeniden üretilince üstüne yazılır, yanına _2 eklenmez.
    """
    C = []
    for x in yeni:
        for e in eski:
            if e["tur"] == x["tur"]:
                o = min(x["son"], e["son"]) - max(x["bas"], e["bas"])
                if o > 0:
                    C.append((o / max(x["son"] - x["bas"], e["son"] - e["bas"]) + .5 * (x["ad"] == e["ad"]), x, e))
    alan, veren = set(), set()
    for p, x, e in sorted(C, key=lambda c: -c[0]):
        if p > .6 and id(x) not in alan and e["id"] not in veren:
            alan.add(id(x))
            veren.add(e["id"])
            x["id"] = e["id"]


def oranla(a, ayar, b):
    """Boyut ayarı değiştiyse kadrajı yeni orana uydurur; yoksa görüntü esner."""
    o = oran(a["tur"], ayar)
    for x in (a, *(a.get("parcalar") or [])):
        k = x["kutu"]
        if abs(k["w"] / k["h"] / o - 1) > .03:
            w = max(32, (k["w"] * k["h"] * o) ** .5)
            x["kutu"] = sigdir(k["x"] + (k["w"] - w) / 2, k["y"] + (k["h"] - w / o) / 2, w, w / o, (0, 0, b["en"], b["boy"]))


def parca(a, sn):
    """Adayı montajın bir sahnesine çevirir. tam: sahnenin uzatılabileceği yer."""
    n = max(6, round(sn * FH))
    return {"ad": a["ad"], "bas": a["bas"], "son": min(a["son"], a["bas"] + n), "tam": [a["bas"], a["son"]], "sinir": list(a["sinir"]),
            "kutu": dict(a["kutu"]), "ayna": a["ayna"], "takip": a["takip"], "iz": a["iz"], "yuz": a["yuz"],
            "genis": a.get("genis") or 0, "alan": a.get("alan")}


def montaj(A, ad, sn):
    """Aynı türden adayları sırayla, sert kesmeyle birbirine bağlayan tek klip."""
    P = [parca(a, sn) for a in A]
    return {"id": yeni_id(), "tur": A[0]["tur"], "ad": ad, "sahne": 0, "sinir": list(P[0]["sinir"]), "bas": P[0]["bas"], "son": P[0]["son"],
            "mod": "duz", "gecis": 0, "hiz": 1.0, "ayna": False, "kutu": dict(P[0]["kutu"]), "takip": False, "iz": [], "dikis": 0, "tipik": 0,
            "yuz": all(a["yuz"] for a in A), "kamera": False, "puan": 0, "secili": True, "elle": True, "benzer": False, "parcalar": P}
