#!/bin/bash
# Fresh ounce-devkit container, /proj and /arm read-only, /out writable.
set -euo pipefail
cd /job
export PATH=/opt/devkitpro/devkitA64/bin:/opt/devkitpro/tools/bin:$PATH
r=/proj/switch2/runtime
test -s /proj/switch2/build/full/generated/default/forzahorizon2_init.cpp
test ! -e sdk
cp -r /arm/sdk /arm/app .
cp -r /proj/switch2/build/full/generated .
git init -q upstream
git -C upstream fetch --depth 1 https://github.com/rexglue/rexglue-sdk.git c94f5ebdcb3c9d1a460ca48e04f9758448f8d518
git -C upstream checkout -q FETCH_HEAD
python3 "$r/dependencies.py"
sed -i 's/CMAKE_CXX_EXTENSIONS OFF/CMAKE_CXX_EXTENSIONS ON/' sdk/thirdparty/spdlog/CMakeLists.txt
while read -r file; do sed -i 's/\r$//' "sdk/$file"; done < <(sed -n 's/^--- a\///p' "$r/ounce.patch" | tr -d '\r')
tr -d '\r' < "$r/ounce.patch" | patch -d sdk -p1
cp "$r/facades.cpp" sdk/src/core/dynlib_switch.cpp
python3 "$r/imports.py"
p=sdk/src/kernel/xboxkrnl/xboxkrnl_modules.cpp
cp "$r/ldi.h" sdk/src/kernel/xboxkrnl/
sed -i '1i #include "ldi.h"
 /REX_EXPORT_STUB(__imp__LDI\(CreateDecompression\|Decompress\|DestroyDecompression\));/d' "$p"
cat "$r/ldi.inc" >> "$p"
python3 "$r/startup.py"
python3 "$r/direct.py"
python3 "$r/loading.py"
python3 "$r/stall.py"
python3 "$r/steps.py"
python3 "$r/scheduling.py"
python3 "$r/waits.py"
python3 "$r/performance.py"
python3 "$r/batch.py"
python3 "$r/native.py"
bash "$r/configure.sh"
ninja -C build -j7 rexruntime rexgpu-xenos rexglue_switch_startup
python3 "$r/optimized.py"
python3 "$r/merge.py"
python3 "$r/layout.py"
cp "$r/game.cmake" "$r/main.cpp" .
bash "$r/configure.sh"
ninja -C build -j6 FH2
python3 "$r/audit.py"
cp build/FH2.elf /out/
bash "$r/notices.sh"
