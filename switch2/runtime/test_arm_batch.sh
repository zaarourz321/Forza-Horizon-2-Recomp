#!/bin/bash
# Build the small ARM64 fixture for test_arm_batch.py.
set -euo pipefail
export PATH=/opt/devkitpro/devkitA64/bin:/opt/devkitpro/tools/bin:$PATH
cd "${1:-/out}"
cat > probe.cpp <<'CPP'
#include <fh2_batch.h>
#include <fh2_memory.h>
#include <fh2_indices.h>
#include <fh2_pm4.h>
namespace fh2mem {
unsigned char watched[pages];
unsigned probes;
void notify(uint32_t) {++probes;}
}
extern "C" uint64_t read_at(uint32_t a) {return fh2mem::offset(a);}
extern "C" uint64_t write_at(uint32_t a) {auto* p=reinterpret_cast<uint8_t*>(0x400000000ull); return uintptr_t(fh2mem::store<16>(p,a))-uintptr_t(p);}
extern "C" uint32_t upload_registers(uint32_t* dst,const uint32_t* src,uint32_t count){return fh2batch::upload(dst,src,count);}
extern "C" uint32_t pm4_track(uint32_t* dst,const uint8_t* src,uint32_t count){return fh2pm4::copy<true>(dst,src,count);}
extern "C" uint32_t pm4_plain(uint32_t* dst,const uint8_t* src,uint32_t count){return fh2pm4::copy<false>(dst,src,count);}
extern "C" uint64_t expand_indices(uint32_t* dst,const uint8_t* src,const uint32_t* a) {
  auto r=fh2index::expand(src,a[0],a[1],a[2],a[3],a[4],a[5],dst);
  return (uint64_t(r.min)<<32) | r.max;
}
extern "C" int32_t draw_offset(uint32_t x,uint32_t first,uint32_t bias) {
  if (!fh2index::compact(x&1,x&2,x&4,bias,(x>>3)&3)) return INT32_MIN;
  return fh2index::offset(first,(x>>16)+bias,bias);
}
CPP
aarch64-none-elf-g++ -nostdlib -mcpu=cortex-a78c+crypto -fno-strict-aliasing -fwrapv -fno-exceptions -std=gnu++23 -O3 -I/proj/switch2/runtime -I/job/sdk/include -Wl,-Ttext,0x100000,-e,read_at probe.cpp -o probe.elf
aarch64-none-elf-objcopy -O binary probe.elf probe.bin
aarch64-none-elf-nm probe.elf >probe.sym
