"""Compile the actual staged presentation signal selection and lifetime logic.
The fake device tracks pending image waits independently of submission fences.
"""
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import present

cc = Path('sdk/src/ui/vulkan/vulkan_presenter.cpp')
h = Path('sdk/include/rex/ui/vulkan/presenter.h')
src, head = cc.read_text(), h.read_text()
present.upgrade()
assert (cc.read_text(), h.read_text()) == (src, head)
assert 'submit_info.pSignalSemaphores = &present_semaphore;' in src
assert 'present_info.pWaitSemaphores = &present_semaphore;' in src
assert 'present_info.pImageIndices = &swapchain_image_index;' in src
assert 'present_semaphore_' not in head

def take(s, start, stop):
    i=s.index(start)
    return s[i:s.index(stop,i)]

cpp = r'''
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>
using VkSemaphore=unsigned;
using VkFramebuffer=unsigned;
using VkImageView=unsigned;
struct VkSemaphoreCreateInfo { unsigned sType; };
constexpr unsigned VK_NULL_HANDLE=0, VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO=1, VK_SUCCESS=0;
#define REXLOG_ERROR(...) ((void)0)
enum class SurfacePaintConnectResult { kFailure, success };
struct VulkanDevice {
 struct Queue {
    struct Acquisition { unsigned id; unsigned queue() const {return id;} };
 };
 Queue::Acquisition AcquireQueue(unsigned family,unsigned id) {assert(family==7);return {id};}
};
struct Api {
 unsigned made{},freed{},views{},buffers{},fault{},pend{},waited{};
 bool live[12]{};
 unsigned vkCreateSemaphore(unsigned,VkSemaphoreCreateInfo* i,void*,unsigned* value) {
    assert(i->sType==1);
    if(fault&&made+1==fault){*value=0xdead;return 1;}
    *value=++made;live[made]=true;
    return 0;
 }
 void vkQueueWaitIdle(unsigned q){assert(pend&(1u<<q));pend&=~(1u<<q);++waited;}
 void vkDestroySemaphore(unsigned,unsigned id,void*){assert(!pend&&id<12&&live[id]);live[id]=false;++freed;}
 void vkDestroyFramebuffer(unsigned,unsigned,void*){assert(!pend);++buffers;}
 void vkDestroyImageView(unsigned,unsigned,void*){assert(!pend);++views;}
};
struct Context {
'''
cpp += take(head,'    struct SwapchainFramebuffer {','    };')+'    };\n'
cpp += r'''
 std::vector<SwapchainFramebuffer> swapchain_framebuffers;
 unsigned present_queues_used{},present_queue_family{7},device{};
 Api dfn{};
 VulkanDevice device_{};
 VulkanDevice *vulkan_device=&device_;
 void DestroySwapchainAndVulkanSurface(){
'''
cpp += take(src,'  // Only on retirement.', '  for (const HdrImage& hdr_image')
cpp += r'''
 }
 SurfacePaintConnectResult create(unsigned n){
    auto& paint_context_=*this;
    for(unsigned image_view=1;image_view<=n;++image_view){
        unsigned framebuffer=image_view+100;
'''
cpp += take(src,'    paint_context_.swapchain_framebuffers.emplace_back','  is_vsync_implicit_out = paint_context_.swapchain_is_fifo;')
cpp += r'''
    return SurfacePaintConnectResult::success;
 }
 unsigned submit(unsigned swapchain_image_index,unsigned present_queue){
    auto& paint_context_=*this;
'''
cpp += take(src,'  VkSemaphore present_semaphore =','  VkSubmitInfo submit_info;')
cpp += take(src,'    paint_context_.present_queues_used |=','    present_result = dfn.vkQueuePresentKHR')
cpp += r'''
    dfn.pend|=1u<<present_queue;
    assert(dfn.waited==0);
    return present_semaphore;
 }
};
int main(){
 std::mt19937 random(52);
 unsigned total=0,negative=0,failures=0;
 for(unsigned n=2;n<=8;++n){
   for(unsigned fault=1;fault<=n;++fault){
       Context ctx;ctx.dfn.fault=fault;
       assert(ctx.create(n)==SurfacePaintConnectResult::kFailure);
       assert(ctx.dfn.made+1==fault&&ctx.dfn.freed==fault-1);
       assert(ctx.dfn.buffers==fault&&ctx.dfn.views==fault);
       assert(ctx.swapchain_framebuffers.empty());++failures;
   }
   for(unsigned mode:{0u,1u,2u}){
     Context ctx;
     assert(ctx.create(n)==SurfacePaintConnectResult::success);
     std::array<unsigned,9> previous{},old{};
     constexpr unsigned trace[]={0,0,1,0,1,0,2,3};
     for(unsigned i=0;i<50000;++i){
        const unsigned idx=i<8?trace[i]%n:random()%n;
        const unsigned queue=mode==2?(i&1):mode;
        previous[idx]=old[idx]=0; // the acquired image is safe again
        const unsigned signal=ctx.submit(idx,queue);
        assert(signal==idx+1 && !std::count(previous.begin(),previous.end(),signal));
        previous[idx]=signal;
        const unsigned per_submission=i%3+1;
        negative+=std::count(old.begin(),old.end(),per_submission)>0;
        old[idx]=per_submission;
        ++total;
     }
     ctx.DestroySwapchainAndVulkanSurface();
     assert(ctx.dfn.waited==(mode==2?2u:1u) && !ctx.present_queues_used);
     assert(ctx.dfn.freed==n&&ctx.dfn.buffers==n&&ctx.dfn.views==n);
     ctx.DestroySwapchainAndVulkanSurface();
     assert(ctx.dfn.freed==n);
   }
 }
 assert(negative>0);
 printf("present: %u operations, no premature signal reuse, %u simulated allocation failures, %u per-submission hazards in negative control\n",total,failures,negative);
}
'''
with TemporaryDirectory() as tmp:
    exe=Path(tmp)/'present'
    subprocess.run(['g++','-std=c++20','-O2','-Wall','-Wextra','-Werror','-x','c++','-','-o',exe],
                   input=cpp,text=True,check=True)
    subprocess.run([exe],check=True)
