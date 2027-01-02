import http.client
import json
import time
from pathlib import Path

import pytest
from conftest import video_yaz
from test_motor import ziplayan

from atolye import ayar as ayar_, proje, setler, sunucu

REHBER = "# Baş\r\n\r\n## Videodan kesilen setler\r\naçıklama\r\n\r\n| Set | pp | banner |\r\n|---|---|---|\r\n| beta (Miku, Teto) | 2 | 1 |\r\n| zeta | 3 | 4 |\r\n\r\nson metin ğüş\r\n"


@pytest.mark.parametrize("a,b", [
    ("All I Want for Christmas Is Teto (feat. Kasane Teto).mp4", "all_i_want_for_christmas_is_teto"),
    ("Şarkı İsmi - Çok Güzel [aB3_x].webm", "sarki_ismi_cok_guzel"), ("ノマドワーカー.mp4", "video"), ("CON.mp4", "video_con"),
    ("[only].mp4", "only"), ("Don't Let Me Down (Official Video).mkv", "dont_let_me_down")])
def test_slug(a, b):
    assert setler.slug(a) == b


def hazirla(ayar, ad="kedi"):
    v = ayar.gelen / f"{ad}.mp4"
    v.write_bytes(b"v" * 5000)
    for t, n in (("pp", 2), ("banner", 1)):
        (ayar.gelen / ad / t).mkdir(parents=True)
        for i in range(n):
            (ayar.gelen / ad / t / f"{i}.gif").write_bytes(b"GIF" + bytes([i]))
    return {"set": ad, "yol": str(v)}


def test_gonder_tasir_yapilacak_kalir(ayar):
    ayar.rehber.write_bytes(REHBER.encode())
    r = setler.gonder(ayar, hazirla(ayar), "tasi")
    h = ayar.setler / "kedi"
    assert r["adet"] == {"pp": 2, "banner": 1} and len(list(h.glob("*/*.gif"))) == 3 and (h / "kaynak/kedi.mp4").exists()
    assert ayar.gelen.is_dir() and not list(ayar.gelen.iterdir())
    m = ayar.rehber.read_bytes().decode()
    assert "| kedi | 2 (480×480) | 1 (1020×360) |\r\n| zeta" in m and "son metin ğüş\r\n" in m and m.count("\r\n") == m.count("\n")
    assert len(list((ayar.veri / "yedek").iterdir())) == 1


def test_gonder_ustune_yazmaz_ve_satiri_gunceller(ayar):
    ayar.rehber.write_bytes(REHBER.encode())
    (ayar.setler / "beta/pp").mkdir(parents=True)
    (ayar.setler / "beta/pp/0.gif").write_bytes(b"ESKI")
    (ayar.setler / "beta/pp/eski.gif").write_bytes(b"ESKI")
    setler.gonder(ayar, hazirla(ayar, "beta"), "birak")
    assert (ayar.setler / "beta/pp/0.gif").read_bytes() == b"ESKI" and (ayar.setler / "beta/pp/0_2.gif").exists()
    assert (ayar.gelen / "beta.mp4").exists()
    m = ayar.rehber.read_text(encoding="utf-8")
    assert "| beta (Miku, Teto) | 4 | 1 |" in m and m.count("| beta") == 1


def test_disaridaki_video_kopyalanir(ayar, tmp_path):
    p = hazirla(ayar)
    d = tmp_path / "baska"
    d.mkdir()
    Path(p["yol"]).rename(d / "kedi.mp4")
    p["yol"] = str(d / "kedi.mp4")
    setler.gonder(ayar, p, "tasi")
    assert (d / "kedi.mp4").exists() and (ayar.setler / "kedi/kaynak/kedi.mp4").exists()


def test_yabanci_dosya_olan_klasor_silinmez(ayar):
    p = hazirla(ayar)
    (ayar.gelen / "kedi/notum.txt").write_text("x")
    setler.gonder(ayar, p, "birak")
    assert (ayar.gelen / "kedi/notum.txt").exists()


def test_bozuk_ayar_ve_sinirlar(ayar):
    ayar.dosya.write_text("{bozuk", encoding="utf-8")
    a = type(ayar)(ayar.veri)
    assert a["pp_boy"] == 480
    a.guncelle({"pp_boy": 99999, "fps": "yok", "bilinmeyen": 1, "azami_mb": -3})
    assert a["pp_boy"] == 1024 and a["fps"] == 30 and a["azami_mb"] == 1.0 and "bilinmeyen" not in a.d
    with pytest.raises(ValueError):
        a.guncelle({"sablon_klasoru": "Z:/yok/boyle"})


def test_kimlik_tasininca_degismez(tmp_path):
    a = tmp_path / "a.mp4"
    a.write_bytes(bytes(range(256)) * 20000)
    k = proje.kimlik(a)
    a.rename(tmp_path / "b.mp4")
    assert proje.kimlik(tmp_path / "b.mp4") == k


@pytest.fixture
def uyg(ayar):
    ayar.guncelle({"klasor_izle": False})
    u = sunucu.Uygulama(ayar.veri)
    s, _ = sunucu.baslat(u)
    yield u, s.server_port
    u.kapat()
    s.shutdown()
    s.server_close()


def iste(port, yol, govde=None, **b):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    c.request("POST" if govde is not None else "GET", yol, json.dumps(govde) if govde is not None else None, b)
    y = c.getresponse()
    v = y.read()
    c.close()
    return y.status, v, y


def test_yetkisiz_erisim_kapali(uyg):
    u, port = uyg
    k = {"X-Atolye": u.anahtar}
    assert iste(port, "/api/durum")[0] == 403
    assert iste(port, "/api/durum", **{"X-Atolye": "yanlis"})[0] == 403
    assert iste(port, "/api/durum", **k)[0] == 200
    assert iste(port, "/api/durum", **k, Host="kotu.site")[0] == 403
    assert iste(port, "/api/ekle", {"yollar": []}, **k, Origin="http://kotu.site")[0] == 403
    # yalnız çerezle (başka sayfadan form gibi) yazma isteği geçmez
    assert iste(port, "/api/ekle", {"yollar": []}, Cookie=f"atolye{port}={u.anahtar}")[0] == 403
    assert iste(port, "/web/..%2f..%2fbaslat.pyw", **k)[0] == 404
    assert iste(port, "/web/%2e%2e", **k)[0] == 404
    assert iste(port, "/vekil/..%2f..", **k)[0] == 404
    assert iste(port, "/?k=yanlis")[0] == 403


def bekle(u, sn=90):
    t = time.time()
    while u.isci.acik():
        assert time.time() - t < sn, "iş bitmedi"
        time.sleep(.05)


def test_uctan_uca(uyg, ayar):
    """Yapılacak'a düşen video: çözümle, düzenle, üret, gönder."""
    import numpy as np
    u, port = uyg
    ayar.rehber.write_bytes(REHBER.encode())
    F = np.concatenate([ziplayan(110, (240, 230, 220), w=640, h=360), ziplayan(100, (60, 90, 40), w=640, h=360)])
    v = video_yaz(u.ayar.gelen / "Zıp Zıp (feat. X).mp4", F)
    u.tara()
    assert not u.depo.p                                     # ilk görüşte beklenir: kopyalanıyor olabilir
    u.tara()
    bekle(u)
    k = {"X-Atolye": u.anahtar}
    d = json.loads(iste(port, "/api/durum", **k)[1])
    assert d["videolar"][0]["set"] == "zip_zip" and d["videolar"][0]["aday"] >= 2, d
    pid = d["videolar"][0]["id"]
    p = json.loads(iste(port, f"/api/proje/{pid}", **k)[1])
    a = next(a for a in p["adaylar"] if a["tur"] == "banner")
    s, g, y = iste(port, f"/onizleme/{pid}/{a['id']}", **k)
    assert s == 200 and g[:4] == b"RIFF"
    s, g, y = iste(port, f"/vekil/{pid}", **k, Range="bytes=0-99")
    assert s == 206 and len(g) == 100
    # geçersiz değerler sınıra çekilir ya da reddedilir
    s, g, _ = iste(port, f"/api/aday/{pid}/{a['id']}", {"bas": -50, "son": 99999, "kutu": {"x": -9, "y": 9999, "w": 9000, "h": 1}, "hiz": 99}, **k)
    x = json.loads(g)
    assert s == 200 and x["bas"] == 0 and x["son"] <= 210 and x["hiz"] == 3 and x["kutu"]["x"] >= 0
    assert abs(x["kutu"]["w"] / x["kutu"]["h"] - 1020 / 360) < .05
    assert iste(port, f"/api/aday/{pid}/{a['id']}", {"mod": "yok"}, **k)[0] == 400
    assert iste(port, f"/api/aday/{pid}/{a['id']}", {"kutu": None}, **k)[0] == 400
    # 24 karelik ritimde tam döngü kusursuz, yarım döngü değil
    x = json.loads(iste(port, f"/api/aday/{pid}/{a['id']}", {"bas": 5, "son": 53, "hiz": 1, "mod": "duz", "kutu": {"x": 0, "y": 0, "w": 640, "h": 1}}, **k)[1])
    assert x["mod"] == "loop"
    x = json.loads(iste(port, f"/api/aday/{pid}/{a['id']}", {"bas": 5, "son": 41}, **k)[1])
    assert x["mod"] == "duz"
    r = json.loads(iste(port, f"/api/dongu/{pid}/{a['id']}", {}, **k)[1])["sonuc"]
    assert r and r[0]["mod"] == "loop" and (r[0]["son"] - r[0]["bas"]) % 24 == 0
    e = json.loads(iste(port, f"/api/aday-yeni/{pid}", {"tur": "pp", "kare": 150}, **k)[1])
    assert e["elle"] and e["kutu"]["w"] == e["kutu"]["h"]
    # elle klip başka sahneye taşınabilir, süresini korur
    t = json.loads(iste(port, f"/api/aday-tasi/{pid}/{e['id']}", {"kare": 20}, **k)[1])
    assert t["bas"] == 20 and t["sinir"][1] <= 112 and t["son"] <= t["sinir"][1] and t["ad"] == e["ad"], t
    t = json.loads(iste(port, f"/api/aday-tasi/{pid}/{e['id']}", {"kare": 99999}, **k)[1])
    assert t["sinir"][0] >= 108 and t["son"] <= 210 and t["son"] - t["bas"] >= 12, t
    s, _, _ = iste(port, f"/api/uret/{pid}", {"ids": [a["id"], e["id"]]}, **k)
    assert s == 200 and iste(port, f"/api/gonder/{pid}", {"kaynak": "tasi"}, **k)[0] == 400     # iş sürerken gönderilmez
    bekle(u)
    assert not [i for i in u.isci.liste() if i["durum"] == "hata"], u.isci.liste()
    p = json.loads(iste(port, f"/api/proje/{pid}", **k)[1])
    assert len(p["ciktilar"]) == 2 and all(Path(c["dosya"]).stat().st_size > 1000 for c in p["ciktilar"])
    # aynı ayarla yeniden üretim dosyayı çoğaltmaz, ad değişince eskisi kalmaz
    iste(port, f"/api/aday/{pid}/{e['id']}", {"ad": "Güzel An"}, **k)
    iste(port, f"/api/uret/{pid}", {"ids": [a["id"], e["id"]]}, **k)
    bekle(u)
    G = sorted(f.name for f in (u.ayar.gelen / "zip_zip").glob("*/*.gif"))
    assert len(G) == 2 and any("guzel_an" in g for g in G), G
    s, g, _ = iste(port, f"/api/gonder/{pid}", {"kaynak": "tasi"}, **k)
    assert s == 200, g
    assert (u.ayar.setler / "zip_zip/kaynak/zip_zip.mp4").exists() and not v.exists() and u.ayar.gelen.is_dir()
    assert "| zip_zip | 1 " in ayar.rehber.read_text(encoding="utf-8")
    p = json.loads(iste(port, f"/api/proje/{pid}", **k)[1])
    assert p["durum"] == "gonderildi" and p["var"] and all(c["gonderildi"] for c in p["ciktilar"])
    # yeniden açılınca kayıt durur
    assert proje.Depo(ayar.veri).al(pid)["durum"] == "gonderildi"


def test_iptal_ve_bozuk_video(uyg):
    import numpy as np
    u, port = uyg
    (u.ayar.gelen / "bozuk.mp4").write_bytes(b"abc" * 9999)
    x = u.ekle(u.ayar.gelen / "bozuk.mp4")
    bekle(u)
    assert u.depo.al(x["id"])["hata"]
    y = video_yaz(u.ayar.gelen / "uzun.mp4", np.tile(ziplayan(120, (240, 230, 220), w=640, h=360), (6, 1, 1, 1)))
    x = u.ekle(y)
    j = u.isci.acik()[0]
    time.sleep(.3)
    u.isci.iptal(j["id"])
    bekle(u, 15)
    assert j["durum"] == "iptal" and u.depo.al(x["id"])["durum"] == "yeni"
    assert not list(u.depo.klasor(x["id"]).glob("*.yarim*"))


def test_kurulu_surum_kullanici_dosyasini_program_klasorune_koymaz(monkeypatch, tmp_path):
    """Program klasörü güncellemede silinip yazılır."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    veri, sablon = ayar_.yerler(paket=True)
    assert veri == tmp_path / "GIF Atolyesi" and sablon.name == "GIF Atölyesi" and sablon.parent.is_dir()
    assert not any(ayar_.KOK in (y, *y.parents) for y in (veri, sablon))
    assert ayar_.yerler(paket=False) == (ayar_.KOK / "veri", ayar_.KOK.parent)
