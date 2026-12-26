#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
namespace fh2scale {
inline std::atomic<unsigned> target{60};
struct Governor {
  unsigned ceiling=100, floor=100, current=100, middle=100, lastTarget=0;
  unsigned late=0, early=0, count=0, settle=0;
  uint64_t lastJobs=0,lastGpuNs=0,lastUs=0;
  std::array<uint32_t,32> timeUs{},costUs{};
  void setup(unsigned cap,unsigned min,bool largeBuffers){
    ceiling=std::clamp(cap,12u,100u);
    floor=min>=50&&min<ceiling?min:ceiling;
    current=ceiling;
    // At most three persistent scene/depth target sets, or just two
    // with MSAA. Reflections and shadows keep their own dimensions.
    middle=!largeBuffers&&ceiling-floor>=20?((floor+ceiling+5)/10)*5:floor;
    lastTarget=0;lastJobs=lastGpuNs=lastUs=0;reset(4);
  }
  bool enabled() const{return floor<ceiling;}
  void reset(unsigned ignored){
    count=late=early=0;
    settle=ignored;
  }
  bool frame(uint64_t us,uint64_t jobs,uint64_t gpuNs,unsigned fps){
    if(!enabled())return false;
    const auto dt=us-lastUs, samples=jobs-lastJobs, work=gpuNs-lastGpuNs;
    lastUs=us;lastJobs=jobs;lastGpuNs=gpuNs;
    fps=std::clamp(fps,24u,120u);
    if(lastTarget!=fps||!dt||dt>125000||work>240000000||samples>4){
      lastTarget=fps;reset(6);return false;
    }
    // Fence completions can arrive in groups. No readbacks, sleeps,
    // estimates from VBlank or speculative changes on a missing timestamp.
    if(!samples||work<samples*100000)return false;
    if(settle){--settle;return false;}
    costUs[count]=uint32_t(work/(1000*samples));
    timeUs[count]=uint32_t(dt);
    if(++count<timeUs.size())return false;
    count=0;
    std::sort(costUs.begin(),costUs.end());
    std::sort(timeUs.begin(),timeUs.end());
    unsigned budget=1000000u/fps;
    // A new road segment or a shader build is not an overload. Require
    // sustained pressure in the majority of the last 32 normal samples.
    unsigned gpu=costUs[18],wall=timeUs[18];
    unsigned lower=current>middle?middle:floor;
    unsigned higher=current<middle?middle:ceiling;
    const bool urgent=gpu*100u>budget*109u;
    const bool miss=wall*100u>budget*105u&&gpu*100u>budget*89u;
    const bool room=uint64_t(costUs[24])*higher*higher*100 <
                    uint64_t(budget)*current*current*86;
    late=(urgent||miss)?std::min(3u,late+1):0;
    early=room?std::min(5u,early+1):0;
    if(current>floor&&(urgent||late>=2)){
      current=lower;reset(14);return true;
    }
    if(current<ceiling&&early>=4){
      current=higher;reset(16);return true;
    }
    return false;
  }
};
// Guest EDRAM base is 12 bits. Keep all original key bits and reserve
// a disjoint upper byte only for the scaled scene's persistent resources.
constexpr uint64_t targetKey(uint64_t key,unsigned pitch,const Governor& governor){
  return pitch==1280&&governor.floor<governor.ceiling?
    (key|(uint64_t(governor.current)<<48)):key;
}
}
