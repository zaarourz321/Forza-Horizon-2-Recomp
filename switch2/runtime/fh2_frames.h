#pragma once
#include <atomic>
#include <cstdint>

namespace fh2perf {
// The presenter serializes main target paints, even when it changes threads.
// Only its successful, non-interpolated guest sequence numbers reach the HUD.
// Application loop readers use the published totals, never the mutable sample.
struct Meter {
  uint64_t latest{}, anchorUs{}, previousUs{};
  uint32_t intervals{};
  int32_t fps{-1};
  uint32_t tenths{};
  uint64_t worstUs{};
  bool sample(uint64_t sequence,uint64_t nowUs) {
    const bool newFrame=sequence && sequence!=latest;
    if (!latest) {
      if (newFrame) {
        latest=sequence;
        previousUs=anchorUs=nowUs;
      }
      return newFrame;
    }
    if (nowUs<anchorUs || nowUs<previousUs) {
      anchorUs=previousUs=nowUs;
      intervals=0;
      fps=-1;
      tenths=0;
      worstUs=0;
      if (newFrame) latest=sequence;
      return newFrame;
    }
    if (newFrame) {
      latest=sequence;
      ++intervals;
      if (nowUs-previousUs>worstUs) worstUs=nowUs-previousUs;
      previousUs=nowUs;
    }
    const uint64_t span=nowUs-anchorUs;
    if (span>=1000000) {
      tenths=intervals && span<=uint64_t(intervals)*99999 ? uint32_t((span+50*intervals)/(100*intervals)) : 0;
      fps=int32_t((uint64_t(intervals)*1000000+span/2)/span);
      anchorUs=nowUs;
      intervals=0;
    }
    return newFrame;
  }
};
inline std::atomic<bool> visible{true};
// Size in percent, corner (bit 0 right / bit 1 bottom) and detailed view.
inline std::atomic<unsigned> hud{100},sceneScale{100};
inline std::atomic<int> exportedFps{-1};
inline std::atomic<uint64_t> delivered{}, slowFrames{}, longFrames{};
// Quarter-millisecond bins, rounded up. Overflow is reported explicitly.
// The display path uses one relaxed increment per unique game frame.
constexpr unsigned overflow=513;
inline std::atomic<uint32_t> pacing[overflow+1]{};
inline void interval(uint64_t us) {
  const unsigned slot=us>128000?overflow:unsigned((us+249)/250);
  pacing[slot].fetch_add(1,std::memory_order_relaxed);
}
struct FrameWindow {
  uint32_t previous[overflow+1]{};
  struct Summary {
    unsigned count{},within17{},over128{},p50{},p95{},p99{};
  };
  Summary read() {
    Summary s{};
    uint32_t delta[overflow+1];
    for(unsigned k=0;k<=overflow;++k) {
      const auto n=pacing[k].load(std::memory_order_relaxed);
      delta[k]=n-previous[k];previous[k]=n;
      s.count+=delta[k];
      if(k<=68)s.within17+=delta[k];
    }
    s.over128=delta[overflow];
    if(!s.count)return s;
    auto quantile=[&](unsigned p){
      const auto target=(uint64_t(s.count)*p+99)/100;
      uint64_t n=0;
      for(unsigned k=0;k<overflow;++k) {
        n+=delta[k];
        if(n>=target)return k*250;
      }
      return overflow*250;
    };
    s.p50=quantile(50);s.p95=quantile(95);s.p99=quantile(99);
    return s;
  }
};
inline Meter meter;
}

// Keep this entry point independent of the clock and driver for NRO tests.
extern "C" __attribute__((noinline)) int32_t FH2FrameAccepted(uint64_t sequence,uint64_t nowUs);
