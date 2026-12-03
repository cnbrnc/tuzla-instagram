#!/usr/bin/env python3
"""Sıralama listesi Reels'ini hazırlar (şablon: reel_liste): "…en çok duyulan 5 cümle" gibi.

  python3 liste.py <senaryo.json> <çıktı-hafta.json>
  python3 reel.py <çıktı-hafta.json> <klasör>

Senaryo: {"id", "ust", "baslik": [satırlar], "maddeler": ["5. sıradaki", ..., "1. sıradaki"] (SONDAN BAŞA yazılır),
          "damga", "sahneler", "caption", "kapanis_k", "kapanis"}
Satırlar sondan başa daktilo gibi yazılır; 1 numara en sonda açılır. Ses: yalnız efekt (tuş tıkları, satır sesi, zil).
"""
import json
import math
import os
import struct
import sys
import wave

ROOT = os.path.dirname(os.path.abspath(__file__))
SR = 44100
HARF = 0.038        # bir harfin yazılma süresi (sn)


def ton(frekanslar, sure, sonum, guc):
    return [guc * sum(math.sin(2 * math.pi * f * i / SR) for f in frekanslar) / len(frekanslar) * math.exp(-i / (SR * sonum))
            for i in range(int(SR * sure))]


def main():
    sen = json.load(open(sys.argv[1], encoding="utf-8"))
    pid, n = sen["id"], len(sen["maddeler"])
    pop, tus, zil = ton([520, 780], 0.09, 0.02, 0.5), ton([2100], 0.018, 0.004, 0.22), ton([1318.5, 1975.5, 2637], 0.8, 0.18, 0.55)
    olay, satirlar, t = [], [None] * n, 0.7
    for k, metin in enumerate(sen["maddeler"]):          # k = 0 → n. sıra … k = n-1 → 1. sıra
        no, bir = n - k, (k == n - 1)
        if bir:
            t += float(sen.get("bir_bekle", 0.9))        # 1 numaradan önce kısa bekleme
        olay.append((t - 0.04, zil if bir else pop, 1.0))
        harfler = []
        for j, h in enumerate(metin):
            harfler.append({"h": h, "t": round(t + 0.08 + j * HARF, 3)})
            if h != " " and j % 2 == 0:
                olay.append((t + 0.08 + j * HARF, tus, 1.0))
        satirlar[no - 1] = {"no": no, "bir": bir, "t": round(t, 3), "harfler": harfler}
        t += 0.08 + len(metin) * HARF + float(sen.get("ara", 0.75))
    damga_t = t - 0.25
    kart = t + float(sen.get("son_bekle", 1.6))
    uzat = round(kart - 6.75, 2)
    toplam = 9.0 + uzat
    mix = [0.0] * int(SR * toplam)
    for z, ornek, kaz in olay:
        b = int(z * SR)
        for j, x in enumerate(ornek):
            if 0 <= b + j < len(mix):
                mix[b + j] += x * kaz
    tepe = max(abs(x) for x in mix) or 1.0
    d = os.path.join(ROOT, "work", "ses", "liste")
    os.makedirs(d, exist_ok=True)
    ses = os.path.join(d, pid + ".wav")
    with wave.open(ses, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x / tepe * 0.8)) * 32767)) for x in mix))
    post = {"id": pid, "key": pid, "format": "reel", "template": "reel_liste", "stil": "sinematik", "group": sen.get("group", "mizah"),
            "kanca_kalibi": "siralama", "tag": sen.get("tag", "HIRDAVAT HÂLLERİ"), "ust": sen["ust"], "baslik": sen["baslik"],
            "satirlar": satirlar, "damga": sen.get("damga"), "damga_t": round(damga_t, 3), "uzat": uzat, "kart": round(kart, 3),
            "bg_gecis": 999, "sahneler": sen["sahneler"], "ses_dosya": os.path.relpath(ses, ROOT),
            "kapanis_tur": "slogan", "kapanis_k": sen.get("kapanis_k", "SEN TARİF ET"), "search_code": sen.get("kapanis", "BİZ BULURUZ"),
            "kapak_ms": int(sen.get("kapak_ms", 1500)), "caption": sen["caption"], "kaynak": sen.get("kaynak", ""),
            "kaynak_video": sen.get("kaynak_video", "")}
    json.dump({"hafta": "taslak", "taslak": sen.get("taslak", ""), "posts": [post]}, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("süre %.2f sn, kapanış kartı %.2f sn" % (toplam, kart))


if __name__ == "__main__":
    main()
