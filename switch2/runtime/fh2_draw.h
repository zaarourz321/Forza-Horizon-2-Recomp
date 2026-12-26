#pragma once
#include <cstdint>
#include <cstddef>

// These helpers are independent of the driver. Every decision depends only
// on the current command buffer's recorded state, never on a previous frame.
namespace fh2draw {
// The upload ring and long-lived geometry pool are distinct allocations.
// Offsets are relative to the bound buffer. Check the logical and physical
// limits without relying on unsigned addition that could wrap.
constexpr bool fits(uint64_t pos,uint64_t bytes,uint64_t logical,uint64_t actual) {
  const auto limit=logical<actual?logical:actual;
  return pos<=limit && bytes<=limit-pos;
}
struct Span {
  uint32_t first;
  uint32_t count;
};
template<class Buffer, class Offset>
inline Span changed(uint32_t n, const Buffer* buffers, const Offset* offsets,
                    uint32_t& valid, Buffer* oldBuffers, Offset* oldOffsets) {
  // Bind a single contiguous slice. A shorter declaration does not unbind
  // its unused tail. Invalidation is explicit at every buffer/slot switch.
  uint32_t first=0, end=n;
  const auto same=[&](uint32_t i) {
    return i<valid && buffers[i]==oldBuffers[i] && offsets[i]==oldOffsets[i];
  };
  while(first<n && same(first)) ++first;
  if(first==n) return {n,0};
  while(end>first+1 && same(end-1)) --end;
  for(uint32_t i=first;i<end;++i) {
    oldBuffers[i]=buffers[i];
    oldOffsets[i]=offsets[i];
  }
  if(n>valid) valid=n;
  return {first,end-first};
}

// Vulkan face bits. Submit one command when identical front/back values are
// required and skip channels that have not changed. The high byte is unused.
template<uint32_t shift, class Fn, class Cmd>
inline uint32_t aspect(Fn fn, Cmd cmd, uint32_t front,uint32_t back,
                       uint32_t dirtyFront,uint32_t dirtyBack) {
  constexpr auto mask=uint32_t{0xff}<<shift;
  if(!((dirtyFront|dirtyBack)&mask)) return 0;
  const auto a=(front>>shift)&255u,b=(back>>shift)&255u;
  if(a==b) {fn(cmd,3u,a); return 1;}
  const bool f=dirtyFront&mask, g=dirtyBack&mask;
  if(f) fn(cmd,1u,a);
  if(g) fn(cmd,2u,b);
  return uint32_t(f)+uint32_t(g);
}
template<class Driver,class Cmd>
inline uint32_t stencil(Driver& d, Cmd cmd, uint32_t front, uint32_t back,
                        bool valid=false, const uint32_t* old=nullptr) {
  const uint32_t df=valid?(front^old[0]):~0u, db=valid?(back^old[1]):~0u;
  uint32_t n=aspect<0>(d.vkCmdSetStencilReference,cmd,front,back,df,db);
  n+=aspect<8>(d.vkCmdSetStencilCompareMask,cmd,front,back,df,db);
  n+=aspect<16>(d.vkCmdSetStencilWriteMask,cmd,front,back,df,db);
  return n;
}
} // namespace fh2draw
