#!/usr/bin/env python3
"""Seslendirmeli, esprili "Müşteri ne istiyor?" Reels'ini hazırlar (şablon: reel_tarif).

  python3 tarif.py <senaryo.json> <çıktı-hafta.json>
  python3 reel.py <çıktı-hafta.json> <klasör>

Senaryo: {"id", "caption", "baslik", "kapanis", "kapanis_ses", "hiz" (müşteri sesinin hızı, örn. 1.1), "sahneler": [zemin videoları],
          "gaglar": [{"musteri": "müşterinin tarifi", "cevap": "CEVAP", "cevap_ses": "Cevap.", "alt": "küçük açıklama",
                      "urun": {"product_dir": ...} | null, "bekle": 0.65}]}
Yaptığı iş: her cümleyi seslendirir (Supertonic: müşteri "musteri_ses" ya da espri başına "ses", hırdavatçı "hirdavatci_ses";
her cümle dinle.py ile yazıya dökülüp denetlenir: FARKLI çıkanı yeniden yaz), zaman çizelgesini seslerin süresinden
çıkarır, sesleri ve efektleri (balon sesi, tik, zil) tek dosyada karıştırır, reel.py için hafta dosyasını yazar.
Kurgu: müşteri tarif eder → izleyen tahmin eder (kısa bekleme) → cevap ve ürün gelir. Son espride ürün yoktur.

Ek alanlar:
  gag "sonsoz": müşterinin cevaptan sonraki son sözü (fıkranın vurucu cümlesi); "fikra": true ise ardından fıkra havası çalar.
  "fikra_kapanis": true → kapanışta da fıkra havası (assets/fikra-havasi.wav: kodla üretilmiş özgün horon ezgisi).
  "kayit": "dosya" ya da ["dosya", ...] → GERÇEK SES. Kullanıcı cümleleri sırayla, aralarında en az 1 sn susarak okur:
           her espri için müşteri, cevap, (varsa) son söz; en sonda kapanış. Kayıt sessizliklerden bölünür.
           Parça sayısı tutmazsa hata verir ve bulduğu parçaları yazar ("kayit_esik": -32 dB, "kayit_bosluk": 0.6 sn ile ayarla).
  --sessiz : konuşmaları karıştırmaz (yalnız efekt ve müzik). Senaryoyu ve kurguyu göstermek içindir; süreler yapay sesten alınır.
"""
import json
import math
import os
import struct
import subprocess
import sys
import wave

from seslendir import seslendir

ROOT = os.path.dirname(os.path.abspath(__file__))
SR = 44100


def oku(yol):
    """wav dosyasını 44,1 kHz tek kanal kayan nokta listesine çevirir."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", yol, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                       capture_output=True, check=True).stdout
    return [x / 32768.0 for x in struct.unpack("<%dh" % (len(r) // 2), r)]


def bol(dosyalar, esik, bosluk):
    """Kayıtları sessizliklerden böler; konuşma parçalarını (örnek listesi) sırayla döndürür."""
    parcalar = []
    for yol in dosyalar:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", yol, "-af", "silencedetect=noise=%ddB:d=%s" % (esik, bosluk), "-f", "null", "-"],
                           capture_output=True, text=True).stderr
        bas = [float(x.split("silence_start: ")[1].split()[0]) for x in r.splitlines() if "silence_start: " in x]
        bit = [float(x.split("silence_end: ")[1].split()[0]) for x in r.splitlines() if "silence_end: " in x]
        ses = oku(yol)
        sure = len(ses) / float(SR)
        sinir = [0.0]
        for b, e in zip(bas, bit + [sure]):
            sinir += [b, e]
        sinir.append(sure)
        for b, e in zip(sinir[0::2], sinir[1::2]):
            if e - b > 0.25:
                parcalar.append(ses[max(0, int((b - 0.06) * SR)):int((e + 0.12) * SR)])
    return parcalar


def ton(frekanslar, sure, sonum, guc=0.5):
    n = int(SR * sure)
    return [guc * sum(math.sin(2 * math.pi * f * i / SR) for f in frekanslar) / len(frekanslar) * math.exp(-i / (SR * sonum))
            for i in range(n)]


def main():
    sen = json.load(open(sys.argv[1], encoding="utf-8"))
    cikti = sys.argv[2]
    sessiz = "--sessiz" in sys.argv
    kayit = sen.get("kayit")
    sira = []                      # gerçek kayıttan gelen parçalar, okunma sırasıyla
    if kayit:
        sira = bol([os.path.join(ROOT, k) for k in ([kayit] if isinstance(kayit, str) else kayit)],
                   int(sen.get("kayit_esik", -32)), float(sen.get("kayit_bosluk", 0.6)))
        gerek = sum(2 + (1 if g.get("sonsoz") else 0) for g in sen["gaglar"]) + 1
        if len(sira) != gerek:
            raise SystemExit("HATA: kayıtta %d parça bulundu, senaryo %d cümle istiyor. Parça süreleri (sn): %s"
                             % (len(sira), gerek, ", ".join("%.1f" % (len(p) / float(SR)) for p in sira)))

    def konus(ses, metin, dosya, hiz=1.0):
        """Cümlenin sesini (örnek listesi) ve süresini döndürür: gerçek kayıt varsa sıradaki parça, yoksa yapay ses."""
        if sira:
            p = sira.pop(0)
            return p, len(p) / float(SR)
        # Yapay ses her üretimde biraz farklı okur. En çok 8 kez üret, her birini yazıya dök (robotun kulağı bu),
        # metinle birebir tutanı al; tutan çıkmazsa en yakın olanı al ve FARKLI diye yaz (o cümleyi yeniden yazmak gerekir).
        import shutil
        try:
            import dinle
        except Exception as e:
            dinle = None
            print("  (dinleme denetimi yapılamadı: %s)" % e)

        def uzaklik(a, b):
            onceki = list(range(len(b) + 1))
            for i, x in enumerate(a, 1):
                simdi = [i]
                for j, y in enumerate(b, 1):
                    simdi.append(min(onceki[j] + 1, simdi[j - 1] + 1, onceki[j - 1] + (x != y)))
                onceki = simdi
            return onceki[-1]

        en_iyi = None
        for deneme in range(8 if dinle else 1):
            gecici = dosya + ".deneme.wav"
            s = seslendir(ses, metin, gecici, hiz)
            duyulan = dinle.dinle(gecici) if dinle else ""
            u = uzaklik(dinle.sade(duyulan), dinle.sade(metin)) if dinle else 0
            if en_iyi is None or u < en_iyi[0]:
                en_iyi = (u, s, duyulan)
                shutil.copy(gecici, dosya)
            if u == 0:
                break
        if os.path.exists(dosya + ".deneme.wav"):
            os.remove(dosya + ".deneme.wav")
        u, s, duyulan = en_iyi
        if dinle:
            print("  %s [%s, %d. denemede] %s  →  %s" % ("TAMAM " if u == 0 else "FARKLI", ses, deneme + 1, metin, duyulan))
        return ([] if sessiz else oku(dosya)), s

    pid = sen["id"]
    d = os.path.join(ROOT, "work", "ses", "tts", pid)
    os.makedirs(d, exist_ok=True)
    olay, t = [], 0.15          # olay: (zaman, örnekler, kazanç)
    pop, tik, zil = ton([520, 780], 0.09, 0.02, 0.5), ton([1500], 0.03, 0.006, 0.35), ton([1318.5, 1975.5, 2637], 0.7, 0.16, 0.5)
    gaglar = []
    fikra = oku(os.path.join(ROOT, "assets", "fikra-havasi.wav")) if os.path.exists(os.path.join(ROOT, "assets", "fikra-havasi.wav")) else []

    def hava(sure):
        """Fıkra havasından 'sure' saniyelik parça; sonu yumuşak kapanır."""
        n = int(sure * SR)
        p = (fikra * (n // max(len(fikra), 1) + 1))[:n]
        k = int(0.25 * SR)
        return [x * (1.0 if j < n - k else (n - j) / float(k)) for j, x in enumerate(p)]

    for i, g in enumerate(sen["gaglar"]):
        m = os.path.join(d, "m%d.wav" % i)
        mses, ms = konus(g.get("ses") or sen.get("musteri_ses", "st8"), g["musteri"], m, g.get("hiz", sen.get("hiz", 1.0)))
        c0, c1 = t, t + ms
        olay += [(c0 - 0.05, pop, 1.0), (c0, mses, 1.0)]
        bekle = float(g.get("bekle", 0.65))
        for k in range(int(bekle / 0.3)):
            olay.append((c1 + 0.08 + k * 0.3, tik, 1.0))
        r = c1 + bekle
        c = os.path.join(d, "c%d.wav" % i)
        cses, cs = konus(sen.get("hirdavatci_ses", "st9"), g.get("cevap_ses") or g["cevap"], c, sen.get("hiz", 1.0))
        olay += [(r - 0.02, zil, 0.8), (r + 0.05, cses, 1.0)]
        son = r + 0.05 + cs
        ek = {}
        if g.get("sonsoz"):
            s = os.path.join(d, "s%d.wav" % i)
            s0 = son + 0.3
            sses, ss = konus(g.get("ses") or sen.get("musteri_ses", "st8"), g["sonsoz"], s, g.get("hiz", sen.get("hiz", 1.0)))
            olay += [(s0 - 0.05, pop, 1.0), (s0, sses, 1.0)]
            son = s0 + ss
            sk = g["sonsoz"].split()
            ek = {"s0": round(s0, 3), "son_kelimeler": [{"k": w, "t": round(s0 + 0.05 + j * (ss - 0.25) / max(len(sk), 1), 3)} for j, w in enumerate(sk)]}
        if g.get("fikra") and fikra:
            fs = float(g.get("fikra_sure", 1.9))
            olay.append((son + 0.12, hava(fs), 0.55))
            ek["f0"] = round(son + 0.12, 3)
            son += 0.12 + fs
        son += float(g.get("kal", 0.6))
        kelime = g["musteri"].split()
        gaglar.append(dict(g, c0=round(c0, 3), c1=round(c1, 3), r=round(r, 3), son=round(son, 3),
                           kelimeler=[{"k": w, "t": round(c0 + 0.05 + j * (ms - 0.25) / max(len(kelime), 1), 3)} for j, w in enumerate(kelime)], **ek))
        t = son + 0.12
    # kapanış: standart kapanış kartı t anında gelir; hırdavatçı son sözü söyler
    k = os.path.join(d, "kapanis.wav")
    kses, ks = konus(sen.get("hirdavatci_ses", "st9"), sen["kapanis_ses"], k, sen.get("hiz", 1.0))
    olay.append((t + 0.35, kses, 1.0))
    toplam = t + 0.35 + ks + 0.7
    if sen.get("fikra_kapanis") and fikra:
        olay.append((t + 0.35 + ks + 0.1, hava(2.2), 0.55))
        toplam = t + 0.35 + ks + 0.1 + 2.3
    uzat = round(toplam - 9.0, 2)          # reel.py: süre 9 + uzat; kapanış kartı 6,75 + uzat
    kart = 6.75 + uzat
    # karıştır
    n = int(SR * (9.0 + uzat))
    mix = [0.0] * n
    for z, ornek, kaz in olay:
        b = int(z * SR)
        for j, x in enumerate(ornek):
            if 0 <= b + j < n:
                mix[b + j] += x * kaz
    tepe = max(abs(x) for x in mix) or 1.0
    ses = os.path.join(d, "karisim.wav")
    with wave.open(ses, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x / tepe * 0.9)) * 32767)) for x in mix))
    post = {"id": pid, "key": sen.get("key", pid), "format": "reel", "template": "reel_tarif", "stil": "sinematik",
            "group": sen.get("group", "mizah"), "kanca_kalibi": "musteri-tarifi", "tag": sen.get("tag", "POV: HIRDAVATÇISIN"),
            "baslik": sen["baslik"], "gaglar": gaglar, "uzat": uzat, "kart": round(kart, 3), "bg_gecis": 999,
            "sahneler": sen["sahneler"], "ses_dosya": os.path.relpath(ses, ROOT), "seslendirme": ("gercek" if kayit else "yok" if sessiz else "yapay"),
            "kapanis_tur": "slogan", "kapanis_k": sen.get("kapanis_k", "SEN TARİF ET"), "search_code": sen.get("kapanis", "BİZ BULURUZ"),
            "kapak_ms": int(sen.get("kapak_ms", 1500)), "caption": sen["caption"], "kaynak": sen.get("kaynak", ""),
            "kaynak_video": sen.get("kaynak_video", "")}
    # zemin sahnelerinin süresi: her espri bir sahne, sonuncusu videonun sonuna kadar
    for i, s in enumerate(post["sahneler"][:-1]):
        s["sure"] = round((gaglar[i]["son"] + 0.12) - (gaglar[i - 1]["son"] + 0.12 if i else 0), 3) if i < len(gaglar) else 1.0
    json.dump({"hafta": "taslak", "taslak": sen.get("taslak", ""), "posts": [post]}, open(cikti, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("süre %.2f sn, kapanış kartı %.2f sn" % (9 + uzat, kart))


if __name__ == "__main__":
    main()
