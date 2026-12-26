#include "fh2_materials.h"
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <random>
struct Slot {
    std::array<uint32_t,6> fetch{};
    unsigned ranura=1,monton=0;
    uint64_t generacion{},fotograma{},valido_hasta{};
};
using namespace fh2sampler;
int main() {
  Lifetimes life{};
  const auto start=life.stamp(0x42123000,true);
  assert(start==life.uploads);
  assert(life.stamp(0,false)==life.targets && life.stamp(0x40000000,true)==life.targets);
  assert(life.stamp(0x02123000,false)==life.targets);
  life.changeTarget();
  assert(life.current(start));
  life.observe(0xe2123000);
  assert(!life.current(start));
  assert(life.stamp(0x02123001,true)==life.targets);
  uint64_t next=life.uploads;
  life.observe(0x42123000);
  assert(next==life.uploads);
  for (unsigned j=0;j<(1u<<17);++j) {
    auto t=life.stamp(j<<12,true);
    if(j && j!=0x2123) assert(t==life.uploads);
    life.observe((j<<12)|0xc0000000u);
    assert(life.stamp(j<<12,true)==life.targets);
  }
  life={};
  std::array<Slot,8> ways{};
  Pairs<8> set{};
  for (uint32_t i=0;i<10000;++i) {
    uint32_t key[6]{0,1,2,3,4,i%2};
    bool same=false;
    auto& o=set.find(ways,4,key,same);
    assert((i>=2)==same);
    if(!same) std::copy_n(key,6,o.fetch.data());
  }
  std::array<Slot,16> slots{};
  std::array<uint32_t,96> regs{};
  std::array<uint32_t,352> src{},dst{};
  std::mt19937 rng(5489u);
  fh2material::Cache c{};
  for(unsigned k=1;k<65536;++k) {
    const unsigned frame=k*3, mask=k;
    for(auto& i:regs)i=rng();
    for(auto& i:src)i=rng();
    unsigned idx=std::countr_zero(mask);
    for(unsigned j=0;j<16;++j) {
      Slot& e=slots[j];
      std::copy_n(regs.data()+6*j,6,e.fetch.data());
      e.ranura=j+1;e.monton=0;e.fotograma=frame-1;e.valido_hasta=frame;
      e.generacion=(j==idx && k%2)?life.targets:life.uploads;
    }
    auto& slot=slots[idx];
    auto read=[&]{return c.find(&slots,k,frame,mask,regs.data(),life);};
    auto save=[&]{c.remember(&slots,k,frame,mask,regs.data(),life,slots,src.data(),k%2);};
    assert(!read());
    slot.monton=2;save();assert(!read());slot.monton=0;
    --slot.valido_hasta;save();assert(!read());++slot.valido_hasta;
    slot.fotograma=UINT64_MAX;save();assert(!read());slot.fotograma=frame;
    slot.ranura=0;save();assert(!read());slot.ranura=1;
    slot.fetch[4]^=1;save();assert(!read());slot.fetch[4]^=1;
    slot.generacion+=2;save();assert(!read());slot.generacion-=2;
    save();
    const auto* e=read();
    assert(e && e->reflection==bool(k%2));
    assert(!c.find(&regs,k,frame,mask,regs.data(),life));
    assert(!c.find(&slots,k,frame+1,mask,regs.data(),life));
    assert(!c.find(&slots,k,frame,mask^1,regs.data(),life));
    dst.fill(0x12345678);
    e->value.restore(dst.data());
    for(unsigned i=0;i<dst.size();++i)
      assert(dst[i]==((i<64||(90<=i && i<122)||(288<=i && i<304))?src[i]:0x12345678));
    for(unsigned j=0;j<regs.size();++j) {
      regs[j]^=1u<<(k%32);
      assert(bool(read())==!(mask&(1u<<(j/6))));
      regs[j]^=1u<<(k%32);
    }
    life.changeTarget();assert(bool(read())==!(k&1));
    if(k%4==0)c.invalidate();else life.drop();
    assert(!read());
  }
  std::puts("PASS: all 131072 texture pages, 65535 shader masks, 6291360 fetch mutations, frame expiry, aliases and cube fallback");
}
