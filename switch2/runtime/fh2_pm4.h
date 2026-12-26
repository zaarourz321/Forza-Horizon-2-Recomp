#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#if defined(__aarch64__)
#include <arm_neon.h>
#endif

// Fast linear, side-effect-free register packets. Refuse to combine a
// packet which straddles generation domains, wraps at the ring end, or
// has to be logged for replay of the reflection mip chain.
namespace fh2pm4 {
enum class Domain : uint32_t { slow, plain, vertex, pixel, fetch, viewport };
constexpr Domain domain(uint32_t first, uint32_t count) {
  // Coherency, scratch and gamma side effects live below 0x2000.
  if(first<0x2000 || first>=0x5003 || count<2 || count>0x5003-first) return Domain::slow;
  const uint32_t end=first+count;
  if(first>=0x4000) {
    if(first<0x4400) return end<=0x4400 ? Domain::vertex : Domain::slow;
    if(first<0x4800) return end<=0x4800 ? Domain::pixel : Domain::slow;
    if(first<0x48c0) return end<=0x48c0 ? Domain::fetch : Domain::slow;
    return Domain::plain;
  }
  if(end>0x4000) return Domain::slow;
  if(end<=0x2080 || first>=0x2303) return Domain::plain;
  if(first<0x2083) return first>=0x2080 && end<=0x2083 ? Domain::viewport : Domain::slow;
  if(end<=0x210f) return Domain::plain;
  if(first<0x2115) return first>=0x210f && end<=0x2115 ? Domain::viewport : Domain::slow;
  if(end<=0x2204) return Domain::plain;
  if(first<0x2207) return first>=0x2204 && end<=0x2207 ? Domain::viewport : Domain::slow;
  return end<=0x2302 ? Domain::plain : Domain::slow;
}

inline uint32_t word(const uint8_t* src) {
  uint32_t x;
  std::memcpy(&x,src,sizeof x);
  return __builtin_bswap32(x);
}
template<bool compare>
inline bool copy(uint32_t* __restrict dst, const uint8_t* __restrict src, uint32_t n) {
  uint32_t delta=0;
#if defined(__aarch64__)
  if(n>=4) {
    auto group=[&](unsigned i,uint32x4_t d) {
      const auto x=vreinterpretq_u32_u8(vrev32q_u8(vld1q_u8(src+i*4)));
      if constexpr(compare) d=vorrq_u32(d,veorq_u32(x,vld1q_u32(dst+i)));
      vst1q_u32(dst+i,x);
      return d;
    };
    uint32x4_t d=vdupq_n_u32(0);
    if(n>=16) {
      uint32x4_t b=d,c=d,e=d;
      do {
        d=group(0,d); b=group(4,b); c=group(8,c); e=group(12,e);
        n-=16; src+=64; dst+=16;
      } while(n>=16);
      if constexpr(compare) d=vorrq_u32(vorrq_u32(d,b),vorrq_u32(c,e));
    }
    if(n>=8) {
      auto b=group(4,vdupq_n_u32(0));
      d=group(0,d);
      if constexpr(compare) d=vorrq_u32(d,b);
      n-=8; src+=32; dst+=8;
    }
    if(n>=4) { d=group(0,d); n-=4; src+=16; dst+=4; }
    if constexpr(compare) delta=vmaxvq_u32(d);
  }
#endif
  for(uint32_t i=0;i<n;++i) {
    const uint32_t x=word(src+i*4);
    if constexpr(compare) delta|=dst[i]^x;
    dst[i]=x;
  }
  return delta!=0;
}
} // namespace fh2pm4
