#pragma once
#include <cstdint>
#include <cstddef>
#include <vector>
#include <limits>
#if defined(__aarch64__)
#include <arm_neon.h>
#endif

namespace fh2batch {
// Retain live storage across command lists. Every writer fills its own
// payload, including counts for variable-length fields. Padding is ignored.
// Only the active prefix is replayed. Reallocate on the cold growth path.
struct Stream {
  std::vector<uintmax_t> words;
  size_t used{};
  void init(size_t capacity) { words.resize(capacity); }
  void reset() { used=0; }
  __attribute__((noinline)) void grow(size_t need) {
    const size_t next=words.size()*2;
    words.resize(next>need ? next : need);
  }
  inline uintmax_t* claim(size_t count) {
    const size_t at=used;
    const size_t end=at+count;
    if (__builtin_expect(end>words.size(),0)) grow(end);
    used=end;
    return words.data()+at;
  }
};

// A buffer bound at zero plus firstIndex references exactly the same bytes
// as rebinding each mesh at its byte offset. Preserve an explicit byte offset
// when a range would exceed 32-bit indices. Begin each recording unbound.
template<class Buffer, class Type>
struct Indices {
  Buffer buffer{};
  Type type{};
  uint64_t boundOffset{};
  bool valid{};
  void reset() { valid=false; }
  bool bind(Buffer next,Type format,uint64_t at) {
    if (valid && buffer==next && type==format && boundOffset==at) return false;
    buffer=next; type=format; boundOffset=at; valid=true;
    return true;
  }
  static constexpr uint32_t first(uint64_t& offset,uint32_t stride,uint32_t count) {
    if (stride!=2 && stride!=4) return 0;
    if (offset%stride) return 0;
    const uint64_t index=offset/stride;
    if (index>std::numeric_limits<uint32_t>::max()-count) return 0;
    offset=0;
    return uint32_t(index);
  }
};

// Shader float/bool register writes are pure data. Compare as bits, including
// signed zeros and NaNs. Fetch registers also track memory residency and must
// always take the full invalidation path.
inline bool upload(uint32_t* dst,const uint32_t* src,uint32_t count) {
  uint32_t different=0;
#if defined(__aarch64__)
  if (count>=4) {
    uint32x4_t changed=vdupq_n_u32(0);
    do {
      const auto value=vreinterpretq_u32_u8(vrev32q_u8(vreinterpretq_u8_u32(vld1q_u32(src))));
      changed=vorrq_u32(changed,veorq_u32(value,vld1q_u32(dst)));
      vst1q_u32(dst,value);
      src+=4; dst+=4; count-=4;
    } while (count>=4);
    different=vmaxvq_u32(changed);
  }
#endif
  for (uint32_t i=0;i<count;++i) {
    const uint32_t value=__builtin_bswap32(src[i]);
    different|=dst[i]^value;
    dst[i]=value;
  }
  return different!=0;
}
}
