import cv2
import numpy as np
import pytest
from conftest import oku_sayac, sayac, video_yaz

from atolye import aday, dongu, sahne, uret, video


@pytest.mark.parametrize("fps", ["30", "60", "25", "24000/1001", "30000/1001", "12"])
def test_kaynak_ve_vekil_ayni_kareyi_verir(tmp_path, fps):
    """Seçilen kare ile üretilen kare aynı olmalı, yoksa döngü kayar ve komşu sahne sızar."""
    y = video_yaz(tmp_path / "a.mp4", sayac(200), fps)
    b = video.bilgi(y)
    F = video.vekil_uret(y, b, tmp_path / "v.mp4")
    tam = [oku_sayac(f) for f in video.vekil_kareler(tmp_path / "v.mp4", 0, len(F), 320, 180)]
    assert len(tam) == len(F) and tam[-1] > 190
    for bas in (0, 1, 2, 3, 7, 50, 81, len(F) - 12):
        k = [oku_sayac(f) for f in video.kaynak_kareler(y, b, bas, 10, (0, 0, 320, 180))]
        v = [oku_sayac(f) for f in video.vekil_kareler(tmp_path / "v.mp4", bas, bas + 10, 320, 180)]
        assert k == tam[bas:bas + 10], (fps, bas)
        assert v == tam[bas:bas + 10], (fps, bas)


def test_degisken_kare_hizi_ve_gec_baslayan_goruntu(tmp_path):
    y = video_yaz(tmp_path / "a.mkv", sayac(200), "30", ["-vf", "select='mod(n,7)',setpts=PTS+0.4/TB", "-fps_mode", "vfr"])
    b = video.bilgi(y)
    F = video.vekil_uret(y, b, tmp_path / "v.mp4")
    tam = [oku_sayac(f) for f in video.vekil_kareler(tmp_path / "v.mp4", 0, len(F), 320, 180)]
    for bas in (0, 2, 11, 40, 97, 130):
        assert [oku_sayac(f) for f in video.kaynak_kareler(y, b, bas, 8, (0, 0, 320, 180))] == tam[bas:bas + 8], bas


def test_dondurulmus_ve_kare_olmayan_piksel(tmp_path):
    y = video_yaz(tmp_path / "a.mp4", sayac(40, 360, 240), "30", ["-vf", "setsar=2/1"])
    b = video.bilgi(y)
    assert (b["en"], b["boy"]) == (720, 240)
    assert next(video.kaynak_kareler(y, b, 5, 1, (0, 0, 720, 240))).shape == (240, 720, 3)


def test_bozuk_dosya_anlasilir_hata(tmp_path):
    (tmp_path / "x.mp4").write_bytes(b"degil" * 1000)
    with pytest.raises(video.VideoHatasi):
        video.bilgi(tmp_path / "x.mp4")


def ziplayan(n, renk, faz=0, w=160, h=90):
    """0,8 sn'de bir zıplayan karakter: ardışık fark büyük ama sahne aynı."""
    F = np.full((n, h, w, 3), renk, np.uint8)
    F[:, ::6] = np.array(renk) // 2
    for i in range(n):
        y = 40 + (12 if ((i + faz) // 12) % 2 else 0)
        cv2.circle(F[i], (80, y), 22, (60, 20, 220), -1)
        cv2.circle(F[i], (72, y - 4), 4, (255, 255, 255), -1)
    return F


def test_ziplama_kesim_sayilmaz_gercek_kesim_bulunur():
    F = np.concatenate([ziplayan(120, (240, 230, 220)), ziplayan(100, (60, 90, 40)), ziplayan(90, (200, 120, 230))])
    S = sahne.sahneler(sahne.tanim(F))
    assert len(S) == 3
    for (a, b), (x, y) in zip(S, [(0, 120), (120, 220), (220, 310)]):
        assert abs(a - x) <= 1 and abs(b - y) <= 1


def test_tek_kare_sizinti_kenardan_kirpilir():
    F = ziplayan(120, (240, 230, 220))
    F[-2:] = (10, 200, 10)
    a, b = sahne.kirp_kenar(sahne.tanim(F), 0, 120)
    assert (a, b) == (0, 118)


def test_dongu_ritmi_bulur():
    q = dongu.tanim(ziplayan(150, (240, 230, 220), 5), 16 / 9)
    d = dongu.ara(q)[0]
    assert (d["son"] - d["bas"]) % 24 == 0 and d["dikis"] < .5
    assert dongu.kusursuz_mu(d["dikis"], dongu.tipik_hareket(q))


def test_dongu_yasak_kareden_gecmez():
    q = dongu.tanim(ziplayan(150, (240, 230, 220)), 16 / 9)
    for d in dongu.ara(q, yasak=[70]):
        assert not d["bas"] < 70 < d["son"]


@pytest.mark.parametrize("alt,ust", [(0, 200), (50, 200), (0, 80), (50, 80)])
def test_gecis_sahnenin_disina_tasmaz_ve_yumusaktir(alt, ust):
    A = dongu.plan(50, 80, "gecis", 8, 1, alt, ust)
    assert all(alt <= min(i, j) and max(i, j) < ust for i, j, _ in A)
    c = [i * (1 - w) + j * w for i, j, w in A]              # karenin "zamanı"
    adim = [abs(y - x) for x, y in zip(c, c[1:] + c[:1])]
    assert max(adim) < 6                                    # başa dönüş dahil sıçrama yok


def test_bumerang_ve_hiz():
    A = [i for i, _, _ in dongu.plan(0, 5, "bumerang")]
    assert A == [0, 1, 2, 3, 4, 3, 2, 1]
    assert len(dongu.plan(0, 60, "loop", hiz=2)) == 30 and len(dongu.plan(0, 60, "loop", hiz=.5)) == 120


def test_sigdir_oran_ve_sinir():
    for k in ((-50, -50, 300, 300), (1800, 1000, 400, 400), (0, 0, 5000, 5000), (3, 3, 101.7, 101.7)):
        r = aday.sigdir(*k, (0, 0, 1920, 1080))
        assert 0 <= r["x"] and r["x"] + r["w"] <= 1920 and 0 <= r["y"] and r["y"] + r["h"] <= 1080
        assert abs(r["w"] - r["h"]) <= 2 and r["w"] % 2 == 0


def test_siyah_serit():
    F = np.full((30, 90, 160, 3), 150, np.uint8)
    F[:, :12] = F[:, -12:] = 0
    s = sahne.serit(F)
    assert .12 < s[1] < .16 and .84 < s[3] < .88 and s[0] == 0
    G = np.full((30, 90, 160, 3), 150, np.uint8)
    G[:, :30] = 5                                           # tek yanda karanlık: gökyüzü olabilir
    assert sahne.serit(G)[1] == 0


def aday_(**k):
    return {"tur": "pp", "bas": 10, "son": 40, "mod": "loop", "gecis": 0, "hiz": 1, "ayna": False, "sinir": [0, 100], "takip": False,
            "iz": [], "kutu": {"x": 0, "y": 0, "w": 180, "h": 180}, **k}


def test_gif_boyut_siniri(tmp_path):
    r = np.random.default_rng(1)
    C = cv2.resize(r.integers(0, 255, (60, 60, 3), np.uint8), (300, 300))[None].repeat(60, 0)
    C = np.ascontiguousarray(np.stack([np.roll(c, i * 5, 1) for i, c in enumerate(C)]))
    f, mb, _ = uret.gif_yaz(C, tmp_path / "a.gif", 30, 1.0)
    assert mb <= 1.0 and (tmp_path / "a.gif").stat().st_size <= 1.0e6 and not list(tmp_path.glob("*.yarim*"))


def test_uretim_dogru_kareler_ve_ayna(tmp_path, ayar):
    F = sayac(100)
    y = video_yaz(tmp_path / "a.mp4", F)
    b = video.bilgi(y)
    ayar.guncelle({"pp_boy": 180})
    k = {"x": 0, "y": 0, "w": 320, "h": 180}
    C = uret.kurgula(aday_(kutu=k), b, (320, 180), lambda s, n, t: video.kaynak_kareler(y, b, s, n, t))
    assert [oku_sayac(f) for f in C] == list(range(10, 40))
    A = uret.kurgula(aday_(kutu=k, ayna=True), b, (320, 180), lambda s, n, t: video.kaynak_kareler(y, b, s, n, t))
    assert [oku_sayac(f[:, ::-1]) for f in A] == list(range(10, 40))
    bil, _ = uret.uret(aday_(), b, y, tmp_path / "o.gif", ayar)
    c = cv2.VideoCapture(str(tmp_path / "o.gif"))
    assert int(c.get(cv2.CAP_PROP_FRAME_COUNT)) == 30 and bil["en"] == 180


def test_takip_yolu_karakteri_ortada_tutar_ve_dongude_kapanir():
    b = {"en": 1920, "boy": 1080}
    iz = [[i, .3 + .3 * i / 90, .5] for i in range(0, 91, 6)]
    a = aday_(bas=0, son=90, takip=True, iz=iz, sinir=[0, 91], mod="gecis", gecis=6, kutu={"x": 660, "y": 300, "w": 400, "h": 400})
    K = uret.kutular(a, uret.adimlari(a), b)
    orta = [(K[i][0] + 200) / 1920 - (.3 + .3 * i / 90) for i in range(15, 75, 6)]
    assert max(map(abs, orta)) < .03
    a["mod"] = "loop"
    K = uret.kutular(a, uret.adimlari(a), b)
    assert abs(K[0][0] - K[89][0]) <= 2


def test_denetim_sizinti_ve_sinir(ayar):
    from atolye import denetim
    C = np.ascontiguousarray(ziplayan(96, (240, 230, 220)))
    bil = {"mb": 1, "fps": 30, "en": 160, "boy": 90}
    a = aday_(tur="banner", bas=0, son=96)
    assert denetim.denetle(a, C, bil, ayar) == []
    S = C.copy()
    S[-1] = (10, 200, 10)
    assert any("Sondaki 1 kare" in u for u in denetim.denetle(a, S, bil, ayar))
    assert any("sahne sınırı" in u for u in denetim.denetle(a, C, bil, ayar, [0, 40]))


@pytest.mark.parametrize("mod", dongu.MODLAR)
@pytest.mark.parametrize("n", [24, 25])
def test_izleyen_kadraj_seyrek_okumada_da_calisir(mod, n):
    """Önizleme iki karede bir okur; çift uzunlukta son kare listede yoktur."""
    a = aday_(tur="pp", bas=10, son=10 + n, mod=mod, gecis=6 if mod == "gecis" else 0, takip=True, sinir=[0, 90],
              iz=[(i, .4 + i / 900, .5) for i in range(0, 90, 6)], kutu={"x": 100, "y": 50, "w": 200, "h": 200})
    b = {"en": 640, "boy": 360}
    for s in (1, 2):
        K = uret.kutular(a, uret.adimlari(a, s), b)
        assert all(0 <= x <= 440 and 0 <= y <= 160 for x, y in K.values())


def test_parlamayla_bolunen_cekim_birlesik_sunulur(ayar):
    r = np.random.default_rng(3)
    A_, B_ = r.uniform(0, 255, (2, 300)).astype(np.float32)
    q = np.concatenate([np.repeat(A_[None], 50, 0), np.full((12, 300), 250, np.float32), np.repeat(A_[None], 50, 0), np.repeat(B_[None], 60, 0)])
    S = [(0, 50), (62, 112), (112, 172)]
    X = [{**aday_(tur="banner"), "id": str(i), "ad": f"sahne{i + 1:02d}", "sahne": i + 1, "puan": 80, "yuz": True, "secili": True} for i in range(3)]
    R = aday.birlesikler(S, q, X, ayar)
    assert [x["ad"] for x in R] == ["sahne01_birlesik"] and R[0]["sinir"] == [0, 112] and not R[0]["secili"]
    assert R[0]["son"] - R[0]["bas"] > 90 and R[0]["puan"] < 69
