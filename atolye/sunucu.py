"""Yalnız bu bilgisayardan erişilen HTTP sunucusu."""
import ctypes
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import traceback
import urllib.parse
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import SURUM, aday, dongu, dosyasec, ekrankarti, gorsel, hazir, isler, netlik, preset, proje, setler, video, yuz
from .ayar import KARE_HIZI as FH
from .ayar import KOK, SABLON, VIDEO_UZANTI, Ayar, hata_metni

WEB = KOK / "web"
PARCA = 2 << 20             # bir istekte en çok bu kadar video baytı
# kayıt defterindeki tür tablosu başka programlarca bozulmuş olabilir, bu yüzden bilinenler sabit
TUR = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".png": "image/png", ".ico": "image/x-icon", ".jpg": "image/jpeg",
       ".webp": "image/webp", ".gif": "image/gif", ".mp4": "video/mp4"}
ADAY_ALAN = {"ad", "bas", "son", "mod", "gecis", "hiz", "ayna", "kutu", "takip", "secili", "genis"}
AZAMI_GENIS = {"pp": 60, "banner": 200}
MONTAJ_ALAN = {"ad", "hiz", "ayna", "secili", "parcalar"}
AZAMI_PARCA, AZAMI_SN = 20, 60


class _Yanip(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD), ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]


def yanip_son(hwnd):
    """Pencere arkadaysa görev çubuğundaki düğmesi öne getirilene kadar yanıp söner."""
    k = ctypes.WinDLL("user32")
    k.GetForegroundWindow.restype = wintypes.HWND
    k.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    s = wintypes.DWORD()
    k.GetWindowThreadProcessId(k.GetForegroundWindow(), ctypes.byref(s))
    if s.value == os.getpid():              # öndeki pencere bizim, belki dosya penceremiz
        return False
    k.FlashWindowEx(ctypes.byref(_Yanip(ctypes.sizeof(_Yanip), hwnd, 2 | 12, 0, 0)))     # yalnız görev çubuğu, öne gelene kadar
    return True


class Uygulama:
    """Sunucunun paylaştığı durum: ayarlar, projeler, işler, klasör izleme."""

    def __init__(self, veri=None):
        self.ayar = Ayar(veri)
        self.depo = proje.Depo(self.ayar.veri)
        self.isci = isler.Isci(self.ayar, self.depo, self._is_bitti)
        self.anahtar = secrets.token_urlsafe(24)
        self.pencere = None                 # pywebview penceresi (varsa)
        self.goster = lambda: None
        self.kapandi = threading.Event()
        self._boy, self._bilinen = {}, {}
        self.hazir, self._kucuk = {}, {}    # Setler sayfasında gösterilen dosyalar: kimlik -> (yol, setin klasörü, setin adı)
        self.gonder_kilit = threading.Lock()
        self.son_istek = 0.0                # arayüz en son ne zaman bir şey istedi
        self.gorsel_yer = self.ayar.veri / "gorsel"
        self._artik_sil()
        threading.Thread(target=self._izle, daemon=True).start()

    def _is_bitti(self, j):
        """Uzun iş bitti, sırada başka iş de yok: başka programa geçmiş kullanıcıya haber verilir."""
        if self.pencere and j["durum"] != "iptal" and not self.isci.acik():
            yanip_son(self.pencere.native.Handle.ToInt64())

    def _artik_sil(self):
        """Uygulama iş ortasında kapandıysa geride kalan kendi yarım dosyalarını siler."""
        L = [*self.depo.kok.glob("*/*.yarim.*"), *self.depo.kok.glob("*/*.tmp"), *self.ayar.gelen.glob("*.yukleniyor")]
        L += [f for f in self.depo.kok.glob("*/onizleme/*.webp") if f.name.count(".") > 1]
        L += [f for f in self.gorsel_yer.glob("*") if f.is_file()]     # tarayıcıdan yüklenmiş resim kopyaları
        L += [f for u in ("*.yarim.gif", "*.tmp") for f in (self.ayar.gelen / gorsel.KLASOR).glob(u)]
        L += (self.ayar.sablon / preset.KLASOR).glob("*.yarim")
        for s in {p["set"] for p in self.depo.p.values()}:
            L += [f for t in ("pp", "banner") for f in (self.ayar.gelen / s / t).glob("*.gif") if setler.yarim_mi(f)]
        for f in L:
            try:
                f.unlink()
            except OSError:
                pass

    # --- Yapılacak klasörünü izleme -----------------------------------------
    def tara(self):
        """Yeni videoları ekler. Kopyalanması süren dosyayı boyutu durana kadar bekletir."""
        for f in setler.gelen_videolar(self.ayar.gelen):
            try:
                st = f.stat()
            except OSError:
                continue
            im = (st.st_size, st.st_mtime_ns)
            if self._bilinen.get(str(f)) == im:
                continue
            if st.st_size == 0 or self._boy.get(str(f)) != im:
                self._boy[str(f)] = im
                continue
            try:
                with open(f, "rb"):
                    pass
                self._ekle(f)
            except OSError:
                continue                    # hâlâ yazılıyor
            except Exception:               # tek bozuk dosya izlemeyi durdurmasın
                traceback.print_exc()
            self._bilinen[str(f)] = im

    def _ekle(self, yol, elle=False):
        once = set(self.depo.p)
        x = self.depo.p.get(proje.kimlik(yol))
        if x and x.get("gizli") and not elle:
            return x                        # kullanıcı listeden kaldırmıştı
        x = self.depo.ekle(yol)
        if x["id"] not in once or (elle and (x["durum"] == "yeni" or x["temiz"])):
            if self.ayar["otomatik_cozumle"] or elle:
                self.isci.ekle("cozumle", x["id"])
        return x

    def _izle(self):
        while not self.kapandi.wait(2.0):
            if self.ayar["klasor_izle"]:
                try:
                    self.tara()
                except Exception:
                    traceback.print_exc()

    def ekle(self, yol):
        yol = Path(str(yol).strip().strip('"'))
        if not yol.is_file():
            raise ValueError("Dosya bulunamadı.")
        if yol.suffix.lower() not in VIDEO_UZANTI:
            raise ValueError(f"Bu tür desteklenmiyor: {yol.suffix or 'uzantısız'}")
        return self._ekle(yol, elle=True)

    def ekle_hepsi(self, yollar):
        """Birden çok dosya: biri olmazsa öbürleri yine eklenir. (kimlikler, uyarı)"""
        L, H = [], []
        for y in yollar:
            try:
                L.append(self.ekle(y)["id"])
            except (ValueError, OSError) as e:
                H.append(f"{Path(str(y)).name}: {hata_metni(e)}")
        if H and not L:
            raise ValueError("; ".join(H))
        return L, "; ".join(H)

    def netlestir(self, d):
        """Hazır GIF ve resimleri netleştirme sırasına koyar; işlerin kimliklerini döner."""
        boyut, duzey = d.get("boyut", "ayni"), d.get("duzey", "hizli")
        if boyut not in gorsel.BOYUT or duzey not in netlik.DUZEY:
            raise ValueError("Geçersiz seçenek.")
        L, H = [], []
        for y in map(Path, d.get("yollar", [])):
            if not y.is_file():
                H.append(f"{y.name}: Dosya bulunamadı.")
            elif y.suffix.lower() not in gorsel.UZANTI:
                H.append(f"{y.name}: Bu tür desteklenmiyor.")
            else:
                L.append(self.isci.ekle("netlestir", None, yol=str(y), boyut=boyut, duzey=duzey))
        if H and not L:
            raise ValueError("; ".join(H))
        return L, "; ".join(H)

    def preset_yaz(self, pid, ciftler):
        """Seçilen pp ve banner'ları ProfileSets dosyasına yazar."""
        with self.depo.kilit:
            p = self.depo.al(pid)
            C = {c["id"]: c for c in p["ciktilar"] if not setler.yarim_mi(Path(c["dosya"]))}
            ad, kok, L = p["set"], p["onek"].replace("_", " "), []
            for x, y in ciftler:
                pp, bn = C.get(x), C.get(y)
                if not pp and not bn:
                    continue
                L.append((f"{kok[:1].upper()}{kok[1:]} {(pp or bn)['ad'].replace('_', ' ')}", pp and Path(pp["dosya"]), bn and Path(bn["dosya"])))
        if not L:
            raise ValueError("Önce GIF üret.")
        return self._preset(ad, L)

    def _preset(self, ad, L):
        adlar, Y = set(), []
        for isim, *x in L:                          # eklentide aynı adlı iki preset ayırt edilemez
            k, i = isim, 2
            while isim in adlar:
                isim, i = f"{k} {i}", i + 1
            adlar.add(isim)
            Y.append((isim, *x))
        D, ek = preset.yaz(self.ayar.sablon, ad, Y)
        return {"dosyalar": [f.name for f in D], "adet": len(Y), "kisisel": ek}

    # --- hazır setler ----------------------------------------------------------
    def hazir_liste(self):
        """Setler'deki ve öbür klasörlerdeki setler. Dışarıya yalnız burada bulunan dosyalar sunulur."""
        S = []
        for ad, d in hazir.klasorler(self.ayar.sablon):
            try:
                F = hazir.dosyalar(d)
                es = hazir.eslestir(F["pp"], F["banner"], d)
                x = {t: [{"id": hazir.kimlik(f), "ad": f.stem, "v": f"{f.stat().st_mtime_ns:x}"} for f in F[t]] for t in F}
            except OSError:
                continue                            # o sırada taşınan ya da silinen set
            if not F["pp"] and not F["banner"]:
                continue
            for t in F:
                self.hazir.update({hazir.kimlik(f): (f, d, ad) for f in F[t]})
            for p, i in zip(x["pp"], es):
                p["es"] = None if i is None else x["banner"][i]["id"]
            S.append({"ad": ad, "setler": d.parent == self.ayar.setler, **x})
        return {"setler": S}

    def hazir_dosya(self, kim):
        if kim not in self.hazir:
            raise KeyError("Bulunamadı")
        f = self.hazir[kim][0]
        if not f.exists():
            raise ValueError(f"{f.name} artık yerinde değil.")
        return f

    def hazir_kucuk(self, kim):
        f = self.hazir_dosya(kim)
        k = kim, f.stat().st_mtime_ns
        if k not in self._kucuk:
            self._kucuk[k] = hazir.kucuk(f)
        return self._kucuk[k]

    def hazir_preset(self, ciftler):
        al = lambda k: self.hazir_dosya(k) if k else None
        L = [(al(x), al(y), self.hazir[x or y]) for x, y in ciftler if x or y]
        if not L:
            raise ValueError("Önce pp ya da banner seç.")
        return self._preset(setler.temiz_ad(L[0][2][2], 60) or "set", [(hazir.preset_adi(*k), pp, bn) for pp, bn, k in L])

    def ayar_guncelle(self, d):
        self.ayar.guncelle(d)
        with self.depo.kilit:                       # banner oranı değiştiyse eski kadrajlar yeni orana uyar
            for p in self.depo.p.values():
                if p["bilgi"]:
                    kutular = lambda: [x["kutu"] for a in p["adaylar"] for x in (a, *(a.get("parcalar") or []))]
                    once = kutular()
                    for a in p["adaylar"]:
                        aday.oranla(a, self.ayar, p["bilgi"])
                    if once != kutular():
                        p["surum"] = time.time()
                        self.depo.kaydet(p)

    def kapat(self):
        self.kapandi.set()
        self.isci.kapat()

    # --- görünüm -------------------------------------------------------------
    def durum(self):
        with self.depo.kilit:
            V = [{"id": p["id"], "ad": p["ad"], "set": p["set"], "durum": p["durum"], "hata": p["hata"], "eklendi": p["eklendi"],
                  "aday": len(p["adaylar"]), "cikti": len(p["ciktilar"]),
                  "bekleyen": sum(not c["gonderildi"] for c in p["ciktilar"]), "sure": (p["bilgi"] or {}).get("sure"),
                  "var": p["yol"], "surum": p.get("surum", 0)}
                 for p in self.depo.p.values() if not p.get("gizli")]
        for v in V:                                     # kopmuş bir ağ sürücüsü yanıt beklerken bütün uygulama durmasın
            v["var"] = Path(v["var"]).exists()
        V.sort(key=lambda v: -v["eklendi"])
        return {"videolar": V, "isler": self.isci.liste(), "ayarlar": self.ayar.d, "surum": SURUM, "sablon": str(SABLON),
                "yuz_modeli": yuz.durum(False),
                "gelen": str(self.ayar.gelen), "setler": str(self.ayar.setler), "pencere": self.pencere is not None, "uzantilar": sorted(VIDEO_UZANTI)}

    def proje_gorunum(self, pid):
        with self.depo.kilit:
            p = json.loads(json.dumps(self.depo.al(pid)))
        for a in p["adaylar"]:
            a["imza"] = isler.imza(a, self.ayar)
        A = {a["id"]: a for a in p["adaylar"]}
        p["netlik_etkin"] = duzey = netlik.etkin(p, self.ayar)
        C = []
        for c in p["ciktilar"]:
            f = Path(c["dosya"])
            if setler.yarim_mi(f):
                continue                    # kullanıcı Gezgin'den silmiş
            a = A.get(c["aday"])
            c["eski"] = bool(a and (isler.imza(a, self.ayar, duzey) != c["imza"] or a["ad"] != c["ad"]) and not c["gonderildi"])
            c["dosya_adi"], c["v"] = f.name, f"{f.stat().st_mtime_ns:x}"
            C.append(c)
        yer = {a["id"]: i for i, a in enumerate(p["adaylar"])}
        C.sort(key=lambda c: (yer.get(c["aday"], 1e9), c.get("zaman", 0)))
        p["ciktilar"] = C
        p["dosya"] = Path(p["yol"]).name
        p["var"] = Path(p["yol"]).exists()
        p["yapilacakta"] = setler.icinde(p["yol"], self.ayar.gelen)
        return p

    # --- düzenleme -------------------------------------------------------------
    def _montaj_dogrula(self, p, a):
        """Her sahne kendi başına klip gibi denetlenir; montajın kendi yeri ilk sahnesininkidir."""
        P = []
        if not isinstance(a["parcalar"], list) or not 1 <= len(a["parcalar"]) <= AZAMI_PARCA:
            raise ValueError(f"Montajda 1 ile {AZAMI_PARCA} arası sahne olabilir.")
        for x in a["parcalar"]:
            y = {"id": a["id"], "tur": a["tur"], "mod": "duz", "gecis": 0, "hiz": 1, "secili": True, "ad": x["ad"], "ayna": x["ayna"],
                 "takip": x["takip"], "bas": x["bas"], "son": x["son"], "kutu": x["kutu"], "sinir": [int(v) for v in x["sinir"][:2]],
                 "iz": [[int(i), float(u), float(v)] for i, u, v in x["iz"][:20000]], "genis": x.get("genis"), "alan": x.get("alan")}
            self.aday_dogrula(p, y)
            t0, t1 = (int(v) for v in x["tam"])
            P.append({**{k: y[k] for k in ("ad", "bas", "son", "kutu", "ayna", "takip", "iz", "sinir", "genis", "alan")}, "yuz": bool(x.get("yuz")),
                      "tam": [max(0, min(t0, y["bas"])), min(p["bilgi"]["kare"], max(t1, y["son"]))]})
        a["hiz"] = round(float(min(max(.25, a["hiz"]), 3)), 2)
        if sum(x["son"] - x["bas"] for x in P) / a["hiz"] > AZAMI_SN * FH:
            raise ValueError(f"Montaj {AZAMI_SN} saniyeyi geçemez. Sahneleri kısalt ya da azalt.")
        a.update(parcalar=P, bas=P[0]["bas"], son=P[0]["son"], sinir=P[0]["sinir"], kutu=dict(P[0]["kutu"]), mod="duz", gecis=0, takip=False,
                 ayna=bool(a["ayna"]), secili=bool(a["secili"]), ad=setler.temiz_ad(str(a["ad"])) or "montaj", yuz=all(x["yuz"] for x in P))
        return a

    def aday_dogrula(self, p, a):
        if a.get("parcalar") is not None:
            return self._montaj_dogrula(p, a)
        b = p["bilgi"]
        n = b["kare"]
        a["bas"] = int(min(max(0, a["bas"]), n - 6))
        a["son"] = int(min(max(a["bas"] + 6, a["son"]), n, a["bas"] + 60 * FH))
        if a["mod"] not in dongu.MODLAR:
            raise ValueError("Geçersiz bitiş türü.")
        a["gecis"] = int(min(max(0, a["gecis"]), 30))
        if a["mod"] == "gecis" and a["gecis"] < 2:
            a["gecis"] = 8
        a["hiz"] = round(float(min(max(.25, a["hiz"]), 3)), 2)
        a["ayna"], a["takip"], a["secili"] = bool(a["ayna"]), bool(a["takip"]) and len(a["iz"]) > 1, bool(a["secili"])
        a["ad"] = setler.temiz_ad(str(a["ad"])) or f"klip_{a['id'][:4]}"
        k = {e: float(a["kutu"][e]) for e in "xywh"}
        if not all(abs(v) < 1e6 for v in k.values()) or k["w"] <= 0 or k["h"] <= 0:
            raise ValueError("Geçersiz kadraj.")
        o = aday.oran(a["tur"], self.ayar)
        w = max(32, k["w"])
        a["kutu"] = aday.sigdir(k["x"], k["y"], w, w / o, (0, 0, b["en"], b["boy"]))
        a["genis"] = int(min(max(0, a.get("genis") or 0), AZAMI_GENIS[a["tur"]]))
        if a.get("alan") is not None:
            x0, y0, x1, y1 = (int(v) for v in a["alan"])
            a["alan"] = [max(0, x0), max(0, y0), min(b["en"], x1), min(b["boy"], y1)] if x0 < x1 and y0 < y1 else None
        s = a["sinir"]
        if a["bas"] < s[0] or a["son"] > s[1]:  # kullanıcı sahnenin dışına uzattı
            a["sinir"] = [min(s[0], a["bas"]), max(s[1], a["son"])]
        return a

    def aday_guncelle(self, pid, cid, d):
        with self.depo.kilit:
            p = self.depo.al(pid)
            a = json.loads(json.dumps(self.depo.aday(pid, cid)))
            montaj = a.get("parcalar") is not None
            alan = MONTAJ_ALAN if montaj else ADAY_ALAN
            d = {k: v for k, v in d.items() if k in alan}
            y = {**a, **d}
            y["kutu"] = dict(y["kutu"])
            self.aday_dogrula(p, y)
            olc = not montaj and any(y[k] != a[k] for k in ("bas", "son", "kutu", "takip", "mod"))
        if olc:
            try:
                self._dikis_olc(p, y)
            except (video.VideoHatasi, OSError, ValueError, RuntimeError):
                pass                        # ölçülemese de düzenleme geçerli
        with self.depo.kilit:
            once, a = a, self.depo.aday(pid, cid)
            # yalnız bu istekte değişenler yazılır; ölçüm sürerken yapılan başka değişiklik ezilmez
            a.update({k: v for k, v in y.items() if k in d or v != once.get(k)})
            self.depo.kaydet(p)
            return {**a, "imza": isler.imza(a, self.ayar)}

    def _kareler(self, p, a, s0, s1):
        """Adayın kadrajıyla [s0, s1) karelerinin karşılaştırma vektörleri."""
        import numpy as np
        b = p["bilgi"]
        if not (self.depo.klasor(p["id"]) / "vekil.mp4").exists():
            raise video.VideoHatasi(isler.GECICI_YOK)
        ve, vb = video.vekil_boyut(b)
        en = min(aday.AN_EN, ve)
        P = np.stack(list(video.vekil_kareler(self.depo.klasor(p["id"]) / "vekil.mp4", s0, s1, en, max(2, round(vb * en / ve / 2) * 2))))
        yolu = None
        if a["takip"]:
            yolu = yuz.yol({"k": [(i, (x, y, x, y), None, 1) for i, x, y in a["iz"]]}, s0, s0 + len(P))
        return dongu.tanim(aday.kirpik(P, a["kutu"], b, yolu), a["kutu"]["w"] / a["kutu"]["h"])

    def _dikis_olc(self, p, a):
        """Elle değişen aralığın dikişini ölçer; 'loop' adını yalnız gerçekten kusursuzsa verir."""
        s0, s1 = max(0, a["bas"] - 1), min(p["bilgi"]["kare"], a["son"] + 2)
        q = self._kareler(p, a, s0, s1)
        L, i = a["son"] - a["bas"], a["bas"] - s0
        C = dongu.dikis_haritasi(q, L) if len(q) > L else []
        if i < len(C) and C[i] == C[i]:
            a["dikis"], a["tipik"] = round(float(C[i]), 2), round(dongu.tipik_hareket(q), 2)
            if a["mod"] in ("loop", "duz"):
                a["mod"] = "loop" if dongu.kusursuz_mu(a["dikis"], a["tipik"]) else "duz"
        elif a["mod"] == "loop":
            a["mod"] = "duz"

    def aday_yeni(self, pid, d):
        """Elle klip: o andaki sahnede, yüze göre kadrajlanmış."""
        p = self.depo.al(pid)
        if not p["bilgi"]:
            raise ValueError("Önce video çözümlenmeli.")
        b, tur = p["bilgi"], d.get("tur")
        if tur not in ("pp", "banner"):
            raise ValueError("Tür pp ya da banner olmalı.")
        t = int(min(max(0, d.get("kare", 0)), b["kare"] - 7))
        yeri = self._yer(p, tur, t, 3 * FH)         # yüz arama sürerken uygulama beklemesin diye kilitsiz
        with self.depo.kilit:
            adlar, no = {a["ad"] for a in p["adaylar"]}, 1
            while f"elle{no:02d}" in adlar:
                no += 1
            a = {"id": aday.yeni_id(), "tur": tur, "ad": f"elle{no:02d}", "sahne": 0, "mod": "gecis", "gecis": 8, "hiz": 1.0,
                 "ayna": False, "takip": False, "dikis": 0, "tipik": 0, "kamera": False, "puan": 0, "secili": True,
                 "elle": True, "benzer": False, **yeri}
            self.aday_dogrula(p, a)
            p["adaylar"].insert(0, a)
            self.depo.kaydet(p)
            return a

    def _yer(self, p, tur, t, boy):
        """t karesindeki sahnede bir klip yeri: aralık ve (varsa yüze göre) kadraj."""
        b = p["bilgi"]
        s = next((x for x in p["sahneler"] if x[0] <= t < x[1]), None)
        sin = list(s) if s else [t, min(b["kare"], t + 3 * FH)]
        bas, son = t, min(sin[1], t + boy)
        if son - bas < 12:
            bas = max(sin[0], son - boy)
        alan, o = aday.icerik(b, p["serit"]), aday.oran(tur, self.ayar)
        y = {"sinir": sin, "bas": bas, "son": son, "iz": [], "yuz": False, "genis": 0, "alan": [int(round(v)) for v in alan]}
        yakin = next((a for a in p["adaylar"] if a["tur"] == tur and not a["elle"] and a["sinir"][0] <= t < a["sinir"][1]), None)
        if yakin:
            return {**y, "kutu": dict(yakin["kutu"]), "iz": list(yakin["iz"]), "yuz": yakin["yuz"], "alan": yakin.get("alan") or y["alan"]}
        try:
            adim = max(1, (son - bas) // 5)             # karakter kareye sonradan girebilir
            F = list(video.vekil_kareler(self.depo.klasor(p["id"]) / "vekil.mp4", bas, son, *video.vekil_boyut(b, 640), adim))
            with ekrankarti.KILIT.acele():
                kisi = yuz.kisiler({bas + i * adim: yuz.kare_bul(f) for i, f in enumerate(F)}, bas, son)
        except (video.VideoHatasi, OSError, RuntimeError):
            kisi = []
        if kisi:
            kutu = aday.pp_kutu(kisi[0], bas, son, b, alan, self.ayar) if tur == "pp" else aday.banner_kutu(kisi, bas, son, b, alan, o)
            return {**y, "kutu": kutu, "yuz": True}
        w = min(alan[2] - alan[0], (alan[3] - alan[1]) * o) * (.9 if tur == "pp" else 1)
        return {**y, "kutu": aday.sigdir((alan[0] + alan[2] - w) / 2, (alan[1] + alan[3] - w / o) / 2, w, w / o, alan)}

    def aday_tasi(self, pid, cid, d):
        """Klibi videonun başka bir yerine götürür, oradaki yüze göre kadrajlar."""
        p, a = self.depo.al(pid), self.depo.aday(pid, cid)
        if a.get("parcalar"):
            raise ValueError("Montaj taşınamaz.")
        t = int(min(max(0, d.get("kare", 0)), p["bilgi"]["kare"] - 7))
        yeri = self._yer(p, a["tur"], t, max(FH, a["son"] - a["bas"]))
        with self.depo.kilit:
            a = self.depo.aday(pid, cid)
            y = {**a, **yeri, "takip": False, "birlesik": False}
            if y["mod"] == "loop":
                y["mod"] = "duz"
            self.aday_dogrula(p, y)
            a.update(y)
            self.depo.kaydet(p)
            return {**a, "imza": isler.imza(a, self.ayar)}

    def montaj_yap(self, pid, ids, sn):
        """Seçilen klipleri videodaki sırayla tek GIF'te toplar."""
        with self.depo.kilit:
            p = self.depo.al(pid)
            A = [a for a in p["adaylar"] if a["id"] in ids and not a.get("parcalar")]
            if len(A) < 2 or len({a["tur"] for a in A}) != 1:
                raise ValueError("Montaj için aynı türden en az iki klip seç.")
            if len(A) > AZAMI_PARCA:
                raise ValueError(f"Montajda en çok {AZAMI_PARCA} sahne olabilir.")
            adlar, no = {a["ad"] for a in p["adaylar"]}, 1
            while f"montaj{no:02d}" in adlar:
                no += 1
            m = self.aday_dogrula(p, aday.montaj(sorted(A, key=lambda a: a["bas"]), f"montaj{no:02d}", float(min(max(.3, sn), 10))))
            p["adaylar"].insert(0, m)
            self.depo.kaydet(p)
            return m

    def aday_kopya(self, pid, cid):
        with self.depo.kilit:
            p = self.depo.al(pid)
            a = json.loads(json.dumps(self.depo.aday(pid, cid)))
            adlar = {x["ad"] for x in p["adaylar"]}
            i = 2
            while f"{a['ad']}_{i}" in adlar:
                i += 1
            a.update(id=aday.yeni_id(), ad=f"{a['ad']}_{i}", elle=True, secili=True)
            p["adaylar"].insert(next(i for i, x in enumerate(p["adaylar"]) if x["id"] == cid) + 1, a)
            self.depo.kaydet(p)
            return a

    def aday_sil(self, pid, cid):
        with self.depo.kilit:
            p = self.depo.al(pid)
            a = self.depo.aday(pid, cid)
            # yanlışlıkla silinen geri alınabilsin diye son silinenler yerleriyle saklanır
            p["silinen"] = [*(p.get("silinen") or [])[-19:], [p["adaylar"].index(a), a]]
            p["adaylar"] = [x for x in p["adaylar"] if x is not a]
            self.depo.kaydet(p)

    def aday_geri(self, pid, cid, d):
        """Silinen adayı geri getirir; 'aday' verilmişse düzenleyicinin açıldığı andaki hâline döndürür."""
        with self.depo.kilit:
            p = self.depo.al(pid)
            e = d.get("aday")
            if e is None:
                s = next((s for s in p.get("silinen") or [] if s[1]["id"] == cid), None)
                if not s:
                    raise KeyError("Silinen klip bulunamadı.")
                yer = s[0]                              # yer, silindiği andaki sıraya göre: sonradan silinenler hesaba katılır
                for t in p["silinen"][p["silinen"].index(s) + 1:]:
                    if t[0] < yer:
                        yer -= 1
                    else:
                        t[0] += 1
                p["silinen"].remove(s)
                p["adaylar"].insert(min(yer, len(p["adaylar"])), s[1])
                a = s[1]
                aday.oranla(a, self.ayar, p["bilgi"])
            elif self.depo.aday(pid, cid).get("parcalar"):
                a = self.depo.aday(pid, cid)
                a.update(self.aday_dogrula(p, {**a, **{k: e[k] for k in MONTAJ_ALAN}}))
            else:
                a, n = self.depo.aday(pid, cid), p["bilgi"]["kare"]
                e = {"genis": 0, "alan": None, **e}
                y = {**a, **{k: e[k] for k in ADAY_ALAN}, "kutu": dict(e["kutu"]), "alan": e["alan"]}
                y["iz"] = [[int(i), float(u), float(v)] for i, u, v in e["iz"][:20000]]
                y["sinir"] = [int(max(0, e["sinir"][0])), int(min(n, e["sinir"][1]))]
                y["yuz"], y["birlesik"] = bool(e["yuz"]), bool(e.get("birlesik"))
                y["dikis"], y["tipik"] = float(e["dikis"]), float(e["tipik"])
                a.update(self.aday_dogrula(p, y))
            self.depo.kaydet(p)
            return {**a, "imza": isler.imza(a, self.ayar)}

    def dongu_bul(self, pid, cid, d):
        """Kullanıcının ayarladığı aralığın yakınında en iyi döngü noktaları."""
        with self.depo.kilit:
            p = self.depo.al(pid)
            a = {**self.depo.aday(pid, cid), **{k: v for k, v in d.items() if k in ADAY_ALAN}}
            if a.get("parcalar"):
                raise ValueError("Montajda döngü aranmaz.")
            a["kutu"] = dict(a["kutu"])
            self.aday_dogrula(p, a)
            vurus = (p.get("ritim") or {}).get("vurus")
            if d.get("ritim") and not vurus:
                raise ValueError("Bu videoda belirgin bir müzik ritmi bulunamadı.")
        pay = FH if d.get("dar") else 3 * FH
        s0, s1 = max(a["sinir"][0], a["bas"] - pay), min(a["sinir"][1], a["son"] + pay)
        q = self._kareler(p, a, s0, s1)
        tip = dongu.tipik_hareket(q)
        if d.get("ritim"):
            out = []
            for r in dongu.vurusta(q, a["bas"] - s0, a["son"] - s0, vurus):
                m, g = dongu.bitis_sec(r["son"] - r["bas"], r["dikis"], tip, a["kamera"])
                # ileri-geri oynatma uzunluğu ikiye katlar, vuruş kayar
                out.append({"bas": r["bas"] + s0, "son": r["son"] + s0, "dikis": r["dikis"], "vurus": r["kat"],
                            "mod": "gecis" if m == "bumerang" else m, "gecis": g or 8 if m != "loop" else 0})
            return out
        ar = None
        if d.get("dar"):
            x, y = a["bas"] - s0, a["son"] - s0
            ar = (x - FH // 2, x + FH // 2, y - FH // 2, y + FH // 2)
        R = dongu.ara(q, enaz=.6, encok=max(self.ayar["azami_sn"], (a["son"] - a["bas"]) / FH + 1),
                      ideal=min(self.ayar["ideal_sn"], (a["son"] - a["bas"]) / FH) if d.get("dar") else self.ayar["ideal_sn"], adet=4, aralik=ar, vurus=vurus)
        out = []
        for r in R:
            m, g = dongu.bitis_sec(r["son"] - r["bas"], r["dikis"], tip, a["kamera"])
            out.append({"bas": r["bas"] + s0, "son": r["son"] + s0, "dikis": r["dikis"], "mod": m, "gecis": g})
        return out

    def ad_degistir(self, pid, d):
        with self.depo.kilit:
            p = self.depo.al(pid)
            if "set" in d and str(d["set"]).strip():
                yeni = setler.slug(str(d["set"]) + ".xx")
                if yeni != p["set"] and (self.isci.acik(pid) or any(not c["gonderildi"] and Path(c["dosya"]).exists() for c in p["ciktilar"])):
                    raise ValueError("Üretilmiş GIF'ler varken set adı değişmez. Önce gönder ya da sil.")
                p["set"] = yeni
            if "onek" in d:
                p["onek"] = setler.temiz_ad(str(d["onek"]), 24) or p["onek"]
            if d.get("netlik") in netlik.DUZEY:
                p["netlik"] = d["netlik"]
            self.depo.kaydet(p)

    def cikti_sil(self, pid, idler):
        """Üretilmiş GIF'leri çöpe atar. Setler'e gönderilmişse rehberdeki sayı da yenilenir."""
        with self.depo.kilit:
            p = self.depo.al(pid)
            setten = set()
            try:
                for c in [c for c in p["ciktilar"] if c["id"] in idler]:
                    f = Path(c["dosya"])
                    if f.exists():
                        setler.cope_at(f)
                    p["ciktilar"].remove(c)
                    if c["gonderildi"]:
                        setten.add(f.parent.parent)
                        continue
                    for a in p["adaylar"]:      # yeniden üretilmesin diye işareti de kalkar
                        if a["id"] == c["aday"]:
                            a["secili"] = False
            finally:                            # biri silinemese de silinenler kayda geçsin
                self.depo.kaydet(p)
            kok = self.ayar.gelen / p["set"]
        for d in (kok / "pp", kok / "banner", kok):
            try:
                d.rmdir()
            except OSError:
                pass
        for h in setten:                            # rehber kilitliyse hata verir, geri kalan iş ondan önce bitsin
            if h.parent == self.ayar.setler:
                setler.rehbere_yaz(self.ayar, h.name)

    def gonder(self, pid, islem):
        if islem not in ("tasi", "birak", "cop"):
            raise ValueError("Geçersiz seçenek.")
        if self.isci.acik(pid):
            raise ValueError("Bu video için iş sürüyor. Bitince gönder.")
        with self.gonder_kilit, self.depo.kilit:
            p = self.depo.al(pid)
            eski = p["yol"]
            baska = {c["dosya"] for x in self.depo.p.values() if x is not p for c in x["ciktilar"] if not c["gonderildi"]}

            def tasindi(once, yeni):
                for c in p["ciktilar"]:
                    if c["dosya"] == once:
                        c["dosya"], c["gonderildi"] = yeni, True
            try:
                r = setler.gonder(self.ayar, p, islem, baska, tasindi, [(c["tur"], c["dosya"]) for c in p["ciktilar"] if not c["gonderildi"]])
            except OSError as e:
                self.depo.kaydet(p)
                raise ValueError(f"Bir bölümü gönderilemedi, kalanlar yerinde duruyor. {hata_metni(e)}") from e
            p["ciktilar"] = [c for c in p["ciktilar"] if Path(c["dosya"]).exists()]
            p["durum"] = "gonderildi"
            self._bilinen.pop(eski, None)
            self.depo.kaydet(p)
            return r

    def dosya_sec(self, ne="Videolar", uzanti=VIDEO_UZANTI):
        """Yerel dosya seçme penceresi."""
        if not self.pencere:
            raise ValueError("Dosya penceresi yalnız uygulama penceresinde açılır. Dosyayı buraya sürükle.")
        return dosyasec.sec(ne, uzanti, self.pencere.native.Handle.ToInt64())

    def temizle(self):
        """Gönderilmiş projelerin vekil video ve önizlemelerini siler (yeniden üretilebilir)."""
        bos = 0
        for p in list(self.depo.p.values()):
            if (p["durum"] == "gonderildi" or p.get("gizli")) and not self.isci.acik(p["id"]):
                k = self.depo.klasor(p["id"])
                for f in [k / "vekil.mp4", k / "serit.jpg", *k.glob("onizleme/*")]:
                    try:
                        bos += f.stat().st_size
                        f.unlink()
                    except OSError:
                        pass
                with self.depo.kilit:
                    p["durum"] = "gonderildi" if p["durum"] == "gonderildi" else "yeni"
                    p["temiz"], p["surum"] = True, time.time()
                    self.depo.kaydet(p)
        return bos


class Istek(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    u: Uygulama = None

    def log_message(self, *a):
        pass

    # --- yanıtlar ------------------------------------------------------------
    def _bas(self, kod, tur, n, **ek):
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(n))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if self.close_connection:
            self.send_header("Connection", "close")
        for k, v in ek.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()

    def veri(self, b, tur, onbellek="no-store"):
        self._bas(200, tur, len(b), Cache_Control=onbellek)
        if self.command != "HEAD":
            self.wfile.write(b)

    def json(self, d, kod=200):
        b = json.dumps(d, ensure_ascii=False).encode()
        self._bas(kod, "application/json; charset=utf-8", len(b), Cache_Control="no-store")
        if self.command != "HEAD":
            self.wfile.write(b)

    def dosya(self, yol: Path, onbellek="no-cache", tur=None):
        try:
            f = open(yol, "rb")
        except OSError:
            return self.json({"hata": "Bulunamadı"}, 404)
        with f:
            n = os.fstat(f.fileno()).st_size
            tur = tur or TUR.get(yol.suffix.lower()) or mimetypes.guess_type(yol.name)[0] or "application/octet-stream"
            if tur.startswith("text/"):
                tur += "; charset=utf-8"
            a, b, kod, ek = 0, n - 1, 200, {}
            # Oynatıcı bağlantıyı yarım bırakıp bekletebilir; dosya o sırada açık kalırsa Windows
            # üzerine yazmaya ve taşımaya izin vermez. Bu yüzden parça belleğe alınır, dosya hemen kapanır.
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if m and (m[1] or m[2]) and n:
                if m[1]:
                    a = int(m[1])
                    b = min(n - 1, int(m[2])) if m[2] else n - 1
                else:
                    a = max(0, n - int(m[2]))
                b = min(b, a + PARCA - 1)
                if a >= n or a > b:
                    return self._bas(416, tur, 0, Content_Range=f"bytes */{n}")
                kod, ek = 206, {"Content_Range": f"bytes {a}-{b}/{n}"}
            f.seek(a)
            v = b"" if self.command == "HEAD" else f.read(b - a + 1)
        self._bas(kod, tur, b - a + 1, Accept_Ranges="bytes", Cache_Control=onbellek, **ek)
        if v:
            self.wfile.write(v)

    # --- güvenlik --------------------------------------------------------------
    def izinli(self):
        """Başka sitelerin tarayıcı üzerinden bu sunucuyu kullanmasını engeller."""
        ev = self.headers.get("Host", "")
        if ev not in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
            return False
        kay = self.headers.get("Origin")
        if kay and kay not in (f"http://{ev}",):
            return False
        cer = dict(x.strip().split("=", 1) for x in self.headers.get("Cookie", "").split(";") if "=" in x)
        ver = self.headers.get("X-Atolye") or cer.get(f"atolye{self.server.server_port}") or ""
        if not secrets.compare_digest(ver.encode(), self.u.anahtar.encode()):
            return False
        return self.command in ("GET", "HEAD") or bool(self.headers.get("X-Atolye"))

    def _yurut(self, f):
        try:
            f()
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except KeyError as e:
            self.json({"hata": str(e.args[0]) if e.args else "Bulunamadı"}, 404)
        except (TypeError, AttributeError):         # alanın türü yanlış
            traceback.print_exc()
            self.json({"hata": "Geçersiz istek."}, 400)
        except (ValueError, video.VideoHatasi, OSError, MemoryError) as e:
            self.json({"hata": hata_metni(e)}, 400)
        except Exception as e:
            traceback.print_exc()
            self.json({"hata": f"Beklenmeyen hata: {type(e).__name__}"}, 500)

    def do_GET(self):
        self._yurut(self._get)

    do_HEAD = do_GET

    def do_POST(self):
        self._yurut(self._post)

    def do_PUT(self):
        self._yurut(self._put)

    def _get(self):
        y = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(y.query))
        yol = urllib.parse.unquote(y.path)
        if yol == "/" and "k" in q:         # ilk açılış: anahtarı çereze al, adresten sil
            if not secrets.compare_digest(q["k"].encode(), self.u.anahtar.encode()):
                return self.json({"hata": "Yetkisiz"}, 403)
            return self._bas(302, "text/plain", 0, Location="/", Set_Cookie=
                             f"atolye{self.server.server_port}={self.u.anahtar}; HttpOnly; SameSite=Strict; Path=/")
        if not self.izinli():
            return self.json({"hata": "Bu sayfa yalnız GIF Atölyesi uygulamasından açılır."}, 403)
        self.u.son_istek = time.time()
        if yol == "/":
            b = (WEB / "index.html").read_text(encoding="utf-8").replace("%ANAHTAR%", self.u.anahtar).encode()
            self._bas(200, "text/html; charset=utf-8", len(b), Cache_Control="no-store", Content_Security_Policy=
                      "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            return self.wfile.write(b)
        P = yol.strip("/").split("/")
        if P[0] == "web" and len(P) == 2 and re.fullmatch(r"[\w.-]+", P[1]):
            return self.dosya(WEB / P[1])
        if P == ["api", "durum"]:
            return self.json(self.u.durum())
        if P == ["api", "setler"]:
            return self.json(self.u.hazir_liste())
        if P[0] == "hazir" and len(P) == 2:
            return self.dosya(self.u.hazir_dosya(P[1]))
        if P[0] == "hazir" and len(P) == 3 and P[2] == "k":
            return self.veri(self.u.hazir_kucuk(P[1]), "image/jpeg", "private, max-age=31536000, immutable")
        if P[:2] == ["api", "proje"] and len(P) == 3:
            return self.json(self.u.proje_gorunum(P[2]))
        if P[0] == "onizleme" and len(P) == 3:
            f = self.u.isci.onizleme(P[1], P[2])
            # klip o arada değiştiyse yeni görüntü eski adresle saklanmasın; geri alınca yanlış önizleme görünürdü
            ayni = f.name.startswith(f"{P[2]}_{q.get('v')}_")
            return self.dosya(f, "private, max-age=31536000, immutable" if ayni else "no-store", "image/webp")
        if P[0] in ("vekil", "serit") and len(P) == 2:
            self.u.depo.al(P[1])
            return self.dosya(self.u.depo.klasor(P[1]) / ("vekil.mp4" if P[0] == "vekil" else "serit.jpg"))
        if P[0] == "cikti" and len(P) == 3:
            c = next((c for c in self.u.depo.al(P[1])["ciktilar"] if c["id"] == P[2]), None)
            if c:
                return self.dosya(Path(c["dosya"]), tur="image/gif")
        if P[0] == "karsilastir" and len(P) == 4 and P[3] in netlik.DUZEY:
            return self.veri(self.u.isci.tek_kare(P[1], P[2], int(q["kare"]) if "kare" in q else None, P[3], int(q.get("parca", 0))), "image/png")
        if P[0] == "parca" and len(P) == 4:
            return self.veri(self.u.isci.tek_kare(P[1], P[2], parca=int(P[3])), "image/jpeg")
        if P[0] == "net" and len(P) == 3:
            i = self.u.isci.isler.get(int(P[1]))
            if i and i["tur"] == "netlestir" and (P[2] == "once" or i["sonuc"]):
                f = Path(i["_ek"]["yol"] if P[2] == "once" else i["sonuc"]["dosya"])
                return self.dosya(f, tur={".bmp": "image/bmp", ".apng": "image/png", ".jpeg": "image/jpeg"}.get(f.suffix.lower()))
        self.json({"hata": "Bulunamadı"}, 404)

    def _govde(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 <= n <= 2_000_000:
            self.close_connection = True            # okunmayan gövde sonraki isteğe karışmasın
            raise ValueError("İstek çok büyük.")
        d = json.loads(self.rfile.read(n) or b"{}")
        if not isinstance(d, dict):
            raise ValueError("Geçersiz istek.")
        return d

    def _post(self):
        if not self.izinli():
            self.close_connection = True
            return self.json({"hata": "Yetkisiz"}, 403)
        d, u = self._govde(), self.u
        P = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).strip("/").split("/")[1:]
        ne, pid, cid = (P + [None] * 3)[:3]
        tamam = lambda **k: self.json({"tamam": True, **k})
        if ne == "ekle":
            L, uy = u.ekle_hepsi(d.get("yollar", []))
            return tamam(ids=L, uyari=uy)
        if ne == "dosya-sec":
            L, uy = u.ekle_hepsi(u.dosya_sec())
            return tamam(ids=L, uyari=uy)
        if ne == "gorsel-sec":
            return tamam(yollar=u.dosya_sec("GIF ve resimler", gorsel.UZANTI))
        if ne == "netlestir":
            L, uy = u.netlestir(d)
            return tamam(ids=L, uyari=uy)
        if ne == "net-ac":
            i = u.isci.isler.get(int(pid))
            f = Path(i["sonuc"]["dosya"]) if i and i.get("sonuc") else None
            if not f or not f.exists():
                raise ValueError("Dosya artık yerinde değil.")
            subprocess.Popen(f'explorer /select,"{f}"')
            return tamam()
        if ne == "preset":
            return self.json(u.preset_yaz(pid, [(x, y) for x, y in d.get("ciftler", [])]))
        if ne == "hazir-preset":
            return self.json(u.hazir_preset([(x, y) for x, y in d.get("ciftler", [])]))
        if ne == "montaj":
            return self.json(u.montaj_yap(pid, set(d.get("ids", [])), d.get("sn", 1.5)))
        if ne == "cozumle":
            p = u.depo.al(pid)
            if not Path(p["yol"]).exists():
                raise ValueError("Özgün video yerinde yok.")
            return tamam(id=u.isci.ekle("cozumle", pid))
        if ne == "iptal":
            u.isci.iptal(int(pid))
            return tamam()
        if ne == "kaldir":
            p = u.depo.al(pid)
            for i in u.isci.acik(pid):
                u.isci.iptal(i["id"])
            with u.depo.kilit:
                p["gizli"] = True
                u.depo.kaydet(p)
            return tamam()
        if ne == "ad":
            u.ad_degistir(pid, d)
            return tamam(set=u.depo.al(pid)["set"], onek=u.depo.al(pid)["onek"])
        if ne == "aday":
            return self.json(u.aday_guncelle(pid, cid, d))
        if ne == "aday-yeni":
            return self.json(u.aday_yeni(pid, d))
        if ne == "aday-tasi":
            return self.json(u.aday_tasi(pid, cid, d))
        if ne == "aday-kopya":
            return self.json(u.aday_kopya(pid, cid))
        if ne == "aday-sil":
            u.aday_sil(pid, cid)
            return tamam()
        if ne == "aday-geri":
            return self.json(u.aday_geri(pid, cid, d))
        if ne == "dongu":
            return self.json({"sonuc": u.dongu_bul(pid, cid, d)})
        if ne == "sec":
            ids = set(d.get("ids", []))
            with u.depo.kilit:
                p = u.depo.al(pid)
                for a in p["adaylar"]:
                    if a["id"] in ids:
                        a["secili"] = bool(d.get("secili"))
                u.depo.kaydet(p)
            return tamam()
        if ne == "uret":
            p = u.depo.al(pid)
            ids = [a["id"] for a in p["adaylar"] if a["id"] in set(d.get("ids", []))]
            if not ids:
                raise ValueError("Önce en az bir klip seç.")
            if any(i["tur"] == "uret" for i in u.isci.acik(pid)):
                raise ValueError("Bu video için üretim zaten sürüyor.")
            return tamam(id=u.isci.ekle("uret", pid, ids=ids))
        if ne == "gonder":
            return self.json(u.gonder(pid, d.get("kaynak", u.ayar["kaynak_islem"])))
        if ne == "cikti-sil":
            u.cikti_sil(pid, set(d.get("ids", [])))
            return tamam()
        if ne == "ac" and d.get("hazir"):
            subprocess.Popen(f'explorer /select,"{u.hazir_dosya(d["hazir"])}"')
            return tamam()
        if ne == "ac":
            yer = {"gelen": u.ayar.gelen, "setler": u.ayar.setler, "preset": u.ayar.sablon / preset.KLASOR,
                   "net": u.ayar.gelen / gorsel.KLASOR}.get(d.get("yer"))
            if pid:
                p = u.depo.al(pid)
                s, g = u.ayar.setler / p["set"], u.ayar.gelen / p["set"]
                yer = g if g.exists() else s if s.exists() else u.ayar.gelen
                if d.get("cikti"):
                    c = next((c for c in p["ciktilar"] if c["id"] == d["cikti"]), None)
                    if c and Path(c["dosya"]).exists():
                        subprocess.Popen(f'explorer /select,"{Path(c["dosya"])}"')
                        return tamam()
            if not yer or not yer.exists():
                raise ValueError("Klasör henüz yok.")
            os.startfile(str(yer))
            return tamam()
        if ne == "ayarlar":
            u.ayar_guncelle(d)
            return self.json(u.ayar.d)
        if ne == "temizle":
            return tamam(mb=round(u.temizle() / 1e6, 1))
        if ne == "goster":
            u.goster()
            return tamam()
        self.json({"hata": "Bulunamadı"}, 404)

    def _put(self):
        """Sürüklenen dosyanın yolu bilinmiyorsa içeriği Yapılacak'a kaydedilir."""
        self.close_connection = True                    # gövde yarım okunursa sonraki isteğe karışmasın
        if not self.izinli():
            return self.json({"hata": "Yetkisiz"}, 403)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
        ad = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(q.get("ad", "")).name).strip(". ")[-150:]
        n = int(self.headers.get("Content-Length") or 0)
        resim = q.get("ne") == "gorsel"
        if Path(ad).suffix.lower() not in (gorsel.UZANTI if resim else VIDEO_UZANTI) or n <= 0:
            raise ValueError("Bu dosya türü desteklenmiyor.")
        g = self.u.gorsel_yer if resim else self.u.ayar.gelen
        g.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(g).free < n + 500_000_000:
            raise ValueError("Diskte yer yok.")
        y = setler.essiz(g / ad)
        gec = y.with_name(y.name + ".yukleniyor")
        try:
            with open(gec, "wb") as f:
                kal = n
                while kal:
                    p = self.rfile.read(min(1 << 20, kal))
                    if not p:
                        raise ConnectionError("Yükleme yarıda kaldı.")
                    f.write(p)
                    kal -= len(p)
            x = None if resim else self.u.depo.p.get(proje.kimlik(gec))
            if x and Path(x["yol"]).is_file():
                y = Path(x["yol"])                      # aynı video zaten duruyor, ikinci kopyası bırakılmaz
            else:
                gec.replace(y)
        finally:
            gec.unlink(missing_ok=True)
        self.json({"tamam": True, "yol": str(y)} if resim else {"tamam": True, "ids": [self.u.ekle(y)["id"]]})


def baslat(u: Uygulama, port=0):
    """Sunucuyu arka planda açar; (sunucu, adres) döner."""
    sinif = type("I", (Istek,), {"u": u})
    s = ThreadingHTTPServer(("127.0.0.1", port), sinif)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_port}/?k={u.anahtar}"
