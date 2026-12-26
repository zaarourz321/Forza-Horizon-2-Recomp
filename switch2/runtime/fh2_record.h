#pragma once
#include <vulkan/vulkan.h>
#include <chrono>
#include <cstring>
#include "fh2_channel.h"
#include "fh2_draw.h"

// One ordered stream of Vulkan calls for the existing primary buffer.
// The ring keeps all interpretation, state tracking and allocations. Only
// values go across this boundary, never stack, vector or guest pointers.
// Unusual paths and direct commands use the very same buffer after drain().
namespace fh2record {
struct alignas(64) Draw {
  enum Flag : uint32_t {
    Pipeline=1, Constants=2, Viewport=4, Scissor=8, Blend=16, Bias=32,
    Stencil=64, Vertices=128, Indices=256, Indexed=512
  };
  uint32_t mask,count,first;
  int32_t vertex;
  VkCommandBuffer cmd;
  VkPipeline pipeline;
  VkPipelineLayout layout;
  VkDescriptorSet set;
  uint32_t setIndex,offsets[3];
  VkBuffer index;
  VkIndexType type;
  uint32_t start,length;
  VkViewport view;
  VkRect2D rect;
  float blend[4],bias[3];
  uint32_t front,back,previous[2];
  bool valid;
  VkBuffer buffers[16];
  VkDeviceSize positions[16];

  template<class F> void replay(const F& fn) const {
    if(mask&Pipeline) fn.vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,pipeline);
    if(mask&Constants) fn.vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,
                                                   layout,setIndex,1,&set,3,offsets);
    if(mask&Viewport) fn.vkCmdSetViewport(cmd,0,1,&view);
    if(mask&Scissor) fn.vkCmdSetScissor(cmd,0,1,&rect);
    if(mask&Blend) fn.vkCmdSetBlendConstants(cmd,blend);
    if(mask&Bias) fn.vkCmdSetDepthBias(cmd,bias[0],bias[1],bias[2]);
    if(mask&Stencil) fh2draw::stencil(fn,cmd,front,back,valid,previous);
    if(mask&Vertices) fn.vkCmdBindVertexBuffers(cmd,start,length,buffers,positions);
    if(mask&Indices) fn.vkCmdBindIndexBuffer(cmd,index,0,type);
    if(mask&Indexed) fn.vkCmdDrawIndexed(cmd,count,1,first,vertex,0);
    else fn.vkCmdDraw(cmd,count,1,first,0);
  }
};
static_assert(sizeof(Draw)<=512);

struct Metrics {
  uint64_t draws=0,batches=0,drains=0,blocked=0,waitNS=0,largest=0,inlineTail=0;
};
struct Queue {
  Channel<Draw,128,4> channel;
  const void* dispatcher=nullptr;
  void (*sync)(const void*, const Draw&)=nullptr;
  Metrics total;
  uint32_t burst=0;
  bool enabled=false;
  template<class F, class Setup>
  bool start(const F& fn,Setup setup) {
    dispatcher=&fn;
    sync=[](const void* a,const Draw& d){d.replay(*static_cast<const F*>(a));};
    enabled=channel.start(setup,[f=&fn](const Draw& d){ d.replay(*f); });
    return enabled;
  }
  void drain() {
    if(!burst) return;
    if(burst>total.largest) total.largest=burst;
    burst=0;
    ++total.drains;
    const auto t=std::chrono::steady_clock::now();
    total.blocked+=channel.drainTail([this](const Draw& d) {
      sync(dispatcher,d);
      ++total.inlineTail;
    });
    total.waitNS+=std::chrono::duration_cast<std::chrono::nanoseconds>(
                            std::chrono::steady_clock::now()-t).count();
  }
  void stop() {
    drain();
    channel.finish();
    enabled=false;
  }
  Draw* begin(VkCommandBuffer cmd,bool eligible) {
    if(!enabled) return nullptr;
    if(!eligible) { drain(); return nullptr; }
    auto* d=channel.acquire();
    d->mask=0;
    d->cmd=cmd;
    return d;
  }
  void submit() {
    if(!burst++) ++total.batches;
    ++total.draws;
    channel.commit();
  }
};

// The synchronous path calls the driver directly. Conditions that need
// per-draw queries, non-UBO pushes or extended dynamic state never use a slot.
template<class F>
struct Writer {
  const F& fn;
  Queue& queue;
  Draw* d;
  Writer(const F& f,Queue& q,VkCommandBuffer cmd,bool eligible)
     :fn(f),queue(q),d(q.begin(cmd,eligible)) {}
  void vkCmdBindPipeline(VkCommandBuffer cb,VkPipelineBindPoint point,VkPipeline p) {
    if(!d) return fn.vkCmdBindPipeline(cb,point,p);
    d->mask|=Draw::Pipeline;
    d->pipeline=p;
  }
  void vkCmdBindDescriptorSets(VkCommandBuffer cb,VkPipelineBindPoint point,VkPipelineLayout layout,
                      uint32_t first,uint32_t count,const VkDescriptorSet* sets,
                      uint32_t n,const uint32_t* offsets) {
    if(!d) return fn.vkCmdBindDescriptorSets(cb,point,layout,first,count,sets,n,offsets);
    d->mask|=Draw::Constants;
    d->layout=layout;
    d->setIndex=first;
    d->set=*sets;
    std::memcpy(d->offsets,offsets,sizeof(d->offsets));
  }
  void vkCmdSetViewport(VkCommandBuffer cb,uint32_t start,uint32_t n,const VkViewport* v) {
    if(!d) return fn.vkCmdSetViewport(cb,start,n,v);
    d->mask|=Draw::Viewport;
    d->view=*v;
  }
  void vkCmdSetScissor(VkCommandBuffer cb,uint32_t start,uint32_t n,const VkRect2D* r) {
    if(!d) return fn.vkCmdSetScissor(cb,start,n,r);
    d->mask|=Draw::Scissor;
    d->rect=*r;
  }
  void vkCmdSetBlendConstants(VkCommandBuffer cb,const float* b) {
    if(!d) return fn.vkCmdSetBlendConstants(cb,b);
    d->mask|=Draw::Blend;
    std::memcpy(d->blend,b,sizeof(d->blend));
  }
  void vkCmdSetDepthBias(VkCommandBuffer cb,float a,float b,float c) {
    if(!d) return fn.vkCmdSetDepthBias(cb,a,b,c);
    d->mask|=Draw::Bias;
    d->bias[0]=a; d->bias[1]=b; d->bias[2]=c;
  }
  uint32_t stencil(VkCommandBuffer cb,uint32_t a,uint32_t b,bool valid,const uint32_t* old) {
    if(!d) return fh2draw::stencil(fn,cb,a,b,valid,old);
    d->mask|=Draw::Stencil;
    d->front=a; d->back=b; d->valid=valid;
    if(valid) std::memcpy(d->previous,old,sizeof(d->previous));
    const uint32_t x=valid?(a^old[0]):~0u, y=valid?(b^old[1]):~0u;
    uint32_t n=0;
    for(unsigned i=0;i<24;i+=8) {
      const uint32_t m=0xffu<<i;
      if((x|y)&m) n+=1+(((a^b)&m) && (x&m) && (y&m));
    }
    return n;
  }
  void vkCmdBindVertexBuffers(VkCommandBuffer cb,uint32_t start,uint32_t n,const VkBuffer* b,const VkDeviceSize* v) {
    if(!d) return fn.vkCmdBindVertexBuffers(cb,start,n,b,v);
    d->mask|=Draw::Vertices;
    d->start=start; d->length=n;
    std::memcpy(d->buffers,b,n*sizeof(*b));
    std::memcpy(d->positions,v,n*sizeof(*v));
  }
  void vkCmdBindIndexBuffer(VkCommandBuffer cb,VkBuffer buf,VkDeviceSize offset,VkIndexType type) {
    if(!d) return fn.vkCmdBindIndexBuffer(cb,buf,offset,type);
    d->mask|=Draw::Indices;
    d->index=buf; d->type=type;
  }
  void vkCmdDrawIndexed(VkCommandBuffer cb,uint32_t n,uint32_t instances,uint32_t first,int32_t add,uint32_t base) {
    if(!d) return fn.vkCmdDrawIndexed(cb,n,instances,first,add,base);
    d->mask|=Draw::Indexed;
    d->count=n; d->first=first; d->vertex=add;
    queue.submit();
  }
  void vkCmdDraw(VkCommandBuffer cb,uint32_t n,uint32_t instances,uint32_t first,uint32_t base) {
    if(!d) return fn.vkCmdDraw(cb,n,instances,first,base);
    d->count=n; d->first=first;
    queue.submit();
  }
};
} // namespace fh2record
