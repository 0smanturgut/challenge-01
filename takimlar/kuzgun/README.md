# KUZGUN-SİSMO: Kart üstü ivmeölçerle uçta deprem P/S dalgası yakalama

T3 Gemstone O1'in kart üstü ICM-20948 ivmeölçerinden gelen titreşimde depremin P ve S dalgalarının varış
anını, C7x/MMA hızlandırıcısında çalışan ve sıfırdan eğittiğimiz SismoNet-Lite modeliyle gerçek zamanlı bulur.

> **Durum (17.12.2026):** iskelet, ölçüm boru hattı ve TIDL derleme betikleri hazır. `model/sismonet.onnx`
> şu an **eğitilmemiş** deneme ağırlıkları içerir ve `test-seti/` geçici, sentetik bir settir. İkisi de
> eğitim tamamlanınca değiştirilecek; bu README o zaman sonuçlarla güncellenecek.

## Problem ve kullanım senaryosu

Deprem erken uyarısı, yıkıcı S dalgası gelmeden önce daha hızlı ama zayıf olan P dalgasını yakalamaya
dayanır. P ile S arasındaki fark yakın depremlerde birkaç saniyedir; bu saniyeler asansörü durdurmak,
gaz vanasını kapatmak ya da insanları uyarmak için kullanılır.

Bu iş için çıkarımın uçta yapılması gerekir:

- **Gecikme:** buluta gidip gelme süresi uyarı süresinden yenir. Kartta karar milisaniyeler içinde verilir.
- **Dayanıklılık:** büyük bir depremde ilk çöken şeylerden biri internettir. Kart bağlantısız çalışır.
- **Ölçek:** her binaya konacak ucuz bir sensör düğümü, sürekli ham veri göndermeden yalnızca olay bildirir.

Zorluk, binadaki gündelik titreşimleri (yürüme, kapı çarpması, klima) depremden ayırmaktır. Klasik
STA/LTA tetikleyicisi bunları sık sık deprem sanır. Model, kartın kendi gürültü kayıtlarıyla eğitilerek
bu yanlış alarmları azaltır. Sonuçlar STA/LTA ile aynı test setinde karşılaştırılır.

## Donanım düzeneği

- **Kart:** T3 Gemstone O1 (TI AM67A: 4× Cortex-A53, 2× C7x DSP + MMA, 4 TOPS).
- **Sensör:** kart üstü TDK InvenSense ICM-20948 ivmeölçer.
  - Bağlantı: SPI, `/dev/spidev0.3`, mode 3.
  - Ayarlar: ±2 g, 23.9 Hz alçak geçiren süzgeç, 102.27 Hz örnekleme.
  - Örnekler sensörün FIFO'sundan okunur. Ek sensör ya da kablo yoktur.
- **Erişim:** geliştirme ve demo T3 Vakfı'nın uzaktan erişim kartlarında yapıldı. Kartın imajı, overlay'i ve
  sistem paketleri değiştirilmedi.
- **IMU sürücüsü:** saf Python'dur ve ek paket gerektirmez: `src/kuzgun_sismo/imu/`. Linux spidev'e
  doğrudan ioctl ile erişir.

Uzaktan erişim kartında düzenek fotoğrafı çekilemediği için `docs/` klasörüne kartın terminal çıktıları ve
TIDL alt graf şeması konacaktır.

## Kurulum ve çalıştırma

Referans ortam: T3 Gemstone OS Minimal v2026.1 (Ubuntu 22.04) + t3-gem-o1-edgeai 11.0.

Kurulum tamamlandıktan sonra uygulama internet bağlantısı olmadan çalışmalıdır.

```bash
# Kurulum: ek Python ya da sistem paketi gerekmez (requirements.txt ve apt.txt boş; numpy ve onnxruntime
# referans ortamda hazır). Derlenmiş TIDL dosyaları repoda: model/artifacts/
git clone https://github.com/0smanturgut/challenge-01.git && cd challenge-01
pip install -r takimlar/kuzgun/requirements.txt

# Hızlandırıcı için root ve Edge AI ortamı
sudo su
source /opt/t3-edgeai-env
cd takimlar/kuzgun

# IMU ve hızlandırıcı denemesi
python3 src/araclar/imu_dene.py
python3 src/araclar/tidl_dene.py

# Uygulamayı çalıştırma (canlı demo: canlı IMU şeridi + yapay deprem eklenmiş kopya şeridi, 95 s)
PYTHONPATH=src python3 -m kuzgun_sismo.canli --enjeksiyon 40,75 --pga 60,150

# test-seti/ ile değerlendirme (repo kök dizininden; degerlendir.sh'ı çalıştırır)
cd ../.. && sudo python3 olcum/calistir.py --takim kuzgun
```

## Model

- **Mimari:** SismoNet-Lite. Tam evrişimli, 1B evrişimleri 1×K 2B evrişim olarak yazılmış bir ağ.
  - Giriş [1, 3, 1, 3000]: 30 saniyelik 3 eksenli ivme, 100 Hz.
  - Çıkış [1, 3, 1, 375]: her 80 ms'lik kare için gürültü, P ve S logit değerleri.
  - Yapı: 3 kez 2× alt örnekleme ve 8 artık blok. Son 2 blokta genişleme 2 kullanılır.
  - Boyut: yaklaşık 199 bin parametre, 89.6 M MAC.
  - Tanım: `training/model_tanimi.py`.
- **Model biçimi:** ONNX (opset 11) ve TIDL 11.00 derlenmiş dosyaları (`model/artifacts/`).
- **Model dosyaları:** `model/sismonet.onnx` ve `model/artifacts/`, ikisi de repoda (1 MB altında).
- **Görev türü:** zaman serisinde faz seçimi (dizi etiketleme): her pencerede P ve S varış zamanı.
- **Başarım metriği ve gerekçesi:** P dalgası F1 (±0.5 s).
  - Erken uyarının değeri P dalgasının hem kaçırılmamasına (duyarlılık) hem de gündelik titreşimde alarm
    verilmemesine (kesinlik) bağlıdır; F1 ikisini birlikte ölçer.
  - ±0.5 s toleransı, faz seçimi literatüründeki yaygın değerle uyumludur ve uyarı süresinin küçük bir kesridir.
  - Ek metrikler:
    - S dalgası F1 ve ortalama varış zamanı hatası,
    - saatlik yanlış alarm sayısı,
    - PGA aralığına göre duyarlılık,
    - aynı veride STA/LTA F1'i,
    - hızlandırıcı ve CPU gecikmesi.
- **Eğitim verisi:**
  - Deprem dalgaları: STEAD (Mousavi vd. 2019, CC BY 4.0), SeisBench biçimi.
    - Yerel deprem kayıtlarının hız verisi türevle ivmeye çevrilir.
    - Kayıtlar 1-20 Hz bandına süzülür, log-düzgün dağılımla 2-400 mg tepe ivmeye ölçeklenir ve rastgele 3B dönüşle kartın eksenlerine yansıtılır.
  - Gürültü: kartın kendi ICM-20948 kaydı (oturum A), yerine kişisel veri içermez.
  - Etiket: P ve S varışlarında σ = 0.2 s Gauss eğrileri.
  - Ayrım: olaylar `source_id`'ye göre ayrılır; aynı deprem eğitim ve testte bulunmaz.
- **Test verisi:**
  - Geçici sürüm: 40 sentetik pencere.
  - Hedef sürüm: 400 pencere, `ornekler/` ve `etiketler.csv` biçiminde (`test-seti/README.md`). İçeriği:
    - 240 deprem penceresi: eğitimde kullanılmayan STEAD test olayları + kartın ayrı gün kaydedilen gürültüsü (oturum B),
    - 120 yalnız gerçek gürültü penceresi,
    - 40 yanıltıcı darbe penceresi.
- **Eğitim süreci:** RunPod (x86_64, NVIDIA GPU), PyTorch. Ayrıntılar ve betikler `training/README.md`'de.
- **Hızlandırıcıya derleme:**
  - Araç: TI edgeai-tidl-tools `11_00_06_00` (kartın C7x yazılımıyla uyumlu etiket), ONNX Runtime
    TIDLCompilationProvider, 8 bit nicemleme ve kalibrasyon.
  - Betik: `training/tidl_derle.py`.
- **Hızlandırıcıda / CPU'da çalışan kısım:**
  - C7x/MMA: ağın tamamı (Conv, Relu, Add).
  - CPU: ön işleme (yeniden örnekleme, yüksek geçiren süzgeç, asinh ölçekleme), softmax ve varış zamanı seçimi.
- **Hazır model kullanıldıysa:** kullanılmadı; model sıfırdan eğitildi.

## Sonuçlar

Sonuçlar eğitilmiş model ve asıl test setiyle `olcum/calistir.py` çalıştırıldıktan sonra yazılacak.
Ölçüm çıktısı `sonuc.json`; örnek başına seçimler `tahminler.csv`.

| | Değer |
|---|---|
| P dalgası F1 (±0.5 s) | ölçülecek |
| STA/LTA P F1 (aynı test seti) | ölçülecek |
| Saatlik yanlış alarm | ölçülecek |
| FPS (uçtan uca pencere/s) | ölçülecek |
| Gecikme ortalama / p95 (ms), C7x | ölçülecek |
| Gecikme ortalama (ms), yalnız CPU | ölçülecek |

`degerlendir.sh` aynı test setini hızlandırıcıda ve yalnız CPU'da çalıştırır. Sonuçta hız kazancı
(`hizlanma_kat`), iki çıktı arasındaki en büyük olasılık farkı ve CPU ile elde edilen F1 raporlanır.

## Demo videosu

Bağlantı çekimden sonra eklenecek. Plan: 60-90 saniyelik kesintisiz uzaktan erişim ekran kaydı. Ekranda:

- kartın canlı, değiştirilmemiş IMU akışı ve modelin gürültü kararları;
- aynı canlı akışın, üzerine kayıtlı bir STEAD depreminin eklendiği, açıkça "yapay veri" olarak
  etiketlenmiş kopyası ve modelin bu kopyada P/S'yi yakalaması;
- C7x gecikmesi.

Yöntem, forumda sorulan soruya verilen yanıtla uyumludur (community.t3gemstone.org, konu 1090).

## Bu yarışmadaki katkı

Proje bu yarışma için geliştirilmiştir.

## Kullanılan yapay zekâ araçları

Claude (Anthropic) şu işlerde kullanıldı:

- araştırma ve planlama,
- kod taslakları: IMU sürücüsü, değerlendirme hattı, TIDL derleme betikleri,
- doküman taslakları.

Takım kodu kartta ve RunPod'da çalıştırıp doğruladı.

## Takım ve lisans

- **Takım:** Kuzgun
- **Takım Kaptanı:** 0smanturgut
- **Üyeler:** 0smanturgut ve ikinci üye (GitHub kullanıcı adı eklenecek)
- **Danışman:** yok
- **Lisans:** Bu repodaki çalışmalar referans repodaki lisans koşullarına tabidir; [LICENSE](LICENSE) dosyasına bakın.
- **Üçüncü taraf model, veri seti ve kütüphaneler:**
  - STEAD veri seti: Mousavi vd. 2019, CC BY 4.0, https://github.com/smousavi05/STEAD.
  - SeisBench: GPL-3.0, yalnızca eğitimde veri okumak için; kartta kullanılmaz.
  - TI edgeai-tidl-tools: Texas Instruments Text File License, derleme aracı; repoda kopyası yok.
  - ONNX Runtime: MIT. numpy: BSD-3-Clause. PyTorch: BSD-3-Clause, yalnız eğitimde.
  - ICM-20948 yapılandırma sırası T3'ün resmî örneğinden uyarlandı: t3gemstone/examples, Apache-2.0.
