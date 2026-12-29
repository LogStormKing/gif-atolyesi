"""Kesilen karelerin kalitesini artırır (Real-ESRGAN, ONNX): çizgileri netler, sıkıştırma lekelerini siler."""
import threading

import cv2
import numpy as np

from . import ekrankarti
from .ayar import KOK

DUZEY = {"kapali": "Kapalı", "hizli": "Hızlı", "guclu": "Güçlü"}
MODEL = KOK / "modeller"
DERINLIK = .3
AZAMI_ALAN = 440_000              # modele tek seferde girecek en büyük kare; çıktısı bunun 16 katı olur
KARO, PAY = 640, 16               # daha büyüğü üst üste binen karolara bölünür
_kilit = threading.Lock()
_oturum = {}


def _yukle(duzey):
    with _kilit:
        if duzey not in _oturum:
            try:
                _oturum[duzey] = ekrankarti.Model(MODEL / f"netlik_{duzey}.onnx")
            except Exception as e:
                print("Kalite modeli açılamadı:", e)
                _oturum[duzey] = None
        return _oturum[duzey]


def hazir(duzey):
    return duzey in DUZEY and duzey != "kapali" and _yukle(duzey) is not None


def etkin(p, ayar):
    """Bu videoda uygulanacak düzey: videoya özel seçim > piksel çizimde kapalı > genel ayar."""
    s = p.get("netlik") or ("kapali" if p.get("piksel") else ayar["netlik"])
    return s if s in DUZEY else "kapali"


class Artirici:
    """Kareleri sırayla işler. Bir öncekiyle aynı olan kareyi yeniden hesaplamaz: hem hızlı hem titremesiz."""

    def __init__(self, duzey):
        self.o = _yukle(duzey)
        if self.o is None:
            raise RuntimeError("Kalite artırma modeli yok ya da açılamadı. kur.bat'ı çalıştır.")
        self.son = None
        self.adim = lambda o: None      # çok karolu resimde her karodan sonra çağrılır (0-1)

    def _buyut(self, x):
        """BGR kare -> modelin 4 kat büyük çıktısı (0-1, RGB, kanal önde)."""
        return self.o(np.ascontiguousarray(x[:, :, ::-1].transpose(2, 0, 1)[None], np.float32) / 255)

    def _karolu(self, x, oran):
        """Büyük resim: küçültüp ayrıntı kaybetmek yerine karo karo işlenir. Çıktı 1, 2 ya da 4 kat büyük (0-1, BGR)."""
        h, w = x.shape[:2]
        kat = 1 if oran <= 1 else 2 if oran <= 2 else 4
        Y = np.empty((h * kat, w * kat, 3), np.float32)

        def uclar(n):                   # karoların başladığı yerler; hepsi aynı boyda olsun diye sonuncusu geri kayar
            return [0] if n <= KARO else [*range(0, n - KARO, KARO - 2 * PAY), n - KARO]
        yer = [(a, b) for a in uclar(h) for b in uclar(w)]
        for i, (a, b) in enumerate(yer):
            g = x[a:a + KARO, b:b + KARO]
            y = self._buyut(g).transpose(1, 2, 0)[:, :, ::-1]
            if kat < 4:
                y = cv2.resize(y, (g.shape[1] * kat, g.shape[0] * kat), interpolation=cv2.INTER_AREA)
            u, s = (PAY if a else 0), (PAY if b else 0)         # komşusunu görmeyen kenar atılır
            Y[(a + u) * kat:(a + g.shape[0]) * kat, (b + s) * kat:(b + g.shape[1]) * kat] = y[u * kat:, s * kat:]
            self.adim((i + 1) / len(yer))
        return Y

    def __call__(self, g, boy):
        en, yuk = boy
        if self.son and self.son[0].shape == g.shape and self.son[2] == boy and ayni(self.son[0], g):
            return self.son[1]
        o = min(1.0, en / g.shape[1])
        x = g if o >= .999 else cv2.resize(g, (max(8, round(g.shape[1] * o)), max(8, round(g.shape[0] * o))), interpolation=cv2.INTER_AREA)
        if x.shape[0] * x.shape[1] > AZAMI_ALAN:
            y = self._karolu(x, en / x.shape[1])
        else:
            y = self._buyut(x).transpose(1, 2, 0)[:, :, ::-1]
        y = cv2.resize(y, (en, yuk), interpolation=cv2.INTER_AREA if y.shape[1] >= en else cv2.INTER_CUBIC) * 255
        # modelin renk kayması: geniş alan rengi özgün kareden alınır
        k = (max(2, en // 24), max(2, yuk // 24))
        f = cv2.resize(x, k, interpolation=cv2.INTER_AREA).astype(np.float32) - cv2.resize(y, k, interpolation=cv2.INTER_AREA)
        y = np.clip(y + cv2.resize(f, (en, yuk), interpolation=cv2.INTER_LINEAR) + .5, 0, 255).astype(np.uint8)
        self.son = (g.copy(), y, boy)
        return y


def ayni(a, b):
    """İki kare gözle aynı mı? Küçük bir göz kırpma bile fark sayılsın diye bölge bölge bakılır."""
    f = np.abs(a.astype(np.int16) - b).astype(np.float32).mean(2)
    h, w = f.shape
    return float(cv2.resize(f, (max(1, w // 12), max(1, h // 12)), interpolation=cv2.INTER_AREA).max()) < 5.0


def piksel_tarzi(kareler):
    """Büyütülmüş piksel çizimi mi? Kenarlar düzenli bir ızgaraya oturuyorsa evet; model bu tarzı bozar.

    Yumuşak büyütülmüş (bulanık) videoda da zayıf bir ızgara olur; onda değişim ızgara çizgisinde
    toplanmaz, bu yüzden değişimin ne kadarının ızgarada olduğuna (derinlik) da bakılır.
    """
    T, D = [], []
    for g in kareler:
        y = cv2.cvtColor(g, cv2.COLOR_BGR2GRAY).astype(np.float32)
        t, de = [], []
        for e in (0, 1):
            d = np.minimum(np.abs(np.diff(y, axis=e)), 40).mean(1 - e)
            if len(d) < 64:
                return False
            ham, d = d, d - cv2.blur(d[None], (31, 1))[0]
            f = np.abs(np.fft.rfft(d * np.hanning(len(d)), 4 * len(d)))
            fr = np.fft.rfftfreq(4 * len(d))
            m = (fr > 1 / 9) & (fr < .48)
            t.append(float(f[m].max() / (np.median(f[m]) + 1e-6)))
            v = fr[m][f[m].argmax()]
            de.append(float(abs((ham * np.hanning(len(ham)) * np.exp(-2j * np.pi * v * np.arange(len(ham)))).sum())
                            / ((ham * np.hanning(len(ham))).sum() + 1e-6)))
        T.append(min(t))
        D.append(min(de))
    return bool(T) and float(np.median(T)) > 25 and float(np.median(D)) > DERINLIK
