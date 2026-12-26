#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <random>
#include <thread>
#include <vector>
struct PPCContext {
  union Reg { uint32_t u32; uint64_t u64; double f64; };
  Reg r4{},r5{},f1{},f2{},f3{};
};
#define REXLOG_INFO(...) ((void)0)
#define REXLOG_WARN(...) ((void)0)
#include "fh2_gamma.h"
using namespace fh2tone;
using RGB=std::array<uint8_t,fh2tone::size>;
static void set(uint8_t* p,unsigned u){p[0]=uint8_t(u>>8);p[1]=uint8_t(u);}
static unsigned get(const uint8_t* p){return unsigned(p[0])*256+p[1];}
static void exercise(unsigned seed) {
  std::mt19937 rng(seed);
  std::vector<uint8_t> memory(0x40000,0x57);
  auto* base=memory.data();
  auto* lut=base+0x20000;
  PPCContext pp{};
  pp.r4.u32=2;
  pp.r5.u32=4;
  pp.f1.f64=1;
  pp.f3.f64=-0.1;
  uint16_t x[128];
  for(auto& n:x)n=uint16_t(rng());
  x[0]=0;x[1]=1;x[2]=65534;x[3]=65535;
  for(unsigned frame=0;frame<10000;++frame) {
    RGB target,expected;
    target.fill(0x43);
    expected.fill(0x43);
    int change=frame<9?int(frame)*16384-65536:int(rng()%131071)-65535;
    if(change < -65535)change=-65535;
    if(change > 65535)change=65535;
    pp.f2.f64=double(change)/65535.0;
    Probe probe(base,pp);
    bool ok=probe.restore(target.data(),pp,uint32_t(change));
    if(!ok) {
      for(unsigned i=0;i<128;++i)probe.sample(i,x[i]);
      for(unsigned i=0;i<127;++i)for(unsigned k=0;k<3;++k)
        set(target.data()+512*k+i*4,saturate(x[i],uint32_t(change)));
      slopes(target.data());
    }
    probe.commit();
    assert(probe.restored==ok);
    for(unsigned k=0;k<3;++k){
      auto y=[&](unsigned i){return std::clamp(int(x[i])+change,0,65535);};
      for(unsigned i=0;i<127;++i) {
        auto* out=expected.data()+k*512+4*i;
        set(out,y(i));
        if(i<126)set(out+2,uint16_t(y(i+1)-y(i)));
      }
    }
    assert(target==expected);
    for(unsigned i=0;i<1024;++i)set(lut+2*i,rng()%1024);
    for(auto& v:target)v=uint8_t(rng());
    if(frame%3==1)std::copy_n(target.data(),508,target.data()+512);
    if(frame%4==2)std::copy_n(target.data(),508,target.data()+1024);
    if(frame%9==3){std::copy_n(target.data(),508,target.data()+512);target[1019]^=1;}
    std::copy(target.begin(),target.end(),base+0x10101);
    expected.fill(0x29);
    auto* result=base+0x11003;
    std::fill_n(result-1,fh2tone::size+2,uint8_t(0x29));
    assert(transform(base,0x10101,0x11003,0x20000));
    assert(result[-1]==0x29 && result[fh2tone::size]==0x29);
    for(unsigned c=0;c<3;++c)for(unsigned j=0;j<127;++j) {
      unsigned off=c*512+j*4;
      unsigned idx=get(target.data()+off)/64;
      unsigned last=std::min(1023u,idx+get(target.data()+off+2)/64);
      unsigned v=64*get(lut+2*idx);
      set(expected.data()+off,v);
      set(expected.data()+off+2,64*get(lut+2*last)-v);
    }
    assert(std::equal(expected.begin(),expected.end(),result));
    std::copy(expected.begin(),expected.end(),base+0x18000);
    assert(same(base,0x11003,0x18000));
    base[0x18000+frame%expected.size()]^=1;
    assert(!same(base,0x11003,0x18000));
  }
  assert(curves.hits>9960 && curves.checked>=18 && !curves.disabled);
  assert(!transform(base,0x11000,0x11006,0x20000));
  assert(!transform(base,0x11000,0x13000,0x12ffa));
  assert(!transform(base,0xfffffff0,0x11000,0x20000));
  assert(!transform(base,0x11000,0x13000,0xfffffff0));
  assert(!same(base,0,0x11000));
  RGB dummy{};
  auto miss=[&]() {Probe p(base,pp);return !p.restore(dummy.data(),pp,0);};
  pp.f2.f64=NAN; assert(miss()); pp.f2.f64=0;
  pp.f1.f64=INFINITY;assert(miss()); pp.f1.f64=1;
  pp.f3.f64=0.03;assert(miss()); pp.f3.f64=-0.1;
  pp.r5.u32=3;assert(miss());pp.r5.u32=4;
  curves.calls=12287;
  Probe verify(base,pp);
  assert(!verify.restore(dummy.data(),pp,0)&&verify.verify);
  for(unsigned i=0;i<128;++i)verify.sample(i,x[i]^(i==83));
  verify.commit();
  assert(curves.disabled && miss());
}
void changes(){
 std::mt19937 gen(7106);
 RGB input{},out{},target{};
 std::array<uint8_t,2048> lut{};
 Transform cache{};
 for(auto& x:input)x=uint8_t(gen());
 for(auto& x:lut)x=uint8_t(gen());
 auto check=[&](bool hit){
   out.fill(0x55);target=out;
   convert(input.data(),target.data(),lut.data());
   assert(cache.run(input.data(),out.data(),lut.data())==hit);
   assert(out==target);
 };
 check(false);
 for(auto& x:lut) { x^=17;check(false);check(true); }
 for(unsigned i=0;i<fh2tone::size;++i){
   input[i]^=123;
   check(i%512>=508);check(true);
 }
 puts("PASS changing every input byte and all 2048 lookup bytes, including identical adjacent requests");
}
int main(){
 changes();
 std::thread bg(exercise,1432);
 exercise(1537);bg.join();
 puts("color: 20000 original-domain brightness / RGB / LUT comparisons passed, thread-local invalidation and alias guards passed");
}
