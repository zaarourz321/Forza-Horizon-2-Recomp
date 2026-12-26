// The same Video controller builds the Brightness slider and Subtitles
// spinner on first launch and from Settings. Add the action before the
// game binds its list. Its regular destructor owns both new allocations.
#include <fh2_menu_gate.h>
REX_EXTERN(__imp__sub_82943D38);
REX_EXTERN(__imp__sub_8293E350);
REX_EXTERN(__imp__sub_82735E38);
REX_EXTERN(__imp__sub_82930B90);
REX_EXTERN(sub_82E30F78);
REX_EXTERN(sub_82E35720);
REX_EXTERN(sub_8248CC60);
REX_EXTERN(sub_82D83F90);
REX_EXTERN(sub_825C7000);
REX_EXTERN(sub_82DA57F0);
REX_EXTERN(sub_82995C20);
REX_EXTERN(sub_829967D0);
REX_EXTERN(sub_8240D2C8);
REX_EXTERN(sub_83005338);

namespace fh2video {
constexpr uint32_t screen=0x82060F0C;
constexpr uint32_t entryType=0x8205B69C, valueType=0x82083148;
constexpr uint32_t helpTable=0x8200AAC8, advancedName=0x820BE098;
inline std::atomic<uint32_t> owningList{},focusedScreen{};

template<class Context>
void label(Context& q,uint8_t* base,uint32_t ptr,uint32_t name){
  q.r3.u64=name; sub_82E30F78(q,base);
  q.r5.u64=q.r3.u32; q.r3.u64=ptr; q.r4.u64=helpTable;
  sub_82E35720(q,base);
}
template<class Context>
void explain(Context& q,uint8_t* base,uint32_t page){
  // Set the existing description directly, so it doesn't reuse the
  // subtitle help text. SetText copies the string before returning.
  constexpr char help[]="Press A for frame rate, display, camera and performance settings.";
  q.r1.u64-=288;
  const uint32_t str=q.r1.u32+96;
  for(unsigned i=0;i<sizeof(help);i+=2){
    const auto pair=(uint32_t(help[i])<<16)|(i+1<sizeof(help)?uint32_t(help[i+1]):0u);
    contactWord(base,str+i*2,pair);
  }
  q.r3.u64=page+428;q.r4.u64=str;sub_83005338(q,base);
}
template<class Context>
void install(Context& t,uint8_t* base,uint32_t vec){
  if(!fh2settings::gate.ready.load(std::memory_order_acquire) || t.r1.u32<0x10500 || vec<0x10018)return;
  owningList.store(0,std::memory_order_release);
  focusedScreen.store(0,std::memory_order_release);
  const auto start=CargarU32(base,vec);
  if(!hullRange(start,8)||CargarU32(base,vec+4)!=start+8)return;
  const auto subtitles=CargarU32(base,start+4);
  if(!hullRange(subtitles,28)||CargarU32(base,subtitles)!=entryType ||
     CargarU32(base,subtitles+12)!=1)return;
  const auto choices=CargarU32(base,subtitles+4);
  if(!hullRange(choices,40)||CargarU32(base,choices)!=valueType)return;
  t.r1.u64-=192;
  const uint32_t scratch=t.r1.u32+96;
  auto set=[&](uint32_t a,uint32_t v){contactWord(base,a,v);};
  auto release=[&](){t.r3.u64=scratch;sub_8248CC60(t,base);};
  t.r3.u64=28; sub_825C7000(t,base);
  const auto item=t.r3.u32;
  if(!item)return;
  t.r3.u64=40; sub_825C7000(t,base);
  const auto values=t.r3.u32;
  if(!values){t.r3.u64=item;sub_8240D2C8(t,base);return;}
  for(unsigned i=0;i<28;i+=4)set(item+i,0);
  set(item,entryType);
  set(item+12,2);
  set(item+4,values);
  label(t,base,scratch,advancedName);
  t.r3.u64=item+16;t.r4.u64=scratch;sub_82DA57F0(t,base);
  release();
  // One value. Left/right cannot change the game's subtitles flag.
  t.r3.u64=values;t.r4.u64=1;sub_82995C20(t,base);
  set(values,valueType);
  set(scratch+16,0x4944535f);set(scratch+20,0x53656c65);set(scratch+24,0x63740000); // IDS_Select
  label(t,base,scratch,scratch+16);
  t.r3.u64=values;t.r4.u64=0;t.r5.u64=scratch;t.r6.u64=0;
  t.r7.u64=0;t.r9.u64=1;t.r10.s64=-1;t.f1.f64=1.;
  sub_829967D0(t,base);
  release();
  set(scratch,item);t.r3.u64=vec;t.r4.u64=scratch;
  __imp__sub_82735E38(t,base);
  if(CargarU32(base,vec+4)==CargarU32(base,vec)+12){
    owningList.store(vec-24,std::memory_order_release);
    REXLOG_INFO("[FH2 Video] Advanced row ready");
  }
}
}
REX_HOOK_RAW(sub_82735E38) {
  const bool video=ctx.lr==0x8292DBCCu;
  const auto vec=ctx.r3.u32;
  __imp__sub_82735E38(ctx,base);
  if(video){auto temp=ctx;fh2video::install(temp,base,vec);}
}

REX_HOOK_RAW(sub_82930B90){
  using namespace fh2video;
  const auto page=ctx.r3.u32;
  if(ctx.r4.u32==1 && hullRange(page,444) && CargarU32(base,page)==screen &&
     owningList.load(std::memory_order_acquire)==CargarU32(base,page+388)){
    auto control=CargarU32(base,page+384);
    if(control && ctx.r5.u32==control+8){
      bool advanced=ctx.r6.u32==2;
      focusedScreen.store(advanced?page:0,std::memory_order_release);
      if(advanced&&ctx.r1.u32>=0x10500){auto temp=ctx;explain(temp,base,page);return;}
    }else if(focusedScreen.load(std::memory_order_acquire)==page && hullRange(ctx.r5.u32,8)
             && CargarU32(base,ctx.r5.u32+4)==2){
      return;
    }
  }
  __imp__sub_82930B90(ctx,base);
}

// Keep the X shortcut in the footer as well.
REX_HOOK_RAW(sub_82943D38) {
  const auto bar=ctx.r3.u32;
  const bool add=ctx.lr==0x829281F0 && ctx.r4.u32==3 &&
      fh2settings::gate.ready.load(std::memory_order_acquire);
  __imp__sub_82943D38(ctx,base);
  if(!add || ctx.r1.u32<0x10500)return;
  auto temp=ctx;
  temp.r1.u64-=128;
  const auto label=temp.r1.u32+96;
  fh2video::label(temp,base,label,fh2video::advancedName);
  if(CargarU32(base,label)) {
    temp.r3.u64=bar;temp.r4.u64=2;temp.r5.u64=label;
    __imp__sub_82943D38(temp,base);
  }
  temp.r3.u64=label;
  sub_8248CC60(temp,base);
}
REX_HOOK_RAW(sub_8293E350) {
  using fh2settings::gate;
  using fh2settings::Gate;
  const auto page=ctx.r3.u32;
  if(gate.ready.load(std::memory_order_acquire)&&hullRange(page,444)&&ctx.r4.u32&&ctx.r1.u32>=0x10500 &&
     CargarU32(base,page)==fh2video::screen){
    if(gate.state.load(std::memory_order_acquire)!=Gate::idle)return;
    auto pressed=[&](uint32_t id){
      auto query=ctx;query.r1.u64-=128;
      query.r3.u64=ctx.r4.u32;query.r4.u64=10;query.r5.u64=id;query.r6.u64=0;
      sub_82D83F90(query,base);
      return (query.r3.u32&255)!=0;
    };
    bool selected=fh2video::focusedScreen.load(std::memory_order_acquire)==page &&
                  fh2video::owningList.load(std::memory_order_acquire)==CargarU32(base,page+388);
    if((selected&&pressed(96))||pressed(156)){
      if(gate.openFromVideo()){
        REXLOG_INFO("[FH2 Video] Opening Advanced from {}",selected?"list":"X");
      }
      return;
    }
  }
  __imp__sub_8293E350(ctx,base);
}
