#pragma once
#include "fh2_samplers.h"
#include <bit>
#include <cstddef>

// FH1 groups fetch slots by the shader that actually reads them. This is
// a native implementation for FH2's immutable shared UBOs. No object points
// into guest memory, an upload page, or a driver descriptor allocation.
namespace fh2material {
struct Bindings {
  uint32_t slots[64]; // heaps 2d, 3d, cube and sampler indices
  uint32_t inverse[32];
  uint32_t exp[16];
  void snapshot(const uint32_t* src) {
    std::memcpy(slots,src,sizeof(slots));
    std::memcpy(inverse,src+90,sizeof(inverse));
    std::memcpy(exp,src+288,sizeof(exp));
  }
  void restore(uint32_t* dst) const {
    std::memcpy(dst,slots,sizeof(slots));
    std::memcpy(dst+90,inverse,sizeof(inverse));
    std::memcpy(dst+288,exp,sizeof(exp));
  }
};
struct alignas(64) Entry {
  const void* shader{};
  uint64_t frame{}, uploads{}, targets{}, invalidation{};
  uint32_t mask{};
  bool reflection{};
  uint32_t fetch[16*6]{};
  Bindings value{};
  bool matches(const void* id,uint64_t now,uint32_t used,const uint32_t* regs,
               const fh2sampler::Lifetimes& life,uint64_t changes) const {
    if(shader!=id || frame!=now || invalidation!=changes || mask!=used ||
       (targets && targets!=life.targets) || uploads!=life.uploads) return false;
    // Comparing just a generation is insufficient during register replay.
    // Compare all six words of each active slot, even for consecutive draws.
    for(unsigned m=used;m;m&=m-1) {
      const auto offset=std::countr_zero(m)*6;
      if(std::memcmp(fetch+offset,regs+offset,24)) return false;
    }
    return true;
  }
};
struct Cache {
  struct Set { Entry entries[2];unsigned recent{}; };
  Set sets[16]{};
  uint64_t invalidation=1;
  bool enabled=true;
  void invalidate(){++invalidation;}
  static unsigned index(uint32_t key) {return (key*0x9e3779b9u)>>28;}
  const Entry* find(const void* id,uint32_t key,uint64_t frame,uint32_t used,
                    const uint32_t* regs,const fh2sampler::Lifetimes& life) {
    Set& set=sets[index(key)];
    const auto& a=set.entries[set.recent];
    if(a.matches(id,frame,used,regs,life,invalidation))return &a;
    const auto& b=set.entries[set.recent^1u];
    if(!b.matches(id,frame,used,regs,life,invalidation))return nullptr;
    set.recent^=1u;
    return &b;
  }
  template<class Bank>
  void remember(const void* id,uint32_t key,uint64_t frame,uint32_t used,const uint32_t* regs,
                const fh2sampler::Lifetimes& life,const Bank& bank,const uint32_t* data,bool reflected) {
    bool dynamic=false;
    for(unsigned m=used;m;m&=m-1) {
      const auto i=std::countr_zero(m);
      const auto& slot=bank[i];
      if(!slot.ranura || slot.monton==2 || !life.current(slot.generacion) ||
         slot.fotograma==UINT64_MAX || slot.valido_hasta<frame ||
         std::memcmp(slot.fetch.data(),regs+i*6,24)) return;
      dynamic|=slot.generacion==life.targets;
    }
    Set& set=sets[index(key)];
    auto& entry=set.entries[set.recent^=1u];
    entry.shader=id;entry.frame=frame;entry.mask=used;
    entry.uploads=life.uploads;entry.targets=dynamic?life.targets:0;
    entry.invalidation=invalidation;
    entry.reflection=reflected;
    for(unsigned m=used;m;m&=m-1) {
      auto offset=std::countr_zero(m)*6;
      std::memcpy(entry.fetch+offset,regs+offset,24);
    }
    entry.value.snapshot(data);
  }
};
}
