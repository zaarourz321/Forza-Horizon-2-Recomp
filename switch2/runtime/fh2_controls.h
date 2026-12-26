#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstddef>
#include <string_view>

namespace fh2settings {
using Text=std::string_view;
enum class Page : uint8_t { performance, display, world, camera, system, count };
enum Field : unsigned {
  frameLimit, frameMeter, frameGeneration, frameEngine, renderScale, adaptiveFloor, adaptiveTarget,
  antialias, mirrorRate, motionBlur,
  outputFilter, sharpness, anisotropy, variableRefresh, meterPosition, meterSize,
  preset, viewRange, grassRange, crowd, shadowRange, shadowMap, mirrorRange, treeShadows,
  viewAngle, cameraPreset, gforce, lean, shake, head,
  renderBackend, recorder, corePlan, submit, firstSubmit, batteryCap, batteryMirrors,
  fields
};
inline constexpr Text pages[]{"Performance","Display","World","Camera","System"};
constexpr Text part(Text list,unsigned index) {
  while(index--) {
    const auto end=list.find('|');
    if(end==Text::npos) return {};
    list.remove_prefix(end+1);
  }
  return list.substr(0,list.find('|'));
}
struct Row {
  Page page;
  Text key, title, choices, tip;
  bool live=false;
  constexpr unsigned count() const {
    return unsigned(std::count(choices.begin(),choices.end(),'|'))+1;
  }
  constexpr Text token(unsigned i) const {
    auto s=part(choices,i);
    return s.substr(0,s.find(':'));
  }
  constexpr Text label(unsigned i) const {
    auto s=part(choices,i);
    auto p=s.find(':');
    return p==Text::npos?s:s.substr(p+1);
  }
};
inline constexpr Text distances="preset:Preset|50:50%|60:60%|75:75%|85:85%|100:100%|125:125%|150:150%";
inline constexpr Text forces="100:Original|125:125%|150:150%|0:Off|25:25%|50:50%|75:75%";
inline constexpr Text toggle="on:On|off:Off";
inline constexpr Row rows[]{
 {Page::performance,"refresh","Frame rate limit","auto:Auto|30:30 FPS|40:40 FPS|45:45 FPS|50:50 FPS|60:60 FPS|90:90 FPS|120:120 FPS",
  "Auto follows the display. Choose 60 for steadier timing or 40 for demanding races.",true},
 {Page::performance,"fps","Show FPS","on:Simple|detailed:Detailed|off:Off",
  "Game FPS and generated frames (+FG) are counted separately. Detailed adds timing and scale.",true},
 {Page::performance,"frame_generation","Frame generation","off:Off|30:2x  30 to 60|60:2x  60 to 120",
  "Adds a frame between real frames. Needs a steady source and adds latency. 120 needs a 120 Hz display."},
 {Page::performance,"fg_engine","FG engine","zerofg:ZeroFG 1.3|fh2:FH2 depth",
  "ZeroFG uses optical flow. Falls back to FH2 depth if unavailable. Enable Frame generation first."},
 {Page::performance,"scale","Render resolution","100:1280 x 720|90:1152 x 648|85:1088 x 612|75:960 x 540|70:896 x 504|65:832 x 468|60:768 x 432|50:640 x 360",
  "Sets the maximum scene size. Full resolution keeps distant signs and foliage sharp."},
 {Page::performance,"dynamic","Dynamic resolution","off:Off|90:90% minimum|85:85% minimum|75:75% minimum|70:70% minimum|65:65% minimum|60:60% minimum|50:50% minimum",
  "Lower the scene scale when the GPU is late. Off keeps your chosen resolution."},
 {Page::performance,"target","Dynamic target","60:60 FPS|90:90 FPS|120:120 FPS|30:30 FPS|40:40 FPS|45:45 FPS|50:50 FPS",
  "Sets the GPU time budget for dynamic resolution. Limited by the active frame rate.",true},
 {Page::performance,"aa","Anti-aliasing","off:Off|fxaa:FXAA|smaa:SMAA|2x:2x MSAA|4x:4x MSAA",
  "Smooths diagonal edges. MSAA uses more GPU memory and needs device support."},
 {Page::performance,"reflection_rate","Reflection update","preset:Preset|full:Full|half:1/2|quarter:1/4|sixth:1/6",
  "Spreads updates over several frames. Full keeps the original reflection timing.",true},
 {Page::performance,"blur","Motion blur",toggle,
  "Keep the original blur in motion or disable the speed blur effect."},
 {Page::display,"filter","Output scaling","bilinear:Bilinear|cas:CAS sharpen|fsr_lite:FSR 1 Lite|fsr:FSR 1 Full|nearest:Nearest|sgsr:SGSR 1",
  "SGSR and FSR 1 sharpen an enlarged picture. SGSR uses one pass.",true},
 {Page::display,"sharpness","Sharpening","50:50%|60:60%|70:70%|80:80%|90:90%|100:100%|0:0%|10:10%|20:20%|30:30%|40:40%",
  "Controls the strength of CAS or the sharpening pass of FSR 1 Full.",true},
 {Page::display,"anisotropy","Texture filtering","0:Game|2:2x|4:4x|8:8x|16:16x",
  "Improves road textures and markings at an angle. Higher values add GPU work."},
 {Page::display,"vrr","Variable refresh",toggle,
  "Allow variable refresh when supported. Fixed refresh can limit the available frame rates.",true},
 {Page::display,"position","Counter position","tl:Top left|tr:Top right|bl:Bottom left|br:Bottom right",
  "Move the counter away from the game HUD.",true},
 {Page::display,"meter_size","Counter size","100:Normal|125:Large|150:Extra large|75:Small",
  "Adjust the size of the FPS display.",true},
 {Page::world,"preset","World preset","original:Original|performance:Performance|balanced:Balanced",
  "Original keeps all detail. Performance spreads reflections. Balanced also trims distant scenery."},
 {Page::world,"objects","Object detail",distances,
  "Controls how far objects keep their detailed models."},
 {Page::world,"grass","Grass distance","100:Original|125:125%|150:150%|25:25%|50:50%|60:60%|75:75%|85:85%",
  "Controls the fade distance of grass and bushes."},
 {Page::world,"crowd","Crowds",distances,
  "Changes crowd size and the distance at which spectators appear."},
 {Page::world,"shadow_distance","Shadow distance",distances,
  "Adjusts how far shadows extend across the road."},
 {Page::world,"shadow_scale","Shadow quality","100:Original|85:85%|75:75%|60:60%|50:50%",
  "Sets sun shadow map resolution, independently of distance."},
 {Page::world,"reflection_distance","Reflection detail",distances,
  "Controls the distance visible in reflections. Even the lowest setting keeps live reflections."},
 {Page::world,"trees","Tree shadows",toggle,
  "Includes trees, bushes and fences in shadow maps."},
 {Page::camera,"fov","Field of view","100:Original|105:105%|110:110%|115:115%|120:120%|125:125%|130:130%|75:75%|80:80%|85:85%|90:90%|95:95%",
  "Change the viewing angle for driving cameras. A wider angle shows more of the road."},
 {Page::camera,"camera","Camera motion","100:Original|150:Strong|0:Off|50:Subtle|custom:Custom",
  "Adjust the four motion settings together or tune them separately."},
 {Page::camera,"gforce","Acceleration",forces,
  "Camera response to acceleration and braking."},
 {Page::camera,"lean","Cornering lean",forces,
  "Adjust the response to cornering and sideways slip."},
 {Page::camera,"shake","Speed shake",forces,
  "Control vibration from speed and road texture."},
 {Page::camera,"head","Head motion",forces,
  "Control cockpit movement from suspension and bumps."},
 {Page::system,"renderer","Renderer","auto:Auto|native:Native Vulkan|xenos:Xenos",
  "Auto prefers Vulkan. The advanced render options apply to the native renderer."},
 {Page::system,"recording","Command recording","auto:Worker|inline:Inline",
  "Use a dedicated recording thread on compatible systems."},
 {Page::system,"scheduling","CPU scheduling","auto:Split cores|system:System",
  "Use separate cores for decoding and recording or let the system schedule both."},
 {Page::system,"submit","Draws per batch","500:500|384:384|256:256|640:640|768:768|1024:1024",
  "Submit GPU work between passes. Smaller batches can reduce idle time."},
 {Page::system,"first_submit","First batch","100:100|64:64|128:128|192:192|256:256",
  "Controls how early the GPU may start the first batch of each frame."},
 {Page::system,"battery_limit","Battery FPS limit","same:Same as plugged|60:60 FPS|50:50 FPS|45:45 FPS|40:40 FPS|30:30 FPS|90:90 FPS",
  "Optional lower cap while unplugged. The normal frame limit returns on external power.",true},
 {Page::system,"battery_reflections","Battery reflections","same:Same as plugged|half:1/2 rate|quarter:1/4 rate|sixth:1/6 rate",
  "Limit reflection updates on battery power. All six faces still update in rotation.",true}
};
static_assert(std::size(rows)==fields && std::size(pages)==unsigned(Page::count));
constexpr int number(Text s) {
  int n=0;
  for(char c:s) {
    if(c<'0' || c>'9' || n>1000000) return 0;
    n=10*n+(c-'0');
  }
  return n;
}
constexpr Text trim(Text s) {
  auto p=s.find_first_not_of(" \t\r\n");
  if(p==s.npos)return {};
  return s.substr(p,s.find_last_not_of(" \t\r\n")-p+1);
}
constexpr unsigned find(Text key) {
  for(unsigned i=0;i<fields;++i) if(key==rows[i].key)return i;
  return fields;
}
struct Model {
  std::array<uint8_t,fields> selected{};
  constexpr bool operator==(const Model&) const = default;
  Text token(unsigned id) const {return rows[id].token(selected[id]);}
  Text label(unsigned id) const {return rows[id].label(selected[id]);}
  int value(unsigned id) const {return number(token(id));}
  bool on(unsigned id) const {return token(id)=="on";}
  bool set(unsigned id,Text token) {
    if(id>=fields)return false;
    for(unsigned i=0;i<rows[id].count();++i) if(rows[id].token(i)==token){
      selected[id]=uint8_t(i);
      return true;
    }
    return false;
  }
  void identifyCamera() {
    const Text n=token(gforce);
    if(n!=token(lean) || n!=token(shake) || n!=token(head) || !set(cameraPreset,n))
      set(cameraPreset,"custom");
  }
  void useCameraPreset() {
    Text v=token(cameraPreset);
    if(v!="custom") for(unsigned i=gforce;i<=head;++i)set(i,v);
  }
  void change(unsigned id,int delta) {
    if(id>=fields)return;
    const int n=int(rows[id].count())-(id==cameraPreset);
    int val=int(selected[id]);
    if(val>=n)val=delta<0?0:n-1;
    selected[id]=delta ? uint8_t((val+(delta>0?1:-1)+n)%n) : 0;
    if(id==cameraPreset)useCameraPreset();
    if(id>=gforce&&id<=head)identifyCamera();
  }
  bool parse(Text content) {
    bool valid=true;
    std::array<bool,fields> given{};
    if(content.starts_with("\xef\xbb\xbf"))content.remove_prefix(3);
    while(!content.empty()) {
      auto end=content.find('\n');
      auto line=trim(content.substr(0,end));
      content=end==Text::npos?Text{}:content.substr(end+1);
      line=trim(line.substr(0,line.find_first_of("#;")));
      if(line.empty())continue;
      auto eq=line.find('=');
      if(eq==Text::npos) { valid=false;continue; }
      auto id=find(trim(line.substr(0,eq)));
      auto item=trim(line.substr(eq+1));
      if(!set(id,item))valid=false;
      else given[id]=true;
    }
    if(given[cameraPreset] && token(cameraPreset)!="custom"){
      for(unsigned i=gforce;i<=head;++i)if(!given[i])set(i,token(cameraPreset));
    }
    identifyCamera();
    return valid;
  }
};
}
