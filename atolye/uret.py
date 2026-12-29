"""Önizleme (WebP) ve tam kalite GIF üretimi."""
import subprocess
import threading
from pathlib import Path

import cv2
import numpy as np

from . import dongu, netlik, video, yuz
from .ayar import KARE_HIZI as FH, arac, yerine_koy


def kutular(a, adimlar, b):
    """Gereken her kare için kırpma kutusunun sol üst köşesi: {kare: (x, y)}."""
    k = a["kutu"]
    N = sorted({i for i, _, _ in adimlar} | {j for _, j, _ in adimlar})
    if not a.get("takip") or len(a.get("iz") or []) < 2:
        return {i: (k["x"], k["y"]) for i in N}
    ilk, son = min(N[0], a["bas"]), max(N[-1] + 1, a["son"])     # seyrek okumada uç kareler listede olmayabilir
    kisi = {"k": [(i, (x, y, x, y), None, 1) for i, x, y in a["iz"]]}
    p = yuz.yol(kisi, ilk, son) * [b["en"], b["boy"]]
    bas, bit = a["bas"] - ilk, a["son"] - 1 - ilk
    m = np.median(p[bas:bit + 1], 0)
    d = p - m
    if a["mod"] == "loop" and bit > bas:                # döngü kapanırken kadraj sıçramasın
        t = np.clip((np.arange(len(d)) - bas) / (bit - bas), 0, 1)[:, None]
        d = d - t * (d[bit] - d[bas])
    X = np.clip(k["x"] + d[:, 0], 0, b["en"] - k["w"])
    Y = np.clip(k["y"] + d[:, 1], 0, b["boy"] - k["h"])
    return {i: (int(round(X[i - ilk])), int(round(Y[i - ilk]))) for i in N}


def genis_yer(k, x, y, g, alan):
    """Kadrajın yüzde g genişletilmiş hâli: (videoda kalan bölüm (x, y, w, h), dışarı taşan paylar (üst, alt, sol, sağ; 0-1))."""
    w, h = k["w"] * (1 + g / 100), k["h"] * (1 + g / 100)
    X, Y = x - (w - k["w"]) / 2, y - (h - k["h"]) / 2
    # kullanıcı kadrajı siyah şeride taşırdıysa o bölüm de görüntüden sayılır
    ax, ay, bx, by = min(alan[0], x), min(alan[1], y), max(alan[2], x + k["w"]), max(alan[3], y + k["h"])
    x0, y0, x1, y1 = (int(round(v)) for v in (max(X, ax), max(Y, ay), min(X + w, bx), min(Y + h, by)))
    # yalnız görüntünün gerçekten bittiği yanda pay olur; yarım piksellik yuvarlama dolgu sayılmaz
    pay = (y0 - Y) / h * (Y < ay), (Y + h - y1) / h * (Y + h > by), (x0 - X) / w * (X < ax), (X + w - x1) / w * (X + w > bx)
    return (x0, y0, x1 - x0, y1 - y0), tuple(max(0.0, v) for v in pay)


def dolgu(f, pay):
    """Videonun yetmediği kenarları, görüntünün aynadaki devamını bulanıklaştırarak doldurur. pay: piksel (üst, alt, sol, sağ)."""
    if not any(pay):
        return f
    g = cv2.copyMakeBorder(f, *pay, cv2.BORDER_REFLECT_101)
    H, W = g.shape[:2]
    k = cv2.GaussianBlur(cv2.resize(g, (max(2, W // 4), max(2, H // 4)), interpolation=cv2.INTER_AREA), (0, 0), max(H, W) / 100)
    bul = cv2.resize(k, (W, H), interpolation=cv2.INTER_LINEAR).astype(np.float32)

    def gecis(n, a, b):                                 # görüntünün içinde 1, kenarına doğru yumuşakça 0
        e, m = max(6, max(H, W) // 24), np.ones(n, np.float32)
        r = np.arange(1, e + 1, dtype=np.float32) / (e + 1)
        r = r * r * (3 - 2 * r)
        if a:
            m[:a], m[a:a + e] = 0, r[:max(0, n - a)]
        if b:
            m[n - b:] = 0
            m[n - b - e:n - b] = np.minimum(m[n - b - e:n - b], r[::-1])
        return m
    m = (gecis(H, pay[0], pay[1])[:, None] * gecis(W, pay[2], pay[3])[None])[..., None]
    return (g * m + bul * (1 - m) + .5).astype(np.uint8)


def adimlari(a, seyrek=1):
    s = a.get("sinir") or [0, 10 ** 9]
    A = dongu.plan(a["bas"], a["son"], a["mod"], a.get("gecis", 0), a.get("hiz", 1.0), s[0], s[1])
    return A[::seyrek]


def parcalari(a):
    """Klibi oluşturan tek sahnelik klipler: montajda her sahne, öbürlerinde klibin kendisi."""
    if not a.get("parcalar"):
        return [a]
    return [{"tur": a["tur"], "mod": "duz", "gecis": 0, "hiz": a["hiz"], "yuz": a.get("yuz"), **x,
             "ayna": bool(x.get("ayna")) != bool(a.get("ayna"))} for x in a["parcalar"]]


def kurgula(a, b, boy, oku, seyrek=1, iptal=None, artir=None, ilerleme=None):
    """Çıktı karelerini üretir. oku(bas, adet, (x, y, w, h)) tam boy koordinatla kırpılmış kare verir."""
    if a.get("parcalar"):
        P = parcalari(a)
        return np.concatenate([kurgula(x, b, boy, oku, seyrek, iptal, artir, ilerleme and (lambda o, i=i: ilerleme((i + o) / len(P))))
                               for i, x in enumerate(P)])
    A = adimlari(a, seyrek)
    K = kutular(a, A, b)
    N = sorted(K)
    k, g_ = a["kutu"], a.get("genis") or 0
    if g_:
        G = {i: genis_yer(k, *K[i], g_, a.get("alan") or (0, 0, b["en"], b["boy"])) for i in N}
    else:
        G = {i: ((*K[i], k["w"], k["h"]), (0, 0, 0, 0)) for i in N}
    x0, y0 = min(G[i][0][0] for i in N), min(G[i][0][1] for i in N)
    x1, y1 = max(G[i][0][0] + G[i][0][2] for i in N), max(G[i][0][1] + G[i][0][3] for i in N)
    x0, y0 = x0 - x0 % 2, y0 - y0 % 2
    x1, y1 = min(b["en"], x1 + (x1 - x0) % 2), min(b["boy"], y1 + (y1 - y0) % 2)
    tam = (x0, y0, (x1 - x0) // 2 * 2, (y1 - y0) // 2 * 2)
    ist, F = set(N), {}
    for i, f in enumerate(oku(N[0], N[-1] - N[0] + 1, tam), N[0]):
        if iptal and iptal.is_set():
            raise video.Iptal()
        if i in ist:
            o = f.shape[1] / tam[2]                     # vekilden okunuyorsa ölçek < 1
            (kx, ky, kw, kh), p = G[i]
            x, y = int(round((kx - x0) * o)), int(round((ky - y0) * o))
            w, h = max(2, int(round(kw * o))), max(2, int(round(kh * o)))
            g = f[y:y + h, x:x + w]
            pay = tuple(int(round(v * n)) for v, n in zip(p, (boy[1], boy[1], boy[0], boy[0])))
            ic = boy[0] - pay[2] - pay[3], boy[1] - pay[0] - pay[1]
            F[i] = dolgu(artir(g, ic) if artir else cv2.resize(g, ic, interpolation=cv2.INTER_AREA if g.shape[1] >= ic[0] else cv2.INTER_CUBIC), pay)
            if ilerleme:
                ilerleme(len(F) / len(ist))
    if not F:
        raise video.VideoHatasi("Bu aralıkta kare okunamadı.")
    enson = max(F)
    al = lambda i: F[i] if i in F else F[min(enson, max(min(F), i))]
    C = []
    for i, j, w in A:
        f = al(i) if w <= 0 else cv2.addWeighted(al(i), 1 - w, al(j), w, 0)
        C.append(f[:, ::-1] if a.get("ayna") else f)
    return np.ascontiguousarray(np.stack(C))


def vekil_okur(vekil, b):
    ve, vb = video.vekil_boyut(b)

    def oku(bas, adet, t):
        x, y, w, h = t
        o = ve / b["en"]
        X, Y = int(x * o), int(y * o)
        W, H = min(ve - X, max(2, int(round(w * o)))), min(vb - Y, max(2, int(round(h * o))))
        for f in video.vekil_kareler(vekil, bas, bas + adet, ve, vb):
            yield f[Y:Y + H, X:X + W]
    return oku


def _ffmpeg(komut, veri, iptal=None):
    if iptal and iptal.is_set():
        raise video.Iptal()
    kod, o, e = video.calistir(komut, veri)
    if kod:
        raise video.VideoHatasi("ffmpeg hatası: " + e.strip()[-200:])
    return o


def onizleme(a, b, vekil, hedef: Path, ayar):
    """Izgarada dönen küçük animasyon. Tam üretimle aynı kurguyu kullanır."""
    boy = (240, 240) if a["tur"] == "pp" else (560, int(560 * ayar["banner_boy"] / ayar["banner_en"]) // 2 * 2)
    C = kurgula(a, b, boy, vekil_okur(vekil, b), seyrek=2)
    gec = hedef.with_suffix(f".{threading.get_ident()}.webp")
    try:
        _ffmpeg([arac("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{boy[0]}x{boy[1]}",
                 # -quality bu kodlayıcıda etkisiz, -q:v işler; libwebp_anim ise son kareyi düşürüyor
                 "-r", str(FH / 2), "-i", "-", "-c:v", "libwebp", "-pix_fmt", "yuv420p", "-q:v", "82", "-compression_level", "2",
                 "-loop", "0", str(gec)], C.tobytes())
        yerine_koy(gec, hedef)
    finally:
        gec.unlink(missing_ok=True)
    return C


def cok_tonlu(C):
    """Yumuşak geçişli (fotoğrafımsı) görüntü mü? Düz renkli çizimde titretme çirkin durur."""
    x = C[:: max(1, len(C) // 4)][:, ::3, ::3] >> 4
    k = (x[..., 0].astype(np.int32) << 8) | (x[..., 1].astype(np.int32) << 4) | x[..., 2]
    s = np.sort(np.bincount(k.ravel(), minlength=4096))[::-1]
    return int(np.searchsorted(np.cumsum(s), .985 * s.sum())) > 230


def gif_yaz(C, hedef: Path, fps, azami_mb, iptal=None):
    """Boyut sınırına uyan en iyi GIF. Önce kare hızını, sonra boyutu düşürür. (fps, mb, (en, boy))"""
    n, h, w = C.shape[:3]
    veri = memoryview(np.ascontiguousarray(C)).cast("B")        # kopyalamadan: uzun klipte yüzlerce MB
    tit = "bayer:bayer_scale=3" if cok_tonlu(C) else "none"
    gec = hedef.with_suffix(".yarim.gif")
    denemeler = [(f, 1.0) for f in (30, 20, 15) if f <= fps] or [(fps, 1.0)]
    if fps not in [d[0] for d in denemeler]:
        denemeler.insert(0, (fps, 1.0))
    denemeler += [(min(fps, 15), .85), (min(fps, 15), .72), (min(fps, 12), .6), (min(fps, 10), .5)]
    try:
        i = 0
        while True:
            f, o = denemeler[i]
            W, H = int(w * o) // 2 * 2, int(h * o) // 2 * 2
            sz = f"fps={f}" + ("" if o == 1 else f",scale={W}:{H}:flags=area")
            _ffmpeg([arac("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FH),
                     "-i", "-", "-filter_complex",
                     f"{sz},split[a][b];[a]palettegen=stats_mode=full[p];[b][p]paletteuse=dither={tit}:diff_mode=rectangle",
                     "-loop", "0", str(gec)], veri, iptal)
            mb = gec.stat().st_size / 1e6
            if mb <= azami_mb or i == len(denemeler) - 1:
                break
            # çok büyükse aradaki basamakları boşuna deneme
            i += 1
            while i < len(denemeler) - 1 and mb * (denemeler[i][0] / f) ** .55 * (denemeler[i][1] / o) ** 1.8 > azami_mb * 1.15:
                i += 1
        yerine_koy(gec, hedef)
    finally:
        gec.unlink(missing_ok=True)
    return f, round(mb, 2), (W, H)


def uret(a, b, kaynak, hedef: Path, ayar, iptal=None, duzey="kapali", ilerleme=None):
    """Tam kalite GIF. Dönen: bilgi sözlüğü ve kareler."""
    boy = (ayar["pp_boy"],) * 2 if a["tur"] == "pp" else (ayar["banner_en"], ayar["banner_boy"])
    C = kurgula(a, b, boy, lambda bas, adet, t: video.kaynak_kareler(kaynak, b, bas, adet, t, iptal), iptal=iptal,
                artir=netlik.Artirici(duzey) if duzey != "kapali" else None, ilerleme=ilerleme)
    f, mb, son = gif_yaz(C, hedef, ayar["fps"], ayar["azami_mb"], iptal)
    return {"fps": f, "mb": mb, "en": son[0], "boy": son[1], "sn": round(len(C) / FH, 2)}, C
