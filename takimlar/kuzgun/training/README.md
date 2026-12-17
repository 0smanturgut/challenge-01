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

Derleme sonunda `model/artifacts/derleme_raporu.json` şunları gösterir:

- alt graf sayısı: hedef 1, yani ağın tamamı C7x'te;
- `allowedNode.txt` içeriği;
- x86 öykünmesindeki TIDL ile CPU çıktıları arasındaki fark.

`model/artifacts/` kartta `src/araclar/tidl_dene.py` ile sınanır.

## Derleme sorunlarında yedek yollar

| Belirti | Yapılacak |
|---|---|
| Kartta "Network version ... Expected ..." | Derleme etiketi kart yazılımıyla uyuşmuyor; `11_00_06_00` dışında bir etiket kullanılmış olabilir |
| Alt graf sayısı > 1, bir düğüm CPU'da | `derleme_raporu.json` ve `tempDir/runtimes_visualization.svg`'de düğümü bul. Genişlemeli evrişimse `--varyant genislemesiz` |
| Adım (2,2) evrişim desteklenmiyor | Adım 1 evrişim + ayrı alt örnekleme ya da girişi 2B'ye katlama (8×375) |
| 8 bit doğruluk düşük (olasılık farkı > 0.1) | `--olcek-turu 4`, sonra ilk katman 16 bit, sonra `--bit 16` |
