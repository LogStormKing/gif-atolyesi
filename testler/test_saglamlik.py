"""Yarım kalan iş, bozuk kayıt, dolu disk, ad çakışması ve gönderilmiş GIF'lerin korunması."""
import errno
import json
import time
from pathlib import Path

import numpy as np
import pytest
from conftest import video_yaz
from test_dosya import bekle, iste
from test_motor import aday_, ziplayan

from atolye import aday, isler, proje, setler, sunucu, uret, video


@pytest.fixture
def uyg(ayar):
    ayar.guncelle({"klasor_izle": False, "netlik": "kapali", "pp_boy": 128, "banner_en": 300, "banner_boy": 106})
    u = sunucu.Uygulama(ayar.veri)
    s, _ = sunucu.baslat(u)
    yield u, s.server_port
    u.kapat()
    s.shutdown()
    s.server_close()


def projeli(u, ad="kedi.mp4", n=70, renk=(240, 230, 220)):
    """Çözümlemeyi beklemeden, iki adayı hazır bir proje."""
    v = video_yaz(u.ayar.gelen / ad, ziplayan(n, renk, w=320, h=180))
    p = u.depo.ekle(v)
    A = [{**aday_(sinir=[0, n]), "id": f"a{i}", "ad": f"sahne0{i + 1}", "tur": t, "sahne": i + 1, "secili": True, "puan": 80, "yuz": False,
          "elle": False, "benzer": False, "dikis": 0, "tipik": 0, "kamera": False,
          "kutu": {"x": 0, "y": 0, "w": 180, "h": 180} if t == "pp" else {"x": 0, "y": 0, "w": 320, "h": 112}}
         for i, t in enumerate(("pp", "banner"))]
    p.update(bilgi={**video.bilgi(v), "kare": n}, serit=[0, 0, 1, 1], sahneler=[[0, n]], adaylar=A, durum="cozuldu")
    u.depo.kaydet(p)
    return p


def uret_bekle(u, p, ids=("a0", "a1")):
    u.isci.ekle("uret", p["id"], ids=list(ids))
    bekle(u)
    H = [i["hata"] for i in u.isci.liste() if i["durum"] == "hata"]
    assert not H, H


def test_gonderilmis_gif_yeniden_uretince_silinmez(uyg):
    u, _ = uyg
    p = projeli(u)
    uret_bekle(u, p)
    u.gonder(p["id"], "birak")
    eski = sorted((u.ayar.setler / p["set"]).glob("*/*.gif"))
    assert len(eski) == 2
    u.aday_guncelle(p["id"], "a0", {"bas": 12, "son": 44})
    uret_bekle(u, p, ["a0"])
    assert all(e.exists() for e in eski), "Setler'deki GIF silindi"
    C = u.proje_gorunum(p["id"])["ciktilar"]
    assert sorted(c["gonderildi"] for c in C) == [False, True, True]
    # yeni üretileni silmek Setler'dekine dokunmaz
    yeni = next(c for c in C if not c["gonderildi"])
    u.cikti_sil(p["id"], {yeni["id"]})
    assert all(e.exists() for e in eski) and not Path(yeni["dosya"]).exists()


def test_yarim_kalan_gif_gonderilmez(ayar):
    d = ayar.gelen / "kedi/pp"
    d.mkdir(parents=True)
    (d / "iyi.gif").write_bytes(b"GIF89a.....")
    (d / "bos.gif").touch()
    (d / "kalan.yarim.gif").write_bytes(b"GIF89a")
    r = setler.gonder(ayar, {"set": "kedi", "yol": str(ayar.gelen / "yok.mp4")}, "birak")
    assert r["adet"]["pp"] == 1 and [f.name for f in (ayar.setler / "kedi/pp").iterdir()] == ["iyi.gif"]


def test_acilista_yarim_dosyalar_temizlenir(ayar):
    ayar.guncelle({"klasor_izle": False})
    u = sunucu.Uygulama(ayar.veri)
    p = projeli(u)
    d = ayar.gelen / p["set"] / "pp"
    d.mkdir(parents=True)
    (d / "x.gif").touch()
    (d / "x.yarim.gif").write_bytes(b"GIF89a")
    (d / "kullanicinin.gif").write_bytes(b"GIF89a....")
    k = u.depo.klasor(p["id"])
    (k / "vekil.yarim.mp4").write_bytes(b"x")
    (k / "proje.json.1.2.tmp").write_bytes(b"x")
    u.kapat()
    u = sunucu.Uygulama(ayar.veri)
    u.kapat()
    assert [f.name for f in d.iterdir()] == ["kullanicinin.gif"] and [f.name for f in k.iterdir()] == ["proje.json"]


def test_ayni_adli_iki_video_birbirinin_gifini_almaz(uyg):
    u, _ = uyg
    a = projeli(u, "kedi (1).mp4")
    b = projeli(u, "kedi (2).mp4", renk=(60, 90, 40))
    assert a["set"] != b["set"]
    # kullanıcı iki videoyu bilerek aynı sete koyabilir; o zaman da herkes kendininkini gönderir
    u.ad_degistir(b["id"], {"set": a["set"]})
    uret_bekle(u, a)
    uret_bekle(u, b)
    u.gonder(a["id"], "birak")
    C = u.proje_gorunum(b["id"])["ciktilar"]
    assert len(C) == 2 and not any(c["gonderildi"] for c in C)
    u.gonder(b["id"], "birak")
    assert len(list((u.ayar.setler / a["set"]).glob("*/*.gif"))) == 4


def test_yarida_kalan_gonderim_kaydi_bozmaz(uyg, monkeypatch):
    u, _ = uyg
    p = projeli(u)
    uret_bekle(u, p)
    asil, say = setler.shutil.move, []

    def move(a, b):
        say.append(a)
        if len(say) == 2:
            raise PermissionError(13, "kilitli", a)
        return asil(a, b)
    monkeypatch.setattr(setler.shutil, "move", move)
    with pytest.raises((OSError, ValueError)):
        u.gonder(p["id"], "birak")
    C = u.proje_gorunum(p["id"])["ciktilar"]
    assert sorted(c["gonderildi"] for c in C) == [False, True]
    monkeypatch.undo()
    u.gonder(p["id"], "birak")
    assert all(c["gonderildi"] for c in u.proje_gorunum(p["id"])["ciktilar"])


@pytest.mark.parametrize("icerik", ["[]", "null", "{}", '{"id": "x", "durum": "yeni"}', "{yarim", '"metin"'])
def test_bozuk_proje_kaydi_uygulamayi_durdurmaz(ayar, icerik):
    d = ayar.veri / "projeler" / "x"
    d.mkdir(parents=True)
    (d / "proje.json").write_text(icerik, encoding="utf-8")
    ayar.guncelle({"klasor_izle": False})
    u = sunucu.Uygulama(ayar.veri)
    u.durum()
    u.kapat()


def test_disk_dolunca_kuyruk_takilmaz(uyg, monkeypatch):
    u, _ = uyg
    p = projeli(u)
    asil = proje.atomik_yaz

    def dolu(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(proje, "atomik_yaz", dolu)
    u.isci.ekle("cozumle", p["id"])
    bekle(u, 40)
    j = u.isci.liste()[-1]
    assert j["durum"] == "hata" and "yer" in j["hata"].lower(), j
    monkeypatch.setattr(proje, "atomik_yaz", asil)
    u.isci.ekle("cozumle", p["id"])
    bekle(u, 40)
    assert u.isci.liste()[-1]["durum"] == "bitti"


def test_atomik_yazma_artik_birakmaz(tmp_path, monkeypatch):
    from atolye import ayar as A
    monkeypatch.setattr(A, "yerine_koy", lambda *a, **k: (_ for _ in ()).throw(OSError(errno.ENOSPC, "x")))
    with pytest.raises(OSError):
        A.atomik_yaz(tmp_path / "a.json", "{}")
    assert not list(tmp_path.iterdir())


def test_benzer_adaylardan_yalniz_biri_isaretlenir():
    A = [{"id": str(i), "tur": "pp", "ad": f"sahne{i:02d}", "sahne": i, "sinir": [i * 100, i * 100 + 90], "puan": 90 - i, "yuz": True,
          "secili": False, "mod": "loop", "bas": 0, "son": 60} for i in range(3)]
    P = {"0": np.zeros((12, 12, 3), np.float32), "1": np.ones((12, 12, 3), np.float32), "2": np.full((12, 12, 3), 200, np.float32)}
    aday.onerileri_isaretle(A, P)
    assert [a["secili"] for a in A] == [True, False, True] and A[1]["benzer"]


def test_tam_adayi_yalniz_kendi_sahnesini_etkiler():
    o = {"tur": "pp", "yuz": True, "mod": "gecis", "bas": 0, "son": 60, "puan": 80}
    A = [{**o, "id": "1", "ad": "sahne10", "sahne": 10, "sinir": [0, 60]},
         {**o, "id": "2", "ad": "sahne100_tam", "sahne": 100, "sinir": [900, 960], "bas": 900, "son": 960}]
    aday.onerileri_isaretle(A, {})
    assert A[0]["secili"] and A[1]["secili"]


def test_oran_ayari_degisince_goruntu_esnemez(uyg):
    u, port = uyg
    p = projeli(u)
    s, g, _ = iste(port, "/api/ayarlar", {"banner_en": 600, "banner_boy": 300}, **{"X-Atolye": u.anahtar})
    assert s == 200
    k = u.depo.al(p["id"])["adaylar"][1]["kutu"]
    assert abs(k["w"] / k["h"] - 2) < .04, k


def test_yeniden_cozumleme_dosya_adini_cogaltmaz(uyg):
    u, _ = uyg
    v = video_yaz(u.ayar.gelen / "zip.mp4", np.concatenate([ziplayan(110, (240, 230, 220), w=320, h=180), ziplayan(100, (60, 90, 40), w=320, h=180)]))
    p = u.depo.ekle(v)
    for _ in range(2):
        u.isci.ekle("cozumle", p["id"])
        bekle(u)
        uret_bekle(u, p, [a["id"] for a in p["adaylar"]])
    G = [f.stem for f in (u.ayar.gelen / p["set"]).glob("*/*.gif")]
    assert len(G) == len(p["adaylar"]) and not any(g.endswith("_2") for g in G), G


def test_onek_degisince_uretilmis_dosya_yeniden_adlanir(uyg):
    u, _ = uyg
    p = projeli(u)
    uret_bekle(u, p)
    u.ad_degistir(p["id"], {"onek": "pisi"})
    uret_bekle(u, p)
    G = [f.name for f in (u.ayar.gelen / p["set"]).glob("*/*.gif")]
    assert len(G) == 2 and all(g.startswith("pisi_") for g in G), G


def test_dosya_penceresinde_bir_kotu_dosya_digerlerini_engellemez(uyg, monkeypatch):
    u, port = uyg
    (u.ayar.gelen / "not.txt").write_text("x")
    v = video_yaz(u.ayar.gelen / "b.mp4", ziplayan(40, (240, 230, 220), w=320, h=180))
    monkeypatch.setattr(u, "dosya_sec", lambda: [str(u.ayar.gelen / "not.txt"), str(v)])
    s, g, _ = iste(port, "/api/dosya-sec", {}, **{"X-Atolye": u.anahtar})
    d = json.loads(g)
    assert s == 200 and len(d["ids"]) == 1 and "not.txt" in d["uyari"]


def test_betik_turu_kayit_defterinden_etkilenmez(uyg, monkeypatch):
    """Bazı programlar .js türünü text/plain yapar; tarayıcı o zaman arayüzü çalıştırmaz."""
    u, port = uyg
    monkeypatch.setattr(sunucu.mimetypes, "guess_type", lambda *a, **k: ("text/plain", None))
    k = {"X-Atolye": u.anahtar}
    assert "javascript" in iste(port, "/web/app.js", **k)[2].getheader("Content-Type")
    assert "text/css" in iste(port, "/web/style.css", **k)[2].getheader("Content-Type")


def test_gecici_dosyasi_silinen_proje_bilinir(uyg):
    u, port = uyg
    p = projeli(u)
    uret_bekle(u, p)
    u.gonder(p["id"], "birak")
    u.temizle()
    k = {"X-Atolye": u.anahtar}
    s, g, _ = iste(port, f"/api/proje/{p['id']}", **k)
    assert json.loads(g)["temiz"] is True
    s, g, _ = iste(port, f"/api/dongu/{p['id']}/a0", {}, **k)
    assert s == 400 and "çözümle" in json.loads(g)["hata"].lower(), g


def test_hata_iletileri_turkce(uyg, monkeypatch):
    u, port = uyg
    p = projeli(u)
    monkeypatch.setattr(proje, "atomik_yaz", lambda *a, **k: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
    s, g, _ = iste(port, f"/api/sec/{p['id']}", {"ids": ["a0"], "secili": False}, **{"X-Atolye": u.anahtar})
    assert s == 400 and "Diskte yer" in json.loads(g)["hata"], g


def test_ayar_uretim_sirasinda_degisse_de_gif_ayni_ayarla_biter(uyg, monkeypatch):
    u, _ = uyg
    p = projeli(u)
    asil = uret.uret

    def yavas(a, b, kaynak, hedef, ayar, *r, **k):
        u.ayar.guncelle({"pp_boy": 256})
        return asil(a, b, kaynak, hedef, ayar, *r, **k)
    monkeypatch.setattr(isler.uret, "uret", yavas)
    uret_bekle(u, p, ["a0"])
    c = p["ciktilar"][0]
    assert c["en"] == 128 and u.proje_gorunum(p["id"])["ciktilar"][0]["eski"]


def test_buyuk_govde_baglantiyi_bozmaz(uyg):
    import http.client
    u, port = uyg
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    k = {"X-Atolye": u.anahtar}
    try:
        c.request("POST", "/api/sec/x", b"x" * 2_100_000, k)
        assert c.getresponse().status == 400
    except (ConnectionError, http.client.HTTPException):
        pass                                # gövde okunmadan kapanabilir
    c.close()
    assert iste(port, "/api/durum", **k)[0] == 200


def test_uzun_ve_turkce_yol(uyg):
    u, port = uyg
    ad = "Çok Uzun Şarkı İsmi ığüşöç " + "ö" * 170 + ".mp4"
    p = projeli(u, "a.mp4")
    v = Path(p["yol"]).rename(u.ayar.gelen / ad)
    assert len(str(v)) > 260
    u.ekle(v)
    bekle(u)
    x = u.depo.al(p["id"])
    assert Path(x["yol"]).name == ad
    uret_bekle(u, x, [x["adaylar"][0]["id"]])
    u.gonder(x["id"], "tasi")
    assert len(list((u.ayar.setler / x["set"] / "kaynak").iterdir())) == 1


def test_indirme_ara_dosyalari_eklenmez(ayar):
    for ad in ("klip.f137.mp4", "klip.temp.mp4", "klip.mp4", ".gizli.mp4"):
        (ayar.gelen / ad).write_bytes(b"x")
    assert [f.name for f in setler.gelen_videolar(ayar.gelen)] == ["klip.mp4"]


# --- dosya seçme penceresi --------------------------------------------------------------
def test_dosya_penceresinin_yaniti_cozulur():
    from atolye import dosyasec
    son = "\0" * 40
    assert dosyasec.coz("C:\\video ğ\\a b.mp4" + son) == ["C:\\video ğ\\a b.mp4"]
    assert dosyasec.coz("C:\\video ğ\0a b.mp4\0ş.mkv" + son) == ["C:\\video ğ\\a b.mp4", "C:\\video ğ\\ş.mkv"]
    assert dosyasec.coz("D:\\\0a.mp4\0b.mp4" + son) == ["D:\\a.mp4", "D:\\b.mp4"]


def test_dosya_penceresi_kitapligin_takilan_penceresini_kullanmaz(ayar, monkeypatch):
    """.NET'in penceresi hiç görünmeden takılıyordu: Video ekle düğmesi hiçbir şey yapmıyor gibiydi."""
    from types import SimpleNamespace as N

    from atolye import dosyasec
    u = sunucu.Uygulama(ayar.veri)
    u.pencere = N(native=N(Handle=N(ToInt64=lambda: 42)), create_file_dialog=lambda *a, **k: pytest.fail("kitaplığın penceresi açıldı"))
    G = []
    monkeypatch.setattr(dosyasec, "sec", lambda ad, uz, sahip=None, **k: G.append((ad, sahip)) or ["C:\\a.mp4"])
    try:
        assert u.dosya_sec() == ["C:\\a.mp4"] and G == [("Videolar", 42)]
    finally:
        u.kapat()
