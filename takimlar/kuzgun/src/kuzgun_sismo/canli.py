"""Canlı demo: kart üstü IMU akışında gerçek zamanlı P/S dalgası yakalama.

    sudo su; source /opt/t3-edgeai-env
    PYTHONPATH=src python3 -m kuzgun_sismo.canli --enjeksiyon 40,75 --sure 95

Ekranda iki şerit vardır:
  [1] CANLI     kartın ICM-20948 akışı, hiçbir değişiklik yapılmadan modele verilir.
  [2] KOPYA     aynı canlı akışın kopyası + belirtilen anlarda eklenen kayıtlı bir deprem (STEAD test olayı).
                Bu şerit açıkça YAPAY VERİ olarak etiketlenir; gerçek P/S anları bilindiği için hata gösterilir.
Uzaktan erişim kartını sallamak mümkün olmadığından deprem anı bu yolla gösterilir (forum, konu 1090).

Her --adim saniyede son 30 s iki şerit için de modelden geçer (C7x/MMA). Olay günlüğü ve adım kayıtları
--kayit dosyasına (CSV) yazılır. Geliştirme için --kaynak kayit.npz ile kaydedilmiş bir akış oynatılabilir.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from . import ayarlar, karar, onislem
from .calistirici import Calistirici

BLOKLAR = "▁▂▃▄▅▆▇█"
KOK = Path(__file__).resolve().parents[2]


# --------------------------------------------------------------------------- veri kaynakları
def imu_kaynagi(aygit: str):
    from .imu.icm20948 import AkisOkuyucu, ICM20948
    imu = ICM20948(aygit)
    imu.yapilandir(fifo=True)
    try:
        for zaman, blok, _ in AkisOkuyucu(imu, okuma_araligi_sn=0.05):
            yield zaman, blok
    finally:
        imu.kapat()


def dosya_kaynagi(yol: str, hiz: float = 1.0):
    """imu_kaydet.py kaydını gerçek zamanlı (ya da hiz kat hızlı) oynatır."""
    v = np.load(yol)
    zaman, ivme = v["zaman_sn"].astype(np.float64), v["ivme_mg"].astype(np.float64)
    zaman = zaman - zaman[0]
    bas = time.monotonic()
    i = 0
    while i < len(zaman):
        j = min(len(zaman), i + 5)
        bekle = zaman[j - 1] / hiz - (time.monotonic() - bas)
        if bekle > 0:
            time.sleep(bekle)
        yield zaman[i:j], ivme[i:j]
        i = j


# --------------------------------------------------------------------------- deprem ekleme
@dataclass
class Olay:
    dalga: np.ndarray          # (T, 3) birim tepeli ivme, 100 Hz
    p: int
    s: int
    ad: str


def olaylari_yukle(yol: Path) -> list[Olay]:
    if yol.is_file():
        v = np.load(yol)
        return [Olay(v["dalga"][k].astype(np.float64), int(v["p"][k]), int(v["s"][k]),
                     f"STEAD test olayı #{int(v['satir'][k])}") for k in range(len(v["p"]))]
    # Olay dosyası yoksa sentetik deprem (ekranda SENTETİK yazar)
    sys.path.insert(0, str(KOK / "training"))
    from sentez import sentetik_deprem
    rng = np.random.default_rng(3)
    return [Olay(sentetik_deprem(rng, 6000, 1000, 1700), 1000, 1700, "SENTETİK deprem")]


@dataclass
class Enjeksiyon:
    baslangic: float           # akış zamanı: olayın P'sinin eklendiği an
    olay: Olay
    pga_mg: float
    donus: np.ndarray

    @property
    def p_an(self) -> float:
        return self.baslangic

    @property
    def s_an(self) -> float:
        return self.baslangic + (self.olay.s - self.olay.p) / ayarlar.ORNEKLEME_HZ

    def degeri(self, zaman: np.ndarray) -> np.ndarray:
        t_olay = (zaman - self.baslangic) * ayarlar.ORNEKLEME_HZ + self.olay.p
        sonuc = np.zeros((len(zaman), 3))
        m = (t_olay >= 0) & (t_olay < len(self.olay.dalga) - 1)
        if m.any():
            for k in range(3):
                sonuc[m, k] = np.interp(t_olay[m], np.arange(len(self.olay.dalga)), self.olay.dalga[:, k])
        # P'den önceki kısım istasyonun kendi gürültüsüdür ve depremle birlikte ölçeklenince (ör. %3.5 x 60 mg)
        # kartta birden başlayan bir gürültü artışı gibi görünür. Kartta gerçek bir depremde P'den önce yalnız
        # kartın gürültüsü olur: P'den 0.5 s önce sıfır, 0.1 s önce tam olacak şekilde yumuşakça açılır.
        acilis = np.clip((t_olay - (self.olay.p - 0.5 * ayarlar.ORNEKLEME_HZ)) / (0.4 * ayarlar.ORNEKLEME_HZ), 0.0, 1.0)
        sonuc *= (0.5 - 0.5 * np.cos(np.pi * acilis))[:, None]
        return self.pga_mg * sonuc @ self.donus


# --------------------------------------------------------------------------- algılama durumu
@dataclass
class Serit:
    ad: str
    etiket: str
    olaylar: list = field(default_factory=list)      # [{p, s, algilama, ...}]
    son_olasilik: np.ndarray | None = None
    son_ivme: np.ndarray | None = None

    def guncelle(self, olasilik: np.ndarray, pencere_bas: float, simdi: float, esik_p: float, esik_s: float,
                 gunluk: list, gercek: Enjeksiyon | None):
        self.son_olasilik = olasilik

        def olay_ani(o):
            return o["p"] if o["p"] is not None else o["s"]

        p = karar.en_iyi_secim(olasilik, ayarlar.P_DALGASI, esik_p)
        if p is not None:
            p_an = pencere_bas + p.zaman_sn
            yeni = simdi - p_an < 10.0 and all(abs(p_an - olay_ani(o)) > 10.0 for o in self.olaylar)
            if yeni:
                olay = {"p": p_an, "s": None, "algilama": simdi, "p_olasilik": p.olasilik}
                self.olaylar.append(olay)
                mesaj = f"[{self.ad}] P dalgası algılandı, olasılık {p.olasilik:.2f}, gecikme {simdi - p_an:.1f} s"
                if gercek is not None:
                    mesaj += f", gerçek P'ye göre hata {p_an - gercek.p_an:+.2f} s"
                gunluk.append((simdi, mesaj))
        s = karar.en_iyi_secim(olasilik, ayarlar.S_DALGASI, esik_s)
        if s is None:
            return
        s_an = pencere_bas + s.zaman_sn
        acik = self.olaylar[-1] if self.olaylar and self.olaylar[-1]["s"] is None else None
        if acik is not None and s_an > acik["p"] + 0.5:
            acik["s"] = s_an
            uyari = s_an - acik["algilama"]
            mesaj = (f"[{self.ad}] S dalgası algılandı, olasılık {s.olasilik:.2f}; "
                     f"P alarmı S'den {uyari:.1f} s önce verildi")
            if gercek is not None:
                mesaj += f" (gerçek S'ye göre hata {s_an - gercek.s_an:+.2f} s)"
            gunluk.append((simdi, mesaj))
        elif (acik is None and s.olasilik >= ayarlar.S_YALNIZ_ESIK
              and ayarlar.S_YALNIZ_BAGLAM_SN <= simdi - s_an < 10.0
              and all(abs(s_an - olay_ani(o)) > 15.0 for o in self.olaylar)):
            # P kaçırıldı ama S güçlü: geç de olsa alarm ver (erken uyarıda alarm vermemekten iyidir)
            self.olaylar.append({"p": None, "s": s_an, "algilama": simdi, "p_olasilik": 0.0})
            mesaj = f"[{self.ad}] S dalgası algılandı (P kaçırıldı), olasılık {s.olasilik:.2f}, gecikme {simdi - s_an:.1f} s"
            if gercek is not None:
                mesaj += f", gerçek S'ye göre hata {s_an - gercek.s_an:+.2f} s"
            gunluk.append((simdi, mesaj))

    def durum(self, simdi: float) -> str:
        if not self.olaylar or simdi - self.olaylar[-1]["algilama"] > 20:
            return "SESSİZ"
        return "S DALGASI" if self.olaylar[-1]["s"] is not None else "P DALGASI ALGILANDI - UYARI"


# --------------------------------------------------------------------------- ekran
def kivilcim(degerler: np.ndarray, genislik: int, ust: float | None = None, log: bool = False) -> str:
    parcalar = np.array_split(np.asarray(degerler, dtype=float), genislik)
    v = np.array([p.max() if len(p) else 0.0 for p in parcalar])
    if log:
        v = np.log10(1 + v)
        ust = np.log10(1 + ust) if ust else None
    ust = ust or max(v.max(), 1e-9)
    idx = np.clip((v / ust * (len(BLOKLAR) - 1)).round().astype(int), 0, len(BLOKLAR) - 1)
    return "".join(BLOKLAR[i] for i in idx)


def ciz(seritler, gunluk, calistirici, model_ms, simdi, bas, enjeksiyonlar, pga_ust):
    genislik = max(40, min(90, shutil.get_terminal_size((100, 40)).columns - 22))
    saglayici = "C7x/MMA (TIDLExecutionProvider)" if calistirici.tidl_aktif else "CPU (hızlandırıcı yok)"
    satirlar = [
        "\033[H\033[J",
        f"\033[1mKUZGUN-SİSMO\033[0m  T3 Gemstone O1  |  model: {saglayici}  |  çıkarım {model_ms:.2f} ms  |  "
        f"{datetime.now():%H:%M:%S}  |  çalışma {simdi - bas:5.1f} s",
        "-" * (genislik + 20),
    ]
    for serit in seritler:
        durum = serit.durum(simdi)
        renk = "\033[41;97m" if "UYARI" in durum else ("\033[43;30m" if "S " in durum else "\033[42;30m")
        satirlar.append(f"\033[1m{serit.etiket}\033[0m   durum: {renk} {durum} \033[0m")
        if serit.son_ivme is not None:
            hp = np.abs(onislem.yuksek_geciren(serit.son_ivme)).max(axis=1)
            satirlar.append(f"  |ivme| son 30 s  {kivilcim(hp, genislik, pga_ust, log=True)}  tepe {hp.max():7.1f} mg")
        if serit.son_olasilik is not None:
            o = serit.son_olasilik
            satirlar.append(f"  P olasılığı      {kivilcim(o[1], genislik, 1.0)}  maks {o[1].max():.2f}")
            satirlar.append(f"  S olasılığı      {kivilcim(o[2], genislik, 1.0)}  maks {o[2].max():.2f}")
        satirlar.append("")
    planli = ", ".join(f"{e.baslangic - bas:.0f} s ({e.olay.ad}, {e.pga_mg:.0f} mg)" for e in enjeksiyonlar)
    satirlar.append(f"Kopyaya yapay deprem ekleme anları: {planli or 'yok'}")
    satirlar.append("Olay günlüğü:")
    for an, mesaj in gunluk[-8:]:
        satirlar.append(f"  {an - bas:6.1f} s  {mesaj}")
    sys.stdout.write("\n".join(satirlar) + "\n")
    sys.stdout.flush()


# --------------------------------------------------------------------------- ana döngü
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kaynak", default="imu", help="'imu' ya da imu_kaydet.py kaydı (.npz)")
    ap.add_argument("--aygit", default=ayarlar.IMU_SPI)
    ap.add_argument("--hiz", type=float, default=1.0, help="dosya oynatma hızı (yalnızca geliştirme)")
    ap.add_argument("--model", default=ayarlar.MODEL_YOLU)
    ap.add_argument("--artifacts", default=ayarlar.ARTIFACT_DIZINI)
    ap.add_argument("--saglayici", choices=("otomatik", "tidl", "cpu"), default="otomatik")
    ap.add_argument("--olaylar", default=str(Path(__file__).with_name("demo_olaylar.npz")))
    ap.add_argument("--enjeksiyon", default="40,75", help="kopyaya deprem eklenecek anlar (s, virgüllü)")
    ap.add_argument("--pga", default="60,150", help="eklenen depremlerin tepe ivmesi (mg, virgüllü)")
    ap.add_argument("--adim", type=float, default=0.5, help="çıkarım aralığı (s)")
    ap.add_argument("--sure", type=float, default=95.0, help="toplam süre (s); 0 = sınırsız")
    ap.add_argument("--kayit", default="canli_gunluk.csv")
    ap.add_argument("--ekransiz", action="store_true", help="ekran yerine yalnız günlük satırları yaz")
    args = ap.parse_args(argv)

    calistirici = Calistirici(args.model, args.artifacts, saglayici=args.saglayici)
    olaylar = olaylari_yukle(Path(args.olaylar))
    rng = np.random.default_rng(5)
    anlar = [float(v) for v in args.enjeksiyon.split(",") if v.strip()]
    pgalar = [float(v) for v in args.pga.split(",") if v.strip()]

    kaynak = imu_kaynagi(args.aygit) if args.kaynak == "imu" else dosya_kaynagi(args.kaynak, args.hiz)
    tampon_t: deque = deque()
    tampon_x: deque = deque()
    canli = Serit("1", "[1] CANLI IMU AKIŞI (değiştirilmemiş, gerçek ortam)")
    kopya = Serit("2", "[2] KOPYA + YAPAY DEPREM (kayıtlı STEAD olayı eklenmiş YAPAY VERİ)")
    gunluk: list = []
    enjeksiyonlar: list[Enjeksiyon] = []
    bas = None
    sonraki = None
    model_ms = 0.0
    pga_ust = max(pgalar) if pgalar else 100.0

    with open(args.kayit, "w", newline="", encoding="utf-8") as f:
        yaz = csv.writer(f)
        yaz.writerow(["akis_zamani_s", "serit", "p_maks", "s_maks", "model_ms", "olay"])
        try:
            for zaman, blok in kaynak:
                if bas is None:
                    bas = float(zaman[0])
                    sonraki = bas + ayarlar.PENCERE_SN
                    for k, an in enumerate(anlar):
                        enjeksiyonlar.append(Enjeksiyon(bas + an, olaylar[k % len(olaylar)],
                                                        pgalar[k % len(pgalar)] if pgalar else 80.0,
                                                        np.linalg.qr(rng.normal(size=(3, 3)))[0]))
                tampon_t.extend(zaman.tolist())
                tampon_x.extend(blok.tolist())
                simdi = float(zaman[-1])
                while tampon_t and tampon_t[0] < simdi - ayarlar.PENCERE_SN - 2:
                    tampon_t.popleft()
                    tampon_x.popleft()
                if simdi < sonraki:
                    continue
                sonraki = simdi + args.adim
                t = np.fromiter(tampon_t, dtype=np.float64)
                x = np.array(tampon_x, dtype=np.float64)
                pencere_bas = simdi - ayarlar.PENCERE_SN + 1 / ayarlar.ORNEKLEME_HZ
                canli_x = onislem.yeniden_ornekle(t, x, baslangic_sn=pencere_bas, ornek_sayisi=ayarlar.PENCERE_ORNEK)
                ek = sum(e.degeri(t) for e in enjeksiyonlar) if enjeksiyonlar else 0.0
                kopya_x = onislem.yeniden_ornekle(t, x + ek, baslangic_sn=pencere_bas, ornek_sayisi=ayarlar.PENCERE_ORNEK)
                etkin = next((e for e in reversed(enjeksiyonlar) if e.baslangic <= simdi), None)
                for serit, veri, gercek in ((canli, canli_x, None), (kopya, kopya_x, etkin)):
                    logit, model_ms = calistirici.zamanla(onislem.model_girdisi(veri))
                    o = onislem.softmax_siniflar(logit)
                    serit.son_ivme = veri
                    onceki = len(gunluk)
                    serit.guncelle(o, pencere_bas, simdi, ayarlar.P_ESIK, ayarlar.S_ESIK, gunluk, gercek)
                    yeni = " | ".join(m for _, m in gunluk[onceki:])
                    yaz.writerow([round(simdi - bas, 2), serit.ad, round(float(o[1].max()), 4),
                                  round(float(o[2].max()), 4), round(model_ms, 3), yeni])
                    if args.ekransiz and yeni:
                        print(f"{simdi - bas:6.1f} s  {yeni}", flush=True)
                if not args.ekransiz:
                    ciz((canli, kopya), gunluk, calistirici, model_ms, simdi, bas, enjeksiyonlar, pga_ust)
                if args.sure and simdi - bas >= args.sure:
                    break
        except KeyboardInterrupt:
            pass
    print(f"\nBitti. Adım kayıtları: {args.kayit}")
    for an, mesaj in gunluk:
        print(f"  {an - (bas or 0):6.1f} s  {mesaj}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
