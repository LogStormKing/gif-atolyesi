"""Müziğin vuruşlarını bulur: döngü uzunluğu vuruşun katı olunca hareket müzikteki gibi akar.

Şarkının temposu sabit varsayılır (animasyon kliplerinde hemen hep öyledir); değilse güven düşük çıkar ve ritim kullanılmaz.
"""
import numpy as np

from . import video
from .ayar import KARE_HIZI as FH
from .ayar import arac

ORNEK, ADIM, PENCERE = 11025, 110, 512
GUVEN = 6.0                       # tempo tepesinin öbür tempolara üstünlüğü


def ses(yol):
    """Tek kanal ses (float32); ses yoksa boş dizi. Görüntüyle aynı sıfır anından başlar."""
    kod, o, _ = video.calistir([arac("ffmpeg"), "-v", "error", "-nostdin", "-i", str(yol), "-map", "0:a:0?", "-vn", "-ac", "1",
                                "-af", f"aresample={ORNEK}:async=1:first_pts=0", "-f", "f32le", "-"])
    return np.nan_to_num(np.frombuffer(o[:len(o) // 4 * 4], np.float32), posinf=0, neginf=0) if not kod else np.zeros(0, np.float32)


def vurgu(s):
    """Ses başlangıçlarının gücü: saniyede ~100 değer."""
    n = (len(s) - PENCERE) // ADIM
    if n < 300:
        return np.zeros(0, np.float32)
    pen = np.hanning(PENCERE).astype(np.float32)
    sinir = np.unique(np.geomspace(2, PENCERE // 2, 25).astype(int))
    B = []
    for a in range(0, n, 4000):                         # parça parça: uzun şarkıda bellek şişmesin
        i = np.arange(a, min(n, a + 4000))[:, None] * ADIM + np.arange(PENCERE)[None]
        g = np.abs(np.fft.rfft(s[i] * pen, axis=1))
        B.append(np.log1p(20 * np.add.reduceat(g, sinir[:-1], axis=1)))
    B = np.concatenate(B)
    v = np.r_[0, np.clip(np.diff(B, axis=0), 0, None).sum(1)]
    k = 101                                             # ağır ağır değişen seviye vuruş değildir
    v = v - np.convolve(np.pad(v, k // 2, mode="edge"), np.ones(k) / k, "valid")
    return (np.clip(v, 0, np.percentile(v, 99.5)) if v.any() else v).astype(np.float32)


def bul(yol):
    """{'bpm', 'vurus' (kare), 'ilk' (kare), 'guven'} ya da None."""
    s = ses(yol)
    if len(s) < 6 * ORNEK or float(np.abs(s).max()) < 1e-3:
        return None
    v = vurgu(s)
    if not v.any():
        return None
    v = v - v.mean()
    hiz = ORNEK / ADIM
    N = 1 << int(np.ceil(np.log2(len(v) * 8)))
    X = np.fft.rfft(v, N)
    g = np.abs(X)
    k = np.arange(int(70 / 60 / hiz * N), int(200 / 60 / hiz * N))
    en = lambda k: np.max([g[np.clip(k + d, 0, len(g) - 1)] for d in (-2, -1, 0, 1, 2)], 0)
    puan = g[k] + .6 * en(2 * k) + .35 * en(4 * k)
    bpm = k * hiz / N * 60
    puan = puan * np.exp(-.5 * (np.log2(bpm / 128) / .7) ** 2)
    i = int(puan.argmax())
    guven = float(puan[i] / (np.median(puan) + 1e-9))
    f = k[i] * hiz / N
    ilk = (-np.angle(X[k[i]]) / (2 * np.pi * f) + (PENCERE / 2) / ORNEK) % (1 / f)
    if guven < GUVEN:
        return None
    return {"bpm": round(float(f * 60), 1), "vurus": round(float(FH / f), 4), "ilk": round(float(ilk * FH), 2), "guven": round(guven, 1)}


def sapma(vurus, L):
    """L karelik döngünün en yakın vuruş katından uzaklığı (kare)."""
    return abs(L - max(1, round(L / vurus)) * vurus)
