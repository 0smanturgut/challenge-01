# KUZGUN-SİSMO: Kart üstü ivmeölçerle uçta deprem P/S dalgası yakalama

T3 Gemstone O1'in kart üstü ICM-20948 ivmeölçerinden gelen titreşimde depremin P ve S dalgalarının varış
anını, C7x/MMA hızlandırıcısında çalışan ve sıfırdan eğittiğimiz SismoNet-Lite modeliyle gerçek zamanlı bulur.

> **Durum (18.12.2026):** model eğitildi ve asıl test setiyle CPU'da değerlendirildi (P F1 0.838, kesintisiz
> 63.5 dakikalık gerçek kart gürültüsünde 0 yanlış alarm). TIDL derlemesinde ağın tamamı tek alt grafta, yani C7x'te.
> Uzaktan erişim kartında Edge AI paketi kurulu olmadığı için C7x üzerinde çalıştırma henüz doğrulanamadı
> (ayrıntı: [Sonuçlar](#sonuçlar)).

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

Uzaktan erişim kartında düzenek fotoğrafı çekilemedi. TIDL alt graf şeması `docs/tidl_runtimes.svg` dosyasında.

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
  - Gürültü: kartın kendi ICM-20948 kaydı (oturum A, 45 dk), kişisel veri içermez.
    - Eğitim A'nın ilk %80'ini, geliştirme (model ve eşik seçimi) eğitimde hiç görülmeyen son %20'sini kullanır.
    - Gürültünün %80'ine faz karıştırma uygulanır: spektrum aynı kalır, dalga biçimi her seferinde yenidir.
      İlk eğitimde bu yoktu ve model 20 dakikalık kaydı ezberledi (ayrıntı: `training/README.md`).
  - Etiket: P ve S varışlarında σ = 0.2 s Gauss eğrileri.
  - Ayrım: olaylar `source_id`'ye göre ayrılır; aynı deprem eğitim ve testte bulunmaz.
- **Test verisi:** 368 pencere + 66.7 dakikalık kesintisiz kayıt, hepsi kartın oturum B kaydından (`test-seti/README.md`):
  - 240 deprem penceresi: eğitimde kullanılmayan STEAD test olayları, 5-400 mg, oturum B gürültüsüne eklenmiş;
  - 96 yalnız gerçek gürültü penceresi;
  - 32 yanıltıcı darbe penceresi (kapı çarpması benzeri);
  - `surekli/`: B'nin ham kaydı. Canlı demonun karar mantığıyla saatlik yanlış alarm ölçülür.
- **Eğitim süreci:** RunPod (x86_64, NVIDIA GPU), PyTorch. Ayrıntılar ve betikler `training/README.md`'de.
- **Hızlandırıcıya derleme:**
  - Araç: TI edgeai-tidl-tools `11_00_06_00` (kartın C7x yazılımıyla uyumlu etiket), ONNX Runtime
    TIDLCompilationProvider, **16 bit** nicemleme. Kalibrasyonda tepe genliğe göre katmanlı seçilmiş 50 geliştirme penceresi kullanılır. 8 bit, x86 öykünmesinde P F1'den 2.4 puan kaybettirdiği için 16 bit seçildi (aşağıda).
  - Betik: `training/tidl_derle.py`.
- **Hızlandırıcıda / CPU'da çalışan kısım:**
  - C7x/MMA: ağın tamamı (Conv, Relu, Add).
  - CPU: ön işleme (yeniden örnekleme, yüksek geçiren süzgeç, asinh ölçekleme), softmax ve varış zamanı seçimi.
- **Hazır model kullanıldıysa:** kullanılmadı; model sıfırdan eğitildi.

## Sonuçlar

Asıl test seti, eğitilmiş model (`model/sismonet.onnx`), eşik 0.5 (geliştirme kümesinde seçildi).
Ölçüm `degerlendir.sh` ile yapıldı; çıktılar `sonuc.json` ve `tahminler.csv`.

| | KUZGUN-SİSMO | STA/LTA (aynı test seti) |
|---|---|---|
| **P dalgası F1 (±0.5 s)** | **0.838** | 0.561 |
| P kesinlik / duyarlılık | 0.912 / 0.775 | 0.552 / 0.571 |
| P varış zamanı ortalama hatası | 0.070 s | — |
| S dalgası F1 / ortalama hata | 0.915 / 0.090 s | yöntem S seçmez |
| P duyarlılığı: 5-20 / 20-100 / 100+ mg | 0.57 / 0.88 / 0.91 | — |
| Yanlış alarm, 128 gürültü ve darbe penceresi | 1 pencere (saatte 0.94) | — |
| **Yanlış alarm, 63.5 dk kesintisiz kayıt** | **0** | — |

- **STA/LTA:** temel yöntemdir. Parametreleri (STA, LTA, eşik) **test setinin kendisinde** en iyi F1'e göre tarandı; yani ona iyimser davranıldı.
- **Kesintisiz kayıt:** canlı demoyla aynı karar mantığı 0.5 s adımla çalıştırıldı. Bu ölçümde 0 yanlış alarm, yalnız-S alarm kuralı (`S_YALNIZ_ESIK`) eklendikten sonra elde edildi. Bu kural, oturum B'nin demo oynatmasında fark edilen bir sorun üzerine eklendi; kuraldan önce aynı kayıtta 1 yanlış alarm vardı.
- **İlk model:** ezberleyen ilk model aynı test setinde P F1 0.708 ve saatte 73 yanlış alarm verdi.

**Hızlandırıcı:**

- **Derleme:** TIDL derlemesinde ağın 39 düğümünün tamamı tek alt grafa, yani C7x/MMA'ya düştü (`model/artifacts/derleme_raporu.json`).
- **Nicemleme etkisi:** TIDL x86 öykünmesinde, aynı 600 geliştirme penceresinde ölçüldü (`training/tidl_dogruluk.py`). Kartın C7x'i ile birebir aynı sonucu vermesi beklenir:

  | | P F1 | S F1 | Gürültü penceresinde alarm |
  |---|---|---|---|
  | CPU, float | 0.824 | 0.901 | 0 / 230 |
  | **TIDL 16 bit (repoda)** | **0.818** | **0.865** | 0 / 230 |
  | TIDL 8 bit | 0.800 | 0.837 | 0 / 230 |

  Bazı büyük genlikli pencerelerde 16 bitte de belirgin bir olasılık farkı kalıyor; inceleme `training/README.md`'de.
- **C7x'te çalıştırma henüz doğrulanamadı:** kullandığımız uzaktan erişim kartında (o1-01) `t3-gem-o1-edgeai` ve bağımlılıkları kurulu değil, `/opt/t3-edgeai-env` dosyası yok. Paket kurmak yasak olduğu için durum T3'e bildirildi.
  - Bu ortamda `degerlendir.sh` TIDL oturumunu önce ayrı bir süreçte dener. O süreç çökerse (bu kartta çıkış kodu -11) model CPU'da çalışır ve sonuçta `tidl_aktif: 0` yazar.

| Ölçüm | Değer |
|---|---|
| Gecikme ortalama / p95, A53 CPU (uzaktan erişim kartı)¹ | 19.7 / 20.4 ms |
| Uçtan uca pencere hızı, A53 CPU¹ | 40.8 pencere/s |
| Gecikme, C7x | referans ortamlı kartta ölçülecek |

¹ 17.12.2026'da aynı mimarideki eğitilmemiş modelle ölçüldü. Çizge ve işlem sayısı aynı olduğu için gecikme ağırlıklardan bağımsızdır; eğitilmiş modelle yeniden ölçülecek.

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
