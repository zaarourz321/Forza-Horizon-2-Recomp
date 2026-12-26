#include <array>
#include <cassert>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <random>
#include <thread>
#include <unordered_set>
#include <unordered_map>
#include <vector>
#include "fh2_uniforms.h"
#include "pair.h"
using V=fast::CacheVerticesEntreFotogramas;
using I=fast::CacheIndicesEntreFotogramas;
using OldV=oldpath::CacheVerticesEntreFotogramas;
using OldI=oldpath::CacheIndicesEntreFotogramas;
template<class L,class R> void counts(L& l,R& r){
#define SAME(x) assert(l.x()==r.x())
  SAME(consultas);SAME(aciertos);SAME(bytes_ahorrados);SAME(copias);
  SAME(bytes_copiados);SAME(sucias);SAME(discrepancias);SAME(llenos);
  SAME(reciclados);SAME(volatiles);SAME(avisos);SAME(entradas);
#undef SAME
}
static void mixed(){
  V v;I i;OldV vo;OldI io;
  v.Configurar(10);vo.Configurar(10);i.Configurar(5);io.Configurar(5);
  std::mt19937 g(291);
  for(unsigned j=0;j<1300000;++j) {
    if(j%64==0){
      auto s=(j/64)%3;
      v.NuevaRanura(s);vo.NuevaRanura(s);i.NuevaRanura(s);io.NuevaRanura(s);
      counts(v,vo);counts(i,io);
    }
    const uint32_t n=(j%5==0?g()%5200:g()%138);
    const uint32_t addr=0x10000+n*65536+(n%8)*4;
    const uint32_t len=4096+(n%7)*4096;
    const uint32_t order=n%4;
    const uint64_t hash=j%113==48?0x4711u:n+1;
    if(j%17==13 || n<=2){
      const uint32_t a=addr+(g()%(len+480)),bytes=4+(g()%35)*512;
      V::EscrituraVigilada(&v,a,bytes,false);OldV::EscrituraVigilada(&vo,a,bytes,false);
      I::EscrituraVigilada(&i,a,bytes,false);OldI::EscrituraVigilada(&io,a,bytes,false);
    }
    uint64_t a0=0,b0=0;uint32_t t0=0,u0=0;
    assert(v.Admite(addr,len)==vo.Admite(addr,len));
    if(v.Admite(addr,len)){
      auto hit=vo.Buscar(addr,len,order,a0,hash);
      assert(v.Buscar(addr,len,order,b0,hash)==hit && a0==b0);
      if(!hit) {
        auto ready=vo.Reservar(len,12,a0,t0);
        assert(v.Reservar(len,12,b0,u0)==ready && t0==u0 && a0==b0);
        if(ready) {
          vo.Anotar(addr,len,order,a0,t0,n+1);v.Anotar(addr,len,order,b0,u0,n+1);
        }
      }
    }
    I::Clave k{addr,len/4,uint32_t(n&1),n%33,2,uint8_t(order),uint8_t(n&1)};
    OldI::Clave q{k.base,k.cuenta,k.indice_reinicio,k.desplazamiento,k.bytes_por_indice,k.orden,k.reinicio};
    assert(i.Admite(k)==io.Admite(q));
    if(i.Admite(k)){
      uint32_t a1=0,a2=0,b1=0,b2=0;uint64_t a3=0,b3=0;
      bool a4=false,b4=false;
      const bool hit=io.Buscar(q,a0,a1,a2,a4,hash,&a3);
      assert(i.Buscar(k,b0,b1,b2,b4,hash,&b3)==hit);
      assert(a0==b0 && a1==b1 && a2==b2 && a3==b3 && a4==b4);
      if(!hit) {
        auto ready=io.Reservar(len/2,a0,t0);
        assert(i.Reservar(len/2,b0,u0)==ready && t0==u0 && a0==b0);
        if(ready) {
          io.Anotar(q,a0,t0,n+1,n,n+27,true,n*17);i.Anotar(k,b0,u0,n+1,n,n+27,true,n*17);
        }
      }
    }
  }
  counts(v,vo);counts(i,io);
  printf("cache: 1300000 paired vertex/index requests, %llu/%llu hits, %llu/%llu recycled, %llu write notifications\n",
    (unsigned long long)v.aciertos(),(unsigned long long)i.aciertos(),(unsigned long long)v.reciclados(),
    (unsigned long long)i.reciclados(),(unsigned long long)v.avisos());
}
static void handoff(){
 V v;v.Configurar(12);v.NuevaRanura(0);
 std::atomic<unsigned> started{},done{};
 constexpr unsigned n=24000;
 auto send=[&](unsigned lane) {
   for(unsigned j=1;j<=n;++j){
     while(started.load(std::memory_order_acquire)<j)std::this_thread::yield();
     V::EscrituraVigilada(&v,0x10000+lane*0x8000+j%128,512,false);
     done.fetch_add(1,std::memory_order_release);
   }
 };
 std::thread a(send,0),b(send,1);
 for(unsigned j=1;j<=n;++j){
   uint64_t out=0;
   for(unsigned lane=0;lane<2;++lane){
     const unsigned addr=0x10000+lane*0x8000;
     v.Anotar(addr,4096,1,0,2*(j-1),0);
     assert(v.Buscar(addr,4096,1,out,0));
   }
   started.store(j,std::memory_order_release);
   while(done.load(std::memory_order_acquire)<j*2){
     v.Buscar(0x10000,4096,1,out,0);
     v.Buscar(0x18000,4096,1,out,0);
   }
   assert(!v.Buscar(0x10000,4096,1,out,0)&&!v.Buscar(0x18000,4096,1,out,0));
 }
 a.join();b.join();
 puts("cache: 48000 concurrent page invalidations observed after publication");
}
template<class VC> void bench(const char* name) {
 VC v; v.Configurar(40); v.NuevaRanura(0);
 for(unsigned k=0;k<512;++k)v.Anotar(0x10000u*(k+1),65536,1,65536ull*k,0,0);
 uint64_t sum=0;
 constexpr unsigned N=1800000;
 auto start=std::chrono::steady_clock::now();
 for(unsigned k=0;k<N;++k){
   if(k%193==0)VC::EscrituraVigilada(&v,0x13000000,4096,false);
   const unsigned addr=0x10000u*(1+((k*219)&511));
   uint64_t out=0;
   if(v.Admite(addr,65536)&&v.Buscar(addr,65536,1,out,0))sum+=out;
 }
 double dt=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-start).count();
 printf("%s %.2f ns/query sum=%llu\n",name,dt/N,(unsigned long long)sum);
 assert(v.aciertos()==N);
}
static void uniforms(){
 fh2draw::Uniforms<352> blocks{};
 uint32_t prev[352]{},orig[352]{};
 std::mt19937 g(88);
 for(unsigned i=0;i<165000;++i){
    auto& b=blocks.begin();
    std::memset(orig,0,sizeof(orig));
    if(i%3)for(unsigned j=0;j<84;++j){unsigned k=g()%352; b[k]=orig[k]=g();}
    assert(std::memcmp(orig,b,sizeof(b))==0);
    if(i%7==2)continue;
    bool again=!std::memcmp(prev,orig,sizeof(prev));
    assert(blocks.same()==again);
    if(i%61==3||!again){
      blocks.publish();std::memcpy(prev,orig,sizeof(prev));
    }
 }
 puts("uniforms: 165000 identical, changed, rejected and invalidated shader blocks passed");
}
int main(){mixed();handoff();uniforms();bench<OldV>("original");bench<V>("hinted");}
