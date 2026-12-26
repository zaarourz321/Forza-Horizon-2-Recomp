#pragma once
#include "fh2_editor.h"
#include <imgui.h>
#include <cmath>
#include <cstdio>

namespace fh2settings {
struct Readout { int fps=-1; unsigned pacing=60, scale=100; bool native=true; int power=-1; int extra=-2; };
namespace ink {
constexpr ImU32 white=IM_COL32(248,250,255,255);
constexpr ImU32 soft=IM_COL32(193,204,224,255);
constexpr ImU32 smoke=IM_COL32(154,169,193,255);
constexpr ImU32 yellow=IM_COL32(255,227,48,255);
constexpr ImU32 red=IM_COL32(255,80,37,255);
constexpr ImU32 mint=IM_COL32(64,239,203,255);
constexpr ImU32 navy=IM_COL32(16,21,36,255);
constexpr ImU32 base=IM_COL32(20,26,42,251);
constexpr ImU32 rules=IM_COL32(77,90,111,174);
constexpr ImU32 card=IM_COL32(31,40,60,255);
}

struct Panel {
  Editor e;
  Model boot;
  Readout info;
  ImDrawList* canvas{};
  ImFont* face{};
  float unit=1.f,x0{},y0{},holdBack{},noPad{};
  bool armed=false;
  static constexpr unsigned maxRows=9;
  unsigned scroll=0;
  explicit Panel(const Model& saved,const Model& running,Readout sample)
      : e(saved),boot(running),info(sample){}
  static ImFont* install(ImFontAtlas* atlas,const unsigned char* data,size_t n){
    ImFontConfig cfg;
    cfg.FontDataOwnedByAtlas=false;
    cfg.OversampleH=2;
    cfg.OversampleV=1;
    static constexpr ImWchar latin[]={0x20,0x7e,0};
    return atlas->AddFontFromMemoryTTF(const_cast<unsigned char*>(data),int(n),34,&cfg,latin);
  }
  ImVec2 at(float x,float y) const{return {x0+x*unit,y0+y*unit};}
  void box(float x,float y,float w,float h,ImU32 c,float radius=0.f){
    canvas->AddRectFilled(at(x,y),at(x+w,y+h),c,radius*unit);
  }
  void slash(float x,float y,float w,float h,ImU32 c,float offset=9){
    canvas->AddQuadFilled(at(x+offset,y),at(x+w,y),at(x+w-offset,y+h),at(x,y+h),c);
  }
  void stroke(float x,float y,float w,float h,ImU32 c,float alpha=1.f){
    canvas->AddLine(at(x,y),at(x+w,y+h),c,unit*alpha);
  }
  void text(float x,float y,float size,ImU32 c,Text s,float align=0,float maxw=0,float wrap=0){
    if(s.empty())return;
    const char* a=s.data();const char* b=a+s.size();
    float width=face->CalcTextSizeA(size*unit,100000,0,a,b).x/unit;
    if(maxw>0 && width>maxw){
      size*=maxw/width;
      width=maxw;
    }
    canvas->AddText(face,size*unit,at(x-width*align,y),c,a,b,wrap*unit);
  }
  void chevron(float x,float y,float sign,ImU32 color){
    stroke(x-4*sign,y-6,5*sign,6,color,2.3f);
    stroke(x-4*sign,y+6,5*sign,-6,color,2.3f);
  }
  void key(float x,float y,Text name,Text what,ImU32 color){
    canvas->AddCircleFilled(at(x,y),13.f*unit,color,28);
    text(x,y-10,20.f,ink::navy,name,.5f);
    text(x+21,y-11,22.f,ink::white,what);
  }
  bool mouseIn(float x,float y,float w,float h) const {
    const auto a=at(x,y),b=at(x+w,y+h),p=ImGui::GetIO().MousePos;
    return p.x>=a.x&&p.y>=a.y&&p.x<b.x&&p.y<b.y;
  }
  void keepVisible() {
    const auto first=e.start(),last=e.end();
    if(last-first<=maxRows || scroll<first || scroll>=last)scroll=first;
    if(e.selected<scroll)scroll=e.selected;
    if(e.selected>=scroll+maxRows)scroll=e.selected+1-maxRows;
  }
  Action input(ImGuiIO& io) {
    const float dt=std::min(io.DeltaTime,.1f);
    auto pressed=[](ImGuiKey key,bool repeat=false){return ImGui::IsKeyPressed(key,repeat);};
    auto down=[](ImGuiKey key){return ImGui::IsKeyDown(key);};
    // Never turn the last key of the opening shortcut into a selection.
    const bool back=down(ImGuiKey_GamepadFaceDown);
    holdBack=back?holdBack+dt:0;
    const bool pad=(io.BackendFlags&ImGuiBackendFlags_HasGamepad)!=0;
    noPad=pad||ImGui::IsMouseDown(0)?0:noPad+dt;
    if(holdBack>1 || noPad>20)return Action::panic;
    if(!armed){
      armed=!(down(ImGuiKey_GamepadL1)||down(ImGuiKey_GamepadR1)||
            down(ImGuiKey_GamepadBack)||down(ImGuiKey_GamepadFaceUp)||
            down(ImGuiKey_GamepadFaceRight)||down(ImGuiKey_GamepadStart)||back);
      return Action::none;
    }
    if(pressed(ImGuiKey_GamepadFaceDown)||pressed(ImGuiKey_Escape))return Action::exit;
    if(pressed(ImGuiKey_GamepadFaceRight)||pressed(ImGuiKey_Enter))return Action::apply;
    if(pressed(ImGuiKey_GamepadL1)||pressed(ImGuiKey_Q))return Action::prev;
    if(pressed(ImGuiKey_GamepadR1)||pressed(ImGuiKey_E))return Action::next;
    if(pressed(ImGuiKey_GamepadFaceUp)||pressed(ImGuiKey_X))return Action::reset;
    if(pressed(ImGuiKey_GamepadStart)||pressed(ImGuiKey_Home))return Action::defaults;
    if(pressed(ImGuiKey_GamepadDpadUp,true)||pressed(ImGuiKey_GamepadLStickUp,true)||pressed(ImGuiKey_UpArrow,true))return Action::up;
    if(pressed(ImGuiKey_GamepadDpadDown,true)||pressed(ImGuiKey_GamepadLStickDown,true)||pressed(ImGuiKey_DownArrow,true))return Action::down;
    if(pressed(ImGuiKey_GamepadDpadLeft,true)||pressed(ImGuiKey_GamepadLStickLeft,true)||pressed(ImGuiKey_LeftArrow,true))return Action::left;
    if(pressed(ImGuiKey_GamepadDpadRight,true)||pressed(ImGuiKey_GamepadLStickRight,true)||pressed(ImGuiKey_RightArrow,true))return Action::right;
    if(!ImGui::IsMouseClicked(0))return Action::none;
    if(e.prompt!=Prompt::none){
      if(mouseIn(396,385,223,66))return Action::apply;
      if(mouseIn(633,385,244,66))return Action::exit;
      return Action::none;
    }
    if(mouseIn(82,127,60,52))return Action::prev;
    if(mouseIn(1137,127,64,52))return Action::next;
    for(unsigned i=0;i<unsigned(Page::count);++i)
      if(mouseIn(145+198*i,127,198,52)){e.switchTo(i);return Action::none;}
    for(unsigned i=scroll;i<std::min(scroll+maxRows,e.end());++i) {
      const int y=193+45*(i-scroll);
      if(mouseIn(92,y,692,45)){
        e.selected=i;
        return mouseIn(515,y,69,45)?Action::left:mouseIn(585,y,199,45)?Action::right:Action::none;
      }
    }
    if(mouseIn(87,605,165,66))return Action::apply;
    if(mouseIn(260,605,143,66))return Action::exit;
    if(mouseIn(411,605,191,66))return Action::reset;
    if(mouseIn(613,605,201,66))return Action::defaults;
    return Action::none;
  }
  static Text errorMessage(Save error){
    switch(error){
      case Save::read:return "Could not read performance.ini";
      case Save::large:return "Settings file is too large";
      case Save::write:return "Could not write to the SD card";
      case Save::verify:return "Could not verify the saved file";
      case Save::replace:return "Could not replace performance.ini";
      default:return {};
    }
  }
  void draw() {
    using namespace ink;
    const auto& row=rows[e.selected];
    const auto& m=e.edit;
    const unsigned deferred=pending(boot,m);
    const bool runtime=live(e.selected,boot,m);
    const auto sz=ImGui::GetIO().DisplaySize;
    canvas->AddRectFilled(ImVec2(0,0),sz,IM_COL32(3,6,15,155));
    box(72,54,1136,620,IM_COL32(3,5,12,103),12);
    box(72,46,1136,624,base,8);
    // Festival video tab, matching the game's yellow page flags and orange selection.
    box(72,46,1136,77,navy,8);
    box(72,46,9,77,yellow);
    box(96,67,95,35,yellow,2);
    text(143,72,25,navy,"VIDEO",.5f);
    text(213,56,49,white,"Advanced");
    for(int i=0;i<3;++i)slash(876.f+18*i,66.f,20.f,35.f,i==2?red:i==1?0xff2c75ff:yellow,12);
    text(1180,65,24,white,"HORIZON  2    /    OUNCE",1.f);
    text(1180,92,15,smoke,"PERFORMANCE AND DISPLAY",1.f);
    box(80,124,1120,54,card);
    text(111,139,24,soft,"L",.5f);
    text(1167,139,24,soft,"R",.5f);
    for(unsigned i=0;i<unsigned(Page::count);++i){
      const bool on=i==e.page();float x=145+198*i;
      if(on) {box(x,124,198,54,IM_COL32(46,57,78,255));box(x,174,198,4,yellow);}
      text(x+99,137,26,on?yellow:soft,pages[i],.5f,176);
    }
    const unsigned stop=std::min(e.end(),scroll+maxRows);
    for(unsigned i=scroll;i<stop;++i){
      const float y=193+45*(i-scroll);
      const bool focus=e.selected==i;
      if(focus){
        box(92,y,692,43,red,3);
        box(92,y,5,43,yellow);
      } else box(92,y,692,43,((i-e.start())&1)?IM_COL32(30,38,57,239):IM_COL32(35,44,64,239),2);
      if(m.selected[i]!=e.saved.selected[i])
        canvas->AddCircleFilled(at(108,y+22),3.6f*unit,yellow,12);
      else if(m.selected[i]!=boot.selected[i]&&!live(i,boot,m))
        box(105,y+19,6,6,smoke,1);
      text(120,y+8,25,white,rows[i].title,0,380);
      const auto valueColor=focus?white:IM_COL32(214,226,250,255);
      if(focus){chevron(545,y+22,-1,valueColor);chevron(762,y+22,1,valueColor);}
      text(654,y+8,25,valueColor,m.label(i),.5f,180);
    }
    if(e.end()-e.start()>maxRows){
      const float div=402.f/(e.end()-e.start());
      box(784,193,4,402,rules);box(784,193+div*(scroll-e.start()),4,div*maxRows,yellow);
    }
    box(803,193,383,245,card,4);
    text(825,212,19,runtime?mint:yellow,runtime?"APPLIES ON SAVE":"RESTART THE NRO");
    text(825,243,31,white,row.title,0,337);
    Text hint=row.tip;
    if(e.selected==frameGeneration){
      if(!m.value(frameGeneration))
        hint="Off lets the game use your full frame rate limit. Lowest input latency.";
      else if(m.value(frameGeneration)==30 || (m.value(frameLimit) && m.value(frameLimit)<60))
        hint="Limits gameplay to 30 FPS and adds up to 30 intermediate frames. Adds latency.";
      else
        hint="Caps gameplay at 60 FPS on a 120 Hz panel, or 30 at 60 Hz. Adds latency.";
    }else if(e.selected==frameLimit && m.value(frameGeneration))
      hint="This is the output limit. Turn off Frame generation for game rates above 60 FPS.";
    else if(e.selected==adaptiveTarget && !m.value(adaptiveFloor))
      hint="This target takes effect only when Dynamic resolution is enabled.";
    text(825,286,23,soft,hint,0,0,335);
    stroke(825,381,338,0,rules);
    text(825,397,21,smoke,"Default");
    text(1162,397,21,white,row.label(0),1,218);
    box(803,449,383,146,IM_COL32(25,35,54,255),4);
    text(825,466,18,smoke,"WHEN OPENED");
    text(1162,466,18,soft,info.power==0?"ON BATTERY":info.power==1?"PLUGGED IN":info.native?"VULKAN":"XENOS",1);
    char fps[18]="--", cap[18]{},scale[18]{};
    if(info.fps>=0)std::snprintf(fps,sizeof(fps),"%d",info.fps);
    if(info.extra==-2)std::snprintf(cap,sizeof(cap),"%u",info.pacing);
    else if(info.extra<0)std::snprintf(cap,sizeof(cap),"--");
    else std::snprintf(cap,sizeof(cap),"+%d",info.extra);
    std::snprintf(scale,sizeof(scale),"%u%%",info.scale);
    for(int i=0;i<3;++i){
      float x=869.f+122.f*i;
      if(i)stroke(x-61,505,0,64,rules);
      text(x,499,42,i==0?mint:white,i==0?fps:i==1?cap:scale,.5f,107);
      text(x,553,19,soft,i==0?"GAME FPS":i==1?(info.extra==-2?"CAP":"FG / SEC"):"SCALE",.5f);
    }
    stroke(92,607,1094,0,rules);
    key(110,638,"A","Save",mint);key(277,638,"B","Back",IM_COL32(255,120,94,255));
    key(429,638,"X","Reset row",IM_COL32(113,193,255,255));
    key(633,638,"+","Defaults",soft);
    char note[80]{};
    if(e.failure!=Save::ok)text(1180,626,21,yellow,errorMessage(e.failure),1,348);
    else if(e.dirty())text(1180,626,22,yellow,"Unsaved changes",1);
    else if(deferred){
      std::snprintf(note,sizeof(note),"Saved    /    %u pending restart",deferred);
      text(1180,626,21,yellow,note,1,345);
    }else if(e.confirmed)text(1180,626,22,mint,"Settings saved",1);
    else text(1180,626,21,soft,"Left / Right to change",1);
    if(e.prompt!=Prompt::none){
      bool reset=e.prompt==Prompt::reset;
      canvas->AddRectFilled(ImVec2(0,0),sz,IM_COL32(2,5,12,190));
      box(368,252,544,216,card,7);
      box(368,252,544,6,yellow);
      text(404,282,34,white,reset?"Restore all defaults?":"Discard unsaved changes?");
      text(404,335,23,soft,reset?"Review the changes before saving.":"Your last saved choices will stay in effect.");
      key(422,418,"A",reset?"Restore":"Discard",yellow);
      key(681,418,"B","Cancel",soft);
    }
  }
  template<class Commit>
  bool paint(ImGuiIO& io,ImFont* font,Commit commit) {
    if(!font||io.DisplaySize.x<100||io.DisplaySize.y<100)return false;
    face=font;canvas=ImGui::GetForegroundDrawList();
    unit=std::min(io.DisplaySize.x/1280.f,io.DisplaySize.y/720.f);
    x0=(io.DisplaySize.x-1280*unit)*.5f;
    y0=(io.DisplaySize.y-720*unit)*.5f;
    keepVisible();
    Event what=e.push(input(io));
    if(what==Event::close)return false;
    if(what==Event::save)e.savedResult(commit(e.edit));
    keepVisible();
    draw();
    return true;
  }
};
}
