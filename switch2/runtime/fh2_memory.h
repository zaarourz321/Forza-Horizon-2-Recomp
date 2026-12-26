#pragma once
#include <stdint.h>
#include <stddef.h>

// The 360 aliases are offsets within a single application-owned array.
// Only the tail of the 4K heap is unmapped in the original memory map.
namespace fh2mem {
constexpr size_t physical = 0x100000000ull;
constexpr size_t bytes = physical + 0x20000000ull;
constexpr size_t pages = 0x20000000u >> 12;
extern unsigned char watched[pages];
void notify(uint32_t page);

inline constexpr size_t canonical(uint32_t a) {
  if (a < 0x7f000000u) return a;
  if (a < 0x80000000u) return physical + (a & 0xffffffu);
  if (a < 0xa0000000u) return a & 0xefffffffu;
  const uint32_t bias = a >= 0xe0000000u ? 0x1000u : 0;
  return physical + ((a + bias) & 0x1fffffffu);
}
// Every 16 MiB region is linear, except the last 4 KiB of the biased
// physical alias. Keep the normal heap and stack at one compare. The
// table keeps translation of constants and GPU addresses in-line without
// repeating the full set of range checks in every generated load.
struct RegionBias {
  size_t add[257]{};
  constexpr RegionBias() {
    for (uint32_t i=0;i<256;++i) add[i]=canonical(i<<24)-(i<<24);
    add[256]=canonical(0xfffff000u)-0xfffff000u;
  }
};
inline constexpr RegionBias regions{};
inline constexpr __attribute__((always_inline)) size_t offset(uint32_t a) {
  if (__builtin_expect(a < 0x7f000000u,1)) return a;
  return a+regions.add[(a>>24)+(a>=0xfffff000u)];
}
inline void touch(uint32_t page) {
  if (__builtin_expect(__atomic_load_n(watched+page,__ATOMIC_ACQUIRE)!=0,0)) notify(page);
}
template<unsigned N>
__attribute__((noinline)) inline uint8_t* storePhysical(uint8_t* base, size_t pos) {
  const auto p=static_cast<uint32_t>(pos-physical);
  touch(p>>12);
  if constexpr (N>1) {
    if ((p & 4095) > 4096-N && (p>>12)+1 < pages) touch((p>>12)+1);
  }
  return base+pos;
}
template<unsigned N>
inline __attribute__((always_inline)) uint8_t* store(uint8_t* base, uint32_t a) {
  static_assert(N>=1 && N<=16);
  if (__builtin_expect(a < 0x7f000000u,1)) return base+a;
  if (a-0x80000000u < 0x20000000u) return base+(a & 0xefffffffu);
  return storePhysical<N>(base,offset(a));
}
}
