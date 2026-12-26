#pragma once
#include <array>
#include <cstdint>
#include <cstring>

namespace fh2sampler {
// Owned exclusively by the draw decoder. A texture uploaded from normal
// guest RAM doesn't depend on the shape of a reflection render target.
// Only proven 2D uploads get an odd token. Aliases, resolves, cubes, views
// that span multiple images and all uncertain requests use an even token.
// The 512 MiB guest physical window is addressed in 4 KiB texture pages.
struct Lifetimes {
  std::array<uint64_t,2048> resolved{};
  uint64_t uploads=1, targets=2;
  bool enabled=true;
  static constexpr uint32_t page(uint32_t base) {return (base>>12)&0x1ffff;}
  void observe(uint32_t base) {
    auto p=page(base);
    auto bit=uint64_t{1}<<(p&63);
    auto& m=resolved[p>>6];
    if(!(m&bit)) {
      m|=bit;
      uploads+=2; // A previously ordinary address may change identity now.
    }
  }
  void changeTarget() {targets+=2;}
  void drop() {uploads+=2;targets+=2;}
  uint64_t stamp(uint32_t base, bool plain) const {
    unsigned p=page(base);
    return enabled && plain && p && !(resolved[p>>6]>>(p&63)&1) ? uploads : targets;
  }
  bool current(uint64_t stamp) const {return (stamp==uploads)|(stamp==targets);}
};

// Retain full 24-byte fetch equality. One additional candidate in the same
// set avoids repeatedly evicting two alternating scenery materials.
template<size_t Count>
struct Pairs {
  static_assert(Count>=2 && !(Count&(Count-1)));
  uint8_t last[Count/2]{};
  template<class Entry>
  Entry& find(std::array<Entry,Count>& entries,uint64_t hash,const uint32_t* fetch,bool& equal) {
    const uint32_t set=uint32_t(hash)&(Count/2-1);
    const uint8_t recent=last[set], other=recent^1;
    auto* pair=&entries[set*2];
    equal=!std::memcmp(pair[recent].fetch.data(),fetch,6*sizeof(uint32_t));
    if(equal) return pair[recent];
    equal=!std::memcmp(pair[other].fetch.data(),fetch,6*sizeof(uint32_t));
    last[set]=other;
    return pair[other];
  }
};
}
