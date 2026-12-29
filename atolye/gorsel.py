"""Hazır GIF ve resimlerin kalitesini artırma. Kare süreleri ve saydamlık korunur, özgün dosyaya dokunulmaz."""
from pathlib import Path

import cv2
import numpy as np

from . import aday, netlik, setler, uret, video, yuz
from .ayar import arac, yerine_koy

UZANTI = {".gif", ".webp", ".png", ".apng", ".jpg", ".jpeg", ".bmp"}
BOYUT = {"ayni": "Aynı boyut", "iki": "2 kat büyük", "pp": "pp", "yakin": "pp, yüze yakın", "banner": "Banner"}
AZAMI_KENAR = 1500
AZAMI_BAYT = 2_000_000_000        # açılmış karelerin bellekteki toplamı
KLASOR = "netlestirilen"


def _bgra(f):
    if f.dtype != np.uint8:
        f = (f >> 8).astype(np.uint8) if f.dtype == np.uint16 else np.clip(f * 255, 0, 255).astype(np.uint8)
    if f.ndim == 2 or f.shape[2] == 1:
        return cv2.cvtColor(f, cv2.COLOR_GRAY2BGRA)
    return f if f.shape[2] == 4 else cv2.cvtColor(f, cv2.COLOR_BGR2BGRA)


def kare_say(b):
    """Hareketli resmin (en, boy, kare) bilgisi, kareleri açmadan. Anlaşılmazsa None."""
    n = 0
    try:
        if b[:4] == b"GIF8":
            en, yuk = (int.from_bytes(b[i:i + 2], "little") for i in (6, 8))
            i = 13 + ((3 << ((b[10] & 7) + 1)) if b[10] & 0x80 else 0)
            while i < len(b) and b[i] in (0x21, 0x2C):
                if b[i] == 0x2C:
                    n, i = n + 1, i + 11 + ((3 << ((b[i + 9] & 7) + 1)) if b[i + 9] & 0x80 else 0)
                else:
                    i += 2
                while b[i]:
                    i += b[i] + 1
                i += 1
            return en, yuk, n
        if b[:4] == b"RIFF" and b[12:16] == b"VP8X":
            en, yuk = (int.from_bytes(b[i:i + 3], "little") + 1 for i in (24, 27))
            i = 12
            while i + 8 <= len(b):
                n += b[i:i + 4] == b"ANMF"
                k = int.from_bytes(b[i + 4:i + 8], "little")
                i += 8 + k + k % 2
            return en, yuk, max(1, n)
        if b[:4] == b"\x89PNG" and b[37:41] == b"acTL":
            return *(int.from_bytes(b[i:i + 4], "big") for i in (16, 20)), int.from_bytes(b[41:45], "big")
    except IndexError:                  # dosya yarım: açılabildiği kadarı açılır
        return (en, yuk, n) if n else None
    return None


def oku(yol):
    """(kareler BGRA, süreler ms)"""
    yol = Path(yol)
    if yol.suffix.lower() not in UZANTI:
        raise ValueError(f"Bu tür desteklenmiyor: {yol.suffix or 'uzantısız'}")
    ham = np.fromfile(yol, np.uint8)
    s = kare_say(ham.tobytes())
    if s and s[0] * s[1] * s[2] * 4 > AZAMI_BAYT:
        raise ValueError(f"Bu dosya çok büyük ({s[0]}×{s[1]}, {s[2]} kare), belleğe sığmaz.")
    K, S = [], []
    if yol.suffix.lower() in (".gif", ".webp", ".png", ".apng"):
        try:
            tamam, a = cv2.imdecodeanimation(ham) if len(ham) else (False, None)
            if tamam and len(a.frames) > 1:
                K, S = [_bgra(f) for f in a.frames], [int(s) for s in a.durations]
        except cv2.error:
            pass
    if not K:
        jpg = yol.suffix.lower() in (".jpg", ".jpeg")       # telefonun yan yazdığı fotoğraf düz okunsun
        f = cv2.imdecode(ham, cv2.IMREAD_COLOR if jpg else cv2.IMREAD_UNCHANGED) if len(ham) else None
        if f is None:
            raise ValueError("Dosya resim ya da GIF olarak okunamadı.")
        K, S = [_bgra(f)], [0]
    if min(K[0].shape[:2]) < 16:
        raise ValueError("Resim çok küçük.")
    return K, S


def hedef_boy(en, yuk, boyut, ayar):
    """(kırpılacak kutu, çıktı boyu)"""
    if boyut in ("pp", "yakin", "banner"):
        E, Y = (ayar["banner_en"], ayar["banner_boy"]) if boyut == "banner" else (ayar["pp_boy"],) * 2
        o = min(en / E, yuk / Y)
        w, h = min(en, round(E * o)), min(yuk, round(Y * o))
        return ((en - w) // 2, (yuk - h) // 2, w, h), (E, Y)
    o = min(2 if boyut == "iki" else 1, max(1, AZAMI_KENAR / max(en, yuk)))
    return (0, 0, en, yuk), (max(2, round(en * o)), max(2, round(yuk * o)))


def yuz_kutu(K, boyut, ayar):
    """Kırpılan boyutlarda kutuyu en büyük yüze göre yerleştirir: (kutu, yüz bulundu mu). Kırpma yoksa ikisi de None."""
    yuk, en = K[0].shape[:2]
    (x, y, w, h), _ = hedef_boy(en, yuk, boyut, ayar)
    if boyut != "yakin" and (boyut not in ("pp", "banner") or (w, h) == (en, yuk)):
        return None, None
    # modelin hazır olduğu boya sığdırılır: her resim boyu için yeniden hazırlanması saniyeler sürer
    o = min(640 / en, 384 / yuk)
    e, b = max(1, round(en * o)), max(1, round(yuk * o))
    B = {}
    for i in range(0, len(K), max(1, -(-len(K) // 8))):
        a = K[i][:, :, 3:].astype(np.float32) / 255
        g = np.full((384, 640, 3), 114, np.uint8)
        g[:b, :e] = cv2.resize((K[i][:, :, :3] * a + 114 * (1 - a)).astype(np.uint8), (e, b), interpolation=cv2.INTER_AREA if o < 1 else cv2.INTER_LINEAR)
        B[i] = [{**s, **{t: [min(1.0, v * k) for v, k in zip(s[t], (640 / e, 384 / b) * 2)] for t in ("yuz", "kafa")}} for s in yuz.kare_bul(g)]
    kisi = yuz.kisiler(B, 0, len(K))
    if not kisi:
        return None, False
    bilgi, alan = {"en": en, "boy": yuk}, (0, 0, en, yuk)
    if boyut == "banner":
        k = aday.banner_kutu(kisi, 0, len(K), bilgi, alan, w / h)
    else:
        k = aday.pp_kutu(kisi[0], 0, len(K), bilgi, alan, ayar)
    if boyut == "yakin":
        w = h = min(en, yuk, round(k["w"]))
    x, y = (round(min(max(0, k[p] + k[q] / 2 - s / 2), t - s)) for p, q, s, t in (("x", "w", w, en), ("y", "h", h, yuk)))
    return (x, y, w, h), True


def _doldur(f):
    """Saydam yerlere komşu rengi yayar; yoksa model kenarda siyah hâle çizer."""
    m = (f[:, :, 3] > 127).astype(np.float32)
    s = max(2.0, min(f.shape[:2]) / 40)
    p = cv2.GaussianBlur(m, (0, 0), s)
    y = cv2.GaussianBlur(f[:, :, :3].astype(np.float32) * m[..., None], (0, 0), s) / np.maximum(p, 1e-4)[..., None]
    y = np.where((p > 1e-3)[..., None], y, 127)
    return np.where(m[..., None] > 0, f[:, :, :3], np.clip(y, 0, 255)).astype(np.uint8)


def isle(K, boyut, duzey, ayar, iptal=None, ilerleme=None, kutu=None):
    """Kareleri kırpıp (kutu verilmemişse ortadan) büyütür ve netler."""
    orta, boy = hedef_boy(K[0].shape[1], K[0].shape[0], boyut, ayar)
    x, y, w, h = kutu or orta
    if len(K) * boy[0] * boy[1] * 4 > AZAMI_BAYT:
        raise ValueError("Bu GIF bu boyutta belleğe sığmaz. Daha küçük boyut seç.")
    alfa = any(int(f[y:y + h, x:x + w, 3].min()) < 250 for f in K)
    artir = netlik.Artirici(duzey) if duzey != "kapali" else None
    C = []

    def adim(o):                        # o: süren karenin ne kadarı bitti
        if iptal and iptal.is_set():
            raise video.Iptal()
        if ilerleme:
            ilerleme((len(C) + o) / len(K))
    if artir:
        artir.adim = adim               # büyük resim karo karo işlenir, o sırada da durdurulabilsin
    for f in K:
        adim(0)
        f = f[y:y + h, x:x + w]
        g = np.ascontiguousarray(_doldur(f) if alfa else f[:, :, :3])
        g = artir(g, boy) if artir else cv2.resize(g, boy, interpolation=cv2.INTER_AREA if w >= boy[0] else cv2.INTER_CUBIC)
        if alfa:
            g = np.dstack([g, cv2.resize(f[:, :, 3], boy, interpolation=cv2.INTER_AREA if w >= boy[0] else cv2.INTER_CUBIC)])
        C.append(g)
        if ilerleme:
            ilerleme(len(C) / len(K))
    return C


def gecikme_yaz(b: bytearray, S):
    """GIF'in kare sürelerini (saniyenin yüzde biri) yerinde değiştirir; kaç kare bulunduğunu döner."""
    def atla(i):
        while b[i]:
            i += b[i] + 1
        return i + 1
    i, n = 13 + ((3 << ((b[10] & 7) + 1)) if b[10] & 0x80 else 0), 0
    while i < len(b) and b[i] != 0x3B:
        if b[i] == 0x21:
            if b[i + 1] == 0xF9:
                if n < len(S):
                    b[i + 4:i + 6] = int(S[n]).to_bytes(2, "little")
                n += 1
            i = atla(i + 2)
        elif b[i] == 0x2C:
            i = atla(i + 11 + ((3 << ((b[i + 9] & 7) + 1)) if b[i + 9] & 0x80 else 0))
        else:
            raise ValueError("GIF yapısı beklenenden farklı.")
    return n


def yuzde_bir(S):
    """ms -> GIF birimi. Yuvarlama birikmesin diye toplam üzerinden gider; tarayıcı 2'den kısasını yavaşlatır."""
    t = np.round(np.cumsum([0, *(s if s > 0 else 100 for s in S)]) / 10).astype(int)
    return [int(min(65535, max(2, d))) for d in np.diff(t)]


def gif_yaz(C, S, hedef: Path, azami_mb, iptal=None):
    """Boyut sınırına uyan en iyi GIF: önce kare sayısını (akıcılık kalıyorsa), sonra boyutu düşürür. (mb, (en, boy), kare)"""
    h, w, kan = C[0].shape
    fps = 1000 * len(C) / max(1, sum(max(s, 20) for s in S))
    denemeler = [(1, 1.0), *([(2, 1.0)] if fps / 2 >= 11 else [])]
    denemeler += [(denemeler[-1][0], o) for o in (.85, .72, .6, .5, .4)]
    gec = hedef.with_suffix(".yarim.gif")
    tit = "bayer:bayer_scale=3" if uret.cok_tonlu(np.stack(C[::max(1, len(C) // 4)])[..., :3]) else "none"
    pal, kul = (":reserve_transparent=1", ":alpha_threshold=128") if kan == 4 else (":reserve_transparent=0", "")
    try:
        i = 0
        while True:
            her, o = denemeler[i]
            K, s = C[::her], [sum(S[k:k + her]) for k in range(0, len(S), her)]
            W, H = max(2, round(w * o)), max(2, round(h * o))
            sz = "null" if o == 1 else f"scale={W}:{H}:flags=area"
            uret._ffmpeg([arac("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra" if kan == 4 else "bgr24", "-s", f"{w}x{h}",
                          "-r", "25", "-i", "-", "-filter_complex",
                          f"{sz},split[a][b];[a]palettegen=stats_mode=full{pal}[p];[b][p]paletteuse=dither={tit}:diff_mode=rectangle{kul}",
                          "-fps_mode", "passthrough", "-loop", "0", str(gec)], np.stack(K).tobytes(), iptal)
            b = bytearray(gec.read_bytes())
            if len(b) <= azami_mb * 1e6 or i == len(denemeler) - 1:
                break
            i += 1
        if gecikme_yaz(b, yuzde_bir(s)) != len(K):
            raise ValueError("GIF kareleri eksik yazıldı.")
        gec.write_bytes(b)
        yerine_koy(gec, hedef)
    finally:
        gec.unlink(missing_ok=True)
    return round(len(b) / 1e6, 2), (W, H), len(K)


def netlestir(yol, klasor: Path, boyut, duzey, ayar, iptal=None, ilerleme=None):
    """Dosyanın netleştirilmiş kopyasını klasöre yazar; sonuç sözlüğü döner."""
    yol = Path(yol)
    K, S = oku(yol)
    ilk = K[0].shape
    kutu, yuzlu = yuz_kutu(K, boyut, ayar)
    C = isle(K, boyut, duzey, ayar, iptal, ilerleme, kutu)
    klasor.mkdir(parents=True, exist_ok=True)
    hedef = setler.essiz(klasor / f"{setler.temiz_ad(yol.stem) or 'gorsel'}_net{'.gif' if len(C) > 1 else '.png'}")
    if len(C) > 1:
        mb, (en, yuk), kare = gif_yaz(C, S, hedef, ayar["azami_mb"], iptal)
    else:
        b = cv2.imencode(".png", C[0])[1]
        gec = hedef.with_name(hedef.name + ".tmp")
        try:
            gec.write_bytes(b.tobytes())
            yerine_koy(gec, hedef)
        finally:
            gec.unlink(missing_ok=True)
        mb, en, yuk, kare = round(len(b) / 1e6, 2), C[0].shape[1], C[0].shape[0], 1
    return {"dosya": str(hedef), "ad": hedef.name, "mb": mb, "en": en, "boy": yuk, "kare": kare, "ilk_en": ilk[1], "ilk_boy": ilk[0],
            "yuz": yuzlu, "kucuk": kare < len(C) or (len(C) > 1 and en < C[0].shape[1])}
