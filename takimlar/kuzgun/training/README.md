# training/

Eğitim, ONNX'e aktarma ve TIDL derlemesi RunPod üzerinde yapılır. TI'ın TIDL araçları yalnızca
x86_64 Ubuntu 22.04 ve Python 3.10 ile çalışır; kartta ya da Apple Silicon'da derleme yapılamaz.
Eğitim verisi bu klasöre konmaz.

| Dosya | Ne yapar | Nerede çalışır |
|---|---|---|
| `model_tanimi.py` | SismoNet-Lite tanımı, BatchNorm katlama, MAC sayımı | RunPod / bilgisayar (PyTorch) |
| `onnx_aktar.py` | ONNX'e aktarma (opset 11), operatör ve çıktı denetimi | RunPod / bilgisayar |
| `sentez.py` | Sentetik deprem, gürültü ve darbe pencereleri; geçici test seti | her yerde (numpy) |
| `runpod_kurulum.sh` | edgeai-tidl-tools `11_00_06_00` kurulumu | RunPod |
| `tidl_derle.py` | TIDL derlemesi, x86 öykünmesiyle doğrulama | RunPod (`tidl_ortam.sh` sonrası) |
| `stead_indir.sh` | STEAD (SeisBench biçimi, ~92 GB) indirme | RunPod |
| `veri_hazirla.py` | STEAD -> birim tepeli 1-20 Hz ivme dalgaları, olay bazında ayrık train/dev/test | RunPod (h5py, pandas) |
| `karisim.py` | Kart gürültüsü + ölçeklenmiş deprem karışımı, yumuşak etiketler (eğitim ve test ortak) | RunPod |
| `egit.py` | Eğitim, geliştirme kümesinde F1 ile model seçimi, eşik taraması, TIDL kalibrasyon girdileri | RunPod (GPU) |
| `test_seti_olustur.py` | Teslimdeki `test-seti/` ve canlı demonun olay dosyası | RunPod |
| `tidl_dogruluk.py` | Aynı pencerelerde CPU (float) ve TIDL öykünmesi (8/16 bit) P/S F1 karşılaştırması | RunPod |
| `surekli_alarm.py` | Kesintisiz kart kaydında canlı demo mantığıyla saatlik yanlış alarm | her yerde (ONNX Runtime) |

## Veri ve etiketler

- **Deprem:** STEAD `earthquake_local` kayıtları kullanılır. Seçim ölçütleri:
  - P ve S etiketi var;
  - S-P farkı 0.3-25 s;
  - merkez üssü uzaklığı 150 km'nin altında;
  - ortalama SNR en az 10 dB.
- **Ön işleme:** Hız kaydı ivmeye türevlenir ve 1-20 Hz bandına süzülür.
- **Ölçek ve yön:** Her pencerede tepe ivme log-düzgün dağılımla 2-400 mg arasında rastgele seçilir. Kayıt rastgele bir 3B dönüşle kartın eksenlerine yansıtılır.
- **Olay bazında ayrım:** SeisBench test kümesindeki olayların (`source_id`) hiçbir kaydı eğitime girmez. Olay başına en fazla 3 istasyon kaydı alınır.
- **Gürültü:** kartın kendi ICM-20948 kaydı kullanılır. Üç ayrık parça vardır:
  - eğitim: oturum A'nın ilk %80'i (`--gurultu-bolum 0:0.8`);
  - geliştirme (model ve eşik seçimi): oturum A'nın son %20'si (`--dev-gurultu-bolum 0.8:1`), eğitimde hiç görülmez;
  - test: ayrı kaydedilen oturum B.
  - Eğitimde gürültünün %80'ine **faz karıştırma** uygulanır (`karisim.faz_karistir`): genlik spektrumu ve eksenler arası ilişki aynı kalır, dalga biçimi her seferinde yenidir.
  - Kazanç 0.7-2.5× arasında rastgele değiştirilir ve beyaz gürültü eklenir, böylece model daha gürültülü ortamlara da (ör. final günü) hazırlanır.
- **Ezber dersi:** ilk eğitimde gürültü olarak 20 dakikalık tek bir kayıt kullanıldı ve geliştirme kümesi de aynı kayıttan üretildi. Model bu kaydı ezberledi:
  - geliştirme kümesinde saatte 0 yanlış alarm gösterdi;
  - görmediği gürültüde pencerelerin %40'ında alarm verdi;
  - kesintisiz kayıtta (`surekli_alarm.py`) saatte ~56 yanlış alarm verdi.

  Faz karıştırma ve ayrık geliştirme gürültüsü bu yüzden eklendi.
- **Yanıltıcı örnekler:** pencerelerin %20'sine kısa, güçlü, 8-24 Hz'lik darbe eklenir (kapı çarpması benzeri).
- **P konumu:** pencerenin 0.5 s'sinden 29.7 s'sine kadar düzgün dağılır. Canlı akışta P önce pencerenin sağ ucunda görünür; model az bağlamla da P seçmeyi öğrenir.
- **Etiket:** P ve S anlarında σ = 0.2 s Gauss eğrisi, gürültü = 1 - P - S. Kayıp: sınıf ağırlıklı (1, 3, 3) yumuşak çapraz entropi.

## RunPod akışı

```bash
# 1. Pod: runpod/pytorch:2.1.0-py3.10-cuda11.8.0-devel-ubuntu22.04, /workspace kalıcı disk >= 150 GB
cd /workspace && git clone -b kuzgun-sismo https://github.com/0smanturgut/challenge-01.git
cd challenge-01/takimlar/kuzgun

# 2. STEAD indirmesini arka planda başlat
nohup bash training/stead_indir.sh > /workspace/stead_indir.log 2>&1 &

# 3. TIDL araçları (bir kez)
bash training/runpod_kurulum.sh

# 4. ONNX (eğitim ortamında, PyTorch ile)
pip install onnx==1.16.2 onnxruntime==1.19.2
python3 training/onnx_aktar.py --rastgele --cikti model/sismonet.onnx      # deneme; eğitimden sonra --agirlik

# 5. TIDL derlemesi (TIDL ortamında)
source /workspace/tidl_ortam.sh
python3 training/tidl_derle.py --model model/sismonet.onnx --artifacts model/artifacts --temizle
deactivate
```

## Eğitim akışı (STEAD indikten ve kart gürültüsü kaydedildikten sonra)

```bash
cd /workspace/challenge-01/takimlar/kuzgun
pip install h5py pandas onnx==1.16.2 onnxruntime==1.19.2
python3 training/veri_hazirla.py --stead /workspace/seisbench/datasets/stead --cikti /workspace/veri

# Oturum A kaydı Mac'ten poda: scp ~/Documents/t3/kayitlar/imu_A_*.npz root@<pod>:/workspace/kayitlar/
python3 training/egit.py --veri /workspace/veri --gurultu '/workspace/kayitlar/imu_A_*.npz' \
    --cikti /workspace/egitim/tam            # eğitim A'nın ilk %80'i, geliştirme son %20'si (varsayılan)

python3 training/onnx_aktar.py --agirlik /workspace/egitim/tam/en_iyi.pt --cikti model/sismonet.onnx
source /workspace/tidl_ortam.sh
python3 training/tidl_derle.py --model model/sismonet.onnx --artifacts model/artifacts \
    --kalibrasyon /workspace/egitim/tam/kalibrasyon.npy --bit 16 --temizle
deactivate

# Teslimdeki test seti ve demo olayları (oturum B; yoksa --gurultu-bolum 0.8:1 ile A'nın son %20'si)
python3 training/test_seti_olustur.py --stead-test /workspace/veri/stead_test.npz \
    --gurultu '/workspace/kayitlar/imu_B_*.npz' --cikti test-seti --demo-olaylar src/kuzgun_sismo/demo_olaylar.npz
```

`egit.py` en iyi eşiği yazdırır. Bu değer `src/kuzgun_sismo/ayarlar.py` içindeki `P_ESIK`'e yazılır.

Derleme sonunda `model/artifacts/derleme_raporu.json` şunları gösterir:

- alt graf sayısı: hedef 1, yani ağın tamamı C7x'te;
- `allowedNode.txt` içeriği;
- x86 öykünmesindeki TIDL ile CPU çıktıları arasındaki fark.

`model/artifacts/` kartta `src/araclar/tidl_dene.py` ile sınanır.

## Nicemleme (18.12.2026)

`tidl_dogruluk.py` aynı 600 geliştirme penceresini ONNX Runtime CPU'da ve TIDL x86 öykünmesinde çalıştırır. Kararlar kartta kullanılan kodla verilir (eşik 0.5).

| | P F1 | S F1 | olasılık farkı %99 / en büyük |
|---|---|---|---|
| CPU, float | 0.824 | 0.901 | — |
| TIDL 16 bit | 0.818 | 0.865 | 0.77 / 0.87 |
| TIDL 8 bit | 0.800 | 0.837 | 0.88 / 0.96 |
| TIDL 8 bit, 600 pencerelik havuzdan katmanlı kalibrasyon | 0.801 | 0.832 | 0.88 / 0.96 |
| TIDL 16 bit, aynı havuz | 0.819 | 0.862 | 0.77 / 0.87 |

- **Seçim:** repoya 16 bit derleme kondu. 8 bit P F1'den 2.4, S F1'den 6.4 puan kaybettiriyor. 16 bit kayıp 0.6 puan; 90 M MAC'lik ağ için C7x'te gerçek zaman bütçesi (0.5 s adım) çok rahat.
- **Fark kenarlarda değil:** pencere kenarındaki karelerde fark ~0; fark, büyük genlikli (PGA > 200 mg) birkaç pencerenin orta karelerinde yoğunlaşıyor.
- **İlk varsayım ve sınaması:** kalibrasyon kümesi neredeyse yalnız küçük genlikli pencerelerden oluşuyordu, bu yüzden aktivasyon aralığının kırpıldığı düşünüldü. Kalibrasyon pencereleri tepe genliğe göre katmanlı seçildi (`karisim.genlige_gore_sec`), ama sonuç değişmedi.
- **Bugünkü değerlendirme:** 16 bitte de fark kaldığı için aralık kırpmasından çok yapısal bir uyumsuzluk olabilir. Derleyici adım 2×2'li 1×7 ve 1×5 evrişimler için "sınırlı doğrulama" uyarısı veriyor. Karma hassasiyet ve adım-1 evrişim + ayrı alt örnekleme denenecek.

## Derleme sorunlarında yedek yollar

| Belirti | Yapılacak |
|---|---|
| Kartta "Network version ... Expected ..." | Derleme etiketi kart yazılımıyla uyuşmuyor; `11_00_06_00` dışında bir etiket kullanılmış olabilir |
| Alt graf sayısı > 1, bir düğüm CPU'da | `derleme_raporu.json` ve `tempDir/runtimes_visualization.svg`'de düğümü bul. Genişlemeli evrişimse `--varyant genislemesiz` |
| Adım (2,2) evrişim desteklenmiyor | Adım 1 evrişim + ayrı alt örnekleme ya da girişi 2B'ye katlama (8×375) |
| 8 bit doğruluk düşük (olasılık farkı > 0.1) | `--olcek-turu 4`, sonra ilk katman 16 bit, sonra `--bit 16` |
