#include "fh2_record.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <functional>
#include <random>
#include <vector>

using namespace fh2record;
using u=uint32_t;
using u64=uint64_t;
using CB=VkCommandBuffer;
template<class T> static T handle(u h) { return (T)(uintptr_t)(h|1u); }

// The driver logs all arguments in order, including the backing data of all
// arrays. Its call trace must be identical with arbitrary ownership changes.
struct Mock {
  mutable u64 hash=1234,commands=0,draws=0;
  template<class T> void val(T v) const {
    auto b=reinterpret_cast<const unsigned char*>(&v);
    for(unsigned i=0;i<sizeof(T);++i) hash=(hash^b[i])*1099511628211ull;
  }
  template<class... Ts> void log(u op,Ts... vs) const {
    ++commands;
    val(op);
    (val(vs),...);
  }
  void vkCmdBindPipeline(CB c,VkPipelineBindPoint p,VkPipeline a) const { log(1,c,p,a); }
  void vkCmdBindDescriptorSets(CB c,VkPipelineBindPoint p,VkPipelineLayout l,u first,u n,
                                 const VkDescriptorSet* set,u k,const u* off) const {
    log(2,c,p,l,first,n,*set,k,off[0],off[1],off[2]);
  }
  void vkCmdSetViewport(CB c,u f,u n,const VkViewport* v) const { log(3,c,f,n,*v); }
  void vkCmdSetScissor(CB c,u f,u n,const VkRect2D* v) const { log(4,c,f,n,*v); }
  void vkCmdSetBlendConstants(CB c,const float* b) const { log(5,c,b[0],b[1],b[2],b[3]); }
  void vkCmdSetDepthBias(CB c,float x,float y,float z) const { log(6,c,x,y,z); }
  std::function<void(CB,u,u)> vkCmdSetStencilReference=[this](CB c,u a,u b){log(7,c,a,b);};
  std::function<void(CB,u,u)> vkCmdSetStencilCompareMask=[this](CB c,u a,u b){log(8,c,a,b);};
  std::function<void(CB,u,u)> vkCmdSetStencilWriteMask=[this](CB c,u a,u b){log(9,c,a,b);};
  void vkCmdBindVertexBuffers(CB c,u f,u n,const VkBuffer* b,const VkDeviceSize* offsets) const {
    log(10,c,f,n);
    for(u i=0;i<n;++i) { val(b[i]);val(offsets[i]); }
  }
  void vkCmdBindIndexBuffer(CB c,VkBuffer b,VkDeviceSize s,VkIndexType t) const { log(11,c,b,s,t); }
  void vkCmdDrawIndexed(CB c,u n,u instances,u f,int32_t v,u base) const {
    log(12,c,n,instances,f,v,base);
    ++draws;
  }
  void vkCmdDraw(CB c,u n,u instances,u f,u base) const {
    log(13,c,n,instances,f,base);
    ++draws;
  }
};

static void issue(Mock& m,Queue& q,u seed,bool eligible) {
  CB cb=handle<CB>(seed>>10);
  Writer f(m,q,cb,eligible);
  if(seed&1) f.vkCmdBindPipeline(cb,VK_PIPELINE_BIND_POINT_GRAPHICS,handle<VkPipeline>(seed));
  if(seed&2) {
    u offsets[]={seed,seed*7,seed*67};
    auto set=handle<VkDescriptorSet>(seed);
    f.vkCmdBindDescriptorSets(cb,VK_PIPELINE_BIND_POINT_GRAPHICS,handle<VkPipelineLayout>(seed),4,1,&set,3,offsets);
    offsets[0]=0;
  }
  if(seed&4) {
    VkViewport viewport={0.0f,float(seed),-3.f,720.f,0.f,1.f};
    f.vkCmdSetViewport(cb,0,1,&viewport);
  }
  if(seed&8) {
    VkRect2D r={{int(seed),0},{1280,seed}};
    f.vkCmdSetScissor(cb,0,1,&r);
  }
  if(seed&16) {
    float v[]={float(seed),1.f,3.f,0.f};
    f.vkCmdSetBlendConstants(cb,v);
  }
  if(seed&32) f.vkCmdSetDepthBias(cb,float(seed),0.f,-1.25f);
  if(seed&64) {
    const u old[]={seed^0x32000,0xadcefab3};
    f.stencil(cb,seed,seed&(seed&128?UINT32_MAX:0x01ff05),seed&256,old);
  }
  if(seed&512) {
    auto start=seed%8, n=1+((seed>>12)%(16-start));
    VkBuffer buf[16]; VkDeviceSize pos[16];
    for(u i=0;i<n;++i) { buf[i]=handle<VkBuffer>(seed+i*2); pos[i]=u64(seed)*8+i; }
    f.vkCmdBindVertexBuffers(cb,start,n,buf,pos);
  }
  if(seed&1024) f.vkCmdBindIndexBuffer(cb,handle<VkBuffer>(seed),0,
                        seed&2048?VK_INDEX_TYPE_UINT32:VK_INDEX_TYPE_UINT16);
  if(seed&4096) f.vkCmdDrawIndexed(cb,seed,1,seed*3,-int32_t(seed>>1),0);
  else f.vkCmdDraw(cb,seed,1,seed*3,0);
}

int main() {
  std::mt19937 gen(13);
  Mock direct,parallel;
  Queue a,b;
  for(u trial=0;trial<10;++trial) {
    assert(b.start(parallel,[]{}));
    for(u i=0;i<50000;++i) {
      u k=gen();
      issue(direct,a,k,false);
      issue(parallel,b,k,(k%61)!=0);
      if((k>>16)%371==0) {
        b.drain();
        direct.log(0,k); parallel.log(0,k);
        assert(direct.hash==parallel.hash);
      }
    }
    b.stop();
    assert(direct.hash==parallel.hash && direct.commands==parallel.commands && direct.draws==parallel.draws);
    assert(b.total.draws>40000 && b.total.batches==b.total.drains);
  }
  Channel<u,4> handoff;
  u n=0,boots=0;
  for(u run=0;run<20;++run) {
    assert(handoff.start([&]{++boots;},[&](u x){assert(x==n);++n;},Sequence::mask-33));
    u sent=n;
    for(u i=0;i<16000;++i) {
      *handoff.acquire()=sent++;
      handoff.commit();
      if(i%977==0) { handoff.drain(); assert(n==sent); }
    }
    handoff.finish();
    assert(n==sent && boots==run+1);
  }
  Channel<u,32,4> partial;
  u expected=0,tail=0;
  for (u cycle=0;cycle<12;++cycle) {
    auto consume=[&](u x) { assert(x==expected); ++expected; };
    assert(partial.start([]{},consume,Sequence::mask-64));
    u sent=expected;
    for(u i=1;i<900;++i) {
      for(u j=0;j<(i%80);++j) {
        *partial.acquire()=sent++;
        partial.commit();
      }
      if(i%12==0)partial.drain();
      else partial.drainTail([&](u x){consume(x); ++tail;});
      assert(expected==sent && !partial.pending());
    }
    *partial.acquire()=sent++;
    partial.commit();
    partial.finish();
    assert(expected==sent);
  }
  assert(tail>=36 && b.total.inlineTail>0 && expected>400000);
  std::printf("Grouped ring: %u transfers and %u local tail commands.\n",expected,tail);
  std::printf("Matched %llu driver calls / %llu draws (%llu queued). "
              "Verified %u ring wrap and shutdown transfers.\n",
              (unsigned long long)direct.commands,(unsigned long long)direct.draws,
              (unsigned long long)b.total.draws,n);
}
