# model/

- `sismonet.onnx`: SismoNet-Lite. Opset 11; giriş `ivme` [1,3,1,3000], çıkış `logit` [1,3,1,375].
  Grafta yalnızca Conv, Relu ve Add düğümleri vardır.
- `artifacts/`: `training/tidl_derle.py` ile edgeai-tidl-tools `11_00_06_00` kullanılarak üretilen TIDL
  dosyaları:
  - `*_tidl_net.bin`, `*_tidl_io_1.bin`, `allowedNode.txt`,
  - `derleme_secenekleri.json`, `derleme_raporu.json`.

> **Geçici:** şu anki `sismonet.onnx` **eğitilmemiş** ağırlıklar içerir. Amacı TIDL derleme ve kartta
> çalışma uyumluluğunu sınamaktır. Eğitilmiş model gelince değiştirilecek ve yeniden derlenecek.
