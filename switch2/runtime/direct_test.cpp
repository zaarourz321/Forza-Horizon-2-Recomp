// Linux host, with the same C interface and memory backend as the NRO.
#include "guest_memory_switch.h"
#include "fh2_memory.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <vector>
#include <thread>
#include <atomic>
#include <cstdlib>
#include <new>
namespace fh2mem {
unsigned char watched[pages]{};
std::atomic<unsigned> calls{};
void notify(uint32_t page) {
  assert(page<pages);
  if (__atomic_exchange_n(watched+page,0,__ATOMIC_ACQ_REL)) ++calls;
}
}
extern "C" void FH2BootEvent(const char* s) {puts(s);}
using namespace fh2mem;
int main() {
  assert(!RexGmInit(0x1000));
  const auto n=bytes+4096;
  auto *b=RexGmInit(n);
  assert(b && !((uintptr_t)b&65535) && RexGmSize()==n);
  assert(RexGmInit(n)==b);
  assert(!RexGmInit(n+4096));
  // Sample both ends of every virtual page, both sides of the biased
  // wrap, and every physical store path before any watches are armed.
  for (uint32_t page=0;page<0x100000;++page) {
    for (uint32_t byte : {0u,1u,4095u}) {
      const uint32_t a=(page<<12)|byte;
      const auto ref=canonical(a);
      assert(ref<bytes && offset(a)==ref);
      assert(store<1>(b,a)==b+ref && store<16>(b,a)==b+ref);
    }
  }
  assert(calls==0 && offset(0xfffff000u)==physical && offset(0xffffefffu)==bytes-1);
  puts("Passed all 1048576 virtual page boundaries and 1/16-byte stores");
  for (size_t a : {0ull,0x40000000ull,0x7f000000ull,0x80000000ull,0x90000000ull,
                   0xa0000000ull,0xc0000000ull,0xe0000000ull,0x100000000ull}) {
    size_t mapped=99;
    const size_t expected=a>=physical ? a:offset(a);
    assert(RexGmWindowToOffset(uintptr_t(b)+a,&mapped) && mapped==expected);
    assert(RexGmAddView(b+a,expected,4096));
  }
  assert(!RexGmAddView(b+n,0,4096));
  assert(!RexGmCommit(n-1,2,REX_GM_WRITE));
  assert(!RexGmCommit(size_t(-1),2,REX_GM_WRITE));
  assert(!RexGmProtect(b+n-5,20,REX_GM_READ,nullptr));
  assert(!RexGmShadowFor(uintptr_t(b)+0xc0000000ull));
  assert(RexGmCommit(physical,0x1000000,REX_GM_WRITE));
  assert(RexGmCommit(physical,0x1000000,REX_GM_WRITE));
  assert(RexGmCommittedBytes()==0x1000000);
  assert(RexGmShadowFor(uintptr_t(b)+0xe0000000ull)==b+physical+4096);
  assert(RexGmCommit(0x80000000,0x40000,REX_GM_WRITE));
  uint32_t tmp=0x383f6e2a;
  std::memcpy(store<4>(b,0x8000001c),&tmp,4);
  assert(!std::memcmp(b+offset(0x9000001c),&tmp,4));
  size_t len=8192;
  RexGmAccess access;
  assert(RexGmProtect(b+physical,4096,REX_GM_READ,&access) && access==REX_GM_WRITE);
  assert(RexGmQueryProtect(b+physical,&len,&access) && access==REX_GM_READ && len==4096);
  assert(RexGmProtect(b+physical,4096,REX_GM_WRITE,&access));
  for (uint32_t pa=0;pa<0x20000000;pa+=4096) {
    uint8_t* p=store<1>(b,0xc0000000u+pa);
    *p=(pa>>12)%251;
    assert(p==b+physical+pa && p==b+offset(0xa0000000u+pa));
    if (pa>=4096 && pa<0x1fd01000u) assert(*p==b[offset(0xe0000000u+pa-4096)]);
    if (pa<0x1000000u) assert(p==b+offset(0x7f000000u+pa));
  }
  for (uint32_t a : {0x10000u,0x40001234u,0x7effffffu,0x8fffffffu}) assert(offset(a)==a);
  watched[0]=watched[1]=1;
  store<8>(b,0xc0000fff);
  assert(calls==2);
  watched[1]=1;
  std::vector<std::thread> threads;
  for (int t=0;t<6;t++) threads.emplace_back([b]{for (int i=0;i<20000;i++)store<4>(b,0xe0000000u);});
  for (auto& t:threads) t.join();
  assert(calls==3);
  assert(RexGmDecommit(physical,4096));
  assert(!RexGmShadowFor(uintptr_t(b)+0xa0000000ull));
  RexGmShutdown();
  assert(!RexGmBase() && !RexGmSize());
  puts("Passed all 131072 physical page aliases, header, boundaries, watch notifications and teardown");
}
