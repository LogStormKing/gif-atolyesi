"""Sahne ayırmanın kolay yanıldığı durumlar: kamera hareketi, kayan arka plan, yumuşak geçiş, kısa çekimler."""
import cv2
import numpy as np
import pytest
from conftest import video_yaz  # noqa: F401  (yol ayarı conftest'te)
from test_motor import aday_, ziplayan

from atolye import aday, sahne, yuz


def dokulu(tohum, h=300, w=500, renk=(200, 160, 120)):
    """Rastgele daire ve kutulardan oluşan, takip edilebilir dokulu resim."""
    r = np.random.default_rng(tohum)
    R = np.full((h, w, 3), renk, np.uint8)
    for _ in range(90):
        x, y = int(r.integers(0, w)), int(r.integers(0, h))
        c = tuple(int(v) for v in r.integers(0, 255, 3))
        if r.random() < .5:
            cv2.circle(R, (x, y), int(r.integers(5, 26)), c, -1)
        else:
            cv2.rectangle(R, (x, y), (x + int(r.integers(8, 44)), y + int(r.integers(8, 44))), c, -1)
    return R


def kamera(R, n, z0, z1, kay=0, h=90, w=160):
    """Resme z0'dan z1'e yakınlaşan (ve kayan) n karelik çekim."""
    H, W = R.shape[:2]
    F = np.empty((n, h, w, 3), np.uint8)
    for i in range(n):
        o = i / max(1, n - 1)
        z = z0 + (z1 - z0) * o
        kw, kh = w / z, h / z
        x, y = (W - kw) / 2 + kay * o, (H - kh) / 2
        M = np.float32([[z, 0, -x * z], [0, z, -y * z]])
        F[i] = cv2.warpAffine(R, M, (w, h), flags=cv2.INTER_AREA)
    return F


def sah(F):
    return sahne.sahneler(sahne.tanim(F), F=F)


def test_yakinlasan_kisa_cekim_kaybolmaz():
    """Hızlı yakınlaşmada her kare yenidir; eskiden çekim ortasından bölünüp iki yarısı da elenirdi."""
    orta = kamera(dokulu(5, 700, 1200, (90, 200, 210)), 24, .55, 1.5)
    F = np.concatenate([ziplayan(90, (240, 230, 220)), orta, ziplayan(90, (60, 90, 40))])
    S = sah(F)
    assert any(a <= 94 and b >= 110 for a, b in S), S
    assert not any(a < 88 and b > 92 or a < 112 and b > 116 for a, b in S), S


def puantiye(tohum, h=200, w=2400, adim=72):
    """Aynı renklerden oluşan, kayınca hep benzer kalan duvar kağıdı."""
    r, R = np.random.default_rng(tohum), np.full((h, w, 3), (225, 205, 235), np.uint8)
    renk = [(200, 90, 160), (90, 170, 230), (120, 60, 90)]
    for y in range(0, h + adim, adim):
        for x in range(0, w + adim, adim):
            cv2.circle(R, (x + int(r.integers(-6, 7)), y + int(r.integers(-6, 7))), int(r.integers(9, 17)), renk[int(r.integers(0, 3))], -1)
    return R


def test_surekli_kayan_arka_plan_bolunmez():
    """Durmadan kayan arka plan tek çekimdir."""
    F = kamera(puantiye(8), 120, .9, .9, kay=1000)
    F[:, 30:75, 60:100] = ziplayan(120, (240, 230, 220))[:, 30:75, 60:100]
    F = np.concatenate([ziplayan(60, (30, 30, 90)), F, ziplayan(60, (60, 160, 60))])
    S = sah(F)
    assert any(a <= 66 and b >= 172 for a, b in S), S


def test_arka_arkaya_iki_sert_kesim_ayri_bulunur():
    F = np.concatenate([ziplayan(60, (240, 230, 220)), kamera(dokulu(1), 9, 1, 1), kamera(dokulu(2, renk=(20, 60, 90)), 60, 1, 1)])
    S = sah(F)
    assert all(not (a < 60 < b) and not (a < 69 < b) for a, b in S), S
    assert len(S) == 2


def test_yumusak_gecis_iki_sahneye_de_sizmaz():
    A, B = ziplayan(80, (240, 230, 220)), kamera(dokulu(2, renk=(20, 60, 90)), 80, 1, 1)
    o = np.linspace(0, 1, 16)[1:-1, None, None, None]
    ara = (A[-1] * (1 - o) + B[0] * o).astype(np.uint8)
    S = sah(np.concatenate([A, ara, B]))
    assert len(S) == 2 and S[0][1] <= 80 + 5 and S[1][0] >= 94 - 5, S


def test_kisa_sahnenin_basindaki_yabanci_kareler_atilir():
    yabanci = kamera(dokulu(7, renk=(10, 10, 200)), 3, 1, 1)
    F = np.concatenate([yabanci, ziplayan(18, (240, 230, 220))])
    assert sahne.kirp_kenar(sahne.tanim(F), 0, 21, sicrama=8) == (3, 21)


def bulgu_(kareler, bos=()):
    y = {"yuz": [.4, .4, .6, .6], "kafa": [.35, .3, .65, .65], "g": .9}
    return {i: [] if i in bos else [y] for i in kareler}


@pytest.mark.parametrize("bos,beklenen", [((), 1), (range(48, 66), 1), (range(30, 90), 0)])
def test_birlesik_klip_karakter_uzun_sure_yoksa_sunulmaz(ayar, bos, beklenen):
    r = np.random.default_rng(3)
    A_ = r.uniform(0, 255, 300).astype(np.float32)
    q = np.concatenate([np.repeat(A_[None], 50, 0), np.full((12, 300), 250, np.float32), np.repeat(A_[None], 50, 0)])
    X = [{**aday_(), "id": str(i), "ad": f"sahne0{i + 1}", "sahne": i + 1, "puan": 80, "yuz": True, "secili": True,
          "kutu": {"x": 60, "y": 20, "w": 200, "h": 140}} for i in range(2)]
    R = aday.birlesikler([(0, 50), (62, 112)], q, X, ayar, bulgu_(range(0, 112, 6), bos), {"en": 320, "boy": 180})
    assert len(R) == beklenen


def yuzlu(x, tohum, boy=.2, y=.4):
    r = np.random.default_rng(tohum).integers(0, 255, (24, 24, 3), np.uint8)
    return {"yuz": [x - boy / 2, y - boy / 2, x + boy / 2, y + boy / 2], "kafa": [0, 0, 1, 1], "g": .9, "r": r}


def test_arkasi_hizla_degisen_ama_yerinde_duran_karakter_sahne_olur():
    """Kesim kuralı her arka plan değişiminde böler; karakter aynı çizimse bölüm tek kliptir."""
    B = {i: [yuzlu(.5 + .01 * (i % 12 == 0), 1)] for i in range(60, 120, 6)}
    assert yuz.akislar([(0, 60), (118, 200)], B, 200) == [(60, 115)]
    # sahne çıkan yerlere karışmaz
    assert yuz.akislar([(0, 90), (90, 200)], B, 200) == []
    # aynı yerde başka karakter ya da başka yerde aynı karakter akışı böler
    baska = {i: [yuzlu(.5, 1 if i < 90 else 2)] for i in range(60, 120, 6)}
    uzak = {i: [yuzlu(.3 if i < 90 else .7, 1)] for i in range(60, 120, 6)}
    for b in (baska, uzak):
        assert yuz.akislar([(0, 60), (118, 200)], b, 200) == []
    # iki örnekten uzun kayıp akışı bitirir
    assert yuz.akislar([(0, 60), (118, 200)], {i: v if not 78 <= i <= 90 else [] for i, v in B.items()}, 200) == []


def test_akista_kisa_parlama_atlanir_uzunu_atlanmaz():
    B = {i: [yuzlu(.5, 1)] for i in range(60, 120, 6)}
    kotu = lambda L: {i: [yuzlu(.5, 9)] if i in L else v for i, v in B.items()}
    assert yuz.akislar([(0, 60), (118, 200)], kotu((78, 84)), 200) == [(60, 115)]
    assert yuz.akislar([(0, 60), (118, 200)], kotu((78, 84, 90)), 200) == []
    # araya giren çekimde yüz başka yerdeyse kısa da olsa tek klip sayılmaz
    assert yuz.akislar([(0, 60), (118, 200)], {i: [yuzlu(.9, 1)] if i == 84 else v for i, v in B.items()}, 200) == []
