#!/usr/bin/env python3
"""Kesintisiz kart kaydında canlı demonun karar mantığıyla saatlik yanlış alarm ölçümü.

Canlı demo (src/kuzgun_sismo/canli.py) her 0.5 s'de son 30 s'yi modelden geçirir ve canli.Serit ile olay açar.
Bu araç aynı şeyi kaydedilmiş bir akış üzerinde, beklemeden yapar. Kayıtta deprem olmadığı için açılan her olay
yanlış alarmdır. Test setindeki pencere bazlı ölçümü (yanlis_alarm_saat) tamamlar: kayan pencerede aynı gürültü
pek çok kez modelden geçer.

    PYTHONPATH=src python3 training/surekli_alarm.py --kayit kayit/imu_B_*.npz --model model/sismonet.onnx \
        --saglayici cpu --cikti sonuc/surekli_alarm.json
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
import time
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))
from kuzgun_sismo import ayarlar, onislem  # noqa: E402
from kuzgun_sismo.calistirici import Calistirici  # noqa: E402
from kuzgun_sismo.canli import Serit  # noqa: E402


def kayit_tara(yol: str, calistirici: Calistirici, adim: float, p_esik: float, s_esik: float) -> dict:
    v = np.load(yol, allow_pickle=False)
    t, x = v["zaman_sn"].astype(np.float64), v["ivme_mg"].astype(np.float64)
    serit = Serit("1", "kayıt")
    gunluk: list = []
    p_maks = []
    simdi = t[0] + ayarlar.PENCERE_SN
    bas_i = 0
    bas = time.perf_counter()
    while simdi <= t[-1]:
        pencere_bas = simdi - ayarlar.PENCERE_SN + 1 / ayarlar.ORNEKLEME_HZ
        while t[bas_i] < pencere_bas - 2:
            bas_i += 1
        son_i = int(np.searchsorted(t, simdi, side="right"))
        veri = onislem.yeniden_ornekle(t[bas_i:son_i], x[bas_i:son_i], baslangic_sn=pencere_bas,
                                       ornek_sayisi=ayarlar.PENCERE_ORNEK)
        logit, _ = calistirici.zamanla(onislem.model_girdisi(veri))
        o = onislem.softmax_siniflar(logit)
        p_maks.append(float(o[ayarlar.P_DALGASI].max()))
        serit.guncelle(o, pencere_bas, simdi, p_esik, s_esik, gunluk, None)
        simdi += adim
    sure_sa = (t[-1] - t[0] - ayarlar.PENCERE_SN) / 3600
    p_maks = np.asarray(p_maks)
    return {
        "kayit": Path(yol).name,
        "taranan_dk": round(sure_sa * 60, 1),
        "pencere": int(len(p_maks)),
        "olay": len(serit.olaylar),
        "p_olay": sum(o["p"] is not None for o in serit.olaylar),
        "yalniz_s_olay": sum(o["p"] is None for o in serit.olaylar),
        "yanlis_alarm_saat": round(len(serit.olaylar) / sure_sa, 2) if sure_sa > 0 else 0.0,
        "p_olasilik_maks_p50": round(float(np.median(p_maks)), 4),
        "p_olasilik_maks_p99": round(float(np.percentile(p_maks, 99)), 4),
        "olay_anlari_dk": [round(((o["p"] if o["p"] is not None else o["s"]) - t[0]) / 60, 2) for o in serit.olaylar],
        "sure_s": round(time.perf_counter() - bas, 1),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kayit", nargs="+", required=True, help="imu_kaydet.py .npz; glob olabilir")
    ap.add_argument("--model", default=ayarlar.MODEL_YOLU)
    ap.add_argument("--artifacts", default=ayarlar.ARTIFACT_DIZINI)
    ap.add_argument("--saglayici", choices=("otomatik", "tidl", "cpu"), default="otomatik")
    ap.add_argument("--adim", type=float, default=0.5, help="canlı demodaki çıkarım aralığı (s)")
    ap.add_argument("--p-esik", type=float, default=ayarlar.P_ESIK)
    ap.add_argument("--s-esik", type=float, default=ayarlar.S_ESIK)
    ap.add_argument("--cikti", help="sonuç JSON")
    args = ap.parse_args()

    dosyalar = sorted({f for desen in args.kayit for f in glob.glob(desen)})
    if not dosyalar:
        raise SystemExit("kayıt bulunamadı")
    calistirici = Calistirici(args.model, args.artifacts, saglayici=args.saglayici)
    sonuclar = []
    for yol in dosyalar:
        r = kayit_tara(yol, calistirici, args.adim, args.p_esik, args.s_esik)
        print(f"{r['kayit']}: {r['taranan_dk']} dk, {r['olay']} olay -> saatte {r['yanlis_alarm_saat']} yanlış alarm "
              f"(P maks olasılık medyan {r['p_olasilik_maks_p50']}, %99 {r['p_olasilik_maks_p99']}; {r['sure_s']} s)")
        sonuclar.append(r)
    toplam_dk = sum(r["taranan_dk"] for r in sonuclar)
    toplam_olay = sum(r["olay"] for r in sonuclar)
    ozet = {"saglayici": calistirici.saglayici, "p_esik": args.p_esik, "s_esik": args.s_esik, "adim_s": args.adim,
            "toplam_dk": round(toplam_dk, 1), "toplam_olay": toplam_olay,
            "yanlis_alarm_saat": round(toplam_olay / (toplam_dk / 60), 2) if toplam_dk else 0.0, "kayitlar": sonuclar}
    print(f"TOPLAM: {ozet['toplam_dk']} dk, {toplam_olay} olay, saatte {ozet['yanlis_alarm_saat']} yanlış alarm")
    if args.cikti:
        Path(args.cikti).parent.mkdir(parents=True, exist_ok=True)
        Path(args.cikti).write_text(json.dumps(ozet, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
