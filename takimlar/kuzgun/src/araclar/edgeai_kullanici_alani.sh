#!/bin/bash
# Edge AI referans ortamı (t3-gem-o1-edgeai) KURULU OLMAYAN bir uzaktan erişim kartında, sisteme hiçbir şey
# kurmadan C7x'i denemek için. Referans ortamı olan kartta gerekmez.
#
#   bash src/araclar/edgeai_kullanici_alani.sh [HEDEF]          # varsayılan: ~/kuzgun/eai
#   sudo env LD_LIBRARY_PATH=HEDEF/usr/lib PYTHONPATH=HEDEF/py python3 olcum/calistir.py --takim kuzgun
#
# Ne yapar: T3'ün apt deposundaki resmî paketleri `apt-get download` ile indirir ve `dpkg-deb -x` ile HEDEF'e
# açar. ONNX Runtime TIDL tekerleğini `pip --target` ile HEDEF/py'ye koyar. Root gerekmez; sistem paketleri,
# imaj ve overlay değişmez. Kartın C7x'leri Edge AI yazılımıyla (vision_apps_eaik) çalışıyor olmalıdır.
set -euo pipefail

HEDEF=$(realpath -m "${1:-$HOME/kuzgun/eai}")
PAKETLER="arm-tidl-j722s libti-vision-apps-j722s t3-onnxruntime ti-rpmsg-char"

mkdir -p "$HEDEF/paket"
cd "$HEDEF/paket"
apt-get download $PAKETLER t3-gem-o1-edgeai
for p in $PAKETLER; do
    dpkg-deb -x "$(ls "${p}"_*.deb | head -1)" "$HEDEF"
done
dpkg-deb --fsys-tarfile "$(ls t3-gem-o1-edgeai_*.deb | head -1)" | tar -x -C "$HEDEF" --wildcards "./opt/whl_packages/*"

L="$HEDEF/usr/lib"
for so in "$L"/libtivision_apps.so.*.*.*; do
    [ -e "$so" ] || continue
    ln -sf "$(basename "$so")" "$L/libtivision_apps.so.11"
    ln -sf "$(basename "$so")" "$L/libtivision_apps.so"
done

# Referans ortamın kurulum betiği de numpy<2 ve aynı tekerleği kurar
python3 -m pip install --quiet --target "$HEDEF/py" "numpy<2" "$HEDEF"/opt/whl_packages/onnxruntime_tidl-*.whl
rm -f "$HEDEF"/paket/*.deb

echo "Hazır. Örnek (repo kök dizininden):"
echo "  sudo env LD_LIBRARY_PATH=$L PYTHONPATH=$HEDEF/py python3 olcum/calistir.py --takim kuzgun"
