// Headless Dear ImGui test. Rasterize the real draw list and atlas when
// given a filename prefix. Requires only the SDK's copy of Dear ImGui.
#include "fh2_panel.h"
#include <cassert>
#include <array>
#include <algorithm>
#include <vector>
#include <cmath>
#include <cstdio>
#include <string>
#include <fh2_font.inc>
using namespace fh2settings;
namespace {
void frame(const char* file,ImDrawData* data,const unsigned char* rgba,int tw,int th){
  const int w=int(data->DisplaySize.x);
  const int h=int(data->DisplaySize.y);
  std::vector<unsigned char> pixels(w*h*3,88);
  for(int c=0;c<data->CmdListsCount;++c) {
    auto& list=*data->CmdLists[c];
    for(const auto& draw:list.CmdBuffer) {
      assert(!draw.UserCallback);
      auto get=[&](int i){return list.VtxBuffer[draw.VtxOffset+list.IdxBuffer[draw.IdxOffset+i]];};
      for(unsigned i=0;i<draw.ElemCount;i+=3){
        const auto a=get(i),b=get(i+1),d=get(i+2);
        const float det=(b.pos.y-d.pos.y)*(a.pos.x-d.pos.x)+(d.pos.x-b.pos.x)*(a.pos.y-d.pos.y);
        if(std::abs(det)<.0001f)continue;
        auto left=std::max(0,int(std::min({a.pos.x,b.pos.x,d.pos.x})));
        auto top=std::max(0,int(std::min({a.pos.y,b.pos.y,d.pos.y})));
        auto right=std::min(w,int(std::max({a.pos.x,b.pos.x,d.pos.x}))+1);
        auto bottom=std::min(h,int(std::max({a.pos.y,b.pos.y,d.pos.y}))+1);
        for(int y=top;y<bottom;++y)for(int x=left;x<right;++x){
          float dx=x+.5f-d.pos.x,dy=y+.5f-d.pos.y;
          float u=((b.pos.y-d.pos.y)*dx+(d.pos.x-b.pos.x)*dy)/det;
          float v=((d.pos.y-a.pos.y)*dx+(a.pos.x-d.pos.x)*dy)/det;
          float z=1-u-v;
          if(u<-.00001||v<-.00001||z<-.00001)continue;
          float X=(a.uv.x*u+b.uv.x*v+d.uv.x*z)*tw-.5f;
          float Y=(a.uv.y*u+b.uv.y*v+d.uv.y*z)*th-.5f;
          int x1=std::clamp(int(X),0,tw-2),y1=std::clamp(int(Y),0,th-2);
          X-=x1;Y-=y1;
          auto sample=[&](int k,int j){return rgba[4*(tw*(y1+j)+x1+k)+3]*(1.f/255);};
          float alpha=((1-X)*sample(0,0)+X*sample(1,0))*(1-Y)+((1-X)*sample(0,1)+X*sample(1,1))*Y;
          auto chan=[&](int s){return float((a.col>>s)&255)*u+float((b.col>>s)&255)*v+float((d.col>>s)&255)*z;};
          alpha*=chan(24)/255;
          for(int k=0;k<3;++k){
            auto& dst=pixels[3*(w*y+x)+k];dst=std::clamp(int(dst+(chan(8*k)-dst)*alpha+.5f),0,255);
          }
        }
      }
    }
  }
  FILE* out=std::fopen(file,"wb");
  assert(out);
  std::fprintf(out,"P6\n%d %d\n255\n",w,h);
  assert(std::fwrite(pixels.data(),1,pixels.size(),out)==pixels.size());std::fclose(out);
}
}
int main(int argc,char** argv){
  ImGui::CreateContext();
  auto& io=ImGui::GetIO();
  io.DisplaySize={1280,720};
  io.IniFilename=nullptr;
  io.BackendFlags|=ImGuiBackendFlags_HasGamepad;
  io.ConfigFlags|=ImGuiConfigFlags_NavEnableGamepad;
  io.DeltaTime=1.f/60;
  io.Fonts->AddFontDefault();
  auto* face=Panel::install(io.Fonts,kFH2Face,sizeof(kFH2Face));assert(face);
  unsigned char* pix=nullptr;int tw=0,th=0;
  io.Fonts->GetTexDataAsRGBA32(&pix,&tw,&th);
  for(auto* f:io.Fonts->Fonts)f->Flags|=ImFontFlags_NoLoadGlyphs;
  assert(tw&&th);
  printf("Atlas %d x %d\n",tw,th);
  Panel panel(Model{},Model{},{57,60,100,true});
  int saves=0;
  auto render=[&](const char* shot=nullptr){
    ImGui::NewFrame();
    bool alive=panel.paint(io,face,[&](const Model&){++saves;return Save::ok;});
    ImGui::Render();auto* data=ImGui::GetDrawData();assert(data);
    if(alive){
      assert(data->TotalVtxCount>1000&&data->TotalVtxCount<44000);
      if(shot&&argc>1)frame((std::string(argv[1])+shot+".ppm").c_str(),data,pix,tw,th);
    }
    return alive;
  };
  auto tap=[&](ImGuiKey key){
    io.AddKeyEvent(key,true);bool live=render();io.AddKeyEvent(key,false);if(live)live=render();return live;
  };
  // Opening X must not reset the first row.
  io.AddKeyEvent(ImGuiKey_GamepadFaceUp,true);
  assert(render("main")&&!panel.armed);
  io.AddKeyEvent(ImGuiKey_GamepadFaceUp,false);assert(render()&&panel.armed);
  assert(tap(ImGuiKey_GamepadDpadRight)&&panel.e.dirty());
  assert(tap(ImGuiKey_GamepadFaceRight)&&panel.e.confirmed&&saves==1);
  assert(tap(ImGuiKey_GamepadR1)&&panel.e.page()==1);
  assert(tap(ImGuiKey_GamepadDpadRight)&&render("display"));
  assert(tap(ImGuiKey_GamepadDpadDown)&&panel.e.selected==sharpness);
  assert(tap(ImGuiKey_GamepadFaceDown)&&panel.e.prompt==Prompt::discard);
  assert(render("confirm"));
  assert(tap(ImGuiKey_GamepadFaceDown)&&panel.e.prompt==Prompt::none);
  assert(tap(ImGuiKey_GamepadFaceUp));
  assert(tap(ImGuiKey_GamepadR1)&&panel.e.page()==2);
  assert(render("world"));
  assert(tap(ImGuiKey_GamepadR1)&&render("camera"));
  assert(tap(ImGuiKey_GamepadR1)&&render("system"));
  assert(tap(ImGuiKey_GamepadR1)&&panel.e.page()==0);
  for(int height:{360,540,720,1080,2160}){
    io.DisplaySize={height*16.f/9,float(height)};
    for(unsigned i=0;i<fields;++i){
      panel.e.selected=i;
      assert(render());
      assert(panel.scroll<=i&&panel.scroll+Panel::maxRows>i);
    }
  }
  io.DisplaySize={1280,720};
  io.AddMousePosEvent(422,148);io.AddMouseButtonEvent(0,true);assert(render());
  assert(panel.e.page()==1);
  io.AddMouseButtonEvent(0,false);assert(render());
  io.AddMousePosEvent(752,212);io.AddMouseButtonEvent(0,true);assert(render());
  assert(panel.e.selected==outputFilter);
  io.AddMouseButtonEvent(0,false);assert(render());
  assert(tap(ImGuiKey_GamepadFaceRight));
  assert(!tap(ImGuiKey_GamepadFaceDown));
  ImGui::DestroyContext();
  puts("PASS gamepad, touch, open, close, persistence, all rows at five display sizes");
}
