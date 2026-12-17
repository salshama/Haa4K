#!/bin/bash
set -e

BASE_DIR="/ceph/salshamaily/haa4K_FCCee"
DELPHES_DIR="$BASE_DIR/delphes"
K4SD_DIR="$DELPHES_DIR/k4simdelphes"
BUILD_DIR="$DELPHES_DIR/k4simdelphes_build"
INSTALL_DIR="$DELPHES_DIR/k4simdelphes_install"

echo "==> Sourcing 2024 AlmaLinux9 stack..."
export PKG_CONFIG_PATH=${PKG_CONFIG_PATH:-}
export XLOCALEDIR=${XLOCALEDIR:-}
source /cvmfs/sw.hsf.org/key4hep/releases/2024-10-03/x86_64-almalinux9-gcc14.2.0-opt/key4hep-stack/2024-10-08-k6xtr3/setup.sh

echo "==> Cloning k4SimDelphes from TomDingley fork..."
if [ -d "$K4SD_DIR/.git" ]; then
    echo "    Already cloned — skipping."
else
    git clone https://github.com/TomDingley/k4SimDelphes.git "$K4SD_DIR"
fi
cd "$K4SD_DIR"
sed -i 's/find_package(k4FWCore 1\.3/find_package(k4FWCore/' CMakeLists.txt

echo "==> Configuring cmake..."
mkdir -p "$BUILD_DIR"
cd "$BUILD_DIR"
cmake "$K4SD_DIR" \
    -DCMAKE_INSTALL_PREFIX="$INSTALL_DIR" \
    -DCMAKE_BUILD_TYPE=Release \
    -DBUILD_PYTHIA_READER=ON \
    -DBUILD_HEPMC_READER=OFF \
    -DBUILD_EVTGEN_READER=OFF \
    -DBUILD_TESTING=OFF \
    -DCMAKE_CXX_STANDARD=20

echo "==> Building..."
make -j$(nproc)

mkdir -p "$INSTALL_DIR/bin" "$INSTALL_DIR/lib"
cp "$BUILD_DIR/standalone/DelphesPythia8_EDM4HEP" "$INSTALL_DIR/bin/"
cp "$BUILD_DIR/converter/libDelphesEDM4HepConverter.so" "$INSTALL_DIR/lib/"
chmod +x "$INSTALL_DIR/bin/DelphesPythia8_EDM4HEP"

echo ""
if [ -f "$INSTALL_DIR/bin/DelphesPythia8_EDM4HEP" ]; then
    echo "Build complete: $INSTALL_DIR/bin/DelphesPythia8_EDM4HEP"
else
    echo "[ERROR] DelphesPythia8_EDM4HEP not found."
    exit 1
fi
