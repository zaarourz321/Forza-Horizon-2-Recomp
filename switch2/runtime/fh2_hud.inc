// Included once by the Vulkan presenter. Use the already open color pass
// so a counter never registers a UI drawer or requests its own presentation.
#include <fh2_frames.h>
#include <fh2_fg.h>
extern "C" int32_t FH2FrameAccepted(uint64_t sequence,uint64_t nowUs) {
  using namespace fh2perf;
  const uint64_t previous=meter.previousUs;
  const bool hadFrame=meter.latest!=0;
  if (meter.sample(sequence,nowUs)) {
    delivered.fetch_add(1,std::memory_order_relaxed);
    if (hadFrame && nowUs>=previous) {
      interval(nowUs-previous);
      if (nowUs-previous>=50000) slowFrames.fetch_add(1,std::memory_order_relaxed);
      if (nowUs-previous>=100000) longFrames.fetch_add(1,std::memory_order_relaxed);
    }
  }
  exportedFps.store(meter.fps,std::memory_order_relaxed);
  return meter.fps;
}

namespace fh2perf {
struct Label {
  // Up to 24 glyphs. Each 3x5 glyph has at most ten horizontal runs.
  VkClearRect plate, pixels[240];
  uint32_t used{}, scale{};
  int32_t value{-2},lastAdded{-2};
  void glyph(int code, int x, int y, int unit) {
    static constexpr uint8_t font[][5]={
      {7,5,5,5,7},{2,6,2,2,7},{7,1,7,4,7},{7,1,7,1,7},{5,5,7,1,1},
      {7,4,7,1,7},{7,4,7,5,7},{7,1,1,1,1},{7,5,7,5,7},{7,5,7,1,7},
      {7,4,6,4,4},{7,5,7,4,4},{0,0,7,0,0}, // F, P, dash. S uses 5.
      {0,0,0,0,2},{5,7,7,5,5},{5,1,2,4,5}, // decimal, M, %
      {0,2,7,2,0},{7,4,5,5,7} // +, G
    };
    const uint32_t start=used;
    for (int row=0;row!=5;++row) {
      const auto bits=font[code][row];
      for (int col=0;col<3;) {
        if (!(bits & (4>>col))) { ++col; continue; }
        const int begin=col++;
        while (col<3 && (bits & (4>>col))) ++col;
        const int left=x+begin*unit, top=y+row*unit;
        const auto width=uint32_t((col-begin)*unit);
        // Combine aligned runs in neighboring rows into a single rectangle.
        bool merged=false;
        for (uint32_t i=start;i<used;++i) {
          auto& rect=pixels[i].rect;
          if (rect.offset.x==left && rect.extent.width==width &&
              rect.offset.y+int(rect.extent.height)==top) {
            rect.extent.height+=unit;
            merged=true;
            break;
          }
        }
        if (!merged) pixels[used++]={{{left,top},{width,uint32_t(unit)}},0,1};
      }
    }
  }
  uint32_t lastW{},lastH{},lastMs{},lastScale{},lastConfig{};
  void layout(int fps, uint32_t s,uint32_t width,uint32_t height,unsigned config,unsigned ms,unsigned quality) {
    const int added=fh2fg::running()?fh2fg::exported.load(std::memory_order_relaxed):-2;
    if (lastAdded==added && value==fps && scale==s && lastW==width && lastH==height &&
        lastMs==ms && lastScale==quality && lastConfig==config) return;
    lastAdded=added;
    lastW=width; lastH=height; lastMs=ms; lastScale=quality; lastConfig=config;
    used=0; value=fps; scale=s;
    const int u=int(s);
    const int digits=fps>=100 ? 3 : 2;
    const int small=u-1;
    const bool detail=(config&1024)!=0 && width>=uint32_t(10*u+47*small) &&
        height>=uint32_t(15*u+(added!=-2 ? 14 : 7)*small);
    const int padding=2*u;
    const bool extra=added!=-2;
    int panelW=detail ? 4*u+47*small : 2*padding+(4*digits+1)*u+11*small;
    if(extra && panelW<4*u+23*small)panelW=4*u+23*small;
    const int panelH=9*u+(detail ? 7*small : 0)+(extra ? 7*small : 0);
    const int x=(config&256) ? int(width)-panelW-3*u : 3*u;
    const int y=(config&512) ? int(height)-panelH-3*u : 3*u;
    const int text=x+padding+(4*digits+1)*u;
    const int top=y+padding+(5*u-5*small)/2;
    plate={{{x,y},{uint32_t(panelW),uint32_t(panelH)},},0,1};
    if (digits==3) glyph(fps/100,x+padding,y+padding,u);
    glyph(fps<0 ? 12 : (fps/10)%10,x+padding+4*(digits-2)*u,y+padding,u);
    glyph(fps<0 ? 12 : fps%10,x+padding+4*(digits-1)*u,y+padding,u);
    glyph(10,text,top,small);
    glyph(11,text+4*small,top,small);
    glyph(5,text+8*small,top,small);
    if(extra){
      const int line=y+7*u+2*small+(detail?7*small:0);
      auto add=[&](int i,int code){glyph(code,x+padding+i*4*small,line,small);};
      add(0,16);
      const int v=added>=0&&added<=999?added:-1;
      if(v>=100)add(1,v/100);
      if(v>=10||v<0)add(2,v<0?12:(v/10)%10);
      add(3,v<0?12:v%10);add(4,10);add(5,17);
    }
    if(detail) {
      auto put=[&](int i,int code) {
        glyph(code,x+padding+i*4*small,y+7*u+2*small,small);
      };
      if(ms && ms<1000) {
        if(ms>=100)put(0,ms/100);
        put(1,(ms/10)%10);put(2,13);put(3,ms%10);
      } else {put(0,12);put(1,12);put(2,13);put(3,12);}
      put(4,14);put(5,5);
      if(quality==100)put(8,1);
      put(9,(quality/10)%10);put(10,quality%10);put(11,15);
    }
  }
};
}
extern "C" __attribute__((noinline)) void FH2DrawFPS(VkCommandBuffer cmd,PFN_vkCmdClearAttachments clear,
                                                       uint32_t width,uint32_t height,int32_t fps) {
  if (!fh2perf::visible.load(std::memory_order_relaxed) || !clear || width<140 || height<90) return;
  static fh2perf::Label label{};
  const unsigned config=fh2perf::hud.load(std::memory_order_relaxed);
  const uint32_t base=height>=1080 && width>=180 ? 5 : height>=600 ? 4 : 3;
  unsigned size=(base*(config&255)+50)/100;
  if(size<2)size=2;
  while(size>2&&(width<36*size||height<15*size+7*(size-1)))--size;
  label.layout(fps>=0 && fps<=999 ? fps : -1,size,width,height,config,fh2perf::meter.tenths,
               fh2perf::sceneScale.load(std::memory_order_relaxed));
  VkClearAttachment ink{};
  ink.aspectMask=VK_IMAGE_ASPECT_COLOR_BIT;
  ink.clearValue.color={{0.025f,0.056f,0.09f,1.f}};
  clear(cmd,1,&ink,1,&label.plate);
  ink.clearValue.color={{0.38f,1.f,0.85f,1.f}};
  clear(cmd,1,&ink,label.used,label.pixels);
}
