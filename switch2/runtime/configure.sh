#!/bin/bash
set -e
export PATH=/opt/devkitpro/devkitA64/bin:/opt/devkitpro/tools/bin:$PATH
cp /proj/switch2/runtime/CMakeLists.txt .
cmake -S . -B build -G Ninja -DCMAKE_TOOLCHAIN_FILE=/opt/devkitpro/libounce/cmake/Switch2.cmake -DREXGLUE_PLATFORM_SWITCH=ON -DREXGLUE_SWITCH_NVK_SDK=/opt/devkitpro/portlibs/switch2 -DREXGLUE_ENABLE_TRACY=OFF -DREXGLUE_USE_VULKAN=ON -DREXGLUE_ENABLE_FIDELITYFX=OFF -DREXGLUE_BUILD_TESTS=OFF -DREXGLUE_ENABLE_PERF_COUNTERS=OFF -DCMAKE_BUILD_TYPE=Release
