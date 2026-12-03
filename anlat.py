#!/usr/bin/env python3
"""Kaydırmalı gönderiyi sesli anlatımlı Reels'e çevirir (şablon: reel_anlat).

  python3 anlat.py <senaryo.json> <çıktı-hafta.json>
  python3 reel.py <çıktı-hafta.json> <klasör>

Senaryo: {"id", "kaynak_hafta": "weeks/....json", "kaynak_id": "<kaydırmalının id'si>"  (ya da doğrudan "slides": [...]),
          "anlatim": [{"ses", "beklenen", "yazi", "not", "baslik"}, ...]   # son slayt (slide_cta) hariç her slayta bir tane, sırayla
          "kapanis": {"yazi": [satırlar], "ses"}, "ses_adi" (st0…st9), "hiz", "search_code", "sahneler", "caption"}
"ses": o sayfada okunacak cümle (konuşma diliyle; kısaltma ve sembol yazma, bkz. ROBOT.md "sesli kısa ders").
"cizim": false → o slaytın çizimi videoda gösterilmez (zemin görüntüsü konuyu zaten gösteriyorsa).
"yazi": ekranda görünecek kısa metin (verilmezse slaytın metni); "not": usta notu (verilmezse slaytınki; "" gizler).
Hazır seslendirme (ör. ElevenLabs'ten tek parça kayıt): "hazir_ses": {"dosya": "work/ses/...mp3", "bolumler": [[t0, t1], ...]};
bölümler sırayla her slaytın anlatımı ve en sonda kapanıştır (python3 hazir.py ile çıkar). Kayıt kesilmeden çalar; sayfalar bu zamanlara oturur.
Desteklenen slaytlar: slide_kapak, slide_madde, slide_tablo. slide_cta atlanır; yerine "Kaydet / Ustana gönder" sahnesi gelir.
"""
import json
import os
import struct
import sys
import wave

from seslendir import seslendir_denetimli
from tarif import oku, ton, SR

ROOT = os.path.dirname(os.path.abspath(__file__))
TUR = {"slide_kapak": "kapak", "slide_madde": "madde", "slide_tablo": "tablo"}


def slaytlar(sen):
    if sen.get("slides"):
        return sen["slides"]
    hafta = json.load(open(os.path.join(ROOT, sen["kaynak_hafta"]), encoding="utf-8"))
    for p in hafta["posts"] if isinstance(hafta, dict) else hafta:
        if p.get("id") == sen["kaynak_id"] or p.get("key") == sen["kaynak_id"]:
            return p["slides"]
    raise SystemExit("HATA: kaydırmalı bulunamadı: %s" % sen["kaynak_id"])


def main():
    sen = json.load(open(sys.argv[1], encoding="utf-8"))
    pid = sen["id"]
    d = os.path.join(ROOT, "work", "ses", "tts", pid)
    os.makedirs(d, exist_ok=True)
    ses_adi, hiz = sen.get("ses_adi", "st6"), float(sen.get("hiz", 1.18))
    gecis, zil = ton([330, 495], 0.12, 0.03, 0.4), ton([1318.5, 1975.5, 2637], 0.7, 0.16, 0.5)
    olay, sayac = [], [0]

    hazir = sen.get("hazir_ses")
    if hazir:
        import subprocess
        wav = os.path.join(d, "hazir.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(ROOT, hazir["dosya"]), "-ac", "1", "-ar", str(SR), wav], check=True)
        olay.append((0.12, oku(wav), 1.0))
        bolumler = [(x + 0.12, y + 0.12) for x, y in hazir["bolumler"]]

    def konus(a, t, efekt=None):
        if hazir:                          # hazır kayıt: zaman kayıttan gelir; t yok sayılır, efekt kısık çalar
            t0, t1 = bolumler[sayac[0]]
            sayac[0] += 1
            if efekt:
                olay.append((t0 - 0.3, efekt, 0.4))
            # sayfa, sıradaki anlatım başlamadan 0,3 sn önce değişir
            sonraki = bolumler[sayac[0]][0] - 0.3 if sayac[0] < len(bolumler) else t1
            return max(t1, sonraki) - float(a.get("bekle", 0.35)) if sayac[0] < len(bolumler) else t1
        sayac[0] += 1
        dosya = os.path.join(d, "%02d.wav" % sayac[0])
        sure, duyulan, tam = seslendir_denetimli(ses_adi, a["ses"], dosya, float(a.get("hiz", hiz)), beklenen=a.get("beklenen"))
        print("  %s %s  →  %s" % ("TAMAM " if tam else "BAK   ", a["ses"], duyulan))
        if efekt:
            olay.append((t - 0.05, efekt, 1.0))
        olay.append((t, oku(dosya), 1.0))
        return t + sure

    sl = [s for s in slaytlar(sen) if s.get("template") in TUR]
    if len(sl) != len(sen["anlatim"]):
        raise SystemExit("HATA: %d slayt var, %d anlatım yazılmış (slide_cta sayılmaz)" % (len(sl), len(sen["anlatim"])))
    kapak, sayfalar, t = None, [], 0.0
    for s, a in zip(sl, sen["anlatim"]):
        tur = TUR[s["template"]]
        s0 = t
        t = konus(a, t + (0.12 if tur == "kapak" else 0.3), None if tur == "kapak" else gecis)
        t += float(a.get("bekle", 0.35))
        sayfa = {"tur": tur, "kicker": s.get("kicker", ""), "code": s.get("code", ""), "headline": a.get("baslik") or s.get("headline", []),
                 "text": a.get("yazi", s.get("text", "")), "tip": a.get("not", s.get("tip", s.get("not_", ""))), "big": s.get("big", ""),
                 "lead": a.get("yazi", s.get("lead", "")), "rows": s.get("rows", []), "birim": s.get("birim", ""),
                 "s0": round(s0, 3), "s1": round(t, 3)}
        if s.get("product_dir"):
            sayfa["image"] = os.path.join(ROOT, s["product_dir"], "product.png")
        elif s.get("illustration_file") and a.get("cizim", True):
            sayfa["cizim"] = open(os.path.join(ROOT, s["illustration_file"]), encoding="utf-8").read()
        if tur == "kapak":
            kapak = sayfa
        else:
            sayfalar.append(sayfa)
    if not kapak:
        raise SystemExit("HATA: ilk slayt slide_kapak olmalı")
    k = dict(sen["kapanis"], s0=round(t, 3))
    t = konus(k, t + 0.25, zil)
    k["s1"] = round(t, 3)
    kart = t + 0.7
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
    post = {"id": pid, "key": sen.get("key", pid), "format": "reel", "template": "reel_anlat", "stil": "sinematik",
            "group": sen.get("group", "bilgi"), "kanca_kalibi": "kaydirmali-anlatim", "tag": sen.get("tag", "USTA İPUCU"),
            "kapak": kapak, "sayfalar": sayfalar, "kapanis": k, "uzat": uzat, "kart": round(kart, 3),
            "bg_gecis": round(kapak["s1"] - 0.1, 3), "sahneler": sen["sahneler"],
            "ses_dosya": os.path.relpath(ses, ROOT), "seslendirme": sen.get("seslendirme", "yapay"),
            "search_code": sen["search_code"], "kapanis_k": sen.get("kapanis_k", "SİTEDE ARAT"),
            "kapak_ms": int(sen.get("kapak_ms", 1200)), "caption": sen["caption"], "kaynak": sen.get("kaynak", ""),
            "kaynak_video": sen.get("kaynak_video", ""), "kaynak_kaydirmali": sen.get("kaynak_id", "")}
    json.dump({"hafta": "taslak", "taslak": sen.get("taslak", ""), "posts": [post]}, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("süre %.2f sn, kapanış %.2f sn" % (9 + uzat, kart))


if __name__ == "__main__":
    main()
