#pragma once
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>

// Keep the game's color pipeline. Cache the exact bytes of the pure ramp
// calculation; the display gamma query, transform, device comparison and
// upload are still executed each time. The cache is local to one thread.
namespace fh2tone {
constexpr uint32_t size=3*128*4;
inline bool stackRange(uint32_t a,uint32_t n) {
  return a>=0x10000 && a<=0x7f000000u-n;
}
inline const uint8_t* linear(const uint8_t* base,uint32_t start,uint32_t n) {
  if (start<0x10000 || start>UINT32_MAX-n) return nullptr;
#if defined(__SWITCH2__)
  const auto begin=fh2mem::offset(start);
  if(fh2mem::offset(start+n-1)!=begin+n-1 || begin+n>fh2mem::bytes) return nullptr;
  return base+begin;
#else
  // All constants and the device in this transform are ordinary CPU data.
  if(start>=0xa0000000u) return nullptr;
  return base+start;
#endif
}
inline uint16_t half(const uint8_t* p) {
  uint16_t w;
  std::memcpy(&w,p,2);
  return __builtin_bswap16(w);
}
inline void writeHalf(uint8_t* p,uint16_t w) {
  w=__builtin_bswap16(w);
  std::memcpy(p,&w,2);
}
// Perform the 10-bit table lookup and delta in the guest's integer domain.
// Leave point 127 to the original code so its final register state matches.
inline void convert(const uint8_t* src,uint8_t* out,const uint8_t* table) {
  for (uint32_t i=0;i<3;++i) {
    const auto* a=src+512*i;
    auto* b=out+512*i;
    // A neutral curve has identical channels. Even for an arbitrary
    // per-channel input, compare every byte before sharing this pass.
    if(i && !std::memcmp(src,a,508)) {
      std::memcpy(b,out,508);
      continue;
    }
    for(uint32_t j=0;j<127*4;j+=4) {
      const uint32_t first=half(a+j)>>6;
      uint32_t last=first+(half(a+j+2)>>6);
      if(last>1023) last=1023;
      const uint32_t lo=half(table+2*first),hi=half(table+2*last);
      writeHalf(b+j,uint16_t(lo<<6));
      writeHalf(b+j+2,uint16_t((hi-lo)<<6));
    }
  }
}
// The title can ask for the same conversion thousands of times between draws.
// A cache hit requires all the input words used by convert() and every byte
// of the display lookup table. Never retain pointers to the game's stack.
// Each channel's last pair is still handled by the original guest loop.
struct Transform {
  uint8_t table[2048], source[3][508], output[3][508];
  bool valid{};
  bool equal(const uint8_t* p,const uint8_t* t)const{
    return valid && !std::memcmp(source[0],p,508) &&
        !std::memcmp(source[1],p+512,508) && !std::memcmp(source[2],p+1024,508)
        && !std::memcmp(table,t,sizeof(table));
  }
  bool run(const uint8_t* p,uint8_t* dst,const uint8_t* t) {
    const bool hit=equal(p,t);
    if(!hit) {
      std::memcpy(table,t,sizeof(table));
      for (unsigned i=0;i<3;++i)std::memcpy(source[i],p+512*i,508);
      convert(p,dst,t);
      for (unsigned i=0;i<3;++i)std::memcpy(output[i],dst+512*i,508);
      valid=true;
    } else {
      for (unsigned i=0;i<3;++i)std::memcpy(dst+512*i,output[i],508);
    }
    return hit;
  }
};
// Avoid a multi-kilobyte TLS block on every emulated worker. A second
// simultaneous call takes the original route without waiting on a lock.
inline Transform cached{};
inline unsigned char converting{};
inline bool transform(uint8_t* base,uint32_t arg,uint32_t result,uint32_t lut) {
  const auto* table=linear(base,lut,2048);
  if(!table || !stackRange(arg,size) || !stackRange(result,size) ||
     (arg<result+size && result<arg+size) ||
     (base+result<table+2048 && table<base+result+size)) return false;
  if(!__atomic_test_and_set(&converting,__ATOMIC_ACQUIRE)) {
    cached.run(base+arg,base+result,table);
    __atomic_clear(&converting,__ATOMIC_RELEASE);
  } else convert(base+arg,base+result,table);
  return true;
}
inline bool same(const uint8_t* base,uint32_t out,uint32_t current) {
  const auto* device=linear(base,current,size);
  return device && stackRange(out,size) && !std::memcmp(base+out,device,size);
}
// The game adds the brightness offset AFTER its power and color-space
// conversions. Repack the exact 16-bit samples whenever the shift changes.
// Never quantize a setting or reuse the hardware display transform.
struct Key {
  const uint8_t* memory;
  uint64_t exponent,contrast;
  uint32_t a,b;
  bool operator==(const Key& k) const {
    return memory==k.memory && exponent==k.exponent && contrast==k.contrast && a==k.a && b==k.b;
  }
};
struct Ramp {
  Key key{};
  uint16_t values[128]{};
  // The exact start and deltas through sample 126. The game supplies the
  // boundary slope and last point as before. No shifted values in the key.
  uint8_t row[506]{};
  uint32_t shift{};
  bool ready{};
  bool valid{};
};
struct Curves {
  Ramp slots[2]{};
  unsigned next{};
  bool disabled{};
  uint32_t calls{},hits{},checked{};
};
inline thread_local Curves curves;
inline uint16_t saturate(uint32_t input,uint32_t offset) {
  // PPC add followed by a signed 32-bit compare, including negative offsets.
  const uint32_t x=input+offset;
  return x>=0x80000000u?0:(x>65535?65535:uint16_t(x));
}
inline void packed(uint8_t* row,const uint16_t* raw,uint32_t offset) {
  uint16_t prev=saturate(raw[0],offset);
  for(unsigned i=0;i<126;++i) {
    uint16_t next=saturate(raw[i+1],offset);
    uint32_t pair=__builtin_bswap32((uint32_t(prev)<<16)|uint16_t(next-prev));
    std::memcpy(row+4*i,&pair,4);
    prev=next;
  }
  writeHalf(row+504,prev);
}
inline void restoreRow(uint8_t* dst,Ramp& r,uint32_t shift) {
  if(!r.ready || r.shift!=shift) {
    packed(r.row,r.values,shift);
    r.shift=shift;
    r.ready=true;
  }
  for(unsigned c=0;c<3;++c)std::memcpy(dst+c*512,r.row,sizeof(r.row));
}
inline void slopes(uint8_t* dst) {
  // The game emits the same X samples to R,G,B. Word 127 at the
  // boundary and word 128's endpoint are still handled by the game.
  for (unsigned i=0;i<126;++i) {
    const uint16_t slope=uint16_t(half(dst+4*i+4)-half(dst+4*i));
    for(unsigned t=0;t<3;++t) writeHalf(dst+4*i+2+512*t,slope);
  }
}
struct Probe {
  Key key;
  Ramp* slot=nullptr;
  bool verify=false;
  bool mismatch=false;
  bool restored=false;
  explicit Probe(const uint8_t* base,const PPCContext& ctx)
      : key{base,ctx.f1.u64,ctx.f3.u64,ctx.r4.u32,ctx.r5.u32} {}
  bool restore(uint8_t* out,PPCContext& ctx,uint32_t shift) {
    auto& s=curves;
    if(s.disabled) return false;
    ++s.calls;
#if !defined(__SWITCH2__)
    if (s.calls<=2 || !(s.calls&65535u))
      REXLOG_INFO("[FH2] color calls={} hits={} verified={} mode={}/{} power={} offset={} contrast={}",
                  s.calls,s.hits,s.checked,key.a,key.b,ctx.f1.f64,ctx.f2.f64,ctx.f3.f64);
#endif
    // Preserve the original floating-point path for non-finite inputs
    // and settings that may take the domain-error branch of pow.
    if(!(ctx.f1.f64>0 && ctx.f1.f64<=8 && ctx.f2.f64>=-1 && ctx.f2.f64<=1 &&
         ctx.f3.f64>=-1 && ctx.f3.f64<=0)) return false;
    for(auto& q:s.slots) {
      if(!q.valid || !(q.key==key)) continue;
      if(s.checked<16 || !(s.calls&4095u)) { slot=&q;verify=true;return false; }
      restoreRow(out,q,shift);
      restored=true;
      ++s.hits;
      return true;
    }
    slot=&s.slots[s.next++&1];
    slot->valid=false;
    slot->ready=false;
    return false;
  }
  inline void sample(uint32_t i,uint16_t value) {
    if(!slot) return;
    if(verify) mismatch|=slot->values[i]!=value;
    else slot->values[i]=value;
  }
  void commit() {
    if(!slot)return;
    if(verify) {
      ++curves.checked;
      if(mismatch) {
        curves.disabled=true;
        REXLOG_WARN("[FH2] color parity check failed, disabling ramp reuse");
      }
    } else {
      slot->key=key;
      slot->valid=true;
    }
  }
};
} // namespace fh2tone
