"""1.2.0 özellikleri: geniş kadraj, hazır setler, yüze göre kırpma, bitince haber."""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from conftest import oku_sayac, sayac, video_yaz
from test_motor import aday_
from test_saglamlik import projeli, uret_bekle, uyg  # noqa: F401
from test_yenilik import iste

from atolye import aday, gorsel, hazir, isler, preset, sunucu, uret, video, yuz


def fon(n, renk=(40, 160, 230), en=320, boy=180):
    """Her yeri desenli kareler: dolgu ile gerçek görüntü ayırt edilebilsin."""
    F = np.full((n, boy, en, 3), renk, np.uint8)
    F[:, ::8], F[:, :, ::8] = 20, 240
    return F


# --- geniş kadraj -------------------------------------------------------------------
def test_genis_kadraj_videodan_alir_yetmezse_doldurur(tmp_path):
    y = video_yaz(tmp_path / "a.mp4", sayac(20))
    b = video.bilgi(y)
    oku = lambda s, n, t: video.kaynak_kareler(y, b, s, n, t)
    k = {"x": 100, "y": 60, "w": 60, "h": 60}
    dar = {**aday_(bas=0, son=8, kutu=k, sinir=[0, 20], tur="pp")}
    # çevresinde yer varsa daha geniş kesmekle aynıdır
    C = uret.kurgula({**dar, "genis": 50}, b, (120, 120), oku)
    T = uret.kurgula({**dar, "kutu": {"x": 85, "y": 45, "w": 90, "h": 90}}, b, (120, 120), oku)
    assert np.abs(C.astype(int) - T).mean() < 2
    # tam boy kadrajda yanlar videodan, üst ve alt dolgudan gelir; ortadaki görüntü yerinde ve küçülmüştür
    G = {**dar, "kutu": {"x": 70, "y": 0, "w": 180, "h": 180}, "genis": 25}
    (x, yy, w, h), p = uret.genis_yer(G["kutu"], 70, 0, 25, (0, 0, 320, 180))
    assert (yy, h) == (0, 180) and abs(w - 225) <= 1 and p[2] == p[3] == 0 and abs(p[0] - .1) < .01 and abs(p[1] - .1) < .01
    C = uret.kurgula(G, b, (200, 200), oku)
    assert C.shape == (8, 200, 200, 3) and C[:, :8].std() > 0 and C[0].min() >= 0


def test_genis_dolgu_kenarla_uyumlu_ve_ortaya_dokunmaz():
    f = fon(1)[0]
    g = uret.dolgu(f, (40, 40, 0, 0))
    assert g.shape == (260, 320, 3)
    ic = slice(40 + 14, 260 - 40 - 14)
    assert (g[ic] == f[14:-14]).all()                       # orta bölüm birebir özgün
    ust = g[:30].astype(int)
    assert ust.std(0).mean() < .5 * f.std(0).mean()         # dolgu bulanık
    assert np.abs(ust.mean((0, 1)) - f[:30].mean((0, 1))).max() < 25    # rengi kenardakiyle aynı
    assert uret.dolgu(f, (0, 0, 0, 0)) is f


@pytest.mark.parametrize("tur,g,kutu", [("pp", 60, {"x": 0, "y": 0, "w": 180, "h": 180}), ("banner", 200, {"x": 0, "y": 40, "w": 320, "h": 112}), ("pp", 13, {"x": 139, "y": 1, "w": 177, "h": 177})])
def test_genis_uclarda_da_dogru_boyda_cikar(tmp_path, tur, g, kutu):
    y = video_yaz(tmp_path / "a.mp4", fon(12))
    b = video.bilgi(y)
    video.vekil_uret(y, b, tmp_path / "v.mp4")
    a = aday_(bas=0, son=12, kutu=kutu, sinir=[0, 12], tur=tur, genis=g, takip=True, iz=[[0, .3, .4], [6, .5, .5], [11, .7, .6]])
    for boy in ((480, 480), (1020, 360), (128, 128), (120, 120)):
        assert uret.kurgula(a, b, boy, uret.vekil_okur(tmp_path / "v.mp4", b)).shape[1:3] == boy[::-1]


def test_genis_siyah_seridi_almaz(tmp_path):
    F = fon(10)
    F[:, :24], F[:, -24:] = 0, 0                            # film şeridi
    y = video_yaz(tmp_path / "a.mp4", F)
    b = video.bilgi(y)
    a = aday_(bas=0, son=10, kutu={"x": 94, "y": 24, "w": 132, "h": 132}, sinir=[0, 10], tur="pp", genis=30, alan=[0, 24, 320, 156])
    C = uret.kurgula(a, b, (200, 200), lambda s, n, t: video.kaynak_kareler(y, b, s, n, t))
    assert C[0][:10].mean() > 60 and C[0][-10:].mean() > 60
    a["alan"] = None
    assert uret.kurgula(a, b, (200, 200), lambda s, n, t: video.kaynak_kareler(y, b, s, n, t))[0][:10].mean() < 30


def test_genis_ayari_kaydedilir_imzayi_degistirir_geri_alinir(uyg):
    u, port = uyg
    p = projeli(u)
    u.depo.aday(p["id"], "a0")["hiz"] = 1.0
    ilk = json.loads(json.dumps(u.depo.aday(p["id"], "a0")))        # eski kayıtta bu alan hiç yok
    im = isler.imza(ilk, u.ayar)
    k, r, _ = iste(port, "POST", f"/api/aday/{p['id']}/a0", {"genis": 25}, u.anahtar)
    y = json.loads(r)
    assert k == 200 and y["genis"] == 25 and y["imza"] != im
    assert json.loads(iste(port, "POST", f"/api/aday/{p['id']}/a0", {"genis": 999}, u.anahtar)[1])["genis"] == 60
    assert iste(port, "POST", f"/api/aday/{p['id']}/a0", {"genis": "x"}, u.anahtar)[0] == 400
    uret_bekle(u, p, ["a0"])
    assert not u.proje_gorunum(p["id"])["ciktilar"][0]["eski"]
    y = json.loads(iste(port, "POST", f"/api/aday-geri/{p['id']}/a0", {"aday": ilk}, u.anahtar)[1])
    assert y["genis"] == 0 and y["imza"] == im and u.proje_gorunum(p["id"])["ciktilar"][0]["eski"]
    # montaja giren sahne genişliğini korur
    u.aday_guncelle(p["id"], "a0", {"genis": 20})
    p["adaylar"].append({**json.loads(json.dumps(u.depo.aday(p["id"], "a0"))), "id": "a7", "genis": 0})
    m = u.montaj_yap(p["id"], {"a0", "a7"}, .5)
    assert sorted(x["genis"] for x in m["parcalar"]) == [0, 20]


def test_genis_es_aslina_gore_isaretlenir():
    o = {"tur": "pp", "yuz": True, "mod": "gecis", "bas": 0, "son": 60, "sinir": [0, 60], "genis": 0}
    A = [{**o, "id": "1", "ad": "sahne01", "sahne": 1, "puan": 80}, {**o, "id": "2", "ad": "sahne01_genis", "sahne": 1, "puan": 79, "genis": 20},
         {**o, "id": "3", "ad": "sahne02", "sahne": 2, "puan": 40}, {**o, "id": "4", "ad": "sahne02_genis", "sahne": 2, "puan": 39, "genis": 20}]
    v = np.zeros((3, 12, 12, 3), np.float32)
    aday.onerileri_isaretle(A, {"1": v, "2": v, "3": v + 90, "4": v + 90})
    assert [a["secili"] for a in A] == [True, True, False, False] and not A[1]["benzer"]


def test_genis_yalniz_kafa_sigmayinca_onerilir(ayar):
    b = {"en": 1280, "boy": 720}

    def kisi(h):
        k = (.5 - h * 720 / 1280 / 2, .5 - h / 2, .5 + h * 720 / 1280 / 2, .5 + h / 2)
        return {"k": [(i, (k[0] + .05, .5, k[2] - .05, k[3] - .02), k, .9) for i in range(0, 60, 6)]}
    for h, bek in ((.4, 0), (.7, 0), (.95, 18), (1.0, 24)):
        K = kisi(h)
        g = aday.genis_oner(K, 0, 60, b, aday.pp_kutu(K, 0, 60, b, (0, 0, 1280, 720), ayar), ayar)
        assert abs(g - bek) <= 2 and (g == 0) == (bek == 0), (h, g)


# --- hazır setler -------------------------------------------------------------------
def resim_yaz(yol, renk=(40, 160, 230), en=64, boy=64):
    yol.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".png", np.full((boy, en, 3), renk, np.uint8))[1].tofile(yol)
    return yol


@pytest.fixture
def setli(uyg):
    """Kullanıcının klasörlerindeki düzenlerin küçük örneği."""
    u, port = uyg
    k = u.ayar.sablon
    for y in ("Setler/nomad/pp/nomad_ui_dans_pp_loop", "Setler/nomad/pp/nomad_kafu_cerceveler_pp", "Setler/nomad/pp/nomad_yalniz_pp",
              "Setler/ikili/teto/teto_pp", "Setler/ikili/miku/miku_tam_pp", "Femme/pp/femme_01_pp", "Femme/pp/femme_gif_01_pp"):
        resim_yaz(k / f"{y}.png")
    for y in ("Setler/nomad/banner/nomad_ui_teto_arama_teto_dans_banner_loop", "Setler/nomad/banner/nomad_ui_teto_arama_ui_dans_banner_loop",
              "Setler/nomad/banner/nomad_cerceve_banner", "Setler/ikili/teto/banner_tam", "Setler/ikili/miku/banner_ayna", "Femme/banner/femme_01_banner", "Femme/banner/femme_gif_01_banner"):
        resim_yaz(k / f"{y}.png", en=180)
    for y in ("Setler/nomad/kaynak/kapak.png", "Setler/nomad/onizleme.png", "Setler/ikili/dikey.png", "Yapılacak/bekleyen/pp/a_pp.png", "Yapılacak/bekleyen/banner/a_banner.png"):
        resim_yaz(k / y, en=64, boy=64 if "dikey" not in y else 160)
    (k / "Setler/bos").mkdir()
    (k / "Setler/nomad/pp/yarim.gif").write_bytes(b"")
    return u, port, k


def test_hazir_setleri_bulur_ve_adina_gore_eslestirir(setli):
    u, port, k = setli
    kod, r, _ = iste(port, "GET", "/api/setler", None, u.anahtar)
    S = {s["ad"]: s for s in json.loads(r)["setler"]}
    assert kod == 200 and list(S) == ["ikili", "nomad", "Femme"] and S["nomad"]["setler"] and not S["Femme"]["setler"]
    assert [len(S[a][t]) for a in S for t in ("pp", "banner")] == [2, 2, 3, 3, 2, 2]     # kaynak, önizleme, dikey, boş dosya ve bekleyenler yok
    es = {p["ad"]: next(b["ad"] for b in s["banner"] if b["id"] == p["es"]) for s in S.values() for p in s["pp"]}
    assert es["nomad_ui_dans_pp_loop"] == "nomad_ui_teto_arama_ui_dans_banner_loop"      # yan yana geçen sözcükler
    assert es["nomad_kafu_cerceveler_pp"] == "nomad_cerceve_banner"                      # ek almış sözcük
    assert es["miku_tam_pp"] == "banner_ayna" and es["teto_pp"] == "banner_tam"          # önce aynı karakterin klasörü
    assert es["femme_01_pp"] == "femme_01_banner" and es["femme_gif_01_pp"] == "femme_gif_01_banner"
    assert hazir.eslestir([k / "a.png"], [], k) == [None] and hazir.eslestir([], [k / "a.png"], k) == []
    assert hazir.preset_adi(k / "Setler/ikili/teto/teto_pp.png", k / "Setler/ikili", "ikili") == "Teto"
    assert hazir.preset_adi(k / "Setler/x/pp.gif", k / "Setler/x", "x_seti") == "X seti"


def test_hazir_yalniz_listelenen_dosyalari_sunar(setli):
    u, port, k = setli
    gizli = hazir.kimlik(k / "Setler/nomad/kaynak/kapak.png")
    ilk = hazir.kimlik(k / "Setler/nomad/pp/nomad_ui_dans_pp_loop.png")
    assert iste(port, "GET", f"/hazir/{ilk}", None, u.anahtar)[0] == 404                 # liste istenmeden hiçbiri
    json.loads(iste(port, "GET", "/api/setler", None, u.anahtar)[1])
    assert iste(port, "GET", f"/hazir/{ilk}", None, u.anahtar)[1] == (k / "Setler/nomad/pp/nomad_ui_dans_pp_loop.png").read_bytes()
    kod, r, y = iste(port, "GET", f"/hazir/{ilk}/k", None, u.anahtar)
    assert kod == 200 and y.getheader("Content-Type") == "image/jpeg" and cv2.imdecode(np.frombuffer(r, np.uint8), 1).shape == (144, 144, 3)
    for yol in (f"/hazir/{gizli}", f"/hazir/{gizli}/k", "/hazir/..", f"/hazir/{ilk}/x"):
        assert iste(port, "GET", yol, None, u.anahtar)[0] == 404, yol
    assert iste(port, "GET", f"/hazir/{ilk}", None, "yanlis")[0] == 403
    (k / "Setler/nomad/pp/nomad_ui_dans_pp_loop.png").write_bytes(b"bozuk")
    assert iste(port, "GET", f"/hazir/{ilk}/k", None, u.anahtar)[0] == 400


def test_hazir_setten_preset(setli):
    u, port, k = setli
    pr = k / preset.KLASOR
    pr.mkdir()
    (pr / "nomad.json").write_text(json.dumps([{"name": "eski", "avatarDataUrl": "x", "nick": "ben"}]), encoding="utf-8")
    once = {f: f.read_bytes() for f in k.rglob("*.*") if f.is_file() and "veri" not in f.parts}
    S = {s["ad"]: s for s in json.loads(iste(port, "GET", "/api/setler", None, u.anahtar)[1])["setler"]}
    L = [[p["id"], p["es"]] for p in S["nomad"]["pp"]]
    kod, r, _ = iste(port, "POST", "/api/hazir-preset", {"ciftler": [*L, L[0], [None, L[0][1]], [None, None], ["", L[0][1]]]}, u.anahtar)
    r = json.loads(r)
    assert kod == 200 and r["dosyalar"] == ["nomad_2.json"] and r["adet"] == 6 and r["kisisel"]
    X = json.loads((pr / "nomad_2.json").read_text(encoding="utf-8"))
    assert len({x["name"] for x in X}) == 6 and all(x["nick"] == "ben" and x["bannerDataUrl"].startswith("data:image/png") for x in X)
    assert "avatarDataUrl" not in X[4] and "avatarDataUrl" not in X[5]
    assert all(f.read_bytes() == b for f, b in once.items())                             # kullanıcının dosyaları olduğu gibi
    assert iste(port, "POST", "/api/hazir-preset", {"ciftler": []}, u.anahtar)[0] == 400
    assert iste(port, "POST", "/api/hazir-preset", {"ciftler": [["yok", None]]}, u.anahtar)[0] == 404
    assert iste(port, "POST", "/api/hazir-preset", {"ciftler": [[["x"], None]]}, u.anahtar)[0] == 400
    (k / "Setler/nomad/pp/nomad_yalniz_pp.png").unlink()
    assert iste(port, "POST", "/api/hazir-preset", {"ciftler": L}, u.anahtar)[0] == 400
    assert sorted(f.name for f in pr.iterdir()) == ["nomad.json", "nomad_2.json"]


# --- yüze göre kırpma ---------------------------------------------------------------
def kirmizi_bul(f):
    """Yüz modeli yerine: kırmızı dikdörtgen yüzdür."""
    h, w = f.shape[:2]
    y, x = np.nonzero((f[:, :, 2] > 180) & (f[:, :, 0] < 90) & (f[:, :, 1] < 90))
    if not len(x):
        return []
    k = [x.min() / w, y.min() / h, (x.max() + 1) / w, (y.max() + 1) / h]
    return [{"yuz": k, "kafa": k, "g": .9}]


def yuzlu(en, boy, x, y, b, alfa=255):
    f = np.full((boy, en, 4), (120, 120, 120, alfa), np.uint8)
    f[y:y + b, x:x + b] = 20, 20, 230, 255
    return f


def test_kirpma_yuze_gore_kayar(monkeypatch):
    monkeypatch.setattr(yuz, "kare_bul", kirmizi_bul)
    A = {"pp_boy": 100, "banner_en": 300, "banner_boy": 100}
    orta = lambda k: (k[0] + k[2] / 2, k[1] + k[3] / 2)
    # yatay resim, yüz sağda: eski ortadan kırpma yüzü keserdi
    k, v = gorsel.yuz_kutu([yuzlu(900, 300, 640, 60, 90)], "pp", A)
    assert v and k[2:] == (300, 300) and abs(orta(k)[0] - 685) < 6
    k, v = gorsel.yuz_kutu([yuzlu(900, 300, 800, 60, 90)], "pp", A)
    assert v and k == (600, 0, 300, 300)                    # kenarda dışarı taşmaz
    # dikey resim, yüz üstte; saydam zemin yüz aramayı bozmaz
    k, v = gorsel.yuz_kutu([yuzlu(300, 1200, 100, 100, 100, 0)], "banner", A)
    assert v and k[2:] == (300, 100) and k[1] < 160 and k[1] + k[3] > 140
    k, v = gorsel.yuz_kutu([yuzlu(900, 600, 200, 100, 120)], "yakin", A)
    assert v and k[2] == k[3] and 140 < k[2] < 340 and abs(orta(k)[0] - 260) < 6 and k[1] <= 100 and k[1] + k[3] >= 220
    # hareketli: yüzün gezdiği yerin ortası
    k, v = gorsel.yuz_kutu([yuzlu(900, 300, 500 + 4 * i, 60, 90) for i in range(21)], "pp", A)
    assert v and abs(orta(k)[0] - 585) < 12
    # yüz yoksa ortadan, kırpma gerekmiyorsa hiç aranmaz
    assert gorsel.yuz_kutu([np.full((300, 900, 4), 120, np.uint8)], "yakin", A) == (None, False)
    for b, f in (("ayni", yuzlu(900, 300, 0, 0, 90)), ("iki", yuzlu(900, 300, 0, 0, 90)), ("pp", yuzlu(300, 300, 0, 0, 90)), ("banner", yuzlu(300, 100, 0, 0, 50))):
        assert gorsel.yuz_kutu([f], b, A) == (None, None)


def test_yuze_yakin_pp_uctan_uca(uyg, monkeypatch, tmp_path):
    monkeypatch.setattr(yuz, "kare_bul", kirmizi_bul)
    u, port = uyg
    y = tmp_path / "ş yan.png"
    cv2.imencode(".png", yuzlu(900, 300, 640, 60, 90))[1].tofile(y)
    monkeypatch.setattr(gorsel.netlik, "Artirici", lambda d: lambda f, boy: cv2.resize(f, boy))
    kod, r, _ = iste(port, "POST", "/api/netlestir", {"yollar": [str(y)], "boyut": "yakin", "duzey": "hizli"}, u.anahtar)
    i = u.isci.isler[json.loads(r)["ids"][0]]
    son = time.time() + 30
    while i["durum"] not in ("bitti", "hata") and time.time() < son:
        time.sleep(.05)
    assert kod == 200 and i["durum"] == "bitti" and i["sonuc"]["yuz"] is True and (i["sonuc"]["en"], i["sonuc"]["boy"]) == (128, 128)
    f = cv2.imdecode(np.fromfile(i["sonuc"]["dosya"], np.uint8), 1)
    m = f[:, :, 2].astype(int) - f[:, :, 0] > 100
    assert m.mean() > .15 and abs(np.nonzero(m)[1].mean() - 64) < 6           # yüz ortada ve büyük


def test_banner_cok_yakin_yuzde_gozleri_keser_mi():
    b, alan = {"en": 1024, "boy": 1024}, (0, 0, 1024, 1024)
    for y0, y1 in ((300, 700), (200, 750), (100, 900), (300, 640)):
        kisi = [{"alan": 1, "k": [(0, (.2, y0 / 1024, .8, y1 / 1024), (.1, max(0, y0 - 150) / 1024, .9, y1 / 1024), .9)]}]
        k = aday.banner_kutu(kisi, 0, 1, b, alan, 1020 / 360)
        goz = y0 + .45 * (y1 - y0)                          # gözler yüz kutusunun ortasına yakın
        assert k["y"] + 30 < goz < k["y"] + k["h"] - 30, (y0, y1, k)


# --- bitince haber ------------------------------------------------------------------
def test_is_bitince_pencere_arkadaysa_haber(uyg, monkeypatch):
    u, _ = uyg
    H = []
    monkeypatch.setattr(sunucu, "yanip_son", H.append)

    class Pen:
        class native:
            class Handle:
                ToInt64 = staticmethod(lambda: 77)
    bekle = lambda i: [time.sleep(.02) for _ in range(500) if u.isci.isler[i]["durum"] in ("bekliyor", "calisiyor")]
    monkeypatch.setattr(u.isci, "netlestir", lambda j: time.sleep(.15))
    bekle(u.isci.ekle("netlestir", None, yol="a.png"))
    time.sleep(.1)
    assert H == []                                          # pencere yok (tarayıcıda)
    u.pencere = Pen
    L = [u.isci.ekle("netlestir", None, yol="a.png") for _ in range(3)]
    [bekle(i) for i in L]
    time.sleep(.1)
    assert H == [77]                                        # her işte değil, hepsi bitince bir kez
    i = u.isci.ekle("netlestir", None, yol="a.png")
    u.isci.iptal(i)
    monkeypatch.setattr(u.isci, "netlestir", lambda j: (_ for _ in ()).throw(video.Iptal()))
    bekle(i)
    bekle(u.isci.ekle("netlestir", None, yol="a.png"))
    time.sleep(.1)
    assert len(H) <= 2                                      # durdurulan iş haber vermez
    monkeypatch.setattr(sunucu, "yanip_son", lambda h: 1 / 0)
    monkeypatch.setattr(u.isci, "netlestir", lambda j: None)
    for _ in range(2):                                      # haber verilemese de kuyruk ölmez
        i = u.isci.ekle("netlestir", None, yol="a.png")
        bekle(i)
        assert u.isci.isler[i]["durum"] == "bitti"
    u.pencere = None
