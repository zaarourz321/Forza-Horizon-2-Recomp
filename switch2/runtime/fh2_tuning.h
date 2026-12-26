#pragma once
#include "fh2_quality.h"
#include <string>
namespace fh2settings {
constexpr unsigned facePeriod(Text option) {
  return option=="full"?1u:option=="half"?2u:option=="quarter"?4u:option=="sixth"?6u:0u;
}
inline unsigned activeLimit(const Model& m,bool unplugged) {
  auto cap=unsigned(m.value(frameLimit));
  auto battery=unsigned(m.value(batteryCap));
  return unplugged&&battery?(!cap?battery:std::min(cap,battery)):cap;
}
inline unsigned activePeriod(const Model& m,bool unplugged,Text bootPreset) {
  auto normal=facePeriod(m.token(mirrorRate));
  auto battery=facePeriod(m.token(batteryMirrors));
  if(!unplugged||!battery)return normal;
  // 'preset' defers to the six, two or one face schedule selected at boot.
  if(!normal && ((bootPreset=="performance"&&battery<4)||bootPreset=="balanced"))return normal;
  return std::max(normal,battery);
}
inline unsigned meterConfig(const Model& m) {
  return unsigned(m.value(meterSize))|(unsigned(m.selected[meterPosition])<<8)|
         ((m.token(frameMeter)=="detailed")?1024u:0u);
}
inline std::string percent(int n) {
  char s[20];
  std::snprintf(s,sizeof(s),"%d.%02d",n/100,n%100);
  return s;
}
inline Text effect(const Model& m) {
  const auto t=m.token(outputFilter);
  return t=="fsr_lite"?"fsr":t=="nearest"?"bilinear":t;
}
template<class Set>
inline void setStartup(const fh2perf::Options& options,Set set) {
  const auto& m=options.model;
  auto scalar=[&](const char* key,Field field,const char* base){
    if(m.token(field)=="preset")set(key,base);
    else set(key,percent(m.value(field)).c_str());
  };
  auto exact=[&](const char* key,Field id){set(key,std::string(m.token(id)).c_str());};
  const auto& q=*options.quality;
  set("fh2_reflexo_faces",q.faces);
  scalar("fh2_mundo_objetos",viewRange,q.objects);
  scalar("fh2_mundo_reflexos",mirrorRange,q.reflections);
  scalar("fh2_mundo_sombras",shadowRange,q.shadows);
  scalar("fh2_mundo_multidao",crowd,q.crowd);
  scalar("fh2_mundo_grama",grassRange,"1.0");
  exact("fh2_nativo_escala",renderScale);
  set("fh2_scale_floor",std::to_string(m.value(adaptiveFloor)).c_str());
  exact("fh2_scale_target",adaptiveTarget);
  exact("nfsmw_nativo_sombras_escala",shadowMap);
  exact("nfsmw_nativo_anisotropico",anisotropy);
  exact("fh2_nativo_envio_parcial",submit);
  set("nfsmw_sombras_sin_vegetacion",m.on(treeShadows)?"false":"true");
  set("nfsmw_nativo_sin_desenfoque",m.on(motionBlur)?"false":"true");
  const auto aa=m.token(antialias);
  set("nfsmw_antialiasing",aa=="fxaa"?"fxaa":"apagado");
  set("fh2_smaa",aa=="smaa"?"true":"false");
  set("fh2_nativo_msaa",aa=="4x"?"4":aa=="2x"?"2":"0");
  set("present_effect",std::string(effect(m)).c_str());
  set("present_nearest",m.token(outputFilter)=="nearest"?"true":"false");
  set("present_fh2_lite",m.token(outputFilter)=="fsr_lite"?"true":"false");
  set("present_fsr_max_upsampling_passes","1");
  set("present_fsr_sharpness_reduction",percent(200-2*m.value(sharpness)).c_str());
  set("present_cas_additional_sharpness",percent(m.value(sharpness)).c_str());
}
}
