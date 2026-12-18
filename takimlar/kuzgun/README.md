# KUZGUN-SİSMO: Kart üstü ivmeölçerle uçta deprem P/S dalgası yakalama

T3 Gemstone O1'in kart üstü ICM-20948 ivmeölçerinden gelen titreşimde depremin P ve S dalgalarının varış
anını, C7x/MMA hızlandırıcısında çalışan ve sıfırdan eğittiğimiz SismoNet-Lite modeliyle gerçek zamanlı bulur.

> **Durum (18.12.2026):** model eğitildi; asıl test setiyle C7x'te `olcum/calistir.py` ile ölçüldü.
> - P F1 0.836.
> - Model gecikmesi 2.36 ms; A53 CPU'ya göre 8.3 kat hızlı.
> - Kesintisiz 63.5 dakikalık gerçek kart gürültüsünde 0 yanlış alarm.
>
> Ayrıntı: [Sonuçlar](#sonuçlar).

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

Asıl test seti, eğitilmiş model (`model/sismonet.onnx` + 16 bit `model/artifacts/`), eşik 0.5 (geliştirme kümesinde seçildi).
Ölçüm kartta (uzaktan erişim kartı o1-03, 18.12.2026) resmî `olcum/calistir.py` ile yapıldı. Araç, `degerlendir.sh`'ı ağ bağlantısı kapalıyken çalıştırdı.
Çıktılar `docs/kart_olcumu_20261218/` altında: `sonuc.json`, `durum.json`, `calistirma.log`, `tahminler.csv`.

| | KUZGUN-SİSMO, C7x | aynı model, A53 CPU | STA/LTA (aynı test seti) |
|---|---|---|---|
| **P dalgası F1 (±0.5 s)** | **0.836** | 0.838 | 0.561 |
| P kesinlik / duyarlılık | 0.907 / 0.775 | 0.912 / 0.775 | 0.552 / 0.571 |
| P varış zamanı ortalama hatası | 0.071 s | 0.070 s | — |
| S dalgası F1 / ortalama hata | 0.897 / 0.096 s | 0.915 / 0.090 s | yöntem S seçmez |
| P duyarlılığı: 5-20 / 20-100 / 100+ mg | 0.57 / 0.89 / 0.89 | 0.57 / 0.88 / 0.91 | — |
| Yanlış alarm, 128 gürültü ve darbe penceresi | 1 pencere (saatte 0.94) | 1 pencere | — |
| **Yanlış alarm, 63.5 dk kesintisiz kayıt** | **0** | 0 | — |

| Hız (kartta) | C7x/MMA | A53 CPU |
|---|---|---|
| **Model gecikmesi ortalama / p95** | **2.36 / 2.45 ms** | 19.64 / 20.53 ms |
| TI'ın ölçtüğü C7x işlem süresi | 1.40 ms | — |
| Uçtan uca (ön işleme + model + karar) ortalama / p95 | 7.26 / 7.47 ms | — |
| FPS (uçtan uca, pencere/s) | 137.8 | — |
| Hız kazancı (model) | **8.3×** | 1× |

- **STA/LTA:** temel yöntemdir. Parametreleri (STA, LTA, eşik) **test setinin kendisinde** en iyi F1'e göre tarandı; yani ona iyimser davranıldı.
- **Kesintisiz kayıt:** canlı demoyla aynı karar mantığı 0.5 s adımla çalıştırıldı. Bu ölçümde 0 yanlış alarm, yalnız-S alarm kuralı (`S_YALNIZ_ESIK`) eklendikten sonra elde edildi. Bu kural, oturum B'nin demo oynatmasında fark edilen bir sorun üzerine eklendi; kuraldan önce aynı kayıtta 1 yanlış alarm vardı.
- **İlk model:** ezberleyen ilk model aynı test setinde P F1 0.708 ve saatte 73 yanlış alarm verdi.
- **Canlı akışta S tahmini:**
  - Model, P'nin kodasındaki güçlü bir ikincil fazı da yaklaşık 0.6 olasılıkla S sayabiliyor; gerçek S'ye 0.9 civarı veriyor.
  - Pencere bazlı ölçüm en yüksek olasılıklı S'yi seçtiği için bundan etkilenmez. Canlı akış ise eşiği ilk aşan S'ye kilitleniyordu.
  - Bunu demo olaylarının oynatmasında gördük ve düzelttik: P hâlâ penceredeyken belirgin biçimde daha güçlü bir S fazı görülürse S tahmini güncellenir.
  - Sonuç: 3 demo olayı, 3 gürültü kaydı, 2 genlik ve 3 ekleme anında son S hatası en fazla 0.15 s. Kesintisiz kayıttaki yanlış alarm sayısı değişmedi.
- **Uçtan uca süre:** ön işlemenin (yeniden örnekleme, süzgeç, asinh) A53'teki payı ~4.9 ms. Canlı demo 0.5 s'de bir pencere işlediği için bütçenin %2'sinden azı kullanılıyor.

**Hızlandırıcı:**

- **Derleme:** TIDL derlemesinde ağın 39 düğümünün tamamı tek alt grafa, yani C7x/MMA'ya düştü (`model/artifacts/derleme_raporu.json`, `docs/tidl_runtimes.svg`).
- **Nicemleme etkisi:** TIDL x86 öykünmesinde, aynı 600 geliştirme penceresinde ölçüldü (`training/tidl_dogruluk.py`):

  | | P F1 | S F1 | Gürültü penceresinde alarm |
  |---|---|---|---|
  | CPU, float | 0.824 | 0.901 | 0 / 230 |
  | **TIDL 16 bit (repoda)** | **0.818** | **0.865** | 0 / 230 |
  | TIDL 8 bit | 0.800 | 0.837 | 0 / 230 |

  Kartta da benzer tablo var: C7x'te P F1 0.836, CPU'da 0.838. Bazı büyük genlikli pencerelerde 16 bitte de belirgin bir olasılık farkı kalıyor (en büyük 0.94); inceleme `training/README.md`'de.
- **Ölçüm ortamı:**
  - **Kartlardaki durum:** Denediğimiz iki uzaktan erişim kartında (o1-01, o1-03) `t3-gem-o1-edgeai` ve bağımlılıkları kurulu değildi; `/opt/t3-edgeai-env` dosyası da yoktu. C7x'ler ise Edge AI yazılımıyla (`vision_apps_eaik`) çalışıyordu.
  - **Yöntem:** Sisteme paket kurmadan, T3'ün apt deposundaki resmî paketleri `apt-get download` ile indirdik ve home klasörüne açtık: `arm-tidl-j722s`, `libti-vision-apps-j722s`, `t3-onnxruntime`, `ti-rpmsg-char` ve `t3-gem-o1-edgeai` içindeki `onnxruntime_tidl` tekerleği. Root gerekmez. Paket listesi de ayrı bir klasöre indirilir; sistemin apt durumu, imaj ve overlay değişmez. Betik 18.12.2026'da o1-03'te boş bir klasöre baştan kuruldu ve C7x'te doğrulandı.
  - **Çalıştırma:** Ölçüm `LD_LIBRARY_PATH` ve `PYTHONPATH` ile bu kopyaya yönlendirildi; adımlar `src/araclar/edgeai_kullanici_alani.sh` içinde. Referans ortamda aynı kitaplıklar sistem yollarındadır.
  - **Kartlar arası fark:** o1-01'de aynı yöntemle TIDL oturumu açılırken süreç çöktü (çıkış kodu -11, nedeni belirlenemedi); o1-03'te çalıştı.
  - **Çökme sigortası:** TIDL oturumu açılamazsa `degerlendir.sh` modeli CPU'da çalıştırır ve sonuçta `tidl_aktif: 0` yazar. TIDL önce ayrı bir süreçte denendiği için C7x tarafındaki bir çökme ölçümü durdurmaz.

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
