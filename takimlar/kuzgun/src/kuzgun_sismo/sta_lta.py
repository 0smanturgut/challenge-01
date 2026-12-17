"""Klasik STA/LTA tetikleyici: modelin karşılaştırıldığı sismoloji temel yöntemi.

Karakteristik fonksiyon: yüksek geçiren süzgeçten geçmiş üç eksenin karelerinin toplamı.
STA/LTA oranı eşiği ilk aştığı an P varışı kabul edilir. S fazı için bu yöntem seçim yapmaz.
"""

from __future__ import annotations

import numpy as np

from . import ayarlar, onislem

STA_SN = 0.5
LTA_SN = 10.0
ESIK = 4.0


def _kayan_ortalama_geri(x: np.ndarray, n: int) -> np.ndarray:
    """Her örnek için önceki n örneğin ortalaması (nedensel)."""
    toplam = np.concatenate([[0.0], np.cumsum(x, dtype=np.float64)])
    sonuc = np.full(len(x), np.nan)
    sonuc[n - 1:] = (toplam[n:] - toplam[:-n]) / n
    return sonuc


def oran(ivme_mg: np.ndarray, hz: float = ayarlar.ORNEKLEME_HZ) -> np.ndarray:
    x = onislem.yuksek_geciren(ivme_mg, hz=hz)
    kf = np.sum(x * x, axis=1)
    sta = _kayan_ortalama_geri(kf, int(STA_SN * hz))
    lta = _kayan_ortalama_geri(kf, int(LTA_SN * hz))
    # LTA, STA'yı içermesin diye STA penceresi kadar geriden alınır
    kaydir = int(STA_SN * hz)
    lta_onceki = np.full_like(lta, np.nan)
    lta_onceki[kaydir:] = lta[:-kaydir]
    with np.errstate(divide="ignore", invalid="ignore"):
        r = sta / np.maximum(lta_onceki, 1e-12)
    return np.nan_to_num(r, nan=0.0)


def p_secimi(ivme_mg: np.ndarray, esik: float = ESIK, hz: float = ayarlar.ORNEKLEME_HZ) -> float | None:
    r = oran(ivme_mg, hz)
    asan = np.flatnonzero(r >= esik)
    if len(asan) == 0:
        return None
    # STA penceresi geriye baktığı için tetik anı varıştan biraz sonradır; yarım STA kadar düzeltilir
    return max(0.0, asan[0] / hz - STA_SN / 2)
