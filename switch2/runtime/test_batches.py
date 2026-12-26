"""Replay the actual SDK command writer and decoder against a recording Vulkan stub."""
import os
from pathlib import Path
import sys, re, tempfile, subprocess
r=Path(__file__).parent
def test(prefix,optimized):
    root=Path(prefix)/'sdk'
    h=(root/'include/rex/graphics/vulkan/deferred_command_buffer.h').read_text()
    c=(root/'src/graphics/vulkan/deferred_command_buffer.cpp').read_text()
    def strip(src):return src[src.index('namespace rex::graphics::vulkan {'):]
    h,c=strip(h),strip(c)
    used=['BindIndexBuffer','DrawIndexed','BindDescriptorSets','BeginRenderPass','EndRenderPass',
          'SetScissor','Draw','PipelineBarrier']
    unused=set(re.findall(r'dfn\.vkCmd(\w+)',c))-set(used)
    code=r"""
#include <cassert>
#include <cstdio>
#include <random>
#include <cstring>
#include <cstdint>
#include <cstddef>
#include <vector>
#include <vulkan/vulkan.h>
#include <fh2_batch.h>
#define assert_null(x) assert((x)==nullptr)
#define assert_unhandled_case(x) assert(false)
namespace rex {
constexpr size_t align(size_t n,size_t a) {return (n+a-1)&~(a-1);}
}
namespace ui::vulkan {
struct VulkanDevice {
struct Functions {
""" + ''.join('void vkCmd'+n+'(...)const{assert(false);}\n' for n in sorted(unused)) + r"""
  struct Mesh {VkBuffer buffer; uint64_t byte; uint32_t count; VkIndexType format;};
  std::vector<Mesh> expected;
  mutable uint32_t draws=0,bindings=0,total=0,sets=0,plain=0,barriers=0;
  mutable VkBuffer current{};
  mutable VkDeviceSize offset{};
  mutable VkIndexType type{};
  mutable bool open=false;
  void vkCmdBeginRenderPass(VkCommandBuffer, const VkRenderPassBeginInfo* info,VkSubpassContents) const {
    assert(!open && info->renderArea.extent.width==1280 && info->renderArea.extent.height==720);
    assert(info->clearValueCount==1 && info->pClearValues[0].color.uint32[2]==0xaabbccdd);
    open=true;
  }
  void vkCmdEndRenderPass(VkCommandBuffer) const {assert(open);open=false;}
  void vkCmdBindIndexBuffer(VkCommandBuffer,VkBuffer buf,VkDeviceSize off,VkIndexType fmt) const {
    assert(open);current=buf;offset=off;type=fmt;++bindings;
  }
  void vkCmdDrawIndexed(VkCommandBuffer,uint32_t n,uint32_t instances,uint32_t first,int32_t base,uint32_t start) const {
    assert(open && instances==1 && !base && !start && draws<expected.size());
    const auto& m=expected[draws++];
    assert(type==m.format && m.buffer==current && n==m.count);
    assert(offset+uint64_t(first)*(type==VK_INDEX_TYPE_UINT16 ? 2 : 4)==m.byte);
    total++;
  }
  void vkCmdSetScissor(VkCommandBuffer,uint32_t start,uint32_t n,const VkRect2D* rect) const {
    assert(open && start==0 && n==1 && rect->offset.x==int(draws%20) && rect->extent.width==960);
  }
  void vkCmdDraw(VkCommandBuffer,uint32_t n,uint32_t instances,uint32_t first,uint32_t start) const {
    assert(open && n==3 && instances==1 && !first && !start); ++plain;
  }
  void vkCmdBindDescriptorSets(VkCommandBuffer,VkPipelineBindPoint point,VkPipelineLayout,uint32_t,
                               uint32_t count,const VkDescriptorSet* desc,uint32_t dynamic,const uint32_t* offsets) const {
    assert(open && point==VK_PIPELINE_BIND_POINT_GRAPHICS);
    assert(count==draws%4+1 && dynamic==draws%3);
    for(uint32_t i=0;i<count;i++)assert(uintptr_t(desc[i])==draws+i+1);
    for(uint32_t i=0;i<dynamic;i++)assert(offsets[i]==draws+i+7);
    ++sets;
  }
  void vkCmdPipelineBarrier(VkCommandBuffer,VkPipelineStageFlags,VkPipelineStageFlags,
         VkDependencyFlags,uint32_t n,const VkMemoryBarrier* mb,
         uint32_t bn,const VkBufferMemoryBarrier*,uint32_t im,const VkImageMemoryBarrier*)const {
    assert(!open && n==1 && !bn && !im && mb && mb->srcAccessMask==VK_ACCESS_SHADER_WRITE_BIT);
    ++barriers;
  }
};
Functions api;
const Functions& functions()const{return api;}
};
}
namespace rex::graphics::vulkan {
class VulkanCommandProcessor {
 public:
  ui::vulkan::VulkanDevice d;
  const ui::vulkan::VulkanDevice* GetVulkanDevice()const{return &d;}
};
}
""" + h + '\n' + c + r"""
int main(){
  using namespace rex::graphics::vulkan;
  VulkanCommandProcessor cp;
  auto& v=cp.d.api;
  DeferredCommandBuffer cb(cp,16);
  std::mt19937 rnd(37);
  unsigned plain=0;
  for (unsigned round=0;round<72;++round) {
    cb.Reset();v.current=nullptr;v.expected.clear();v.draws=0;
    if (round==10) {cb.Execute(nullptr);assert(!v.draws);continue;}
    VkMemoryBarrier barrier={};barrier.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;
    cb.CmdVkPipelineBarrier(0,0,0,1,&barrier,0,nullptr,0,nullptr);
    VkRenderPassBeginInfo info={};
    VkClearValue clear={};clear.color.uint32[2]=0xaabbccdd;
    info.clearValueCount=1;info.pClearValues=&clear;info.renderArea.extent={1280,720};
    cb.CmdVkBeginRenderPass(&info,VK_SUBPASS_CONTENTS_INLINE);
    unsigned objects=(round%3==1 ? 1 : round%3==2 ? 197 : 4200);
    for(unsigned i=0;i<objects;++i) {
      const unsigned stride=(i/29+round)%2 ? 2 : 4;
      const VkIndexType type=stride==2 ? VK_INDEX_TYPE_UINT16 : VK_INDEX_TYPE_UINT32;
      VkBuffer buf=reinterpret_cast<VkBuffer>(uintptr_t((i/11)%4+1));
      const uint32_t count=3*(rnd()%4000+1);
      uint64_t offset=(i%51 ? uint64_t(rnd()&0x03ffffffu) : uint64_t(0xffffffffu))*stride;
      v.expected.push_back({buf,offset,count,type});
      VkDescriptorSet sets[4];uint32_t offsets[2];
      for(unsigned j=0;j<4;++j)sets[j]=reinterpret_cast<VkDescriptorSet>(uintptr_t(i+j+1));
      for(unsigned j=0;j<2;++j)offsets[j]=i+j+7;
      cb.CmdVkBindDescriptorSets(VK_PIPELINE_BIND_POINT_GRAPHICS,nullptr,0,i%4+1,sets,i%3,offsets);
      VkRect2D scissor={{int(i%20),0},{960,720}};
      cb.CmdVkSetScissor(0,1,&scissor);
      if (!(i%7)) { cb.CmdVkDraw(3,1,0,0); ++plain; }
      uint32_t first=0;
#if TEST_NEW
      first=fh2batch::Indices<VkBuffer,VkIndexType>::first(offset,stride,count);
#endif
      cb.CmdVkBindIndexBuffer(buf,offset,type);
      cb.CmdVkDrawIndexed(count,1,first,0,0);
    }
    cb.CmdVkEndRenderPass();
    cb.Execute(nullptr);
    assert(!v.open && v.draws==objects && v.sets==v.total && plain==v.plain);
  }
  assert(v.barriers==71);
  std::printf("%u %u %u %u\n",v.total,v.plain,v.sets,v.bindings);
}
"""
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'replay'
        subprocess.run(['g++','-std=gnu++23','-fno-strict-aliasing','-O3','-I'+str(r),
                        '-idirafter','/opt/devkitpro/portlibs/switch2/include','-DTEST_NEW='+str(int(optimized)),
                        '-fsanitize=undefined','-fno-sanitize-recover=undefined',
                        '-x','c++','-','-o',str(exe)],input=code,text=True,check=True)
        return list(map(int,subprocess.check_output([str(exe)],text=True).split()))
old=test(os.environ.get('FH2_REFERENCE','/arm'),False)
new=test(sys.argv[1] if len(sys.argv)>1 else '.',True)
assert old[:3]==new[:3] and old[-1]==old[0] and 0<new[-1]<old[-1]
print(f'PASS: {new[0]} indexed draws at identical byte offsets, {new[1]} nonindexed, {new[2]} descriptor sets')
print(f'Synthetic shared mesh buffers: {old[-1]} -> {new[-1]} index binds')
