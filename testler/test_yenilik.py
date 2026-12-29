"""Montaj, önce/sonra karşılaştırması, hazır GIF netleştirme, preset yazma, ritim ve ekran kartı yedeği."""
import base64
import http.client
import json
import time
import urllib.parse
from pathlib import Path

import cv2
import numpy as np
import pytest
from conftest import oku_sayac, sayac, video_yaz
from test_dosya import bekle
from test_motor import aday_, ziplayan
from test_saglamlik import projeli, uret_bekle, uyg  # noqa: F401

from atolye import aday, denetim, dongu, ekrankarti, gorsel, isler, preset, ritim, uret, video


def iste(port, yontem, yol, govde, anahtar):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    b = govde if isinstance(govde, bytes) else None if govde is None else json.dumps(govde)
    c.request(yontem, urllib.parse.quote(yol, safe="/?=&"), b, {"X-Atolye": anahtar})
    r = c.getresponse()
    v = r.read()
    c.close()
    return r.status, v, r


# --- montaj -------------------------------------------------------------------
def test_montaj_sahneleri_sirayla_sert_kesmeyle_birlestirir(tmp_path):
    y = video_yaz(tmp_path / "a.mp4", sayac(120))
    b, k = video.bilgi(y), {"x": 0, "y": 0, "w": 320, "h": 180}
    A = [{**aday_(bas=x, son=s, kutu=k, sinir=[0, 120], ayna=ay), "ad": f"s{x}", "yuz": False} for x, s, ay in ((10, 60, False), (80, 90, True))]
    m = aday.montaj(A, "montaj01", .7)
    C = uret.kurgula(m, b, (320, 180), lambda s, n, t: video.kaynak_kareler(y, b, s, n, t))
    assert [oku_sayac(f) for f in C[:21]] == list(range(10, 31))
    assert [oku_sayac(f[:, ::-1]) for f in C[21:]] == list(range(80, 90))
    # bütün montaj aynalanınca kendi aynası olan sahne düzelir
    C = uret.kurgula({**m, "ayna": True}, b, (320, 180), lambda s, n, t: video.kaynak_kareler(y, b, s, n, t))
    assert [oku_sayac(f) for f in C[21:]] == list(range(80, 90))


def test_montaj_uctan_uca(uyg):
    u, port = uyg
    p = projeli(u, n=90)
    ikinci = {**json.loads(json.dumps(p["adaylar"][0])), "id": "a9", "ad": "sahne09", "bas": 50, "son": 80}
    p["adaylar"].insert(0, ikinci)
    k, m, _ = iste(port, "POST", f"/api/montaj/{p['id']}", {"ids": ["a0", "a9"], "sn": .5}, u.anahtar)
    m = json.loads(m)
    assert k == 200 and [x["ad"] for x in m["parcalar"]] == ["sahne01", "sahne09"] and m["parcalar"][0]["son"] == 25
    im = isler.imza(m, u.ayar)
    # süre uzatılır, sıra değişir; önizleme ve GIF buna uyar
    P = [dict(x, son=x["bas"] + 20) for x in reversed(m["parcalar"])]
    y = u.aday_guncelle(p["id"], m["id"], {"parcalar": P, "bas": 3, "mod": "loop"})
    assert y["imza"] != im and y["bas"] == 50 and y["mod"] == "duz" and [x["ad"] for x in y["parcalar"]] == ["sahne09", "sahne01"]
    assert u.isci.onizleme(p["id"], m["id"]).stat().st_size > 0 if (u.depo.klasor(p["id"]) / "vekil.mp4").exists() else True
    uret_bekle(u, p, [m["id"]])
    c = next(c for c in u.proje_gorunum(p["id"])["ciktilar"] if c["aday"] == m["id"])
    assert abs(c["sn"] - 40 / 30) < .02 and not c["eski"] and "loopsuz" in c["dosya_adi"]
    # yeniden çözümlemede kalır, bozuk istek kaydı bozmaz
    u.isci.ekle("cozumle", p["id"])
    bekle(u)
    assert any(a["id"] == m["id"] for a in u.depo.al(p["id"])["adaylar"])
    assert u.isci.onizleme(p["id"], m["id"]).stat().st_size > 0
    for kotu in ([], [{"bas": 1}], "x", P * 11):
        assert iste(port, "POST", f"/api/aday/{p['id']}/{m['id']}", {"parcalar": kotu}, u.anahtar)[0] in (400, 404)
    assert [x["ad"] for x in u.depo.aday(p["id"], m["id"])["parcalar"]] == ["sahne09", "sahne01"]
    assert iste(port, "GET", f"/parca/{p['id']}/{m['id']}/1", None, u.anahtar)[0] == 200


def test_montaj_ayni_turden_en_az_iki_klip_ister(uyg):
    u, port = uyg
    p = projeli(u)
    for ids in (["a0"], ["a0", "a1"], []):
        assert iste(port, "POST", f"/api/montaj/{p['id']}", {"ids": ids}, u.anahtar)[0] == 400


def test_montajda_sert_kesmeler_uyari_sayilmaz(ayar):
    A = [{**aday_(bas=x, son=x + 30, tur="banner"), "ad": f"s{x}", "yuz": False} for x in (0, 60)]
    C = np.concatenate([ziplayan(30, (240, 230, 220)), ziplayan(30, (20, 60, 200))])
    assert denetim.denetle(aday.montaj(A, "m", 5), C, {"mb": 1, "fps": 30, "en": 160, "boy": 90}, ayar, [0, 60]) == []


# --- önce/sonra -----------------------------------------------------------------
def test_karsilastirma_uretilecek_karenin_aynisini_verir(uyg):
    u, port = uyg
    p = projeli(u)
    for a, boy in (("a0", (128, 128)), ("a1", (106, 300))):
        k, g, _ = iste(port, "GET", f"/karsilastir/{p['id']}/{a}/kapali?kare=20", None, u.anahtar)
        f = cv2.imdecode(np.frombuffer(g, np.uint8), 1)
        assert k == 200 and f.shape[:2] == boy
        b, x = p["bilgi"], u.depo.aday(p["id"], a)
        C = uret.kurgula(x, b, boy[::-1], lambda s, n, t: video.kaynak_kareler(p["yol"], b, s, n, t))
        assert np.abs(C[20 - x["bas"]].astype(int) - f).max() <= 2
    assert iste(port, "GET", f"/karsilastir/{p['id']}/a0/baska", None, u.anahtar)[0] == 404
    assert iste(port, "GET", f"/karsilastir/{p['id']}/a0/kapali?kare=x", None, u.anahtar)[0] == 400


# --- hazır GIF ve resimler --------------------------------------------------------
def gif(yol, F, sure, alfa=False):
    a = cv2.Animation()
    a.frames = [f if f.shape[2] == 4 or not alfa else np.dstack([f, np.full(f.shape[:2], 255, np.uint8)]) for f in F]
    a.durations = np.array(sure, np.int32)
    tamam, b = cv2.imencodeanimation(".gif", a)
    assert tamam
    b.tofile(yol)
    return yol


def test_gif_kare_sureleri_ve_sayisi_korunur(tmp_path, ayar):
    F = list(ziplayan(12, (240, 230, 220)))
    F[5] = F[4].copy()                                      # birbirinin aynısı kareler de yerinde kalmalı
    sure = [40, 40, 200, 40, 70, 70, 40, 500, 40, 40, 90, 40]
    y = gif(tmp_path / "çizim ğ.gif", F, sure)
    r = gorsel.netlestir(y, tmp_path / "net", "iki", "kapali", ayar)
    K, S = gorsel.oku(r["dosya"])
    assert len(K) == 12 and S == sure and K[0].shape[:2] == (180, 320) and y.exists()
    bul = lambda f, boy: cv2.GaussianBlur(cv2.resize(f[:, :, :3], boy, interpolation=cv2.INTER_AREA), (7, 7), 0).astype(int)
    for a, b in zip(gorsel.oku(y)[0], K):
        assert np.abs(bul(b, (160, 90)) - bul(a, (160, 90))).mean() < 3


def test_saydam_gif_saydam_kalir(tmp_path, ayar):
    F = []
    for i in range(6):
        f = np.zeros((80, 80, 4), np.uint8)
        cv2.circle(f, (30 + 4 * i, 40), 18, (40, 80, 230, 255), -1)
        F.append(f)
    y = gif(tmp_path / "a.gif", F, [100] * 6)
    K, _ = gorsel.oku(gorsel.netlestir(y, tmp_path, "ayni", "kapali", ayar)["dosya"])
    assert len(K) == 6
    for f, k, g in zip(F, K, gorsel.oku(y)[0]):             # önceki kareden iz kalmamalı
        assert ((k[:, :, 3] > 127) == (f[:, :, 3] > 127)).mean() > .97
        assert np.abs(k[40, :, :3][f[40, :, 3] > 0].astype(int).mean(0) - g[40, :, :3][f[40, :, 3] > 0].mean(0)).max() < 8


def test_resim_png_olur_ve_pp_ortadan_kirpilir(tmp_path, ayar):
    f = np.full((100, 200, 4), (10, 20, 30, 255), np.uint8)
    f[:, 50:150] = (200, 100, 50, 255)
    f[:10, :, 3] = 0
    y = tmp_path / "ş.png"
    cv2.imencode(".png", f)[1].tofile(y)
    r = gorsel.netlestir(y, tmp_path / "n", "pp", "kapali", ayar)
    K, S = gorsel.oku(r["dosya"])
    assert r["ad"].endswith(".png") and K[0].shape == (480, 480, 4) and tuple(K[0][240, 240]) == (200, 100, 50, 255) and K[0][5, 5, 3] < 30
    assert gorsel.netlestir(y, tmp_path / "n", "pp", "kapali", ayar)["dosya"] != r["dosya"]     # üstüne yazmaz


def test_buyuk_gif_sinira_sigar(tmp_path, ayar):
    r = np.random.default_rng(1)
    F = [cv2.resize(r.integers(0, 255, (50, 50, 3), np.uint8), (200, 200)) for _ in range(40)]
    ayar.guncelle({"azami_mb": 1.0})
    s = gorsel.netlestir(gif(tmp_path / "a.gif", F, [33] * 40), tmp_path, "ayni", "kapali", ayar)
    assert s["mb"] <= 1.0 and s["kucuk"]
    assert abs(sum(gorsel.oku(s["dosya"])[1]) - 40 * 30) <= 60      # kare azalsa da süre aynı


def test_netlestirme_uctan_uca(uyg, tmp_path):
    u, port = uyg
    g = gif(tmp_path / "a.gif", list(ziplayan(5, (240, 230, 220))), [100] * 5)
    k, r, _ = iste(port, "PUT", "/yukle?ne=gorsel&ad=a.gif", g.read_bytes(), u.anahtar)
    yol = json.loads(r)["yol"]
    (tmp_path / "bozuk.png").write_bytes(b"degil")
    k, r, _ = iste(port, "POST", "/api/netlestir", {"yollar": [yol, str(tmp_path / "bozuk.png"), str(tmp_path / "yok.gif")], "boyut": "ayni", "duzey": "kapali"}, u.anahtar)
    r = json.loads(r)
    assert k == 200 and len(r["ids"]) == 2 and "yok.gif" in r["uyari"]
    bekle(u)
    J = {i["id"]: i for i in u.isci.liste()}
    a, b = (J[i] for i in r["ids"])
    assert a["durum"] == "bitti" and Path(a["sonuc"]["dosya"]).parent == u.ayar.gelen / "netlestirilen"
    assert b["durum"] == "hata" and "okunamadı" in b["hata"]
    assert iste(port, "GET", f"/net/{a['id']}/sonra", None, u.anahtar)[1][:4] == b"GIF8"
    assert iste(port, "GET", f"/net/{b['id']}/sonra", None, u.anahtar)[0] == 404
    u.tara(), u.tara()
    assert not u.depo.p                                     # sonuç klasörü video sanılmaz


# --- preset -----------------------------------------------------------------------
KISISEL = {"bio": "selam", "accentColor": 5, "themeColors": [1, 2], "globalName": "Ad", "nameplate": {"skuId": "1"}}


def test_preset_kisisel_alanlari_en_yeniden_alir_ve_eskilere_dokunmaz(ayar):
    kok = ayar.sablon
    eski = kok / "profile-presets-main-1.json"
    eski.write_text(json.dumps([{"name": "x", "timestamp": 1, "avatarDataUrl": "data:,", "bannerDataUrl": "data:,", **KISISEL, "bio": "eski"}]), encoding="utf-8")
    import os
    os.utime(eski, (1, 1))
    d = kok / "Profil_Presetleri"
    d.mkdir()
    (d / "kedi.json").write_text("[" + json.dumps({"name": "ş", "timestamp": 1, "avatarDataUrl": "data:," + "A" * 9_000_000, "bannerDataUrl": "", **KISISEL}) + "]", encoding="utf-8")
    once = {f: f.read_bytes() for f in (eski, d / "kedi.json")}
    pp, bn = kok / "a.gif", kok / "b.png"
    pp.write_bytes(b"GIF89a123")
    bn.write_bytes(b"\x89PNG456")
    D, ek = preset.yaz(kok, "kedi", [("Kedi 1", pp, bn), ("Kedi 2", pp, None)])
    assert ek and [f.name for f in D] == ["kedi_2.json"] and all(f.read_bytes() == b for f, b in once.items())
    L = json.loads(D[0].read_text(encoding="utf-8"))
    assert [x["name"] for x in L] == ["Kedi 1", "Kedi 2"] and "bannerDataUrl" not in L[1]
    assert {k: L[0][k] for k in KISISEL} == KISISEL and base64.b64decode(L[0]["avatarDataUrl"].split(",")[1]) == b"GIF89a123"
    assert L[0]["bannerDataUrl"].startswith("data:image/png;base64,") and list(L[0])[:4] == ["name", "timestamp", "avatarDataUrl", "bannerDataUrl"]


def test_preset_buyuk_dosyayi_boler_yarida_kalani_siler(ayar, monkeypatch):
    monkeypatch.setattr(preset, "AZAMI", 3000)
    g = ayar.sablon / "a.gif"
    g.write_bytes(b"GIF8" + bytes(1500))
    D, ek = preset.yaz(ayar.sablon, "kedi", [(f"K{i}", g, None) for i in range(4)])
    assert not ek and [len(json.loads(f.read_bytes())) for f in D] == [1, 1, 1, 1]
    with pytest.raises(OSError):
        preset.yaz(ayar.sablon, "yarim", [("a", g, None), ("b", ayar.sablon / "yok.gif", None)])
    assert not list((ayar.sablon / "Profil_Presetleri").glob("yarim*"))


def test_preset_uctan_uca(uyg):
    u, port = uyg
    p = projeli(u)
    assert iste(port, "POST", f"/api/preset/{p['id']}", {"ciftler": [["a", "b"]]}, u.anahtar)[0] == 400
    uret_bekle(u, p)
    C = {c["tur"]: c["id"] for c in p["ciktilar"]}
    k, r, _ = iste(port, "POST", f"/api/preset/{p['id']}", {"ciftler": [[C["pp"], C["banner"]], [C["pp"], None]]}, u.anahtar)
    r = json.loads(r)
    L = json.loads((u.ayar.sablon / "Profil_Presetleri" / r["dosyalar"][0]).read_bytes())
    assert k == 200 and r["adet"] == 2 and [x["name"] for x in L] == ["Kedi sahne01", "Kedi sahne01 2"]


# --- ritim --------------------------------------------------------------------------
def tiklar(yol, bpm, ilk=.3, sn=20):
    s = np.random.default_rng(1).normal(0, .004, sn * 44100)
    t = np.arange(1500) / 44100
    for k in np.arange(ilk, sn - .1, 60 / bpm):
        i = int(k * 44100)
        s[i:i + 1500] += np.sin(2 * np.pi * 900 * t) * np.exp(-t * 90) * .8
    ham = yol.with_suffix(".raw")
    ham.write_bytes((s * 30000).clip(-32768, 32767).astype("<i2").tobytes())
    v = video_yaz(yol.with_suffix(".s.mp4"), sayac(sn * 30, 64, 64))
    video.calistir([uret.arac("ffmpeg"), "-v", "error", "-y", "-i", str(v), "-f", "s16le", "-ar", "44100", "-ac", "1", "-i", str(ham), "-c:v", "copy", "-c:a", "aac", str(yol)])
    return yol


@pytest.mark.parametrize("bpm", [96, 128, 174.5])
def test_ritim_tempoyu_ve_ilk_vurusu_bulur(tmp_path, bpm):
    r = ritim.bul(tiklar(tmp_path / "a.mp4", bpm))
    kat = r["bpm"] / bpm
    assert min(abs(kat - x) for x in (.5, 1, 2)) < .004
    v = 1800 / bpm * (2 if kat < .7 else 1)
    d = (r["ilk"] - 9) % min(r["vurus"], 1800 / bpm)
    assert min(d, min(r["vurus"], 1800 / bpm) - d) < 1.5, (r, v)


def test_sessiz_ya_da_ritimsiz_videoda_ritim_yok(tmp_path):
    y = video_yaz(tmp_path / "a.mp4", sayac(300, 64, 64))
    assert ritim.bul(y) is None
    video.calistir([uret.arac("ffmpeg"), "-v", "error", "-y", "-i", str(y), "-f", "lavfi", "-i", "anoisesrc=d=10:a=0.2", "-c:v", "copy", "-shortest", str(tmp_path / "b.mp4")])
    assert ritim.bul(tmp_path / "b.mp4") is None


def test_vurusta_uzunluk_vurus_katidir_ve_dikisi_en_az_yeri_secer():
    q = dongu.tanim(ziplayan(150, (240, 230, 220), 5), 16 / 9)
    R = dongu.vurusta(q, 20, 70, 12.0)
    assert [r["son"] - r["bas"] for r in R] == [12 * r["kat"] for r in R] and R[0]["kat"] == 4 and R[0]["dikis"] < .5
    assert all(0 <= r["bas"] and r["son"] <= 150 for r in R)
    # klip kısa olsa da 0,6 sn'den kısa döngü önerilmez
    assert min(r["son"] - r["bas"] for r in dongu.vurusta(q, 20, 32, 11.4)) >= 18


def test_ritim_yoksa_ritme_oturt_anlasilir_hata_verir(uyg):
    u, port = uyg
    p = projeli(u)
    k, r, _ = iste(port, "POST", f"/api/dongu/{p['id']}/a0", {"ritim": True}, u.anahtar)
    assert k == 400 and "ritmi" in json.loads(r)["hata"]


# --- ekran kartı yedeği ----------------------------------------------------------------
def test_ekran_karti_hatasinda_islemciye_gecer(monkeypatch):
    class Sahte:
        def __init__(self, ad): self.ad = ad
        def get_providers(self): return [self.ad]
        def get_inputs(self): return [type("G", (), {"name": "x"})]
        def run(self, _, g):
            if self.ad != "CPUExecutionProvider":
                raise UnicodeDecodeError("utf-8", "aygıt askıya alındı".encode("cp1254"), 3, 4, "x")
            return [[g["x"] * 2]]
    acilan = []

    def ac(self, islemci):
        acilan.append(islemci)
        return Sahte("CPUExecutionProvider" if islemci else "DmlExecutionProvider")
    monkeypatch.setattr(ekrankarti.Model, "_ac", ac)
    monkeypatch.delenv("ATOLYE_ISLEMCI", raising=False)
    m = ekrankarti.Model(Path(__file__))
    assert m.saglayici == "Dml"
    assert (m(np.ones(3)) == 2).all() and m.saglayici == "CPU" and acilan == [False, False, True]


def test_islemcide_de_ayni_yuzu_bulur(monkeypatch):
    from atolye import yuz
    if not yuz.durum():
        pytest.skip("yüz modeli yok")
    monkeypatch.setenv("ATOLYE_ISLEMCI", "1")
    m = ekrankarti.Model(yuz.MODEL / "yuz.onnx")
    x = np.random.default_rng(1).random((1, 3, 320, 320), np.float32)
    t = time.time()
    a = m(x)
    assert m.saglayici == "CPU" and np.allclose(a, yuz._oturum["yuz"](x), atol=.6) and time.time() - t < 20


# --- önizleme ---------------------------------------------------------------------------
def test_onizleme_temiz_ve_eksiksizdir(tmp_path, ayar):
    """Izgaradaki küçük animasyon üretilecek GIF'i olduğundan kötü göstermemeli, son karesi de düşmemeli."""
    F = ziplayan(60, (240, 230, 220), w=320, h=180)
    y = video_yaz(tmp_path / "a.mp4", F)
    b = video.bilgi(y)
    video.vekil_uret(y, b, tmp_path / "v.mp4")
    C = uret.onizleme(aday_(bas=0, son=60, sinir=[0, 60]), b, tmp_path / "v.mp4", tmp_path / "o.webp", ayar)
    _, x = cv2.imdecodeanimation(np.fromfile(tmp_path / "o.webp", np.uint8))
    assert len(x.frames) == len(C) == 30 and abs(sum(map(int, x.durations)) - 2000) < 40
    assert max(np.abs(f[:, :, :3].astype(int) - c).mean() for f, c in zip(x.frames, C)) < 4


def test_kullanicinin_bekledigi_is_uzun_uretimin_onune_gecer():
    import threading
    import time
    s, dur, uzun = ekrankarti.Sira(), threading.Event(), [0, 0]

    def uretim(i):
        while not dur.is_set():
            with s:
                time.sleep(.03)
                uzun[i] += 1
    T = [threading.Thread(target=uretim, args=(i,), daemon=True) for i in (0, 1)]
    [t.start() for t in T]
    try:
        time.sleep(.3)
        assert min(uzun) >= 2 and abs(uzun[0] - uzun[1]) <= 1          # uzun işler kendi aralarında sırayla
        t0 = time.time()
        with s.acele():
            once = None
            for _ in range(5):                                          # beş kısa adım arasına uzun iş giremez
                with s:
                    once = once or list(uzun)
                    time.sleep(.01)
            assert uzun == once
        assert time.time() - t0 < .25
        n = sum(uzun)
        time.sleep(.2)
        assert sum(uzun) > n                                            # sonra üretim kaldığı yerden sürer
    finally:
        dur.set()
        [t.join(2) for t in T]
