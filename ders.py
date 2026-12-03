#!/usr/bin/env python3
"""Seslendirmeli "15 saniyede usta bilgisi" Reels'ini hazırlar (şablon: reel_ders).

  python3 ders.py <senaryo.json> <çıktı-hafta.json>
  python3 reel.py <çıktı-hafta.json> <klasör>

Kurgu (izleyeni tutmak için): ilk karede soru → iki seçenek → hüküm (damga) → kısa açıklama satırları →
kaydedilecek küçük tablo → "Kaydet". Her adım seslendirilir; yazı ve ses aynı anda gelir.
Senaryo: {"id", "soru": {"yazi": [satırlar], "ses"}, "secenek": {"a", "b", "ses"}, "hukum": {"yazi", "ses"},
          "aciklama": [{"a", "b", "ses", "beklenen"}], "tablo": [{"a", "b", "ses", "beklenen"}], "birim",
          "kapanis": {"yazi", "ses"}, "ses_adi" (st0…st9), "hiz", "search_code", "sahneler", "caption"}
Hazır seslendirme (ör. ElevenLabs'ten tek parça kayıt): senaryoya "hazir_ses": {"dosya": "work/ses/...mp3", "bolumler": [[t0, t1], ...]} ekle.
"bolumler" adımların kayıttaki başlangıç ve bitiş saniyeleridir; sıra: soru, seçenek, hüküm, açıklamalar, tablo satırları, kapanış.
Kayıt kesilmez, olduğu gibi çalar (doğal tonlama bozulmasın); yazılar bu zamanlara oturur. Sessizlikleri görmek için:
  ffmpeg -i kayit.mp3 -af silencedetect=noise=-38dB:d=0.12 -f null -
"beklenen": sesin yazıya dökülmüş hâli (sayılar rakamla çıkar: "M6'ya 10" gibi); verilmezse "ses" metniyle karşılaştırılır.
"""
import json
import os
import struct
import sys
import wave

from seslendir import seslendir_denetimli
from tarif import oku, ton, SR

ROOT = os.path.dirname(os.path.abspath(__file__))


def main():
    sen = json.load(open(sys.argv[1], encoding="utf-8"))
    pid = sen["id"]
    d = os.path.join(ROOT, "work", "ses", "tts", pid)
    os.makedirs(d, exist_ok=True)
    ses_adi, hiz = sen.get("ses_adi", "st6"), float(sen.get("hiz", 1.15))
    pop, zil = ton([520, 780], 0.09, 0.02, 0.45), ton([1318.5, 1975.5, 2637], 0.7, 0.16, 0.5)
    olay = []
    sayac = [0]

    hazir = sen.get("hazir_ses")
    if hazir:
        import subprocess
        wav = os.path.join(d, "hazir.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(ROOT, hazir["dosya"]), "-ac", "1", "-ar", str(SR), wav], check=True)
        olay.append((0.12, oku(wav), 1.0))
        bolumler = [(a + 0.12, b + 0.12) for a, b in hazir["bolumler"]]

    def konus(adim, t, efekt=None):
        """Adımı seslendirir, t anına koyar; adıma t0 ve t1 yazar; bitiş zamanını döndürür."""
        if hazir:                          # hazır kayıt: zaman kayıttan gelir, efekt kısık çalar
            t0, t1 = bolumler[sayac[0]]
            sayac[0] += 1
            if efekt:
                olay.append((t0 - 0.04, efekt, 0.45))
            adim["t0"], adim["t1"] = round(t0, 3), round(t1, 3)
            return t1
        sayac[0] += 1
        dosya = os.path.join(d, "%02d.wav" % sayac[0])
        sure, duyulan, tam = seslendir_denetimli(ses_adi, adim["ses"], dosya, hiz, beklenen=adim.get("beklenen"))
        print("  %s %s  →  %s" % ("TAMAM " if tam else "BAK   ", adim["ses"], duyulan))
        if efekt:
            olay.append((t - 0.04, efekt, 1.0))
        olay.append((t, oku(dosya), 1.0))
        adim["t0"], adim["t1"] = round(t, 3), round(t + sure, 3)
        return t + sure

    t = konus(sen["soru"], 0.12)
    t = konus(sen["secenek"], t + 0.15, pop)
    t = konus(sen["hukum"], t + 0.45, zil)
    t += 0.35
    for a in sen.get("aciklama", []):
        t = konus(a, t + 0.12, pop)
    t += 0.2
    for a in sen.get("tablo", []):
        t = konus(a, t + 0.1, pop)
    t = konus(sen["kapanis"], t + 0.3, zil)
    kart = t + 0.55
    uzat = round(kart - 6.75, 2)
    mix = [0.0] * int(SR * (9.0 + uzat))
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
    post = {"id": pid, "key": sen.get("key", pid), "format": "reel", "template": "reel_ders", "stil": "sinematik",
            "group": sen.get("group", "bilgi"), "kanca_kalibi": "soru-secenek", "tag": sen.get("tag", "USTA BİLGİSİ"),
            "soru": sen["soru"], "secenek": sen["secenek"], "hukum": sen["hukum"], "aciklama": sen.get("aciklama", []),
            "tablo": sen.get("tablo", []), "birim": sen.get("birim", ""), "kapanis": sen["kapanis"],
            "uzat": uzat, "kart": round(kart, 3), "bg_gecis": 999, "sahneler": sen["sahneler"],
            "ses_dosya": os.path.relpath(ses, ROOT), "seslendirme": sen.get("seslendirme", "yapay"),
            "search_code": sen["search_code"], "kapanis_k": sen.get("kapanis_k", "SİTEDE ARAT"),
            "kapak_ms": int(sen.get("kapak_ms", 1500)), "caption": sen["caption"], "kaynak": sen.get("kaynak", ""),
            "kaynak_video": sen.get("kaynak_video", "")}
    json.dump({"hafta": "taslak", "taslak": sen.get("taslak", ""), "posts": [post]}, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("süre %.2f sn, kapanış %.2f sn" % (9 + uzat, kart))


if __name__ == "__main__":
    main()
