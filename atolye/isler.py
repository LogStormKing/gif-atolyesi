"""İş kuyruğu: çözümleme ve üretim."""
import itertools
import json
import re
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import cv2
import numpy as np

from . import aday, denetim, ekrankarti, gorsel, netlik, ritim, sahne, uret, video, yuz
from .ayar import KARE_HIZI as FH, hata_metni, yer_var_mi
from .setler import cope_at, essiz, temiz_ad, yarim_mi

GECICI_YOK = "Bu videonun geçici dosyaları silinmiş. Önce yeniden çözümle."
ONIZLEME = 2                      # önizleme biçimi değişince artırılır; eski önizlemeler yenilenir
PARCA = 30 * FH                   # çok uzun sahneler bu boyda parçalara ayrılır
AZAMI_BEKLEYEN = 3_000_000_000    # döngü aramada aynı anda bellekte duran karelerin baytı


class Isci:
    def __init__(self, ayar, depo, bildir=lambda *a: None):
        self.ayar, self.depo, self.bildir = ayar, depo, bildir
        self.isler, self.sira = {}, itertools.count(1)
        self.kilit = threading.Condition()
        self.dur = False
        self.on_kapi = threading.Semaphore(6)
        self.on_kilit, self.on_kilitler = threading.Lock(), {}
        # çözümleme ve üretim ayrı şeritte: uzun çözümleme üretimi bekletmesin
        self.seritler = [threading.Thread(target=self._calis, args=(s,), daemon=True) for s in ("cozumle", "uret", "netlestir")]
        for t in self.seritler:
            t.start()

    # --- kuyruk ------------------------------------------------------------
    def ekle(self, tur, pid, **ek):
        with self.kilit:
            for i in self.isler.values():
                if tur == "cozumle" and i["tur"] == tur and i["pid"] == pid and i["durum"] in ("bekliyor", "calisiyor"):
                    return i["id"]
            j = {"id": next(self.sira), "tur": tur, "pid": pid, "durum": "bekliyor", "ilerleme": 0.0, "adim": "Sırada",
                 "hata": "", "zaman": time.time(), "_iptal": threading.Event(), "_ek": ek,
                 "_eski": ""}                       # anahtarlar baştan tam: liste() okurken sonradan eklenen anahtar hata verir
            if tur == "netlestir":
                j.update(ad=Path(ek["yol"]).name, sonuc=None)
            self.isler[j["id"]] = j
            for k in [k for k, i in self.isler.items() if i["durum"] in ("bitti", "hata", "iptal")][:-30]:
                del self.isler[k]
            self.kilit.notify_all()
            return j["id"]

    def iptal(self, jid):
        with self.kilit:
            j = self.isler.get(jid)
            if j:
                j["_iptal"].set()
                if j["durum"] == "bekliyor":
                    j["durum"], j["adim"] = "iptal", "Durduruldu"

    def acik(self, pid=None):
        with self.kilit:
            return [i for i in self.isler.values() if i["durum"] in ("bekliyor", "calisiyor") and pid in (None, i["pid"])]

    def liste(self):
        with self.kilit:
            return [{k: v for k, v in i.items() if k[0] != "_"} for i in self.isler.values()]

    def kapat(self):
        with self.kilit:
            self.dur = True
            for i in self.isler.values():
                i["_iptal"].set()
            self.kilit.notify_all()
        video.hepsini_kapat()
        son = time.time() + 8                   # yarım dosyalarını silebilsinler diye kısa süre beklenir
        for t in self.seritler:
            if t is not threading.current_thread():
                t.join(max(0, son - time.time()))

    def _calis(self, serit):
        while True:
            with self.kilit:
                j = None
                while j is None:
                    if self.dur:
                        return
                    j = next((i for i in self.isler.values() if i["tur"] == serit and i["durum"] == "bekliyor"), None)
                    if j is None:
                        self.kilit.wait()
                j["durum"] = "calisiyor"
            try:
                getattr(self, serit)(j)
                j["durum"], j["ilerleme"], j["adim"] = "bitti", 1.0, "Bitti"
            except video.Iptal:
                j["durum"], j["adim"] = "iptal", "Durduruldu"
            except (video.VideoHatasi, KeyError, ValueError, OSError, RuntimeError, MemoryError, cv2.error) as e:
                traceback.print_exc()
                j["durum"], j["hata"] = "hata", hata_metni(e)[:300]
            except Exception as e:      # iş parçacığı ölürse kuyruk sonsuza dek takılır
                traceback.print_exc()
                j["durum"], j["hata"] = "hata", f"Beklenmeyen hata: {type(e).__name__}: {e}"[:300]
            if serit == "cozumle":
                p = self.depo.p.get(j["pid"])
                if p:
                    with self.depo.kilit:
                        if p["durum"] == "cozuluyor":   # yarıda kaldı: önceki hâline döner
                            p["durum"] = j.get("_eski") or ("cozuldu" if p["adaylar"] else "yeni")
                        p["hata"] = j["hata"]
                        try:
                            self.depo.kaydet(p)
                        except OSError:         # disk dolu olabilir; kuyruk yine de sürmeli
                            traceback.print_exc()
            try:
                self.bildir(j)
            except Exception:           # haber verilemese de kuyruk sürmeli
                traceback.print_exc()

    # --- çözümleme ---------------------------------------------------------
    def cozumle(self, j):
        ip, p = j["_iptal"], self.depo.al(j["pid"])
        ayar = dict(self.ayar.d)                        # iş sürerken ayar değişirse adaylar karışmasın

        def ileri(ad, a, b):
            def f(o):
                j["adim"], j["ilerleme"] = ad, a + (b - a) * o
            f(0)
            return f
        with self.depo.kilit:
            j["_eski"], p["durum"], p["hata"] = p["durum"], "cozuluyor", ""
        b = video.bilgi(p["yol"])
        kl = self.depo.klasor(p["id"])
        kl.mkdir(parents=True, exist_ok=True)
        yer_var_mi(kl, 300 + b["sure"] * .4)
        vekil = kl / "vekil.mp4"
        F = video.vekil_uret(p["yol"], b, vekil, ileri("Video okunuyor", 0, .42), ip)
        n = len(F)
        ileri("Sahneler ayrılıyor", .42, .5)(0)
        ser = sahne.serit(F)
        q = sahne.tanim(F)
        S = sahne.sahneler(q, F=F)
        try:
            rit = ritim.bul(vekil)                      # sessiz videoda None
        except Exception as e:                          # yan bilgi; bulunamaması çözümlemeyi durdurmasın
            print("Ritim aranamadı:", repr(e))
            rit = None
        ortalar = {i: float(F[i].mean()) for i in range(0, n, yuz.ADIM)}
        del F
        if ip.is_set():
            raise video.Iptal()

        # yüzler: saniyede 5 kare
        f = ileri("Yüzler aranıyor", .5, .72)
        ve, vb = video.vekil_boyut(b)
        ye, yb = video.vekil_boyut(b, 640)
        bulgu = {}
        for i, kare in enumerate(video.vekil_kareler(vekil, 0, None, ye, yb, yuz.ADIM, ip)):
            k = i * yuz.ADIM
            bulgu[k] = yuz.kare_bul(kare) if ortalar.get(k, 50) > 8 else []
            for s in bulgu[k]:
                s["r"] = yuz.kafa_resmi(kare, s)
            if i % 20 == 0:
                f(min(1, k / n))
        oran = sum(1 for v in bulgu.values() if v) / max(1, len(bulgu))
        try:                                            # özgün çözünürlükte bakılır, vekil ızgarayı siler
            piksel = netlik.piksel_tarzi([next(iter(video.kaynak_kareler(p["yol"], b, (x + y) // 2, 1, (0, 0, b["en"], b["boy"]))))
                                          for x, y in S[::max(1, -(-len(S) // 7))]])
        except (video.VideoHatasi, StopIteration, OSError):
            piksel = False
        akis = [yuz.akis_kirp(a, c, bulgu, list(video.vekil_kareler(vekil, a, c, *video.vekil_boyut(b, 320)))) for a, c in yuz.akislar(S, bulgu, n)]
        S = sorted([*S, *akis])
        yuzlu = oran > .6                               # altındaysa model bu çizimi tanımıyor olabilir: yüzsüz pp de önerilir

        # sahneler: kareler sırayla okunur, hesap koşut yapılır
        f = ileri("Döngüler aranıyor", .72, .92)
        P, no = [], 0
        for a, c in S:
            no += 1
            ad = max(1, -(-(c - a) // PARCA))
            for t in range(ad):
                P.append((no, f"p{t + 1}" if t else "", a + (c - a) * t // ad, a + (c - a) * (t + 1) // ad))
        en = min(aday.AN_EN, ve)
        boy = max(2, round(vb * en / ve / 2) * 2)
        enb = max((c - a for _, _, a, c in P), default=1) * en * boy * 3
        A, orta, bekle = [], {}, threading.Semaphore(int(min(8, max(2, AZAMI_BEKLEYEN // enb))))

        def hesapla(no, parca, a, c, kareler):
            try:
                if ip.is_set():
                    return []
                K = np.stack(kareler)
                kareler.clear()                         # aynı kareler bellekte iki kez durmasın
                R = aday.sahne_adaylari(no, a, c, K, bulgu, b, ser, ayar, yuzlu, parca, rit and rit["vurus"], (S[no - 1] in akis))
                for x in R:
                    orta[x["id"]] = np.stack([cv2.resize(aday.kirpik(K[m:m + 1], x["kutu"], b)[0], (12, 12) if x["tur"] == "pp" else (24, 8),
                                                         interpolation=cv2.INTER_AREA).astype(np.float32)
                                              for m in (min(max(0, m - a), len(K) - 1) for m in (x["bas"], (x["bas"] + x["son"]) // 2, x["son"] - 1))])
                return R
            finally:
                bekle.release()
        with ThreadPoolExecutor(6) as ex:
            gel, sirada, tampon = [], 0, []
            for i, kare in enumerate(video.vekil_kareler(vekil, 0, n, en, boy, 1, ip)):
                if sirada >= len(P):
                    break
                no, parca, a, c = P[sirada]
                if a <= i < c:
                    tampon.append(kare)
                if i == c - 1:
                    bekle.acquire()
                    gel.append(ex.submit(hesapla, no, parca, a, c, tampon))
                    tampon, sirada = [], sirada + 1
                if i % 60 == 0:
                    f(i / n)
            for g in gel:
                A += g.result()
        if ip.is_set():
            raise video.Iptal()
        A = sorted(A + aday.birlesikler(S, q, A, ayar, bulgu, b), key=lambda x: x["sahne"])
        aday.onerileri_isaretle(A, orta)
        with self.depo.kilit:
            elle = [x for x in p["adaylar"] if x.get("elle")]
            aday.kimlik_devret([x for x in p["adaylar"] if not x.get("elle")], A)
            for x in A + elle:
                aday.oranla(x, self.ayar, b)
            p.update(bilgi={**b, "kare": n}, serit=ser, sahneler=[list(s) for s in S], adaylar=A + elle, durum="cozuldu",
                     yuzlu=yuzlu, piksel=piksel, ritim=rit, surum=time.time(), temiz=False)
            self.depo.kaydet(p)
        self._serit_resmi(p, vekil, n)
        f = ileri("Önizlemeler hazırlanıyor", .92, 1)
        with ThreadPoolExecutor(5) as ex:
            L = [ex.submit(self.onizleme, p["id"], x["id"], ip) for x in sorted(A, key=lambda x: -x["puan"])]
            for i, g in enumerate(as_completed(L)):
                f(i / max(1, len(L)))
                if g.exception() and not isinstance(g.exception(), video.Iptal):
                    print("Önizleme hatası:", repr(g.exception()))

    def _serit_resmi(self, p, vekil, n):
        """Düzenleyicideki zaman çubuğu için saniyede bir küçük kare."""
        adim = max(FH, -(-n // 600))
        ve, vb = video.vekil_boyut(p["bilgi"])
        h = 54
        w = max(2, round(ve / vb * h / 2) * 2)
        L = list(video.vekil_kareler(vekil, 0, None, w, h, adim))
        if L:
            kol = min(len(L), 150)
            L += [L[0] * 0] * (-len(L) % kol)
            R = np.vstack([np.hstack(L[i:i + kol]) for i in range(0, len(L), kol)])
            (vekil.parent / "serit.jpg").write_bytes(cv2.imencode(".jpg", R, [cv2.IMWRITE_JPEG_QUALITY, 78])[1].tobytes())
            p["seritres"] = {"w": w, "h": h, "kol": kol, "adim": adim}
            self.depo.kaydet(p)

    def onizleme(self, pid, cid, ip=None) -> Path:
        """Adayın o anki ayarlarına ait önizleme; yoksa üretir."""
        if ip and ip.is_set():
            raise video.Iptal()
        with self.depo.kilit:
            p, a = self.depo.al(pid), dict(self.depo.aday(pid, cid))
            b = p["bilgi"]
        d = self.depo.klasor(pid) / "onizleme"
        d.mkdir(parents=True, exist_ok=True)
        y = d / f"{cid}_{imza(a, self.ayar)}_{ONIZLEME}.webp"
        vekil = self.depo.klasor(pid) / "vekil.mp4"
        if not y.exists() and not vekil.exists():
            raise video.VideoHatasi(GECICI_YOK)
        with self.on_kilit:
            k = self.on_kilitler.setdefault(str(y), threading.Lock())
        with k:                     # aynı önizleme iki kez üretilmesin
            if not y.exists():
                with self.on_kapi:
                    uret.onizleme(a, b, vekil, y, self.ayar)
                for e in d.glob(f"{cid}_*.webp"):
                    if e != y and e.name.count(".") == 1:       # iki noktalı olan, o an yazılan başka önizlemedir
                        try:
                            e.unlink()
                        except OSError:
                            pass    # tarayıcı hâlâ okuyor olabilir
        with self.on_kilit:
            self.on_kilitler.pop(str(y), None)
        return y

    def tek_kare(self, pid, cid, kare=None, duzey=None, parca=0):
        """Klibin tek karesi, JPEG ya da PNG baytı. duzey verilirse özgün videodan tam boy ve o kaliteyle, yoksa vekilden küçük."""
        with self.depo.kilit:
            p, a = self.depo.al(pid), json.loads(json.dumps(self.depo.aday(pid, cid)))
            b = p["bilgi"]
        P = uret.parcalari(a)
        a = P[min(max(0, parca), len(P) - 1)]
        K = uret.kutular(a, uret.adimlari(a), b)
        k = (a["bas"] + a["son"]) // 2 if kare is None else kare
        k = min(K, key=lambda i: abs(i - k))
        t = {**a, "bas": k, "son": k + 1, "mod": "duz", "hiz": 1, "takip": False, "kutu": {**a["kutu"], "x": K[k][0], "y": K[k][1]}}
        o = self.ayar["pp_boy"] if a["tur"] == "pp" else self.ayar["banner_en"], self.ayar["pp_boy" if a["tur"] == "pp" else "banner_boy"]
        if duzey is None:
            vekil = self.depo.klasor(pid) / "vekil.mp4"
            if not vekil.exists():
                raise video.VideoHatasi(GECICI_YOK)
            f = uret.kurgula(t, b, (round(120 * o[0] / o[1]), 120), uret.vekil_okur(vekil, b))[0]
            return cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
        if not Path(p["yol"]).exists():
            raise video.VideoHatasi("Özgün video yerinde yok.")
        if duzey != "kapali" and not netlik.hazir(duzey):
            raise video.VideoHatasi("Kalite artırma modeli yok. kur.bat'ı çalıştır.")
        with ekrankarti.KILIT.acele():
            f = uret.kurgula(t, b, o, lambda bas, adet, k: video.kaynak_kareler(p["yol"], b, bas, adet, k),
                             artir=netlik.Artirici(duzey) if duzey != "kapali" else None)[0]
        return cv2.imencode(".png", f)[1].tobytes()

    # --- hazır GIF ve resimler ----------------------------------------------
    def netlestir(self, j):
        e, ayar = j["_ek"], dict(self.ayar.d)
        if e["duzey"] != "kapali" and not netlik.hazir(e["duzey"]):
            raise video.VideoHatasi("Kalite artırma modeli yok. kur.bat'ı çalıştır.")
        j["adim"] = "Netleştiriliyor"
        j["sonuc"] = gorsel.netlestir(e["yol"], self.ayar.gelen / gorsel.KLASOR, e["boyut"], e["duzey"], ayar, j["_iptal"],
                                      lambda o: j.__setitem__("ilerleme", .9 * o))

    # --- üretim ------------------------------------------------------------
    def uret(self, j):
        ip, p = j["_iptal"], self.depo.al(j["pid"])
        ayar = dict(self.ayar.d)                        # iş sürerken ayar değişirse GIF'ler karışmasın
        with self.depo.kilit:
            ids = set(j["_ek"]["ids"])
            L = [json.loads(json.dumps(a)) for a in p["adaylar"] if a["id"] in ids]
            b = p["bilgi"]
        if not L:
            raise video.VideoHatasi("Seçilen klipler artık yok. Yeniden seç.")
        if not Path(p["yol"]).exists():
            raise video.VideoHatasi("Özgün video yerinde yok. Taşındıysa yeniden ekle.")
        duzey = netlik.etkin(p, ayar)
        if duzey != "kapali" and not netlik.hazir(duzey):
            raise video.VideoHatasi("Kalite artırma modeli yok. kur.bat'ı çalıştır ya da kalite artırmayı kapat.")
        kok = self.ayar.gelen / p["set"]
        for t in ("pp", "banner"):
            if any(a["tur"] == t for a in L):
                (kok / t).mkdir(parents=True, exist_ok=True)
        yer_var_mi(kok, 200 + 2 * ayar["azami_mb"] * len(L))
        pay, bit, sorun = {}, [0], []

        def ilerle(a, o):
            pay[a["id"]] = o
            j["ilerleme"] = sum(pay.values()) / len(L)

        def bir(a):
            if ip.is_set():
                return
            im = imza(a, ayar, duzey)
            ad = f"{p['onek']}_{temiz_ad(a['ad']) or 'klip'}_{a['tur']}_{'loop' if a['mod'] == 'loop' else 'loopsuz'}.gif"
            hedef = kok / a["tur"] / ad
            var = [c for c in p["ciktilar"] if c["aday"] == a["id"] and Path(c["dosya"]).exists()]
            eski = next((c for c in var if not c["gonderildi"]), None)
            if not eski and any(c["imza"] == im and c["ad"] == a["ad"] for c in var):
                return                                  # aynısı zaten Setler'de
            if eski and eski["imza"] == im:             # görüntü aynı; yalnız adı değiştiyse yeniden adlandırmak yeter
                with self.depo.kilit:
                    e = Path(eski["dosya"])
                    if eski["ad"] != a["ad"] or not re.fullmatch(re.escape(hedef.stem) + r"(_\d+)?", e.stem):
                        y = essiz(hedef) if e != hedef else e
                        e.rename(y)
                        eski.update(dosya=str(y), ad=a["ad"])
                        self.depo.kaydet(p)
                return
            with self.depo.kilit:
                y = hedef
                if not (eski and Path(eski["dosya"]) == y):
                    y = essiz(y)
                    y.touch()                           # adı ayır: koşut işler aynı adı almasın
            try:
                bil, C = uret.uret(a, b, p["yol"], y, ayar, ip, duzey, lambda o: ilerle(a, .95 * o))
            except BaseException:
                if yarim_mi(y):
                    y.unlink(missing_ok=True)
                raise
            try:
                uy = denetim.denetle(a, C, bil, ayar, [] if a.get("birlesik") else [s[0] for s in p["sahneler"]])
            except Exception:                           # denetlenemese de GIF hazır, kaybolmasın
                traceback.print_exc()
                uy = ["Otomatik denetim yapılamadı, kendin bir bak."]
            with self.depo.kilit:
                # yalnız henüz gönderilmemiş eski sürümün yerini alır; Setler'deki GIF'lere dokunulmaz
                p["ciktilar"] = [c for c in p["ciktilar"] if c is not eski]
                p["ciktilar"].append({"id": eski["id"] if eski else uuid.uuid4().hex[:10], "aday": a["id"], "tur": a["tur"], "ad": a["ad"],
                                      "dosya": str(y), "imza": im, "uyari": uy, "gonderildi": False, "zaman": time.time(), **bil})
                self.depo.kaydet(p)
            if eski and Path(eski["dosya"]) != y:
                try:
                    cope_at(Path(eski["dosya"]))
                except OSError:
                    traceback.print_exc()

        def say(a):
            bir(a)
            ilerle(a, 1)
            bit[0] += 1
            j["adim"] = f"{bit[0]}/{len(L)} GIF"
        j["adim"] = f"0/{len(L)} GIF"
        # uzun klipler çok bellek ister: aynı anda en çok yaklaşık 2 GB kare tutulsun
        enb = max(sum(len(uret.adimlari(x)) for x in uret.parcalari(a)) * 3 *
                  (ayar["pp_boy"] ** 2 if a["tur"] == "pp" else ayar["banner_en"] * ayar["banner_boy"]) for a in L)
        with ThreadPoolExecutor(int(min(4, max(1, 2e9 // (2 * enb))))) as ex:
            for a, g in [(a, ex.submit(say, a)) for a in L]:
                e = g.exception()
                if e and not isinstance(e, video.Iptal):
                    traceback.print_exception(e)
                    sorun.append(f"{a['ad']}: {hata_metni(e)}")
        for d in (kok / "pp", kok / "banner", kok):
            try:
                d.rmdir()                               # boş kaldıysa
            except OSError:
                pass
        if ip.is_set():
            raise video.Iptal()
        if sorun:
            raise video.VideoHatasi(f"{len(sorun)} GIF üretilemedi. " + "; ".join(sorun)[:220])


def imza(a, ayar, duzey=""):
    """Görüntüyü etkileyen alanların özeti; ad ve seçim etkilemez. duzey yalnız üretilmiş GIF'te yazılır."""
    import hashlib
    v = [a["tur"], a["bas"], a["son"], a["mod"], a.get("gecis"), a.get("hiz"), a.get("ayna"), sorted(a["kutu"].items()),
         a.get("takip"), a.get("sinir"), ayar["pp_boy"], ayar["banner_en"], ayar["banner_boy"], ayar["fps"], ayar["azami_mb"]] + ([duzey] if duzey else [])
    v += [[x["bas"], x["son"], sorted(x["kutu"].items()), x["ayna"], x["takip"]] for x in a.get("parcalar") or []]
    v += [["genis", i, x["genis"], x.get("alan")] for i, x in enumerate([a, *(a.get("parcalar") or [])]) if x.get("genis")]
    return hashlib.md5(repr(v).encode()).hexdigest()[:10]
