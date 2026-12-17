"""Eğitim, değerlendirme ve canlı çalışmanın paylaştığı sabitler.

Bu değerler model ağırlıklarıyla birlikte geçerlidir: biri değişirse model yeniden eğitilmeli ve
yeniden derlenmelidir. training/ altındaki betikler de bu modülü kullanır.
"""

ORNEKLEME_HZ = 100.0          # modelin beklediği örnekleme hızı
PENCERE_SN = 30.0             # model penceresi
PENCERE_ORNEK = int(ORNEKLEME_HZ * PENCERE_SN)   # 3000
KANAL = 3                     # ax, ay, az
ALT_ORNEKLEME = 8             # ağın toplam adımı (3 kez 2'ye bölünür)
CIKTI_KARE = PENCERE_ORNEK // ALT_ORNEKLEME      # 375
KARE_SN = ALT_ORNEKLEME / ORNEKLEME_HZ           # 0.08 s

SINIFLAR = ("gurultu", "p_dalgasi", "s_dalgasi")
GURULTU, P_DALGASI, S_DALGASI = 0, 1, 2

# Ön işleme (onislem.py)
YUKSEK_GECIREN_SN = 1.0       # hareketli ortalama çıkarma penceresi (~0.44 Hz kesim)
OLCEK_MG = 1.0                # asinh(x / OLCEK_MG): ~1 mg gürültü tabanı doğrusal, büyük genlik sıkıştırılır

# Karar (karar.py)
P_ESIK = 0.5
S_ESIK = 0.5

# Değerlendirme (metrik.py)
TOLERANS_SN = 0.5             # P/S varış zamanı eşleşme toleransı
PGA_ARALIKLARI_MG = ((5.0, 20.0), (20.0, 100.0), (100.0, float("inf")))

# Model dosyaları (takım klasörüne göre)
MODEL_YOLU = "model/sismonet.onnx"
ARTIFACT_DIZINI = "model/artifacts"

# Kart: ICM-20948 ivmeölçer
IMU_SPI = "/dev/spidev0.3"
IMU_SMPLRT_DIV = 10           # ODR = 1125 / (1 + 10) = 102.27 Hz
IMU_ODR_HZ = 1125.0 / (1 + IMU_SMPLRT_DIV)
