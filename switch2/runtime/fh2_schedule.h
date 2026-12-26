#pragma once
#include <bit>
#include <cstdint>

// CPU numbers refer to the host's granted mask, never an Xbox processor ID.
// Do not reduce affinity on an applet or a restricted/nonstandard launch.
namespace fh2sched {
enum class Role : unsigned { decode, record, simulation, render, count };
struct Assignment { std::uint32_t mask{}; int ideal{-1}; };
struct Plan {
  std::uint32_t allowed{};
  bool split{};
  constexpr Assignment operator[](Role role) const {
    if (!split) return {};
    switch (role) {
      case Role::decode: return {0x10,4};
      case Role::record: return {0x02,1};
      case Role::simulation: return {allowed & ~0x12u,2};
      case Role::render: return {allowed & ~0x12u,3};
      default: return {};
    }
  }
};
constexpr Plan plan(std::uint64_t mask,bool requested) {
  if (mask>UINT32_MAX) return {};
  return {std::uint32_t(mask),requested && (mask&0x3f)==0x3f};
}
// Only at a render-pass boundary and only for work that the existing
// submission code deems safe. Don't cut tiny UI-only frames into extra jobs.
constexpr bool send(std::uint64_t draws,int interval,bool first,unsigned early=100) {
  return interval>0 && draws>=((first && std::uint32_t(interval)>early) ? early:std::uint32_t(interval));
}
// The game uses two guest vblanks per simulation step. Select only rates
// the active display can deliver evenly. No synthesized or uncapped guest ticks.
constexpr unsigned fallback(unsigned cap) {
  return cap && cap<60 ? 30 : 60;
}
constexpr unsigned forPanel(unsigned cap,bool allowVRR) {
  if (!allowVRR) {
    if (cap==45 || cap==50) return 40;
    if (cap==90) return 60;
  }
  return cap;
}
constexpr unsigned rate(unsigned cap,unsigned num,unsigned den,unsigned display,bool vrr) {
  const unsigned safe=fallback(cap);
  if (!num || !den || display!=120 || cap==60 || cap==30) return safe;
  const unsigned hz=den/num;
  const unsigned desired=forPanel(cap ? cap : 120,vrr);
  return hz>=desired ? desired : safe;
}
struct FacePattern {
  // FH2's own function clamps the face count to [1,6]. Alternate 1/2
  // for a quarter schedule and never stop advancing the environment map.
  bool odd{};
  int count(int period,int original) {
    if(period==4){ odd=!odd; return odd?1:2; }
    odd=false;
    return period==1?6:period==2?3:period==6?1:original;
  }
};
}
