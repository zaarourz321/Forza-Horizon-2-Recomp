#pragma once
#include <bit>
#include <cstdint>
#include <cmath>
#include "fh2_controls.h"

// The title's loaded camera data, after title parsing. Never edit a game
// archive, manifest, controller setting, car or simulation parameter.
namespace fh2lens {
struct Plan {
  int angle=100, accel=100, turn=100, shake=100, bumps=100;
  bool changed()const{return angle!=100||accel!=100||turn!=100||shake!=100||bumps!=100;}
  // Fields from the game's CameraPhysics InputType and OutputType tables.
  // Outputs 0..7 are camera/car-space offsets and impulses. Never change
  // steering, collision responses, photo effects or head-tracking offsets.
  int factor(uint32_t input,uint32_t noise,uint32_t output)const{
    if(output>7||noise>4)return 100;
    switch(input){
      case 2:case 11:return accel;                     // longitudinal G and slip
      case 1:case 9:case 10:return turn;              // lateral G and slip
      case 12:case 13:return noise?shake:100;         // speed noise only
      case 15:case 16:case 17:case 18:case 19:case 20:
      case 35:case 36:return bumps;                   // suspension and landings
      default:return 100;
    }
  }
};
inline Plan configured{};
inline void configure(const fh2settings::Model& m) {
  using namespace fh2settings;
  configured={m.value(viewAngle),m.value(gforce),m.value(lean),m.value(shake),m.value(head)};
}
constexpr uint32_t driveCaller=0x829cc8e8;
constexpr uint32_t stride=272;
struct Field { uint32_t address;float defaultAngle; };
constexpr Field fov[]{
  {0x83390518u,48.5f}, // chase near
  {0x83390558u,58.0f}, // chase far
  {0x833901a0u,53.0f}, // bumper
  {0x833901a8u,66.0f}, // hood
  {0x833901d8u,62.0f}  // driver
};
struct Applied {unsigned angles=0,layers=0;};
template<class Read,class Write>
inline Applied apply(const Plan& settings,uint32_t caller,uint32_t list,Read read,Write write){
  Applied result{};
  if(caller!=driveCaller||!settings.changed()||list<0x10000u||list>0xfffffff0u||(list&3u))return result;
  const auto begin=read(list),end=read(list+4);
  if(begin<0x10000u||(begin&3u)||end<=begin||(end-begin)%stride)return result;
  switch((end-begin)/stride){
    // Both shipping sets: CameraPhysics and CameraPhysicsSansEffects.
    case 80:case 75:case 51:case 47:case 46:case 25:case 26:case 27:break;
    default:return result;
  }
  if(settings.angle!=100){
    for(auto key:fov){
      // One pass may initialize several groups. Never compound a previous
      // scale or replace an angle set by a different camera mode.
      if(read(key.address)==std::bit_cast<uint32_t>(key.defaultAngle)){
        write(key.address,std::bit_cast<uint32_t>(key.defaultAngle*(float(settings.angle)*.01f)));
        ++result.angles;
      }
    }
  }
  for(auto layer=begin;layer<end;layer+=stride){
    int percent=settings.factor(read(layer+68),read(layer+72),read(layer+76));
    if(percent==100)continue;
    const float factor=float(percent)*.01f;
    for(unsigned offset:{224u,228u,232u}){
      const auto p=layer+offset;
      const auto f=std::bit_cast<float>(read(p));
      if(!std::isfinite(f)||f==0||std::fabs(f)>1024)continue;
      write(p,std::bit_cast<uint32_t>(f*factor));
    }
    ++result.layers;
  }
  return result;
}
}
