#pragma once
#include <cstdint>
#include <cstring>
#if defined(__aarch64__)
#include <arm_neon.h>
#endif
namespace fh2index {
constexpr uint32_t Mask=0xffffffu;

// Vulkan adds the draw's signed vertex offset after it reads the index.
// Keep a 16-bit buffer whenever that addition cannot wrap in Xenos's 24-bit
// arithmetic. Primitive restart and generated quad indices use the full path.
inline constexpr bool compact(bool wide,bool restart,bool quads,uint32_t bias,uint32_t endian) {
  return !wide && !restart && !quads && bias<=Mask-0xffffu && endian<=1;
}
inline constexpr int32_t offset(uint32_t first,uint32_t minVertex,uint32_t indexBias) {
  return int32_t(int64_t(first)-int64_t(minVertex)+indexBias);
}
inline uint32_t fetch(const uint8_t* p,bool wide,uint32_t endian) {
  if(!wide) {
    uint16_t h;
    std::memcpy(&h,p,2);
    return endian==1?__builtin_bswap16(h):h;
  }
  uint32_t w;
  std::memcpy(&w,p,4);
  if(endian==2) w=__builtin_bswap32(w);
  if(endian==3) w=(w>>16)|(w<<16);
  if(endian==1) w=((w>>8)&0x00ff00ffu)|((w<<8)&0xff00ff00u);
  return w&Mask;
}
struct Range { uint32_t min,max; };

// Match the scalar primitive-restart sentinel and min/max even on all-reset
// strips. No reads beyond the span. Raw 32-bit values lose their upper eight
// bits before the restart comparison, never after.
template<bool Wide,bool Restart>
inline Range convert(const uint8_t* src,uint32_t n,uint32_t endian,uint32_t bias,
                     uint32_t marker,uint32_t* dst) {
  Range r{UINT32_MAX,0};
  uint32_t i=0;
#if defined(__aarch64__)
  const auto mask=vdupq_n_u32(Mask),add=vdupq_n_u32(bias),reset=vdupq_n_u32(marker);
  uint32x4_t lo0=vdupq_n_u32(UINT32_MAX),lo1=lo0,hi0=vdupq_n_u32(0),hi1=hi0;
  auto process=[&](uint32x4_t x,uint32x4_t& lo,uint32x4_t& hi,uint32_t* out) {
    uint32x4_t a=vandq_u32(vaddq_u32(x,add),mask);
    if constexpr(Restart) {
      const auto skip=vceqq_u32(x,reset);
      hi=vmaxq_u32(hi,vbicq_u32(a,skip));
      a=vorrq_u32(a,skip);
    } else hi=vmaxq_u32(hi,a);
    lo=vminq_u32(lo,a);
    vst1q_u32(out,a);
  };
  auto read4=[&](const uint8_t* p) {
    uint8x16_t b=vld1q_u8(p);
    if(endian==1) b=vrev16q_u8(b);
    else if(endian==2) b=vrev32q_u8(b);
    else if(endian==3) b=vreinterpretq_u8_u16(vrev32q_u16(vreinterpretq_u16_u8(b)));
    return vandq_u32(vreinterpretq_u32_u8(b),mask);
  };
  for(;n-i>=8;i+=8) {
    uint32x4_t a,b;
    if constexpr(Wide) {
      a=read4(src+i*4u);
      b=read4(src+i*4u+16);
    } else {
      auto bytes=vld1q_u8(src+i*2u);
      if(endian==1) bytes=vrev16q_u8(bytes);
      const auto h=vreinterpretq_u16_u8(bytes);
      a=vmovl_u16(vget_low_u16(h)); b=vmovl_high_u16(h);
    }
    process(a,lo0,hi0,dst+i);
    process(b,lo1,hi1,dst+i+4);
  }
  if(i) { r.min=vminvq_u32(vminq_u32(lo0,lo1)); r.max=vmaxvq_u32(vmaxq_u32(hi0,hi1)); }
#endif
  for(;i<n;++i) {
    const auto v=fetch(src+i*(Wide?4u:2u),Wide,endian);
    if constexpr(Restart) if(v==marker) { dst[i]=UINT32_MAX;continue; }
    auto out=(v+bias)&Mask;
    dst[i]=out;
    if(out<r.min) r.min=out;
    if(out>r.max) r.max=out;
  }
  return r;
}

inline Range expand(const uint8_t* source,uint32_t count,bool wide,uint32_t order,
                    uint32_t bias,bool restart,uint32_t marker,uint32_t* dst) {
  if(wide) return restart?convert<true,true>(source,count,order,bias,marker,dst):
                          convert<true,false>(source,count,order,bias,marker,dst);
  return restart?convert<false,true>(source,count,order,bias,marker,dst):
                 convert<false,false>(source,count,order,bias,marker,dst);
}
}
