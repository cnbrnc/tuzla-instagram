#!/usr/bin/env python3
"""Seslendirmeli, esprili "Müşteri ne istiyor?" Reels'ini hazırlar (şablon: reel_tarif).

  python3 tarif.py <senaryo.json> <çıktı-hafta.json>
  python3 reel.py <çıktı-hafta.json> <klasör>

Senaryo: {"id", "caption", "baslik", "kapanis", "kapanis_ses", "hiz" (müşteri sesinin hızı, örn. 1.1), "sahneler": [zemin videoları],
          "gaglar": [{"musteri": "müşterinin tarifi", "cevap": "CEVAP", "cevap_ses": "Cevap.", "alt": "küçük açıklama",
                      "urun": {"product_dir": ...} | null, "bekle": 0.65}]}
Yaptığı iş: her cümleyi seslendirir (müşteri: fahrettin, hırdavatçı: fettah), zaman çizelgesini seslerin süresinden
çıkarır, sesleri ve efektleri (balon sesi, tik, zil) tek dosyada karıştırır, reel.py için hafta dosyasını yazar.
Kurgu: müşteri tarif eder → izleyen tahmin eder (kısa bekleme) → cevap ve ürün gelir. Son espride ürün yoktur.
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


def ton(frekanslar, sure, sonum, guc=0.5):
    n = int(SR * sure)
    return [guc * sum(math.sin(2 * math.pi * f * i / SR) for f in frekanslar) / len(frekanslar) * math.exp(-i / (SR * sonum))
            for i in range(n)]


def main():
    sen = json.load(open(sys.argv[1], encoding="utf-8"))
    cikti = sys.argv[2]
    pid = sen["id"]
    d = os.path.join(ROOT, "work", "ses", "tts", pid)
    os.makedirs(d, exist_ok=True)
    olay, t = [], 0.15          # olay: (zaman, örnekler, kazanç)
    pop, tik, zil = ton([520, 780], 0.09, 0.02, 0.5), ton([1500], 0.03, 0.006, 0.35), ton([1318.5, 1975.5, 2637], 0.7, 0.16, 0.5)
    gaglar = []
    for i, g in enumerate(sen["gaglar"]):
        m = os.path.join(d, "m%d.wav" % i)
        ms = seslendir("fahrettin", g["musteri"], m, g.get("hiz", sen.get("hiz", 1.0)))
        c0, c1 = t, t + ms
        olay += [(c0 - 0.05, pop, 1.0), (c0, oku(m), 1.0)]
        bekle = float(g.get("bekle", 0.65))
        for k in range(int(bekle / 0.3)):
            olay.append((c1 + 0.08 + k * 0.3, tik, 1.0))
        r = c1 + bekle
        c = os.path.join(d, "c%d.wav" % i)
        cs = seslendir("fettah", g.get("cevap_ses") or g["cevap"], c)
        olay += [(r - 0.02, zil, 0.8), (r + 0.05, oku(c), 1.0)]
        son = r + 0.05 + cs + float(g.get("kal", 0.6))
        kelime = g["musteri"].split()
        gaglar.append(dict(g, c0=round(c0, 3), c1=round(c1, 3), r=round(r, 3), son=round(son, 3),
                           kelimeler=[{"k": w, "t": round(c0 + 0.05 + j * (ms - 0.25) / max(len(kelime), 1), 3)} for j, w in enumerate(kelime)]))
        t = son + 0.12
    # kapanış: standart kapanış kartı t anında gelir; hırdavatçı son sözü söyler
    k = os.path.join(d, "kapanis.wav")
    ks = seslendir("fettah", sen["kapanis_ses"], k)
    olay.append((t + 0.35, oku(k), 1.0))
    toplam = t + 0.35 + ks + 0.7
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
            "sahneler": sen["sahneler"], "ses_dosya": os.path.relpath(ses, ROOT), "seslendirme": True,
            "kapanis_k": sen.get("kapanis_k", "SEN TARİF ET"), "search_code": sen.get("kapanis", "BİZ BULURUZ"),
            "kapak_ms": int(sen.get("kapak_ms", 1500)), "caption": sen["caption"], "kaynak": sen.get("kaynak", ""),
            "kaynak_video": sen.get("kaynak_video", "")}
    # zemin sahnelerinin süresi: her espri bir sahne, sonuncusu videonun sonuna kadar
    for i, s in enumerate(post["sahneler"][:-1]):
        s["sure"] = round((gaglar[i]["son"] + 0.12) - (gaglar[i - 1]["son"] + 0.12 if i else 0), 3) if i < len(gaglar) else 1.0
    json.dump({"hafta": "taslak", "taslak": sen.get("taslak", ""), "posts": [post]}, open(cikti, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("süre %.2f sn, kapanış kartı %.2f sn" % (9 + uzat, kart))


if __name__ == "__main__":
    main()
