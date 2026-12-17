"""Kesintisiz kart kaydında canlı demonun karar mantığıyla yanlış alarm sayımı.

Canlı demo (canli.py) her 0.5 s'de son 30 s'yi modelden geçirir ve canli.Serit ile olay açar. Burada aynı şey
kaydedilmiş bir akış üzerinde beklemeden yapılır. Kayıtta deprem olmadığı için açılan her olay yanlış alarmdır.
Test setindeki pencere bazlı ölçümü tamamlar: kayan pencerede aynı gürültü pek çok kez modelden geçer.
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from . import ayarlar, onislem
from .calistirici import Calistirici
from .canli import Serit

BOSLUK_SN = 0.1


def kayit_tara(yol: str, calistirici: Calistirici, adim: float, p_esik: float, s_esik: float) -> dict:
    v = np.load(yol, allow_pickle=False)
    t, x = v["zaman_sn"].astype(np.float64), v["ivme_mg"].astype(np.float64)
    # Kayıt boşlukları (FIFO taşması): boşluğu içeren pencereler atlanır
    bosluklar = t[1:][np.diff(t) > BOSLUK_SN]
    serit = Serit("1", "kayıt")
    gunluk: list = []
    p_maks = []
    simdi = t[0] + ayarlar.PENCERE_SN
    bas_i = 0
    bas = time.perf_counter()
    while simdi <= t[-1]:
        pencere_bas = simdi - ayarlar.PENCERE_SN + 1 / ayarlar.ORNEKLEME_HZ
        if np.any((bosluklar > pencere_bas - 2) & (bosluklar <= simdi)):
            simdi += adim
            continue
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
    sure_sa = len(p_maks) * adim / 3600      # yalnız taranan (boşluksuz) süre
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
