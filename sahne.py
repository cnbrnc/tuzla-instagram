#!/usr/bin/env python3
"""Senaryolu, seslendirmeli kısa film (diyalog) Reels'ini hazırlar (şablon: reel_sahne).

  python3 sahne.py <senaryo.json> <çıktı-hafta.json>
  python3 reel.py <çıktı-hafta.json> <klasör>

Diziler: "TEZGÂHTA" (müşteri ve hırdavatçı; "Müşteri ne istiyor?" evreni) ve "USTA İLE ÇIRAK".
Kurgu: kanca ilk karede → konuşma balonları (her replik hem ses hem yazı) → kaydedilecek ders kartı → kapanış sloganı.
Fon müziği yok. Sesler bedava ve yayınlanabilir motorla üretilir (Supertonic, seslendir.py); her replik yazıya dökülüp denetlenir.

Senaryo: {"id", "dizi", "kanca": [satırlar],
          "karakterler": {"<anahtar>": {"ad": "MÜŞTERİ", "ses": "st8", "taraf": "sol" | "sag", "hiz": 1.15}},
          "replikler": [{"kim": "<anahtar>", "yazi": "ekrandaki cümle", "ses": "okunacak cümle", "beklenen": "...", "bekle": 0.22}],
          "ders": {"baslik": [satırlar], "satirlar": [{"a", "b"}] ya da "maddeler": [..], "birim", "not", "kim", "yazi", "ses"},
          "kapanis": {"ust": "SEN TARİF ET", "alt": "BİZ BULURUZ", "kim", "ses"},
          "sahneler": [...], "caption", "kaynak"}
Hazır kayıt (ör. ElevenLabs): replikte, derste ve kapanışta "dosya": "work/ses/.../klip.wav" verilirse o klip çalınır
(python3 hazir.py ile bölünür; hazir.parcala klipleri yazar). "acilis": "cit" → başa kısa kırılma sesi koyar.
Replik yazısında *yıldız arasına* alınan sözcük ekranda vurgulu çıkar (altı çizgili).
Yazım kuralları: replik ekranda en çok 3 satır (yaklaşık 80 harf). Yapay ses çok kısa cümleyi ve kısaltmayı bozar:
"Paslanmaz mı?" yerine "Dur bakayım. Paslanmaz mı o?", "M8" yerine "sekizlik" yaz; rakam ekranda kalsın.
"""
import json
import math
import os
import struct
import sys
import wave

from seslendir import seslendir_denetimli
from tarif import oku, ton, SR

ROOT = os.path.dirname(os.path.abspath(__file__))


def esitle(ornek, hedef=0.11):
    """Karakterlerin ses düzeyini eşitler (karekök ortalamaya göre)."""
    konusma = [x for x in ornek if abs(x) > 0.01]
    if not konusma:
        return ornek
    rms = math.sqrt(sum(x * x for x in konusma) / len(konusma))
    k = hedef / rms if rms else 1.0
    return [x * k for x in ornek]


def main():
    sen = json.load(open(sys.argv[1], encoding="utf-8"))
    pid = sen["id"]
    d = os.path.join(ROOT, "work", "ses", "tts", pid)
    os.makedirs(d, exist_ok=True)
    kar = sen["karakterler"]
    pop, zil = ton([520, 780], 0.09, 0.02, 0.35), ton([1318.5, 1975.5, 2637], 0.7, 0.16, 0.4)
    olay, sayac = [], [0]

    def konus(kim, metin, t, beklenen=None, efekt=None, hazir=None):
        sayac[0] += 1
        k = kar[kim]
        if hazir:                                  # hazır kayıttan kesilmiş replik (hazir.parcala); yeniden seslendirilmez
            dosya = os.path.join(ROOT, hazir)
            sure = len(oku(dosya)) / float(SR)
            print("  HAZIR  %-10s %s  (%.2f sn)" % (k["ad"], metin, sure))
        else:
            dosya = os.path.join(d, "%02d.wav" % sayac[0])
            sure, duyulan, tam = seslendir_denetimli(k["ses"], metin, dosya, float(k.get("hiz", 1.15)), beklenen=beklenen)
            print("  %s %-10s %s  →  %s" % ("TAMAM " if tam else "BAK   ", k["ad"], metin, duyulan))
        if efekt:
            olay.append((t - 0.05, efekt, 1.0))
        olay.append((t, esitle(oku(dosya)), 1.0))
        return t + sure

    replikler, t = [], 0.25
    if sen.get("acilis") == "cit":                 # açılışta kısa kırılma sesi (kodla üretilir), sonra kısa sessizlik
        import random
        rnd = random.Random(7)
        cit = [(rnd.uniform(-1, 1) * math.exp(-i / (SR * 0.006)) + 0.6 * math.sin(2 * math.pi * 2600 * i / SR) * math.exp(-i / (SR * 0.02))) * 0.9
               for i in range(int(SR * 0.12))]
        olay.append((0.35, cit, 1.0))
        t = 1.15
    for r in sen["replikler"]:
        t0 = t
        t = konus(r["kim"], r.get("ses", r["yazi"]), t0, r.get("beklenen"), pop, r.get("dosya"))
        k = kar[r["kim"]]
        import html as _h, re as _re
        yh = _re.sub(r"\*([^*]+)\*", r"<mark>\1</mark>", _h.escape(r["yazi"], quote=False))     # *sözcük* → vurgulu
        replikler.append({"kim": r["kim"], "ad": k["ad"], "taraf": k.get("taraf", "sol"), "yazi": r["yazi"].replace("*", ""), "yazi_html": yh,
                          "t0": round(t0, 3), "t1": round(t, 3)})
        t += float(r.get("bekle", 0.22))
    for i, r in enumerate(replikler):          # balon: sıradaki replikte yukarı kayar, ondan sonrakinde silinir
        r["kay"] = replikler[i + 1]["t0"] if i + 1 < len(replikler) else None
        r["sil"] = replikler[i + 2]["t0"] if i + 2 < len(replikler) else None
    ders = dict(sen["ders"])
    ders["s0"] = round(t + 0.3, 3)
    n = len(ders.get("satirlar") or ders.get("maddeler") or [])
    ders["t0"] = round(ders["s0"] + 0.5 + 0.32 * n, 3)
    if ders.get("ses") or ders.get("dosya"):
        t = konus(ders.get("kim") or sen["replikler"][-1]["kim"], ders.get("ses", ders.get("yazi", "")), ders["t0"], ders.get("beklenen"), zil, ders.get("dosya"))
    else:                                          # sessiz ders kartı: yalnız zil
        olay.append((ders["t0"] - 0.05, zil, 1.0))
        t = ders["t0"] + 1.3
    ders["t1"] = round(t, 3)
    for r in replikler:
        r["kay"] = r["kay"] if r["kay"] is not None else ders["s0"]
        r["sil"] = min(r["sil"] if r["sil"] is not None else ders["s0"], ders["s0"])
    kart = max(t + 0.7, ders["s0"] + 3.4)
    kap = sen["kapanis"]
    son = kart + 2.25
    if kap.get("ses") or kap.get("dosya"):
        bit = konus(kap.get("kim") or ders.get("kim") or sen["replikler"][-1]["kim"], kap.get("ses", ""), kart + 0.25, kap.get("beklenen"), None, kap.get("dosya"))
        son = max(son, bit + 0.35)
    uzat = round(kart - 6.75, 2)
    mix = [0.0] * int(SR * max(9.0 + uzat, son))
    for z, ornek, kaz in olay:
        b = int(z * SR)
        for j, x in enumerate(ornek):
            if 0 <= b + j < len(mix):
                mix[b + j] += x * kaz
    tepe = max(abs(x) for x in mix) or 1.0
    ses = os.path.join(d, "karisim.wav")
    with wave.open(ses, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x / tepe * 0.9)) * 32767)) for x in mix))
    post = {"id": pid, "key": sen.get("key", pid), "format": "reel", "template": "reel_sahne", "stil": "sinematik",
            "group": sen.get("group", "senaryo"), "kanca_kalibi": "senaryo", "tag": sen["dizi"], "dizi": sen["dizi"],
            "kanca": sen["kanca"], "replikler": replikler, "ders": ders, "uzat": uzat, "kart": round(kart, 3),
            "bg_gecis": round(ders["s0"] - 0.1, 3), "sahneler": sen["sahneler"],
            "ses_dosya": os.path.relpath(ses, ROOT), "seslendirme": sen.get("seslendirme", "yapay (Supertonic; bedava, yayınlanabilir)"),
            "kapanis_tur": "slogan", "kapanis_k": kap["ust"], "search_code": kap["alt"],
            "kapak_ms": int(sen.get("kapak_ms", 900)), "caption": sen["caption"], "kaynak": sen.get("kaynak", ""),
            "kaynak_video": sen.get("kaynak_video", ""), "senaryo_kaynagi": sen.get("senaryo_kaynagi", "")}
    json.dump({"hafta": "taslak", "taslak": sen.get("taslak", ""), "posts": [post]}, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("süre %.2f sn, ders %.2f sn, kapanış %.2f sn" % (9 + uzat, ders["s0"], kart))


if __name__ == "__main__":
    main()
