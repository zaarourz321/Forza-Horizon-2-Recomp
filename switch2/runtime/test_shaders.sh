#!/bin/bash
# Linux x86-64 test using the port's translator and the loose .fxobj files from /game.
# Run after build.sh in the same container. Uses an isolated headless include directory.
set -euo pipefail
cd /job
r=/proj/switch2/runtime
python3 /arm/tools/xenos/extrair_contenedores.py /game /job/loose_shader_inputs /job/no_tracks
mkdir -p shadercheck/overlay/rex/ui/vulkan shadercheck/ucode
cd shadercheck
sed 's/^#if REX_PLATFORM_GNU_LINUX/#if 0/' ../sdk/include/rex/ui/vulkan/api.h >overlay/rex/ui/vulkan/api.h
python3 - <<'PY'
from pathlib import Path
import struct
seen=set()
for p in sorted(Path('../loose_shader_inputs').glob('*.bin')):
    data=p.read_bytes()
    m,v,s,_,_,_,a=struct.unpack('>7I',data[:28])
    i,j=struct.unpack_from('>II',data,a)
    assert i+j<=s and j>0 and j%12==0
    raw=data[v+i:v+i+j]
    if (m,raw) not in seen: (Path('ucode')/p.name).write_bytes(raw)
    seen.add((m,raw))
print('Distinct shaders',len(seen))
PY
export CCMD="g++ -std=gnu++23 -DNDEBUG -DREX_HAS_VULKAN=1 -DSPDLOG_FMT_EXTERNAL -DSPDLOG_COMPILED_LIB -fno-char8_t -ffunction-sections -fdata-sections -fmax-errors=3 -w -I./overlay -I../sdk/include -I../build/sdk/include -I../sdk/thirdparty/glslang -I../sdk/thirdparty/glslang/glslang -I../sdk/thirdparty/fmt/include -I../sdk/thirdparty/spdlog/include -I../sdk/thirdparty/simde -I../sdk/thirdparty/xxHash -I../sdk/thirdparty/vulkan-headers/include -I../sdk/thirdparty/vulkan-memory-allocator/include -I../sdk/thirdparty/spirv-headers/include -I../sdk/thirdparty/spirv-tools/include -I../sdk/thirdparty/tomlplusplus/include -I../sdk/thirdparty/renderdoc -I../sdk/thirdparty -I../build/sdk/thirdparty/glslang/include  -I./overlay -I../sdk/thirdparty/cli11/include -mssse3 -msse4.1"
printf '%s\n' ../sdk/src/core/{math_gcc,memory,filesystem_posix,cvar,logging,string_buffer,platform/env_posix}.cpp \
  ../sdk/src/graphics/{util/draw,flags,format/ucode,pipeline/shader/{shader,translator,translator_disasm,spirv*}}.cpp \
  ../sdk/thirdparty/glslang/SPIRV/{SpvBuilder,InReadableOrder}.cpp ../sdk/thirdparty/fmt/src/format.cc \
  ../sdk/thirdparty/spdlog/src/{spdlog,async,stdout_sinks,file_sinks,color_sinks,cfg}.cpp "$r/shader_test.cpp" \
  | xargs -n1 -P5 sh -c '$CCMD -c "$0"'
g++ -Wl,--gc-sections *.o -o validate
printf '%s\n' ucode/*.bin | ./validate
test "$(find ucode -name '*.spv' | wc -l)" = "$(find ucode -name '*.bin' | wc -l)"
find ucode -name '*.spv' -print0 | xargs -0 -P6 -n1 spirv-val --target-env vulkan1.2 --scalar-block-layout
echo "Offline translation and SPIR-V verification passed."
