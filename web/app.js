"use strict";
const ANAHTAR = document.querySelector("meta[name=atolye]").content;
const FH = 30;
const $ = (s, k = document) => k.querySelector(s);
const MOD = {loop: "Kusursuz döngü", gecis: "Yumuşak geçiş", bumerang: "İleri-geri", duz: "Düz tekrar"};
const modu = a => a.parcalar ? "montaj" : a.mod, modAdi = a => a.parcalar ? "Montaj" : MOD[a.mod];
const D = {durum: null, pid: null, p: null, sekme: "aday", tur: "hepsi", mod: "hepsi", sira: "sahne", yalniz: "hepsi", daire: true,
  isBitti: new Set(), profil: {es: {}}, hazir: null, ilk: true};

/* ---------- yardımcılar ---------- */
function h(etiket, oz = {}, ...cocuk) {
  const e = document.createElement(etiket);
  for (const [k, v] of Object.entries(oz)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (k === "style") e.style.cssText = v;
    else if (k in e && typeof v !== "string") e[k] = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...cocuk.flat().filter(c => c != null && c !== false));
  return e;
}
async function api(yol, govde) {
  let y;
  try {
    y = await fetch("/api/" + yol, govde === undefined ? {headers: {"X-Atolye": ANAHTAR}} :
      {method: "POST", headers: {"X-Atolye": ANAHTAR, "Content-Type": "application/json"}, body: JSON.stringify(govde)});
  } catch { throw new Error("Uygulamayla bağlantı koptu. Kapatıp yeniden aç."); }
  const d = await y.json().catch(() => ({}));
  if (!y.ok) throw new Error(d.hata || "İşlem yapılamadı.");
  return d;
}
function bildir(m, tur = "", eylem) {
  const k = $("#iletiler"), e = h("div", {class: "ileti " + tur}, m, eylem && h("button", {onclick: () => { e.remove(); eylem[1](); }}, eylem[0]));
  k.append(e);
  const t = $(".taban");         // alt çubuktaki düğmeleri örtmesin
  k.style.bottom = (t ? t.offsetHeight + 14 : 20) + "px";
  if (k.matches(":popover-open")) k.hidePopover();
  k.showPopover();                      // açık pencerenin altında kalmasın diye en üste yeniden çıkar
  setTimeout(() => { e.remove(); if (!k.children.length && k.matches(":popover-open")) k.hidePopover(); }, eylem || tur === "hata" ? 9000 : 4500);
}
window.bildir = bildir;
const dene = f => async (...a) => { try { return await f(...a); } catch (e) { bildir(e.message, "hata"); } };
const sn = k => (k / FH).toFixed(2).replace(".", ",") + " sn";
const dk = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const onUrl = a => `/onizleme/${D.pid}/${a.id}?v=${a.imza}`;
const uzunluk = a => {
  if (a.parcalar) return a.parcalar.reduce((t, x) => t + x.son - x.bas, 0) / a.hiz;
  let n = a.son - a.bas;
  if (a.mod === "bumerang") n = 2 * n - 2;
  return n / a.hiz;
};
function bolum(secenek, deger, sec, ad) {
  return h("div", {class: "bolum", role: "group", "aria-label": ad}, Object.entries(secenek).map(([k, v]) =>
    h("button", {type: "button", "aria-pressed": String(k === deger), onclick: () => sec(k)}, v)));
}

/* Çift tıklamanın ikinci tıkı sayılmaz: ilk tık sayfayı yeniden çizince imlecin altına yandaki klip geliyor, o da siliniyordu.
   Art arda basılması olağan olan düğmeler data-art ile ayrılır. */
let ilkTik;
addEventListener("click", e => {
  const b = e.target.closest("button");
  if (e.detail < 2) ilkTik = b;
  else if (b && !("art" in b.dataset)) e.stopPropagation();
}, true);
addEventListener("dblclick", e => { if (e.target.closest("button") !== ilkTik) e.stopPropagation(); }, true);

/* ---------- durum yoklama ---------- */
let yokluyor = false;
async function yokla() {
  if (yokluyor) return;
  yokluyor = true;
  try {
    const d = await api("durum"), eski = D.durum;
    D.durum = d;
    if (D.pid && !d.videolar.some(v => v.id === D.pid)) { D.pid = null; D.p = null; ciz(); }
    if (!D.pid && !D.hazir && d.videolar.length) await ac(d.videolar[0].id);
    for (const i of d.isler) {
      if (["bitti", "hata", "iptal"].includes(i.durum) && !D.isBitti.has(i.id)) {
        D.isBitti.add(i.id);
        if (D.ilk) continue;
        if (i.tur === "netlestir") {
          if (i.durum === "hata") bildir(`${i.ad}: ${i.hata}`, "hata");
          else if (i.durum === "bitti" && !N.acik()) bildir(`${i.sonuc.ad} hazır.`, "", ["Göster", netPencere]);
          continue;
        }
        const v = d.videolar.find(v => v.id === i.pid);
        if (i.durum === "hata") bildir(`${v ? v.ad + ": " : ""}${i.hata}`, "hata");
        if (i.pid === D.pid) {
          if (i.tur === "uret" && i.durum !== "iptal") D.sekme = "cikti";
          await yenile();
          if (i.durum === "iptal") bildir("Durduruldu. O ana kadar bitenler duruyor.");
          if (i.tur === "uret" && i.durum === "bitti") bildir("GIF'ler hazır.");
        }
      }
    }
    D.ilk = false;
    const v = d.videolar.find(v => v.id === D.pid);
    const e = eski && eski.videolar.find(v => v.id === D.pid);
    if (v && e && (v.surum !== e.surum || v.durum !== e.durum)) await yenile();
    yanCiz();
    ilerlemeCiz();
    netCiz();
  } catch (e) {
    if (!D.koptu) bildir(e.message, "hata");
    D.koptu = true;
    return;
  } finally { yokluyor = false; }
  D.koptu = false;
}
const acikIs = (pid = D.pid, tur) => D.durum && D.durum.isler.find(i => i.pid === pid && ["bekliyor", "calisiyor"].includes(i.durum) && (!tur || i.tur === tur));

async function ac(pid) {
  D.pid = pid; D.p = null; D.sekme = "aday"; D.profil = {es: {}}; D.sonKare = 0; D.hazir = null;
  yanCiz();
  await yenile();
  if (D.p && D.p.durum === "gonderildi" && D.p.ciktilar.length) { D.sekme = "cikti"; ciz(); }
}
async function yenile() {
  const pid = D.pid;
  const p = await api("proje/" + pid);
  if (pid !== D.pid) return;
  D.p = p;
  const o = document.activeElement;     // yazılmakta olan ad silinmesin; yazma bitince çizilir
  if (o && o.matches("#govde input[type=text]") && o.value !== o.defaultValue) D.erteli = true;
  else ciz();
}

/* ---------- yan liste ---------- */
function yanCiz() {
  const V = D.durum ? D.durum.videolar : [];
  const imz = JSON.stringify([V, D.pid, !!D.hazir, V.map(v => { const i = acikIs(v.id); return i && [i.adim, Math.round(i.ilerleme * 100)]; })]);
  if (yanCiz.son === imz) return;
  yanCiz.son = imz;
  // düğmeler yerinde kalır: ilerleme yazısı yenilenirken tıklama ve klavye odağı kaybolmasın
  const k = $("#videolar"), eski = new Map([...k.children].map(e => [e.dataset.id, e]));
  const L = V.map(v => {
    const i = acikIs(v.id);
    let alt;
    if (i) alt = h("span", {}, i.adim, h("div", {class: "cubuk"}, h("i", {style: `width:${i.ilerleme * 100}%`})));
    else if (v.hata) alt = h("span", {class: "hata"}, "Çözümlenemedi");
    else if (v.durum === "gonderildi" && !v.bekleyen) alt = h("span", {}, "Setler'e gönderildi");
    else if (v.durum === "yeni") alt = h("span", {}, "Çözümlenmedi");
    else alt = h("span", {}, v.cikti ? `${v.cikti} GIF üretildi` : `${v.aday} aday`);
    const e = eski.get(v.id) || h("button", {class: "video", "data-id": v.id, title: v.ad, onclick: dene(() => ac(v.id))});
    e.setAttribute("aria-current", String(v.id === D.pid && !D.hazir));
    e.replaceChildren(h("b", {}, v.ad), alt);
    return e;
  });
  if (L.length !== k.children.length || L.some((e, i) => k.children[i] !== e)) k.replaceChildren(...L);
}

/* ---------- ana bölüm ---------- */
function ciz() {
  const g = $("#govde");
  const kay = $(".icerik", g) ? $(".icerik", g).scrollTop : 0, imza0 = g.dataset.gor;
  if (D.hazir) {
    const gor = g.dataset.gor = "setler" + D.hazir.i;
    g.replaceChildren(...hazirCiz());
    if (imza0 === gor) $(".icerik", g).scrollTop = kay;
    return;
  }
  if (!D.p) {
    g.replaceChildren(h("div", {class: "bos"}, h("h2", {}, "Bir video ekle"),
      h("p", {}, "Videoyu bu pencereye sürükle ya da Yapılacak klasörüne at. Uygun pp ve banner klipleri burada çıkar."),
      h("button", {class: "ana", onclick: videoSec}, "Video ekle")));
    return;
  }
  const p = D.p, is = acikIs(p.id, "cozumle");
  if (!p.bilgi || (is && !p.adaylar.length && !p.ciktilar.length)) {
    g.replaceChildren(h("div", {class: "bos"}, h("h2", {}, p.ad),
      is ? [h("p", {id: "isAdim"}, is.adim), h("div", {class: "cubuk"}, h("i", {id: "isCubuk", style: `width:${is.ilerleme * 100}%`})),
        h("button", {onclick: dene(() => api("iptal/" + is.id, {}))}, "Durdur")] :
      [h("p", {}, p.hata || "Bu video henüz çözümlenmedi."),
        h("div", {class: "satir"}, h("button", {class: "ana", disabled: !p.var, onclick: dene(async () => { await api("cozumle/" + p.id, {}); await yokla(); ciz(); })}, p.hata ? "Yeniden dene" : "Çözümle"),
          h("button", {onclick: kaldir}, "Listeden kaldır"))]));
    return;
  }
  const gor = p.id + D.sekme;
  const N = {aday: p.adaylar.length, cikti: p.ciktilar.length};
  g.dataset.gor = gor;
  g.replaceChildren(
    h("header", {class: "ust"},
      h("div", {class: "satir"}, h("h1", {}, p.ad), h("div", {class: "bosluk"}),
        h("button", {class: "sade", onclick: dene(() => api("ac/" + p.id, {}))}, "Klasörü aç"),
        h("button", {class: "sade", disabled: !!is || !p.var, onclick: yenidenCoz}, "Yeniden çözümle"),
        h("button", {class: "sade", onclick: kaldir}, "Listeden kaldır")),
      h("div", {class: "satir"},
        adAlani("Set adı", "set", p.set, 30), adAlani("Dosya öneki", "onek", p.onek, 16),
        p.bilgi && h("span", {class: "soluk kucuk"}, `${p.bilgi.en}×${p.bilgi.boy}, ${dk(p.bilgi.sure)}`),
        !p.var && h("span", {class: "uyari"}, "Özgün video yerinde yok, yeni GIF üretilemez.")),
      h("div", {class: "sekmeler", role: "tablist"}, [["aday", `Adaylar (${N.aday})`], ["cikti", `Üretilenler (${N.cikti})`], ["profil", "Profilde gör"]].map(([k, v]) =>
        h("button", {role: "tab", "aria-selected": String(D.sekme === k), onclick: () => { D.sekme = k; ciz(); }}, v)))),
    ...({aday: adayCiz, cikti: ciktiCiz, profil: profilCiz})[D.sekme]());
  if (imza0 === gor) $(".icerik", g).scrollTop = kay;
  ilerlemeCiz();
}
function adAlani(baslik, k, deger, boy) {
  // sayfa yeniden çizilmez: yazıp hemen bir düğmeye basınca tıklama boşa gitmesin
  const i = h("input", {type: "text", value: deger, size: boy, spellcheck: "false", onkeydown: e => e.key === "Enter" && i.blur(),
    onblur: () => { if (D.erteli) setTimeout(() => { D.erteli = false; ciz(); }, 300); },
    onchange: async () => {
      const p = D.p;
      try { const r = await api("ad/" + p.id, {[k]: i.value}); p.set = r.set; p.onek = r.onek; } catch (e) { bildir(e.message, "hata"); }
      i.value = i.defaultValue = p[k];
    }});
  return h("label", {class: "alan"}, baslik, i);
}
function suzulen() {
  let A = D.p.adaylar.filter(a => (D.tur === "hepsi" || a.tur === D.tur) && (D.mod === "hepsi" || (D.mod === "loop") === (a.mod === "loop")) &&
    (D.yalniz === "hepsi" || a.secili));
  if (D.sira === "puan") A = [...A].sort((a, b) => b.puan - a.puan);
  if (D.sira === "uzun") A = [...A].sort((a, b) => uzunluk(b) - uzunluk(a));
  return A;
}
function adayCiz() {
  if (D.p.temiz) return [h("div", {class: "icerik"}, h("div", {class: "bos"}, h("h2", {}, "Bu videonun geçici dosyaları silinmiş"),
    h("p", {}, "Klipleri yeniden görmek için videoyu bir kez daha çözümle. Üretilmiş GIF'lerin yerinde duruyor."),
    acikIs(D.pid, "cozumle") ? h("p", {id: "isAdim"}, acikIs(D.pid, "cozumle").adim) :
      h("button", {class: "ana", disabled: !D.p.var, onclick: dene(async () => { await api("cozumle/" + D.pid, {}); await yokla(); ciz(); })}, "Çözümle")))];
  const A = suzulen();
  const sec = (ad, k, S) => h("select", {"aria-label": ad, onchange: e => { D[k] = e.target.value; ciz(); }},
    Object.entries(S).map(([v, m]) => h("option", {value: v, selected: D[k] === v}, m)));
  return [
    h("div", {class: "icerik" + (D.daire ? " daire" : "")},
      h("div", {class: "satir", style: "margin-bottom:16px"},
        bolum({hepsi: "Hepsi", pp: "pp", banner: "Banner"}, D.tur, k => { D.tur = k; ciz(); }, "Tür"),
        sec("Döngü", "mod", {hepsi: "Bütün döngüler", loop: "Yalnız kusursuz döngü", diger: "Kusursuz olmayanlar"}),
        sec("Seçim", "yalniz", {hepsi: "Seçili olan ve olmayan", secili: "Yalnız seçili"}),
        sec("Sıra", "sira", {sahne: "Videodaki sırayla", puan: "Önce en iyiler", uzun: "Önce en uzunlar"}),
        h("label", {class: "alan"}, h("input", {type: "checkbox", checked: D.daire, onchange: e => { D.daire = e.target.checked; ciz(); }}), "Daire göster"),
        h("div", {class: "bosluk"}),
        h("button", {onclick: () => elle("pp")}, "Elle pp"), h("button", {onclick: () => elle("banner")}, "Elle banner")),
      A.length ? h("div", {class: "izgara", id: "izgara"}, A.map(kart)) : h("p", {class: "soluk"}, D.p.adaylar.length ? "Bu süzgece uyan klip yok." : "Bu videoda klip yok. Elle pp ya da Elle banner ile kendin ekleyebilir, videoyu yeniden çözümleyebilirsin."),
      h("div", {class: "anahtar", style: "margin-top:22px"}, Object.entries({...MOD, montaj: "Montaj"}).map(([k, v]) => h("span", {}, h("i", {class: "nokta " + k}), v)),
        h("span", {}, "Tıkla: seç. Çift tıkla: düzenle."))),
    tabanAday()];
}
function tabanAday() {
  const S = D.p.adaylar.filter(a => a.secili), say = t => S.filter(a => a.tur === t).length, i = acikIs(D.pid, "uret");
  const gorunen = suzulen();
  return h("footer", {class: "taban", id: "taban"},
    h("b", {}, `${say("pp")} pp, ${say("banner")} banner seçili`),
    h("button", {class: "sade", onclick: () => topluSec(gorunen, true)}, "Görünenleri seç"),
    h("button", {class: "sade", onclick: () => topluSec(gorunen, false)}, "Seçimi kaldır"),
    h("div", {class: "bosluk"}),
    !i && montajTur() && h("button", {class: "sade", title: "Seçili sahneleri sırayla tek GIF'te toplar", onclick: montajYap}, `${montajTur() === "pp" ? "pp" : "Banner"} montajı yap`),
    !i && S.length > 0 && h("button", {class: "sade", disabled: !D.p.var, onclick: () => karsilastir(S[0])}, "Önce/sonra"),
    !i && kaliteSec(),
    i ? [h("span", {id: "uretAdim", class: "soluk"}, i.adim), h("div", {class: "cubuk", style: "width:180px;margin:0"}, h("i", {id: "uretCubuk", style: `width:${i.ilerleme * 100}%`})),
      h("button", {onclick: dene(() => api("iptal/" + i.id, {}))}, "Durdur")] :
      h("button", {class: "ana", disabled: !S.length || !D.p.var, onclick: uretBaslat}, `${S.length} GIF üret`));
}
const KALITE = {kapali: "Kapalı", hizli: "Hızlı", guclu: "Güçlü"};
function kaliteSec() {
  const p = D.p;
  return h("label", {class: "alan", title: p.piksel ? "Piksel çizimlerde kapalı gelir, çünkü tarzı bozar." : "GIF üretilirken çizgileri netler, lekeleri siler. Güçlü yavaştır ve bazı çizimlerde iz bırakabilir."},
    p.piksel && p.netlik_etkin === "kapali" ? "Kalite artırma (piksel çizim)" : "Kalite artırma",
    h("select", {onchange: dene(async e => { await api("ad/" + D.pid, {netlik: e.target.value}); await yenile(); })},
      Object.entries(KALITE).map(([k, v]) => h("option", {value: k, selected: p.netlik_etkin === k}, v))));
}
function tabanYenile() { const t = $("#taban"); if (t && D.sekme === "aday") t.replaceWith(tabanAday()); }
function ilerlemeCiz() {
  const c = acikIs(D.pid, "cozumle"), u = acikIs(D.pid, "uret");
  if (c && $("#isAdim")) { $("#isAdim").textContent = c.adim; if ($("#isCubuk")) $("#isCubuk").style.width = c.ilerleme * 100 + "%"; }
  if (u && $("#uretAdim")) { $("#uretAdim").textContent = u.adim; $("#uretCubuk").style.width = u.ilerleme * 100 + "%"; }
  else if (D.p && D.sekme === "aday" && $("#taban") && !!u !== !!$("#uretAdim")) tabanYenile();
}
const uretBaslat = dene(async () => {
  await api("uret/" + D.pid, {ids: D.p.adaylar.filter(a => a.secili).map(a => a.id)});
  await yokla();
  tabanYenile();
});
function kart(a) {
  const e = h("article", {class: `kart ${a.tur}${a.secili ? " secili" : ""}`, "data-id": a.id},
    h("button", {class: "gorsel", "aria-pressed": String(a.secili), "aria-label": `${a.ad} ${a.tur}, ${modAdi(a)}, ${sn(uzunluk(a))}`,
      onclick: ev => { if (ev.detail < 2) secCevir(a, e); }, ondblclick: () => { secCevir(a, e); duzenle(a); }},
    h("img", {src: onUrl(a), loading: "lazy", alt: "", draggable: "false"})),
    h("span", {class: "im", "aria-hidden": "true"}, "✓"),
    h("div", {class: "bilgi"}, h("i", {class: "nokta " + modu(a), title: a.parcalar ? `Montaj, ${a.parcalar.length} sahne` : `${MOD[a.mod]}, puan ${a.puan}`}),
      h("span", {class: "ad", title: a.ad}, a.tur === "pp" ? sn(uzunluk(a)) : `${a.ad}, ${sn(uzunluk(a))}`),
      h("div", {class: "islem"}, h("button", {onclick: () => duzenle(a)}, "Düzenle"),
        a.tur === "banner" && h("button", {onclick: () => kopyala(a)}, "Kopyala"),
        a.tur === "banner" && h("button", {onclick: () => sil(a)}, "Sil"))));
  return e;
}
let secSira = Promise.resolve();        // çift tıklamada iki istek yer değiştirip seçimi ters bırakmasın
const secYolla = (pid, ids, secili) => secSira = secSira.catch(() => {}).then(() => api("sec/" + pid, {ids, secili}));
const secCevir = dene(async (a, e) => {
  a.secili = !a.secili;
  e.classList.toggle("secili", a.secili);
  $(".gorsel", e).setAttribute("aria-pressed", String(a.secili));
  tabanYenile();
  await secYolla(D.pid, [a.id], a.secili);
});
const topluSec = dene(async (A, s) => {
  A.forEach(a => a.secili = s);
  ciz();
  await secYolla(D.pid, A.map(a => a.id), s);
});
const kopyala = dene(async a => { await yolla(); const y = await api(`aday-kopya/${D.pid}/${a.id}`, {}); await yenile(); duzenle(D.p.adaylar.find(x => x.id === y.id)); });
const sil = dene(async a => {
  const pid = D.pid, K = [...document.querySelectorAll(".kart .gorsel")];
  const sira = K.findIndex(g => g.contains(document.activeElement));
  await yolla();
  await api(`aday-sil/${pid}/${a.id}`, {});
  if ($("#duzen").open) $("#duzen").close();
  await yenile();
  if (sira >= 0) { const Y = document.querySelectorAll(".kart .gorsel"); if (Y.length) Y[Math.min(sira, Y.length - 1)].focus(); }   // klavyeyle ayıklama sürsün
  bildir(`${a.ad} silindi.`, "", ["Geri al", dene(async () => { await api(`aday-geri/${pid}/${a.id}`, {}); if (D.pid === pid) await yenile(); })]);
});
let elleSuruyor = false;                // yüz arama sürerken ikinci tıklama ikinci klip açmasın
const elle = dene(async tur => {
  if (elleSuruyor) return;
  elleSuruyor = true;
  const pid = D.pid, z = setTimeout(() => bildir("Klip hazırlanıyor…"), 700);
  try {
    const y = await api("aday-yeni/" + pid, {tur, kare: D.sonKare || 0});
    if (D.pid !== pid) return;
    await yenile();
    const a = D.p.adaylar.find(x => x.id === y.id);
    if (a) duzenle(a, true);
  } finally { clearTimeout(z); elleSuruyor = false; }
});

/* ---------- üretilenler ---------- */
function ciktiCiz() {
  const C = D.p.ciktilar, bekleyen = C.filter(c => !c.gonderildi), uy = C.filter(c => c.uyari.length).length;
  if (!C.length) return [h("div", {class: "icerik"}, h("div", {class: "bos"}, h("h2", {}, "Henüz GIF üretilmedi"),
    h("p", {}, "Adaylar sekmesinde beğendiklerini seç, sonra üret.")))];
  const kartlar = C.map(c => h("article", {class: "kart cikti " + c.tur},
    h("button", {class: "gorsel", title: "Klasörde göster", onclick: dene(() => api("ac/" + D.pid, {cikti: c.id}))},
      h("img", {src: `/cikti/${D.pid}/${c.id}?v=${c.v}`, loading: "lazy", alt: c.dosya_adi})),
    h("div", {class: "bilgi"}, h("span", {class: "ad", title: c.dosya_adi}, c.tur === "pp" ? `${String(c.mb).replace(".", ",")} MB` : `${c.dosya_adi}, ${String(c.mb).replace(".", ",")} MB`),
      h("div", {class: "islem"}, D.p.adaylar.some(a => a.id === c.aday) && !c.gonderildi && h("button", {onclick: () => duzenle(D.p.adaylar.find(a => a.id === c.aday))}, "Düzenle"),
        h("button", {onclick: () => ciktiSil(c)}, "Sil"))),
    c.gonderildi && bekleyen.length ? h("div", {class: "soluk kucuk"}, "Setler'de") : null,
    c.eski && h("div", {class: "uyari"}, "Sonradan değişti, yeniden üret."),
    c.uyari.map(u => h("div", {class: "uyari"}, u))));
  const eski = C.filter(c => c.eski).map(c => c.aday);
  const kalan = bekleyen.filter(c => !D.p.adaylar.some(a => a.id === c.aday));
  return [h("div", {class: "icerik" + (D.daire ? " daire" : "")},
    kalan.length ? h("div", {class: "satir", style: "margin:0 0 14px"}, h("span", {class: "uyari"}, `${kalan.length} GIF önceki çözümlemeden ya da silinen adaydan kaldı.`),
      h("button", {onclick: dene(async () => { await api("cikti-sil/" + D.pid, {ids: kalan.map(c => c.id)}); await yenile(); bildir(`${kalan.length} GIF Geri Dönüşüm Kutusu'na taşındı.`); })}, "Bunları at")) : null,
    eski.length ? h("div", {class: "satir", style: "margin:0 0 14px"}, h("span", {class: "uyari"}, `${eski.length} GIF'in klibi ya da kalite ayarı sonradan değişti.`),
      h("button", {disabled: !!acikIs() || !D.p.var, onclick: dene(async () => { await api("uret/" + D.pid, {ids: eski}); await yokla(); ciz(); })}, "Değişenleri yeniden üret")) : null,
    uy ? h("p", {class: "uyari", style: "margin:0 0 14px"}, `${uy} GIF'te bakman gereken bir şey var, altında yazıyor.`) : null,
    h("div", {class: "izgara"}, kartlar)),
  h("footer", {class: "taban"}, h("b", {}, bekleyen.length ? `${bekleyen.length} GIF Setler'e gönderilmeyi bekliyor` : "Hepsi Setler'de"),
    h("div", {class: "bosluk"}), h("button", {onclick: dene(() => api("ac/" + D.pid, {}))}, "Klasörü aç"),
    bekleyen.length ? h("button", {class: "ana", disabled: !!acikIs(), onclick: gonderSor}, "Setler'e gönder") : null)];
}
const ciktiSil = dene(async c => {
  const at = async () => { await api("cikti-sil/" + D.pid, {ids: [c.id]}); await yenile(); bildir("Geri Dönüşüm Kutusu'na taşındı."); };
  if (!c.gonderildi) return at();
  pencere("Setler'den sil", h("p", {class: "soluk"}, `${c.dosya_adi} Setler klasöründe duruyor. Geri Dönüşüm Kutusu'na taşınsın mı?`), [["Vazgeç", null], ["Sil", at]]);
});
function gonderSor() {
  const var_ = D.p.var;
  let sec = var_ ? D.durum.ayarlar.kaynak_islem : "birak";
  const S = {tasi: ["Setin kaynak klasörüne koy", D.p.yapilacakta ? "Video Yapılacak'tan taşınır." : "Video başka klasörde olduğu için kopyalanır."],
    birak: ["Olduğu yerde bırak", ""], cop: ["Geri Dönüşüm Kutusu'na at", "Sonra bu videodan yeni GIF üretilemez."]};
  pencere(`Setler/${D.p.set}`, [h("p", {class: "soluk"}, "GIF'ler Setler'e taşınır ve OKU_BENI rehberine eklenir. Özgün video ne olsun?"),
    Object.entries(S).map(([k, [b, a]]) => h("label", {class: "secenek"}, h("input", {type: "radio", name: "kaynak", checked: sec === k, disabled: !var_ && k !== "birak", onchange: () => sec = k}),
      h("span", {}, b, a && h("div", {class: "soluk kucuk"}, a))))],
  [["Vazgeç", null], ["Gönder", async () => {
    const r = await api("gonder/" + D.pid, {kaynak: sec});
    await yokla(); await yenile();
    bildir(`${r.adet.pp} pp ve ${r.adet.banner} banner Setler'e gönderildi.`);
    if (r.uyari) bildir(r.uyari, "hata");
  }]]);
}

/* ---------- profil ---------- */
function profilCiz() {
  const C = D.p.ciktilar, A = D.p.adaylar;
  const L = t => { const c = C.filter(x => x.tur === t); return c.length ? c.map(x => ({id: x.id, ad: x.ad, sahne: (A.find(a => a.id === x.aday) || {}).sahne, url: `/cikti/${D.pid}/${x.id}?v=${x.v}`})) :
    A.filter(x => x.tur === t && x.secili).map(x => ({id: x.id, ad: x.ad, sahne: x.sahne, url: onUrl(x)})); };
  const pp = L("pp"), bn = L("banner");
  if (!pp.length && !bn.length) return [h("div", {class: "icerik"}, h("div", {class: "bos"}, h("h2", {}, "Önce klip seç"), h("p", {}, "Seçtiğin pp ve banner'lar burada Discord profilinde görünür.")))];
  // pp'nin banner eşi: aynı adlı, yoksa aynı sahneden
  const esi = a => (bn.find(b => b.ad === a.ad) || bn.find(b => b.sahne && b.sahne === a.sahne) || {}).id;
  return [h("div", {class: "icerik"}, profilKur(pp, bn, D.profil, esi, "Aynı sahnenin banner'ı varsa birlikte seçilir.",
    C.length ? L => api("preset/" + D.pid, {ciftler: L}) : null, x => C.some(c => c.id === x)))];
}
let yaziliyor = false;                  // büyük sette yazmak birkaç saniye sürer, ikinci tıklama ikinci dosya yazmasın
/* pp, bn: [{id, ad, url, kucuk}]; s: seçim ve elle değiştirilen eşler; esi: pp -> uygun banner; yaz: presetleri yazar; olur: bu dosya presete girebilir mi */
function profilKur(pp, bn, s, esi, not, yaz, olur = () => true) {
  const uygun = x => bn.some(b => b.id === s.es[x.id]) ? s.es[x.id] : esi(x), var_ = x => x && olur(x) ? x : null;
  if (!pp.some(x => x.id === s.pp)) s.pp = pp[0] && pp[0].id;
  if (!bn.some(x => x.id === s.banner)) s.banner = pp.length && uygun(pp.find(x => x.id === s.pp)) || bn[0] && bn[0].id;
  const preset = L => async e => {
    if (yaziliyor) return;
    const b = e.currentTarget;
    yaziliyor = b.disabled = true;
    try {
      const r = await yaz(L);
      bildir(`${r.adet} preset yazıldı: ${r.dosyalar.join(", ")}`, "", ["Klasörü aç", dene(() => api("ac", {yer: "preset"}))]);
      if (!r.kisisel) bildir("Eski bir preset bulunamadı, bu yüzden isim ve renk alanları boş bırakıldı.");
    } catch (x) { bildir(x.message, "hata"); } finally { yaziliyor = b.disabled = false; }
  };
  const url = (X, id) => { const x = X.find(x => x.id === id); return x ? `background-image:url("${x.url}")` : ""; };
  const liste = (X, t) => h("div", {class: "secim"}, X.map(x => h("button", {class: t, "aria-pressed": String(s[t] === x.id), title: x.ad, "aria-label": x.ad, onclick: () => {
    s[t] = x.id;
    if (t === "pp") s.banner = uygun(x) || s.banner;
    else if (s.pp) s.es[s.pp] = x.id;
    ciz();
    const b = $(`.secim .${t}[aria-pressed=true]`);
    if (b) b.focus({preventScroll: true});      // klavyeyle gezen yerini kaybetmesin
  }}, h("img", {src: x.kucuk || x.url, alt: "", loading: "lazy"}))));
  const cok = pp.filter(x => olur(x.id));
  return h("div", {class: "profil"},
    h("div", {class: "dc"}, h("div", {class: "bn", style: url(bn, s.banner)}), h("div", {class: "pf", style: url(pp, s.pp)}),
      h("div", {class: "metin"}, h("b", {}, "Profilin"), h("span", {class: "soluk"}, "Discord'da yaklaşık böyle görünür"))),
    h("div", {}, yaz ? h("div", {class: "satir", style: "margin-bottom:18px"},
      h("button", {disabled: !var_(s.pp) && !var_(s.banner), onclick: preset([[var_(s.pp), var_(s.banner)]])}, "Bu ikiliyi preset yap"),
      cok.length > 1 && h("button", {onclick: preset(cok.map(x => [x.id, var_(uygun(x) || bn[0] && bn[0].id)]))}, `Bütün pp'leri preset yap (${cok.length})`),
      h("span", {class: "soluk kucuk"}, "Equicord için Profil_Presetleri klasörüne yazılır. Discord'da Ayarlar, Profile Sets, Import, sonra Merge seç; Override eski presetlerini siler.")) :
      h("p", {class: "soluk kucuk", style: "margin-top:0"}, "GIF'leri üretince buradan Equicord preseti yapabilirsin."),
      pp.length > 0 && [h("b", {}, "pp"), bn.length > 1 && h("div", {class: "soluk kucuk"}, not, yaz && " Eşi değiştirmek için banner'a tıkla; toplu presette de o kullanılır."), liste(pp, "pp")],
      bn.length > 0 && [h("b", {}, "Banner"), liste(bn, "banner")]));
}

/* ---------- hazır setler ---------- */
const hazirAc = dene(async () => {
  const {setler} = await api("setler"), once = D.hazir;
  D.hazir = {L: setler, i: 0, s: once ? once.s : {}};
  if (once) D.hazir.i = Math.max(0, setler.findIndex(x => x.ad === (once.L[once.i] || {}).ad));
  yanCiz();
  ciz();
});
const hazirKapat = () => { D.hazir = null; yanCiz(); ciz(); yokla(); };
function hazirCiz() {
  const H = D.hazir, S = H.L[H.i], ust = (...x) => h("header", {class: "ust", style: "padding-bottom:14px"}, h("div", {class: "satir"}, h("h1", {}, "Hazır setler"), ...x,
    h("button", {class: "sade", onclick: dene(() => api("ac", {yer: "setler"}))}, "Setler klasörü"), h("button", {class: "sade", onclick: hazirKapat}, "Kapat")));
  if (!S) return [ust(h("div", {class: "bosluk"})), h("div", {class: "icerik"}, h("div", {class: "bos"}, h("h2", {}, "Henüz set yok"), h("p", {}, "Setler'e gönderdiğin GIF'ler burada görünür.")))];
  const yap = X => X.map(x => ({id: x.id, ad: x.ad, url: `/hazir/${x.id}?v=${x.v}`, kucuk: `/hazir/${x.id}/k?v=${x.v}`})), s = H.s[S.ad] = H.s[S.ad] || {es: {}};
  const ad = x => h("option", {value: String(H.L.indexOf(x)), selected: x === S}, `${x.ad} (${x.pp.length} pp, ${x.banner.length} banner)`);
  const grup = (b, X) => X.length > 0 && h("optgroup", {label: b}, X.map(ad));
  return [ust(h("select", {"aria-label": "Set", onchange: e => { H.i = +e.target.value; ciz(); $("#govde select").focus(); }},
      grup("Setler", H.L.filter(x => x.setler)), grup("Öbür klasörler", H.L.filter(x => !x.setler))), h("div", {class: "bosluk"}),
    h("button", {class: "sade", onclick: dene(() => api("ac", {hazir: s.pp || s.banner}))}, "Seçileni klasörde göster")),
  h("div", {class: "icerik"}, profilKur(yap(S.pp), yap(S.banner), s, x => S.pp.find(p => p.id === x.id).es, "Adı en çok benzeyen banner birlikte seçilir.",
    L => api("hazir-preset", {ciftler: L})))];
}
$("#setlerAc").onclick = hazirAc;

/* ---------- pencereler ---------- */
function pencere(baslik, icerik, dugme, genis) {
  const k = $("#kutu");
  k.className = genis ? "genis" : "";
  k.onclose = null;
  k.replaceChildren(h("h2", {}, baslik), ...[icerik].flat(3).filter(Boolean), h("div", {class: "son"}, dugme.map(([ad, f], i) => {
    const b = h("button", {class: i === dugme.length - 1 ? "ana" : "", onclick: dene(async () => {
      if (f) { b.disabled = true; try { await f(); } finally { b.disabled = false; } }
      k.close();
    })}, ad);
    return b;
  })));
  if (!k.open) k.showModal();
}
const yenidenCoz = () => pencere("Yeniden çözümle", h("p", {class: "soluk"}, "Adaylar baştan çıkarılır, seçimin ve düzenlemelerin sıfırlanır. Elle eklediklerin ve üretilmiş GIF'ler kalır."),
  [["Vazgeç", null], ["Yeniden çözümle", async () => { await api("cozumle/" + D.pid, {}); await yokla(); bildir("Çözümleme başladı."); }]]);
const kaldir = () => pencere("Listeden kaldır", h("p", {class: "soluk"}, "Yalnız bu listeden kalkar. Video ve GIF'ler yerinde durur; videoyu yeniden eklersen kaldığın yerden sürer."),
  [["Vazgeç", null], ["Listeden kaldır", async () => { await api("kaldir/" + D.pid, {}); D.pid = null; D.p = null; ciz(); await yokla(); }]]);
$("#ayarAc").onclick = () => {
  if (!D.durum) return;
  const a = {...D.durum.ayarlar};
  const say = (k, ad, adim = 1) => [h("label", {for: "a_" + k}, ad), h("input", {type: "number", id: "a_" + k, value: String(a[k]), step: String(adim), oninput: e => a[k] = e.target.value === "" ? D.durum.ayarlar[k] : +e.target.value})];
  const evet = (k, ad) => [h("label", {for: "a_" + k}, ad), h("input", {type: "checkbox", id: "a_" + k, checked: a[k], onchange: e => a[k] = e.target.checked})];
  const M = D.durum.yuz_modeli;
  pencere("Ayarlar", [h("div", {class: "form"},
    say("pp_boy", "pp boyutu (piksel)", 2), say("banner_en", "Banner genişliği", 2), say("banner_boy", "Banner yüksekliği", 2),
    say("azami_mb", "En büyük dosya (MB)", .1), say("fps", "Saniyedeki kare"), say("ideal_sn", "Aranan uzunluk (sn)", .1), say("azami_sn", "En uzun klip (sn)", .5),
    [h("label", {for: "a_netlik"}, "Kalite artırma (yeni videolarda)"), h("select", {id: "a_netlik", onchange: e => a.netlik = e.target.value},
      Object.entries(KALITE).map(([k, v]) => h("option", {value: k, selected: a.netlik === k}, v)))],
    evet("klasor_izle", "Yapılacak klasörünü izle"), evet("otomatik_cozumle", "Yeni videoyu kendiliğinden çözümle"),
    h("label", {class: "tam"}, "Şablon klasörü (videolar ve GIF'ler burada durur)", h("input", {type: "text", placeholder: D.durum.sablon, value: a.sablon_klasoru, oninput: e => a.sablon_klasoru = e.target.value})),
    h("div", {class: "tam soluk kucuk"}, M === "bekliyor" ? "Yüz modeli ilk çözümlemede yüklenir." : M ? `Yüz modeli ${M === "CPU" ? "işlemcide" : "ekran kartında"} çalışıyor.` : "Yüz modeli yok, kadrajlar harekete göre seçiliyor. Kurulumu yeniden çalıştırınca yüklenir."),
    h("div", {class: "tam"}, h("button", {onclick: dene(async () => { const r = await api("temizle", {}); bildir(`${r.mb} MB yer açıldı.`); })}, "Biten projelerin geçici dosyalarını sil")))],
  [["Vazgeç", null], ["Kaydet", async () => {
    await api("ayarlar", a); await yokla(); if (D.p) await yenile();
    const y = D.durum.ayarlar;
    if (Object.keys(a).some(k => typeof a[k] === "number" && a[k] !== y[k])) bildir("Sınır dışındaki değerler en yakın uygun değere çekildi.");
  }]]);
};
document.querySelectorAll("[data-ac]").forEach(b => b.onclick = dene(() => api("ac", {yer: b.dataset.ac})));

/* ---------- video ekleme ---------- */
const videoSec = dene(async () => {
  if (D.durum && D.durum.pencere) { const r = await api("dosya-sec", {}); if (r.uyari) bildir(r.uyari, "hata"); await yokla(); if (r.ids[0]) await ac(r.ids[0]); }
  else $("#dosya").click();
});
$("#videoSec").onclick = videoSec;
async function yukle(L) {
  let ilk;
  for (const f of L) {                  // biri olmazsa öbürleri yine eklenir
    try {
      if (!D.durum.uzantilar.some(u => f.name.toLowerCase().endsWith(u))) throw new Error("Bu dosya türü desteklenmiyor.");
      bildir(`${f.name} ekleniyor…`);
      const y = await fetch("/yukle?ad=" + encodeURIComponent(f.name), {method: "PUT", headers: {"X-Atolye": ANAHTAR}, body: f})
        .catch(() => { throw new Error("Dosya aktarılamadı. Diskte yer olduğuna bak."); });
      const d = await y.json();
      if (!y.ok) throw new Error(d.hata);
      ilk = ilk || d.ids[0];
      await yokla();
    } catch (e) { bildir(`${f.name}: ${e.message}`, "hata"); }
  }
  if (ilk && !$("dialog[open]")) await dene(ac)(ilk);       // düzenlenen klip başka videoya kaydedilmesin
}
$("#dosya").onchange = e => { yukle([...e.target.files]); e.target.value = ""; };
let surukle = 0;
addEventListener("dragenter", e => { if (e.dataTransfer.types.includes("Files")) { surukle++; $("#birakAlani").hidden = false; } });
addEventListener("dragleave", () => { surukle = Math.max(0, surukle - 1); if (!surukle) $("#birakAlani").hidden = true; });
addEventListener("dragover", e => e.preventDefault());
addEventListener("drop", e => {
  e.preventDefault(); surukle = 0; $("#birakAlani").hidden = true;
  const L = [...e.dataTransfer.files];
  if (L.length && !(D.durum && D.durum.pencere)) (netlikMi(L.map(f => f.name)) ? netYukle : yukle)(L);
});

/* ---------- önce/sonra ---------- */
async function karsilastir(a, kare) {
  await yolla();                        // düzenleyicideki son değişiklik de karşılaştırılsın
  const pid = D.pid, once = h("img", {alt: "Özgün"}), sonra = h("img", {alt: "Netleştirilmiş", class: "sonra"}), cizgi = h("i", {class: "cizgi"});
  const A = D.durum.ayarlar, oran = a.tur === "pp" ? 1 : A.banner_en / A.banner_boy;
  const kutu = h("div", {class: "kars bekle " + a.tur, style: `aspect-ratio:${oran}`}, once, sonra, cizgi), durum = h("span", {class: "soluk kucuk"}), sec = h("div");
  const an = Date.now(), yol = z => `/karsilastir/${pid}/${a.id}/${z}?an=${an}` + (kare == null ? "" : "&kare=" + kare);     // aynı adresli resmi tarayıcı yeniden istemez
  let duzey = D.p.netlik_etkin === "guclu" ? "guclu" : "hizli", no = 0;
  const yer = v => { sonra.style.clipPath = `inset(0 0 0 ${v}%)`; cizgi.style.left = v + "%"; };
  const kaydir = h("input", {type: "range", min: "0", max: "100", value: "50", "aria-label": "Önce ile sonra arasında kaydır", oninput: e => yer(+e.target.value)});
  const yukle = z => {
    duzey = z;
    const n = ++no;
    sec.replaceChildren(bolum({hizli: "Hızlı", guclu: "Güçlü"}, z, yukle, "Kalite"));
    kutu.classList.add("bekle"); durum.textContent = "Hazırlanıyor…";
    sonra.onload = () => { if (n === no) { kutu.classList.remove("bekle"); durum.textContent = "Solda özgün, sağda netleştirilmiş."; } };
    sonra.onerror = dene(async () => {
      if (n !== no) return;
      durum.textContent = "Hazırlanamadı.";
      await fetch(yol(z), {headers: {"X-Atolye": ANAHTAR}}).then(y => y.ok ? 0 : y.json().then(d => { throw new Error(d.hata); }));
    });
    sonra.src = yol(z);
  };
  once.src = yol("kapali");
  kutu.onpointerdown = kutu.onpointermove = e => { if (e.type === "pointerdown" || e.buttons) { const r = kutu.getBoundingClientRect(); kaydir.value = (e.clientX - r.left) / r.width * 100; yer(+kaydir.value); } };
  pencere("Önce ve sonra", [kutu, kaydir, h("div", {class: "satir", style: "margin-top:10px"}, sec, durum),
    D.p.piksel && h("p", {class: "uyari"}, "Bu video piksel çizimi gibi duruyor. Netleştirme tarzını bozabilir.")],
  [["Kapat", null], ["Bu videoda kullan", async () => { await api("ad/" + pid, {netlik: duzey}); await yenile(); bildir(`Bu videonun GIF'leri artık ${KALITE[duzey].toLocaleLowerCase("tr")} kaliteyle üretilir.`); }]], true);
  yer(50);
  yukle(duzey);
}

/* ---------- montaj ---------- */
function montajTur() {                  // hangi türden en az iki klip seçili?
  const say = t => D.p.adaylar.filter(a => a.secili && !a.parcalar && a.tur === t).length > 1;
  return D.tur !== "banner" && say("pp") ? "pp" : D.tur !== "pp" && say("banner") ? "banner" : null;
}
const montajYap = dene(async () => {
  const tur = montajTur(), y = await api("montaj/" + D.pid, {ids: D.p.adaylar.filter(a => a.secili && !a.parcalar && a.tur === tur).map(a => a.id), sn: 1.5});
  await yenile();
  duzenle(D.p.adaylar.find(x => x.id === y.id));
});
function montajAc(a0) {
  const pid = D.pid, a = structuredClone(a0), img = h("img", {alt: "Önizleme"}), on = h("div", {class: "onizle bekle " + a.tur}, img), liste = h("div", {class: "parcalar"});
  const sure = h("b"), sureY = h("span"), hizY = h("span"), ilk = JSON.stringify(a0);
  let z, sira = Promise.resolve(), bek = false;
  img.onload = img.onerror = () => on.classList.remove("bekle");
  img.src = onUrl(a0);
  const enUzun = () => Math.max(...a.parcalar.map(x => x.son - x.bas)) / FH;
  const gonder = () => {
    clearTimeout(z);
    if (!bek) return sira;
    bek = false;
    return sira = sira.then(dene(async () => {
      const y = await api(`aday/${pid}/${a.id}`, {ad: a.ad, hiz: a.hiz, ayna: a.ayna, parcalar: a.parcalar});
      if (!bek) img.src = `/onizleme/${pid}/${y.id}?v=${y.imza}`;
    }));
  };
  const yaz = () => { bek = true; on.classList.add("bekle"); clearTimeout(z); z = setTimeout(gonder, 350); yazilar(); };
  const yazilar = () => { sure.textContent = `${a.parcalar.length} sahne, ${sn(uzunluk(a))}`; sureY.textContent = `Sahne başına en çok ${sn(Math.round(+kay.value * FH))}`; hizY.textContent = `Hız: ${a.hiz.toFixed(2).replace(".", ",")}×`; };
  const kay = h("input", {type: "range", min: "0.4", max: "5", step: "0.1", value: String(Math.min(5, enUzun())), oninput: () => {
    for (const x of a.parcalar) x.son = Math.min(x.tam[1], x.bas + Math.max(6, Math.round(+kay.value * FH)));
    [...liste.querySelectorAll(".sn")].forEach((e, i) => e.textContent = sn(a.parcalar[i].son - a.parcalar[i].bas));
    yaz();
  }});
  const resim = new Map(a.parcalar.map((x, i) => [x, `/parca/${pid}/${a.id}/${i}?v=${a0.imza}`]));   // sıra değişince resimler yeniden istenmesin
  const el = new Map(a.parcalar.map(x => [x, h("img", {src: resim.get(x), alt: ""})]));
  const ciz_ = odak => {
    liste.replaceChildren(...a.parcalar.map((x, i) => {
      const tasi = n => { a.parcalar.splice(i, 1); a.parcalar.splice(i + n, 0, x); ciz_([i + n, n < 0 ? ".yuk" : ".as"]); yaz(); };
      return h("div", {class: "parca"}, h("span", {class: "soluk"}, String(i + 1)), el.get(x), h("div", {class: "bosluk"}, x.ad, h("div", {class: "soluk kucuk sn"}, sn(x.son - x.bas))),
        h("button", {class: "sade yuk", disabled: !i, "aria-label": `${x.ad} öne al`, onclick: () => tasi(-1)}, "▲"),
        h("button", {class: "sade as", disabled: i === a.parcalar.length - 1, "aria-label": `${x.ad} arkaya al`, onclick: () => tasi(1)}, "▼"),
        h("button", {class: "sade", disabled: a.parcalar.length < 2, "aria-label": `${x.ad} çıkar`, onclick: () => { a.parcalar.splice(i, 1); ciz_(); yaz(); }}, "✕"));
    }));
    if (odak) { const s = liste.children[odak[0]], b = $(odak[1], s); (b.disabled ? $("button:not(:disabled)", s) : b).focus(); }
  };
  ciz_(); yazilar();
  pencere("Montaj", h("div", {class: "montaj"}, h("div", {class: "yan_"}, on, sure,
    h("label", {class: "dikey"}, "Ad", h("input", {type: "text", value: a.ad, maxlength: "40", spellcheck: "false", onchange: e => { a.ad = e.target.value; yaz(); }})),
    h("label", {class: "dikey"}, sureY, kay),
    h("label", {class: "dikey"}, hizY, h("input", {type: "range", min: "0.5", max: "2", step: "0.05", value: String(a.hiz), oninput: e => { a.hiz = +e.target.value; yaz(); }})),
    h("label", {class: "yan"}, h("input", {type: "checkbox", checked: a.ayna, onchange: e => { a.ayna = e.target.checked; yaz(); }}), "Ayna görüntüsü")), liste),
  [["Sil", async () => { await gonder(); await sil(a); }], ["Geri al", async () => { bek = false; clearTimeout(z); await sira; await api(`aday-geri/${pid}/${a.id}`, {aday: JSON.parse(ilk)}); }],
    ["Tamam", gonder]], true);
  $("#kutu").onclose = dene(async () => { await gonder(); if (D.pid === pid) await yenile(); });
}

/* ---------- hazır GIF ve resimler ---------- */
const N = {boyut: "ayni", duzey: "hizli", acik: () => $("#kutu").open && !!$("#netListe"), son: ""};
const GORSEL = /\.(gif|webp|a?png|jpe?g|bmp)$/i;
// GIF video olarak da eklenebilir; netleştirme penceresi açık değilse yalnız resimler buraya gelir
const netlikMi = L => L.length > 0 && L.every(y => GORSEL.test(y) && (N.acik() || !/\.gif$/i.test(y)));
window.birakilan = L => { if (!netlikMi(L)) return false; netEkle(L); return true; };
const netEkle = dene(async yollar => {
  if (!N.acik()) netPencere();
  if (!yollar.length) return;
  const r = await api("netlestir", {yollar, boyut: N.boyut, duzey: N.duzey});
  if (r.uyari) bildir(r.uyari, "hata");
  await yokla();
});
async function netYukle(L) {
  if (!N.acik()) netPencere();
  const Y = [];
  for (const f of L) {
    try {
      const y = await fetch("/yukle?ne=gorsel&ad=" + encodeURIComponent(f.name), {method: "PUT", headers: {"X-Atolye": ANAHTAR}, body: f})
        .catch(() => { throw new Error("Dosya aktarılamadı."); }), d = await y.json();
      if (!y.ok) throw new Error(d.hata);
      Y.push(d.yol);
    } catch (e) { bildir(`${f.name}: ${e.message}`, "hata"); }
  }
  if (Y.length) await netEkle(Y);
}
function netPencere() {
  const boyut = h("div"), kalite = h("div");
  const secCiz = () => {
    boyut.replaceChildren(bolum({ayni: "Aynı boyut", iki: "2 kat", pp: "pp", yakin: "pp, yüze yakın", banner: "Banner"}, N.boyut, k => { N.boyut = k; secCiz(); }, "Boyut"));
    kalite.replaceChildren(bolum({hizli: "Hızlı", guclu: "Güçlü"}, N.duzey, k => { N.duzey = k; secCiz(); }, "Kalite"));
  };
  secCiz();
  N.son = "";
  pencere("GIF ve resim netleştir", [h("p", {class: "soluk", style: "margin-top:0"}, "Önce boyutu ve kaliteyi seç, sonra dosyaları ekle ya da buraya sürükle. Özgün dosyaya dokunulmaz, sonuç Yapılacak içindeki netlestirilen klasörüne yazılır."),
    h("div", {class: "satir"}, boyut, kalite, h("div", {class: "bosluk"}), h("button", {class: "ana", onclick: dene(async () => {
      if (D.durum && D.durum.pencere) { const r = await api("gorsel-sec", {}); await netEkle(r.yollar); } else $("#gorselDosya").click();
    })}, "Dosya seç")), h("div", {id: "netListe"})],
  [["Klasörü aç", async () => { await api("ac", {yer: "net"}); }], ["Kapat", null]], true);
  netCiz();
}
function netCiz() {
  if (!N.acik() || !D.durum) return;
  const L = D.durum.isler.filter(i => i.tur === "netlestir").reverse(), imz = JSON.stringify(L.map(i => [i.id, i.durum, Math.round(i.ilerleme * 50)]));
  if (imz === N.son) return;
  N.son = imz;
  const k = $("#netListe"), eski = new Map([...k.children].map(e => [e.dataset.id, e]));
  k.replaceChildren(...L.map(i => {
    const kimlik = `${i.id}${i.durum}`, s = i.sonuc, sur = ["bekliyor", "calisiyor"].includes(i.durum);
    if (eski.has(kimlik)) { const e = eski.get(kimlik), c = $(".cubuk i", e); if (c) c.style.width = i.ilerleme * 100 + "%"; return e; }
    return h("div", {class: "net", "data-id": kimlik}, h("img", {src: `/net/${i.id}/once`, alt: "Önce"}), s ? h("img", {src: `/net/${i.id}/sonra`, alt: "Sonra"}) : h("div", {class: "bosr"}),
      h("div", {class: "bosluk"}, h("b", {}, s ? s.ad : i.ad),
        s ? h("div", {class: "soluk kucuk"}, `${s.ilk_en}×${s.ilk_boy} → ${s.en}×${s.boy}, ${String(s.mb).replace(".", ",")} MB`, s.yuz && ", yüze göre kırpıldı", s.yuz === false && ", yüz bulunamadı, ortadan kırpıldı", s.kucuk && ", boyut sınırına sığsın diye küçültüldü") :
          h("div", {class: i.durum === "hata" ? "uyari" : "soluk kucuk"}, i.durum === "hata" ? i.hata : i.adim),
        sur && h("div", {class: "cubuk"}, h("i", {style: `width:${i.ilerleme * 100}%`}))),
      s ? h("button", {class: "sade", onclick: dene(() => api("net-ac/" + i.id, {}))}, "Klasörde göster") : sur ? h("button", {class: "sade", onclick: dene(() => api("iptal/" + i.id, {}))}, "Durdur") : null);
  }));
}
$("#netAc").onclick = netPencere;
$("#gorselDosya").onchange = e => { netYukle([...e.target.files]); e.target.value = ""; };

addEventListener("beforeunload", e => { if (D.durum && !D.durum.pencere && D.durum.isler.some(i => ["bekliyor", "calisiyor"].includes(i.durum))) e.preventDefault(); });

/* ---------- düzenleyici ---------- */
let E = null;
function birakE(e) {                    // önceki klibin videosu ve çizim döngüsü arkada çalışmasın
  cancelAnimationFrame(e.dongu);
  e.v.pause(); e.v.removeAttribute("src"); e.v.load();
}
function duzenle(a0, yeni) {
  if (!a0) return;
  if (a0.parcalar) return montajAc(a0);
  const p = D.p, b = p.bilgi, d = $("#duzen");
  const a = structuredClone(a0);
  if (E) birakE(E);
  E = {a, ilk: structuredClone(a0), oynat: true, yeni, sira: Promise.resolve()};
  const pay = Math.max(FH, Math.round((a.sinir[1] - a.sinir[0]) * .12));
  E.g0 = Math.max(0, a.sinir[0] - pay); E.g1 = Math.min(b.kare, a.sinir[1] + pay);
  const v = h("video", {src: `/vekil/${p.id}`, muted: true, playsInline: true, preload: "auto"});
  const kad = h("div", {class: "kadraj " + a.tur}, h("i", {class: "dis"}), [0, 1, 2, 3].map(i => h("b", {class: "kb" + i, "data-k": String(i)})));
  const tuval = h("div", {class: "tuval"}, v, h("div", {class: "kirp"}, kad));
  E.v = v; E.kad = kad; E.tuval = tuval;
  const img = h("img", {alt: "Önizleme"}), on = h("div", {class: "onizle " + a.tur}, img);
  E.img = img; E.on = on;
  img.onload = () => on.classList.remove("bekle");
  img.onerror = () => { on.classList.remove("bekle"); };
  d.replaceChildren(
    h("div", {class: "sahne"}, tuval),
    h("div", {class: "zaman"}, h("div", {class: "satir"},
      h("button", {id: "eOynat", onclick: () => { E.oynat = !E.oynat; oynatDugme(); if (E.oynat && (kareNo() < a.bas || kareNo() >= a.son)) git(a.bas); }}, "Durdur"),
      h("button", {"data-art": "", title: "Bir kare geri (sol ok)", onclick: () => adimla(-1)}, "◀"), h("button", {"data-art": "", title: "Bir kare ileri (sağ ok)", onclick: () => adimla(1)}, "▶"),
      h("button", {title: "Kısayol: I", onclick: () => zaman("bas", kareNo())}, "Buradan başlat"), h("button", {title: "Kısayol: O", onclick: () => zaman("son", kareNo() + 1)}, "Burada bitir"),
      h("span", {id: "eSure", class: "soluk"})),
    h("div", {class: "ray", id: "eRay"}),
    h("div", {class: "harita", id: "eHarita", title: "Bütün video. Klibi başka bir sahneye taşımak için tıkla.", role: "button", tabindex: "0", "aria-label": "Klibi videonun başka yerine taşı", onclick: tasi,
      onkeydown: e => { const S = p.sahneler, n = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (!n || !S.length) return; e.preventDefault(); e.stopPropagation();
        const i = S.findIndex(s => s[0] <= a.bas && a.bas < s[1]), s = S[Math.min(S.length - 1, Math.max(0, i + n))]; tasi(null, s[0]); }})),
    h("div", {class: "panel"}, on,
      h("label", {class: "dikey"}, "Ad", h("input", {type: "text", value: a.ad, maxlength: "40", spellcheck: "false", onchange: e => { a.ad = e.target.value; kaydet({ad: a.ad}); }})),
      h("div", {id: "eMod"}),
      h("label", {class: "dikey", id: "eGecisK"}, h("span", {id: "eGecisY"}), h("input", {type: "range", min: "3", max: "24", value: String(a.gecis || 8), oninput: e => { a.gecis = +e.target.value; modCiz(); kaydet({gecis: a.gecis}); }})),
      h("button", {onclick: e => donguBul(e, {})}, "En iyi döngüyü bul"),
      p.ritim && h("button", {title: `Müzik dakikada ${Math.round(p.ritim.bpm)} vuruş. Döngü tam vuruş sayısına denk gelince hareket müzikteki gibi akar.`, onclick: e => donguBul(e, {ritim: true})}, "Ritme oturt"),
      h("div", {class: "oneri", id: "eOneri"}),
      h("div", {class: "kiyas"}, h("div", {}, h("canvas", {id: "eIlk"}), "İlk kare"), h("div", {}, h("canvas", {id: "eSon"}), "Son kare")),
      h("label", {class: "dikey"}, h("span", {id: "eHizY"}), h("input", {type: "range", min: "0.5", max: "2", step: "0.05", value: String(a.hiz), oninput: e => { a.hiz = +e.target.value; hizCiz(); sureCiz(); kaydet({hiz: a.hiz}); }})),
      h("label", {class: "dikey", title: "Kadrajı dışa doğru genişletir. Videonun yetmediği kenar bulanık dolar."}, h("span", {id: "eGenisY"}),
        h("input", {type: "range", id: "eGenis", min: "0", max: a.tur === "pp" ? "60" : "200", step: a.tur === "pp" ? "1" : "5", value: String(a.genis || 0), oninput: e => { a.genis = +e.target.value; kadrajCiz(); kaydet({genis: a.genis}); }})),
      h("label", {class: "yan"}, h("input", {type: "checkbox", checked: a.ayna, onchange: e => { a.ayna = e.target.checked; kaydet({ayna: a.ayna}); }}), "Ayna görüntüsü"),
      h("label", {class: "yan", title: a.iz.length > 1 ? "" : "Bu klipte izlenecek yüz bulunamadı"}, h("input", {type: "checkbox", checked: a.takip, disabled: a.iz.length < 2, onchange: e => { a.takip = e.target.checked; kaydet({takip: a.takip}); }}), "Kadraj karakteri izlesin"),
      h("button", {disabled: !p.var, onclick: () => karsilastir(a, Math.min(Math.max(a.bas, kareNo()), a.son - 1))}, "Önce/sonra"),
      h("div", {class: "bosluk"}),
      h("div", {class: "son"}, h("button", {class: "sade", onclick: () => sil(a)}, "Sil"), h("button", {class: "sade", onclick: () => kopyala(a)}, "Kopyala"),
        h("button", {class: "sade", onclick: geriAl}, "Geri al"), h("div", {class: "bosluk"}), h("button", {class: "ana", onclick: () => d.close()}, "Tamam"))));
  modCiz(); hizCiz();
  if (!d.open) d.showModal();
  yerles(); rayCiz(); sureCiz();
  img.src = onUrl(a0);
  v.onloadedmetadata = () => git(a.bas);
  kiyasCiz();
  kad.onpointerdown = kadrajTut;
  E.dongu = requestAnimationFrame(tik);
}
const kareNo = () => Math.floor(E.v.currentTime * FH + .02);
const git = k => { E.v.currentTime = (k + .5) / FH; };
function oynatDugme() { $("#eOynat").textContent = E.oynat ? "Durdur" : "Oynat"; }
function adimla(n) { E.oynat = false; oynatDugme(); E.v.pause(); git(Math.min(Math.max(0, kareNo() + n), D.p.bilgi.kare - 1)); }
function tik() {
  if (!E || !$("#duzen").open) return;
  const {v, a} = E;
  D.sonKare = kareNo();
  if (E.oynat && !E.suruk && v.readyState > 1 && !v.seeking) {
    if (v.playbackRate !== a.hiz) v.playbackRate = a.hiz;
    if (v.currentTime * FH >= a.son - .5 || v.currentTime * FH < a.bas - 1) git(a.bas);
    else if (v.paused) v.play().catch(() => {});
  } else if (!E.oynat && !v.paused) v.pause();
  const i = $("#eImlec");
  if (i) i.style.left = yuzde(v.currentTime * FH) + "%";
  E.dongu = requestAnimationFrame(tik);
}
const yuzde = k => (k - E.g0) / (E.g1 - E.g0) * 100;
function yerles() {
  if (!E) return;
  const b = D.p.bilgi, s = $(".sahne"), w = s.clientWidth - 32, y = s.clientHeight - 32, o = Math.min(w / b.en, y / b.boy);
  E.o = o;
  E.tuval.style.width = b.en * o + "px"; E.tuval.style.height = b.boy * o + "px";
  kadrajCiz();
}
addEventListener("resize", () => { if (E && $("#duzen").open) { yerles(); rayCiz(); } });
function kadrajCiz() {
  const k = E.a.kutu, o = E.o, g = E.a.genis || 0;
  E.kad.style.cssText = `left:${k.x * o}px;top:${k.y * o}px;width:${k.w * o}px;height:${k.h * o}px`;
  E.kad.classList.toggle("genis", g > 0);
  $(".dis", E.kad).style.inset = `${-g / 2}%`;     // GIF'e giren gerçek alan
  $("#eGenisY").textContent = g ? `Geniş tut: %${g}` : "Geniş tut: kapalı";
}
function kadrajTut(ev) {
  ev.preventDefault();
  const b = D.p.bilgi, k0 = {...E.a.kutu}, x0 = ev.clientX, y0 = ev.clientY, kose = ev.target.dataset.k, orn = k0.w / k0.h, kad = E.kad;
  kad.setPointerCapture(ev.pointerId);
  E.tut = true;                         // önceki sürüklemenin yanıtı süren sürüklemeyi geri almasın
  kad.onpointermove = e => {
    const dx = (e.clientX - x0) / E.o, dy = (e.clientY - y0) / E.o, k = E.a.kutu;
    if (kose == null) {
      k.x = Math.round(Math.min(Math.max(0, k0.x + dx), b.en - k0.w)); k.y = Math.round(Math.min(Math.max(0, k0.y + dy), b.boy - k0.h));
    } else {
      const sol = kose === "0" || kose === "2", ust = kose === "0" || kose === "1";
      let w = k0.w + Math.max(sol ? -dx : dx, (ust ? -dy : dy) * orn);
      const enW = sol ? k0.x + k0.w : b.en - k0.x, enH = ust ? k0.y + k0.h : b.boy - k0.y;
      w = Math.max(Math.min(64, enW), Math.min(w, enW, enH * orn));
      k.w = Math.round(w); k.h = Math.round(w / orn);
      k.x = Math.round(sol ? k0.x + k0.w - w : k0.x); k.y = Math.round(ust ? k0.y + k0.h - w / orn : k0.y);
    }
    kadrajCiz();
  };
  const bit = () => { E.tut = false; kad.onpointermove = kad.onpointerup = kad.onpointercancel = null; kaydet({kutu: E.a.kutu}); kiyasCiz(); };
  kad.onpointerup = kad.onpointercancel = bit;
}
function rayCiz() {
  const r = $("#eRay"), a = E.a, s = D.p.seritres, C = [];
  if (s) {
    const n = Math.max(1, Math.ceil(r.clientWidth / s.w)), film = h("div", {class: "film"});
    for (let i = 0; i < n; i++) {
      const no = Math.min(Math.floor((D.p.bilgi.kare - 1) / s.adim), Math.round((E.g0 + (i + .5) * s.w / r.clientWidth * (E.g1 - E.g0)) / s.adim));
      film.append(h("i", {style: `width:${s.w}px;background-image:url(/serit/${D.p.id});background-position:-${no % s.kol * s.w}px -${Math.floor(no / s.kol) * s.h}px`}));
    }
    C.push(film);
  }
  if (D.p.ritim) {                      // müzik vuruşları
    const {vurus, ilk} = D.p.ritim;
    for (let k = ilk + Math.ceil((E.g0 - ilk) / vurus) * vurus; k < E.g1; k += vurus) C.push(h("div", {class: "vurus", style: `left:${yuzde(k)}%`}));
  }
  const tut = k => h("div", {class: "tut", "data-t": k, role: "slider", tabindex: "0", "aria-label": k === "bas" ? "Başlangıç" : "Bitiş", "aria-valuenow": String(a[k]),
    onkeydown: e => { const n = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (n) { e.preventDefault(); e.stopPropagation(); zaman(k, a[k] + n * (e.shiftKey ? 10 : 1)); $(`[data-t=${k}]`).focus(); } }}, k === "bas" ? "‹" : "›");
  C.push(h("div", {class: "disari", id: "eD0"}), h("div", {class: "disari", id: "eD1"}), h("div", {class: "aralik", id: "eAra"}), tut("bas"), tut("son"),
    ...a.sinir.filter(x => x > E.g0 && x < E.g1).map(x => h("div", {class: "sinir", title: "Sahne sınırı", style: `left:${yuzde(x)}%`})), h("div", {class: "imlec", id: "eImlec"}));
  r.replaceChildren(...C);
  r.onpointerdown = rayTut;
  rayYer();
}
function haritaCiz() {
  const n = D.p.bilgi.kare, y = k => k / n * 100;
  $("#eHarita").replaceChildren(...D.p.sahneler.map((s, i) => h("i", {class: i % 2 ? "tek" : "", style: `left:${y(s[0])}%;width:${y(s[1] - s[0])}%`})),
    h("b", {style: `left:${y(E.a.bas)}%;width:max(4px,${y(E.a.son - E.a.bas)}%)`}));
}
const tasi = dene(async (ev, k) => {
  const r = $("#eHarita").getBoundingClientRect(), e = E;
  if (k == null) k = Math.round((ev.clientX - r.left) / r.width * D.p.bilgi.kare);
  await yolla();
  const y = await api(`aday-tasi/${D.pid}/${e.a.id}`, {kare: k});
  const yer = D.p.adaylar.findIndex(x => x.id === y.id);
  if (yer >= 0) D.p.adaylar[yer] = y;
  if (E !== e) return;
  const ilk = E.ilk, odak = document.activeElement && document.activeElement.id === "eHarita";
  duzenle(y);
  E.ilk = ilk;                       // Geri al ilk açıldığı yere döndürsün
  if (odak) $("#eHarita").focus();
});
function rayYer() {
  haritaCiz();
  const a = E.a, x = yuzde(a.bas), y = yuzde(a.son);
  $("#eD0").style.cssText = `left:0;width:${x}%`; $("#eD1").style.cssText = `right:0;width:${100 - y}%`;
  $("#eAra").style.cssText = `left:${x}%;width:${y - x}%`;
  $("[data-t=bas]").style.left = `max(0px, calc(${x}% - 13px))`; $("[data-t=son]").style.left = `min(calc(100% - 13px), ${y}%)`;
}
function rayTut(ev) {
  const r = $("#eRay"), a = E.a, t = ev.target.dataset.t || (ev.target.id === "eAra" ? "ara" : "imlec"), b0 = a.bas, s0 = a.son, x0 = ev.clientX;
  const kare = x => Math.round(E.g0 + (x - r.getBoundingClientRect().left) / r.clientWidth * (E.g1 - E.g0));
  E.suruk = true; E.v.pause(); r.setPointerCapture(ev.pointerId);
  let oynadi = false;
  if (t === "imlec") { git(Math.max(E.g0, kare(x0))); E.oynat = false; oynatDugme(); }
  r.onpointermove = e => {
    if (Math.abs(e.clientX - x0) < 3 && !oynadi) return;
    oynadi = true;
    const k = kare(e.clientX), f = Math.round((e.clientX - x0) / r.clientWidth * (E.g1 - E.g0));
    if (t === "bas") { a.bas = Math.max(E.g0, Math.min(k, a.son - 6)); git(a.bas); }
    else if (t === "son") { a.son = Math.min(E.g1, Math.max(k, a.bas + 6)); git(a.son - 1); }
    else if (t === "ara") { const d = Math.min(Math.max(f, E.g0 - b0), E.g1 - s0); a.bas = b0 + d; a.son = s0 + d; git(a.bas); }
    else git(Math.min(Math.max(E.g0, k), E.g1 - 1));
    rayYer(); sureCiz();
  };
  r.onpointerup = r.onpointercancel = () => {
    r.onpointermove = r.onpointerup = r.onpointercancel = null; E.suruk = false;
    if (oynadi && t !== "imlec") { kaydet({bas: a.bas, son: a.son}); kiyasCiz(); }
    else if (t === "ara") { git(kare(x0)); E.oynat = false; oynatDugme(); }
  };
}
function zaman(k, d) {
  const a = E.a;
  if (k === "bas") a.bas = Math.max(0, Math.min(d, a.son - 6)); else a.son = Math.min(D.p.bilgi.kare, Math.max(d, a.bas + 6));
  if (a.bas < E.g0 || a.son > E.g1) { E.g0 = Math.min(E.g0, a.bas); E.g1 = Math.max(E.g1, a.son); }
  rayCiz(); sureCiz(); kaydet({bas: a.bas, son: a.son}); kiyasCiz();
}
function sureCiz() { $("#eSure").textContent = `${sn(uzunluk(E.a))}, videoda ${dk(E.a.bas / FH)}`; }
function hizCiz() { $("#eHizY").textContent = `Hız: ${E.a.hiz.toFixed(2).replace(".", ",")}×`; }
function modCiz() {
  const a = E.a, k = a.mod === "loop" ? "duz" : a.mod;
  $("#eMod").replaceChildren(h("div", {class: "soluk kucuk", style: "margin-bottom:5px"}, "Başa dönüş"), bolum({duz: "Düz", gecis: "Yumuşak", bumerang: "İleri-geri"}, k, m => {
    a.mod = m; if (m === "gecis" && !a.gecis) a.gecis = 8;
    modCiz(); sureCiz(); kaydet({mod: a.mod, gecis: a.gecis});
  }, "Başa dönüş"),
  h("div", {class: "kucuk", style: `margin-top:6px;color:var(--${a.mod === "loop" ? "iyi" : "soluk"})`},
    {loop: "Kusursuz döngü: başa dönüş görünmez.", duz: "Başa dönüşte sıçrama görünebilir.", gecis: "Son kareler ilk karelere erir.", bumerang: "Sona gelince geri oynar."}[a.mod]));
  $("#eGecisK").hidden = a.mod !== "gecis";
  $("#eGecisY").textContent = `Geçiş: ${sn(a.gecis || 8)}`;
}
let kayZ, bekleyen = {};
function kaydet(d) {
  Object.assign(bekleyen, d);
  E.on.classList.add("bekle");
  clearTimeout(kayZ);
  kayZ = setTimeout(yolla, 280);
}
function yolla() {
  clearTimeout(kayZ);
  const e = E;
  if (!e || !Object.keys(bekleyen).length) return e ? e.sira : Promise.resolve();
  const d = bekleyen, pid = D.pid;
  bekleyen = {};
  e.sira = e.sira.then(dene(async () => {
    const y = await api(`aday/${pid}/${e.a.id}`, d);
    const yer = D.p && D.p.adaylar.findIndex(x => x.id === y.id);
    if (yer >= 0) D.p.adaylar[yer] = y;
    if (E !== e || Object.keys(bekleyen).length) return;
    e.a.mod = y.mod; e.a.dikis = y.dikis; e.a.gecis = y.gecis; e.a.sinir = y.sinir;
    if (!e.suruk && !e.tut) { e.a.bas = y.bas; e.a.son = y.son; e.a.kutu = {...y.kutu}; kadrajCiz(); rayYer(); }
    modCiz();
    e.img.src = `/onizleme/${pid}/${y.id}?v=${y.imza}`;
  }));
  return e.sira;
}
const geriAl = dene(async () => {
  const e = E;
  bekleyen = {};
  clearTimeout(kayZ);
  await e.sira;
  const y = await api(`aday-geri/${D.pid}/${e.a.id}`, {aday: e.ilk}), yer = D.p.adaylar.findIndex(x => x.id === y.id);
  if (yer >= 0) D.p.adaylar[yer] = y;
  if (E === e) duzenle(y);
});
const donguBul = dene(async (ev, ek) => {
  const dg = ev.currentTarget, e = E, yazi = dg.textContent;
  dg.disabled = true; dg.textContent = "Aranıyor…";
  try {
    await yolla();
    const r = await api(`dongu/${D.pid}/${e.a.id}`, ek);
    if (E !== e) return;
    $("#eOneri").replaceChildren(...(r.sonuc.length ? r.sonuc.map(s => h("button", {onclick: () => {
      Object.assign(e.a, {bas: s.bas, son: s.son, mod: s.mod, gecis: s.gecis});
      rayCiz(); sureCiz(); modCiz(); git(s.bas); E.oynat = true; oynatDugme();
      kaydet({bas: s.bas, son: s.son, mod: s.mod, gecis: s.gecis}); kiyasCiz();
    }}, h("i", {class: "nokta " + s.mod}), `${s.vurus ? s.vurus + " vuruş, " : ""}${sn(s.son - s.bas)}, ${MOD[s.mod].toLocaleLowerCase("tr")}`)) : [h("span", {class: "soluk kucuk"}, "Bu aralıkta uygun döngü yok. Aralığı genişletip yeniden dene.")]));
  } finally { dg.disabled = false; dg.textContent = yazi; }
});
let kiyasV, kiyasNo = 0;
async function kiyasCiz() {
  const no = ++kiyasNo, a = structuredClone(E.a), b = D.p.bilgi, src = `/vekil/${D.p.id}`;
  await new Promise(r => setTimeout(r, 150));
  if (no !== kiyasNo) return;
  if (!kiyasV || kiyasV.dataset.s !== src) { kiyasV = h("video", {src, muted: true, preload: "auto"}); kiyasV.dataset.s = src; }
  for (const [id, k] of [["#eIlk", a.bas], ["#eSon", a.son - 1]]) {
    await new Promise(r => { const z = setTimeout(r, 2500); kiyasV.onseeked = () => { clearTimeout(z); r(); }; kiyasV.currentTime = (k + .5) / FH; });
    const c = $(id);
    if (no !== kiyasNo || !c) return;
    const o = kiyasV.videoWidth / b.en;
    c.width = 280; c.height = Math.round(280 * a.kutu.h / a.kutu.w);
    if (o) c.getContext("2d").drawImage(kiyasV, a.kutu.x * o, a.kutu.y * o, a.kutu.w * o, a.kutu.h * o, 0, 0, c.width, c.height);
  }
}
$("#duzen").addEventListener("close", dene(async () => {
  const e = E;
  if (!e) return;
  e.v.pause();
  await yolla();
  birakE(e);
  if (E === e) E = null;
  if (D.p) await yenile();
}));

/* ---------- klavye ---------- */
addEventListener("keydown", e => {
  if ($("#kutu").open || e.target.matches("input,select,textarea")) return;
  if ($("#duzen").open) {
    const f = {" ": () => $("#eOynat").click(), ArrowLeft: () => adimla(e.shiftKey ? -10 : -1), ArrowRight: () => adimla(e.shiftKey ? 10 : 1),
      i: () => zaman("bas", kareNo()), o: () => zaman("son", kareNo() + 1)}["ıIİ".includes(e.key) ? "i" : e.key === "O" ? "o" : e.key];   // Türkçe klavyede I tuşu ı yazar
    if (f && !(e.key === " " && e.target.matches("button"))) { e.preventDefault(); f(); }
    return;
  }
  const g = e.target.closest && e.target.closest(".kart:not(.cikti)");
  if (!g) return;
  const L = [...document.querySelectorAll("#izgara .gorsel")], i = L.indexOf($(".gorsel", g)), a = D.p.adaylar.find(a => a.id === g.dataset.id);
  if (e.key === "ArrowRight" && L[i + 1]) { e.preventDefault(); L[i + 1].focus(); }
  if (e.key === "ArrowLeft" && L[i - 1]) { e.preventDefault(); L[i - 1].focus(); }
  if (e.key.toLowerCase() === "e" || (e.key === "Enter" && e.target.matches(".gorsel"))) { e.preventDefault(); duzenle(a); }
  if (e.key === "Delete" && !e.repeat) sil(a);     // tuş basılı kalınca sıradakiler de silinmesin
});

ciz();
yokla();
setInterval(yokla, 1000);
