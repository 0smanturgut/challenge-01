# test-seti/

> **Geçici sürüm:** bu klasördeki 40 pencere `training/sentez.py` ile üretilmiş **sentetik** veridir
> (`kaynak` sütunu `sentetik_*`). Yalnızca değerlendirme hattını kartta sınamak içindir. Asıl test seti
> eğitim tamamlanınca bunun yerine konacak.

Görev türü "Diğer"dir: zaman serisinde faz seçimi. Biçim, [Test Seti Biçimleri](https://docs.t3gemstone.org/tr/competitions/t3-gemstone-challenge/edge-ai/test-set-formats)
sayfasındaki regresyon biçimine benzer.

```text
test-seti/
├── siniflar.txt      gurultu, p_dalgasi, s_dalgasi (modelin çıkış sırası, 0'dan başlar)
├── etiketler.csv
└── ornekler/
    ├── ornek_0001.csv
    └── ...
```

- **`ornekler/*.csv`:** her dosya 30 saniyelik bir penceredir. 100 Hz'de 3000 satır içerir.
  - Başlık: `t,ax,ay,az`.
  - `t` saniye, `ax`, `ay` ve `az` mg cinsinden ivmedir; yerçekimi dahildir, ham sensör ekseninde.
- **`etiketler.csv` sütunları:**
  - `dosya_adi`
  - `sinif_no`: 0 = yalnız gürültü, 1 = deprem içeren pencere.
  - `p_varis_sn`, `s_varis_sn`: pencere başından saniye; yoksa -1.
  - `pga_mg`: depremin tepe ivmesi; darbe penceresinde darbenin tepe ivmesi; saf gürültüde 0.
  - `kaynak`
  - `ornekleme_hz`

Planlanan asıl set (400 pencere):

| Bölüm | Adet | İçerik |
|---|---|---|
| Deprem | 240 | Eğitimde kullanılmayan STEAD test olayları (`source_id` ayrık), ivmeye çevrilip kartın oturum B gürültüsüne eklenmiş; PGA ≥ 5 mg |
| Gerçek gürültü | 120 | Kartın oturum B kaydı (eğitimde kullanılan oturum A'dan farklı gün) |
| Yanıltıcı darbe | 40 | Gürültüye eklenmiş kısa, güçlü titreşimler (kapı çarpması benzeri) |

Test verisi kişisel veri ya da kişiyi tanımlayabilecek bilgi içermez: yalnızca masadaki kartın titreşimi ve
açık lisanslı sismik kayıtlar.
