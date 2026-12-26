#include "fh2_draw.h"
#include "fh2_warm.h"
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <random>
#include <thread>
#include <vector>
struct Commands {
  uint32_t face[2], writes;
  static void word(Commands* c,uint32_t f,uint32_t v,int shift) {
    assert(v<=255 && f && f<=3);
    for(int i=0;i<2;++i) if(f&(1u<<i))
      c->face[i]=(c->face[i]&~(255u<<shift))|(v<<shift);
    ++c->writes;
  }
  static void vkCmdSetStencilReference(Commands* c,uint32_t f,uint32_t v){word(c,f,v,0);}
  static void vkCmdSetStencilCompareMask(Commands* c,uint32_t f,uint32_t v){word(c,f,v,8);}
  static void vkCmdSetStencilWriteMask(Commands* c,uint32_t f,uint32_t v){word(c,f,v,16);}
};
static void state() {
  std::mt19937 rng(30123);
  Commands hw{};
  uint32_t stencil[2]{}, valid=0;
  std::array<uint64_t,16> oldB{},oldO{},requestedB{},requestedO{},realB{},realO{};
  uint32_t cheap=0,full=0;
  for(unsigned k=0;k<500000;++k) {
    const bool reset=k%127==0;
    uint32_t front=k%3==1?(stencil[0]&~255u)|(rng()&255):rng();
    uint32_t back=k%2?front:k%3?stencil[1]:rng();
    if(k%7==3){front=stencil[0];back=stencil[1];}
    if(reset){hw.face[0]=hw.face[1]=0xa5a5a5a5;valid=0;realB.fill(1234);realO.fill(0xffffffffu);}
    hw.writes=0;
    const auto emitted=fh2draw::stencil(hw,&hw,front,back,!reset,stencil);
    assert(emitted==hw.writes && emitted<=6);
    assert(((hw.face[0]^front)&0xffffffu)==0 && ((hw.face[1]^back)&0xffffffu)==0);
    if(!reset && front==stencil[0] && back==stencil[1])assert(!emitted);
    if(front==back)assert(emitted<=3);
    stencil[0]=front;stencil[1]=back;
    const unsigned n=k%4==0?1U:unsigned(rng()%17);
    const auto slot=rng()%16;
    requestedB[slot]=rng()%6;
    requestedO[slot]=rng()&0xfffc;
    const auto s=fh2draw::changed(n,requestedB.data(),requestedO.data(),valid,oldB.data(),oldO.data());
    assert(s.first+s.count<=n && valid>=n && valid<=16);
    for(unsigned i=s.first;i<s.first+s.count;++i) {
      realB[i]=requestedB[i];
      realO[i]=requestedO[i];
    }
    assert(std::equal(requestedB.begin(),requestedB.begin()+n,realB.begin()));
    assert(std::equal(requestedO.begin(),requestedO.begin()+n,realO.begin()));
    cheap+=s.count;
    full+=n;
  }
  assert(cheap<full);
  std::puts("PASS: 500000 command-state transitions including reset, stencil, multi-stream and base-zero");
}
struct Key {uint32_t vs,ps,topology,sample;};
struct Attr {uint32_t ubicacion,enlace,formato,offset;};
struct Stride {uint32_t zancada;};
struct Record {
  static constexpr unsigned kMaxAtributos=2,kMaxEnlaces=1;
  Key clave;
  unsigned huella_vs,huella_ps,n_atributos,n_enlaces;
  Attr atributos[kMaxAtributos];
  uint32_t zancadas[kMaxEnlaces];
};
struct Shader {unsigned huella;};
struct Program {Shader* shader;};
struct Request { Program *vs,*ps; };
struct Input { std::vector<Attr> atributos; std::vector<Stride> enlaces; };
static void validation(){
  Shader vs{123},ps{456};
  Program a{&vs},b{&ps};
  Request p{&a,&b};
  Key key{5,6,3,1};
  Input in{{{1,0,10,0},{2,0,11,4}},{{16}}};
  Record rec{key,123,456,2,1,{{1,0,10,0},{2,0,11,4}},{16}};
  auto good=[&]{return fh2draw::compatible(key,rec,in,p);};
  assert(good());
  ++vs.huella; assert(!good());--vs.huella;
  ++ps.huella; assert(!good());--ps.huella;
  ++key.sample;assert(!good());--key.sample;
  ++rec.atributos[1].formato;assert(!good());--rec.atributos[1].formato;
  ++in.enlaces[0].zancada;assert(!good());--in.enlaces[0].zancada;
  ++rec.n_enlaces;assert(!good());--rec.n_enlaces;
  p.ps=nullptr;assert(!good());
  key.ps=rec.clave.ps=0;assert(good());
  p.vs=nullptr;assert(!good());
  std::puts("PASS: shader identity, pipeline key, vertex format, stride, sample count and depth-only checks");
}
static void warm(){
  fh2draw::Ready<unsigned,96> slots;
  assert(!slots.publish(0,1)&&!slots.take(0));
  slots.init(101);
  for(unsigned i=0;i<96;++i)assert(slots.publish(i,i+1));
  assert(!slots.publish(99,100)&&slots.count()==96);
  assert(slots.take(5)==6);
  assert(!slots.publish(8,10)&&slots.take(8)==9);
  assert(!slots.publish(5,6)&&slots.publish(99,100));
  unsigned destroyed=0;
  slots.clear([&](auto v){assert(v!=0);++destroyed;});
  assert(destroyed==95 && !slots.count());
  constexpr size_t n=4096;
  for(int trial=0;trial<100;++trial) {
    slots.init(n);
    std::vector<unsigned> released(n+1),owned(n+1),remaining(n+1);
    std::thread producer([&]{
      for(unsigned i=0;i<n;++i) {
        if((i+trial)%42==1) std::this_thread::yield();
        if(!slots.publish(i,i+1))++released[i+1];
      }
    });
    for(unsigned i=0;i<n;++i) {
      if((i+trial)%5==0)continue;
      if((i+trial)%31==0)std::this_thread::yield();
      if(auto v=slots.take(i)){assert(v==i+1); ++owned[v];}
      assert(slots.take(i)==0);
    }
    producer.join();
    assert(slots.count()<=96);
    slots.clear([&](unsigned v){++remaining[v];});
    assert(!slots.count());
    for(unsigned i=1;i<=n;++i)assert(released[i]+owned[i]+remaining[i]==1);
  }
  std::puts("PASS: 409600 concurrent pipeline handoffs, bounded ownership, missed and late requests, teardown");
}
int main(){
  static_assert(fh2draw::fits(81788952,337568,192u<<20,192u<<20));
  static_assert(!fh2draw::fits(81788952,337568,64u<<20,192u<<20));
  static_assert(!fh2draw::fits(81788952,337568,192u<<20,64u<<20));
  static_assert(!fh2draw::fits(~uint64_t(0)-15,32,~uint64_t(0),~uint64_t(0)));
  static_assert(fh2draw::fits(128,128,256,512));
  state();validation();warm();
}
