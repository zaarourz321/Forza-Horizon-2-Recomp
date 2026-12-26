#include <vulkan/vulkan.h>
#include <array>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <random>
#include <algorithm>
#include <fh2_hud.inc>
#include <fh2_quality.h>
#include <fh2_schedule.h>
#include <fh2_batch.h>
using namespace fh2perf;
static unsigned calls;
static uint32_t w,h;
static VkRect2D box;
static bool covered[240][440];
static VKAPI_ATTR void VKAPI_CALL check(VkCommandBuffer,uint32_t attachments,
                                         const VkClearAttachment* ink,uint32_t n,const VkClearRect* r) {
  assert(attachments==1 && ink->aspectMask==VK_IMAGE_ASPECT_COLOR_BIT);
  assert(ink->colorAttachment==0 && ink->clearValue.color.float32[3]==1);
  if (!calls++) {
    box=r[0].rect;
    assert(n==1 && box.offset.x>0 && box.offset.y>0 && box.offset.x+box.extent.width<=w &&
           box.offset.y+box.extent.height<=h);
    return;
  }
  assert(calls==2 && n>0 && n<=240);
  for (unsigned i=0;i<n;++i) {
    const auto& b=r[i].rect;
    assert(r[i].baseArrayLayer==0 && r[i].layerCount==1);
    assert(b.extent.width && b.extent.height);
    int l=b.offset.x-box.offset.x,t=b.offset.y-box.offset.y;
    assert(l>0 && t>0 && l+b.extent.width<box.extent.width && t+b.extent.height<box.extent.height);
    for (int y=t;y<t+int(b.extent.height);++y)
      for (int x=l;x<l+int(b.extent.width);++x) {
        assert(!covered[y][x]);
        covered[y][x]=true;
      }
  }
}
int main(){
  {
    FrameWindow bins;
    assert(!bins.read().count);
    for(int n=0;n<91;++n)interval(16667);
    for(int n=0;n<6;++n)interval(33333);
    for(int n=0;n<2;++n)interval(79411);
    interval(2000000);
    auto a=bins.read();
    assert(a.count==100 && a.within17==91 && a.over128==1);
    assert(a.p50==16750 && a.p95==33500 && a.p99==79500);
    assert(!bins.read().count);
    interval(0);interval(128000);interval(UINT64_MAX);
    a=bins.read();
    assert(a.count==3 && a.within17==1 && a.p50==128000 && a.p95>128000);
  }
  Options o;
  using fh2sched::Role;
  using fh2sched::plan;
  static_assert(plan(0x3f,true)[Role::decode].mask==16);
  static_assert(plan(0x3f,true)[Role::record].mask==2);
  static_assert(fh2sched::send(100,500,true) && !fh2sched::send(99,500,true));
  static_assert(fh2sched::send(500,500,false) && !fh2sched::send(499,500,false));
  static_assert(fh2sched::send(49,49,true) && !fh2sched::send(900,0,true));
  for (unsigned grant=0;grant<65536;++grant) {
    const auto p=plan(grant,true);
    assert(!plan(grant,false).split && p.split==((grant & 63)==63));
    for (auto r:{Role::record,Role::decode,Role::simulation,Role::render}) {
      auto a=p[r];
      assert((a.mask&~grant)==0);
      assert(p.split?(a.mask&(1u<<a.ideal))!=0:(!a.mask&&a.ideal==-1));
    }
    if(p.split) {
      assert(!(p[Role::simulation].mask&(p[Role::decode].mask|p[Role::record].mask)));
      assert(!(p[Role::render].mask&(p[Role::decode].mask|p[Role::record].mask)));
    }
  }
  assert(o.split);
  o.parse("scheduling=system");
  assert(!o.split && o.valid);
  o.parse("scheduling=auto");
  assert(o.split && o.valid);
  static_assert(fh2sched::rate(0,1,120,120,true)==120);
  static_assert(fh2sched::rate(0,1,60,120,true)==60);
  static_assert(fh2sched::rate(0,0,120,120,true)==60);
  static_assert(fh2sched::rate(90,1,90,120,false)==60);
  static_assert(fh2sched::rate(90,1,90,120,true)==90);
  static_assert(fh2sched::rate(120,1,120,60,false)==60);
  static_assert(fh2sched::rate(60,1,120,120,true)==60);
  o.parse("refresh=90");
  assert(o.refresh==90 && o.valid);
  o.parse("refresh=auto");
  assert(o.refresh==0 && o.valid);
  assert(o.quality==&original && o.renderer==Renderer::Auto && o.fps && o.valid);
  assert(std::string_view(o.quality->faces)=="6");
  assert(std::string_view(o.quality->reflections)=="1.0");
  o.parse("renderer = xenos\r\npreset=balanced\n");
  assert(o.valid && o.renderer==Renderer::Xenos && o.quality==&balanced);
  o.parse("renderer=native\n");
  assert(o.valid && o.renderer==Renderer::Native);
  o.parse("renderer=auto\n");
  assert(o.valid && o.renderer==Renderer::Auto);
  Options invalid;
  invalid.parse("renderer=na");
  assert(!invalid.valid && invalid.renderer==Renderer::Auto);
  o.parse("\xef\xbb\xbf# header\r\npreset = performance ; test\nfps = off\r\n");
  assert(o.quality==&performance && !o.fps && o.valid);
  o.parse("preset=original\nfps=on");
  assert(o.quality==&original && o.fps && o.valid);
  o.parse("preset=broken\nfps=x\ninvalid");
  assert(o.quality==&original && o.fps && !o.valid);

  for (unsigned hz : {18,19,24,27,30,60,120}) {
    Meter m{};
    assert(!m.sample(0,0));
    assert(m.sample(1,0));
    for (uint64_t f=1;f<=hz*8;++f) {
      const uint64_t time=f*1000000/hz;
      assert(m.sample(1+f*3,time)); // gaps in the sequence must count only once
      assert(!m.sample(1+f*3,time+1));
      if (f>=hz) assert(m.fps==int(hz));
    }
    assert(!m.sample(m.latest,9000000) && m.fps==0);
    assert(m.sample(m.latest+1,1000) && m.fps==-1);
  }
  for (uint32_t width : {139,140,179,180,640,1280,1920,3840}) {
    for (uint32_t height : {89,90,599,600,720,1080,2160}) {
      w=width;h=height;
      for (int fps=-2;fps<=1000;++fps) {
        calls=0;
        std::memset(covered,0,sizeof(covered));
        FH2DrawFPS(nullptr,check,w,h,fps);
        assert(calls==(w>=140 && h>=90 ? 2u : 0u));
      }
    }
  }
  // A title capped at 30 can request 60 presents. It never receives
  // the 60-FPS simulation just because a generated frame was submitted.
  for(unsigned wanted:{0u,30u,60u}){
    for(unsigned base:{0u,30u,40u,45u,50u,60u,90u,120u})for(bool broken:{false,true}){
      auto request=fh2fg::choose(base,wanted,broken);
      if(!wanted||broken) {
        assert(request==base && fh2fg::simulation(request,60)==60);
      }else {
        assert(request&fh2fg::doubledFlag);
        assert((request&255u)==((wanted==60&&(!base||base>=60))?120u:60u));
        for(unsigned hz:{60u,120u}){
          auto display=fh2sched::rate(request&255,1,hz,hz,true);
          const auto actual=fh2fg::simulation(request,display);
          assert(actual*2==display&&actual<=wanted&&(!base||actual<=base));
        }
      }
    }
  }
  fh2fg::Counter ghost{};
  assert(!ghost.accept(0,0));
  for(uint64_t i=1;i<=3600;++i){
    assert(ghost.accept(i*7,1000000*i/60));
    assert(!ghost.accept(i*7,1000000*i/60+1));
    assert(!ghost.accept(0,1000000*i/60+2));
    if(i>=60)assert(ghost.value==60);
  }
  assert(!ghost.accept(0,61500000)&&ghost.value==0);
  assert(ghost.accept(1,1)&&ghost.value==-1);
  fh2fg::requested.store(60);
  for(unsigned level:{75,100,125,150}) for(unsigned bits=0;bits<8;++bits){
    hud.store(level|(bits<<8));
    for(unsigned width:{140,320,640,960,1280,1920,3840})
      for(unsigned height:{90,360,540,720,1080,2160}){
        for(int extra:{-1,0,1,9,27,59,60,99,120,999,1000}) {
          w=width;h=height;
          fh2fg::exported.store(extra);
          calls=0;std::memset(covered,0,sizeof(covered));
          FH2DrawFPS(nullptr,check,w,h,extra<0?-1:extra>60?120:60);
          assert(calls==2);
        }
      }
  }
  fh2fg::requested.store(0);hud.store(100);
  puts("PASS frame-generation rates, fallback, repeated images and 14784 scaled HUD layouts");
  calls=0;
  visible=false;
  FH2DrawFPS(nullptr,check,1280,720,30);
  assert(!calls);

  std::mt19937 rng(3747);
  uint32_t a[2080]{},b[2080]{},ref[2080]{};
  for (int round=0;round<5000;round++) {
    const unsigned n=rng()%2049, s=rng()%16, d=rng()%16;
    for (unsigned i=0;i<n;++i) { a[s+i]=rng(); ref[d+i]=__builtin_bswap32(a[s+i]); }
    bool changed=!std::equal(b+d,b+d+n,ref+d);
    assert(fh2batch::upload(b+d,a+s,n)==changed);
    assert(std::equal(b,b+2080,ref));
    assert(!fh2batch::upload(b+d,a+s,n));
    if (n) {
      const unsigned i=rng()%n;
      a[s+i]^=uint32_t(1)<<(rng()%32);
      assert(fh2batch::upload(b+d,a+s,n));
      ref[d+i]=__builtin_bswap32(a[s+i]);
      assert(std::equal(b,b+2080,ref));
    }
  }
  puts("PASS: frame sampling, repeated paints, 56168 HUD cases, presets, 5000 shader uploads");
}
