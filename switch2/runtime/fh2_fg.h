#pragma once
#include <atomic>
#include <cstdint>

// The display and the game's simulation must never use the same doubled rate.
// All counters here observe successful Vulkan presentations. They do not
// measure panel scanout and never count input events, requests, or repaints.
namespace fh2fg {
inline std::atomic<unsigned> requested{};   // base FPS, 0 = original path
inline std::atomic<bool> failed{};
inline std::atomic<unsigned> recordedEngine{}; // 1 = built-in, 2 = ZeroFG
inline const char* activeEngine(){
  const auto id=recordedEngine.load(std::memory_order_relaxed);
  return id==2?"ZeroFG":id==1?"FH2":"pending";
}
inline std::atomic<uint64_t> sent{};
inline std::atomic<int> exported{-1};
constexpr unsigned doubledFlag=512;
constexpr unsigned choose(unsigned regular,unsigned wanted,bool unavailable){
  // Cap 40/45/50 cannot guarantee a fixed cadence of two on both displays.
  // Respect the user's ceiling even on battery. Use a stable 30 to 60 pair.
  if(!wanted||unavailable)return regular;
  const unsigned source=(wanted>=60&&(!regular||regular>=60))?60:30;
  return (source*2)|doubledFlag;
}
constexpr unsigned simulation(unsigned request,unsigned output){
  return request&doubledFlag?(output>=120?60u:30u):output;
}
inline bool running(){
  return requested.load(std::memory_order_relaxed) && !failed.load(std::memory_order_relaxed);
}
// A repaint of the same history pair, a normal game frame or a failed
// intermediate must not raise the generated rate.
struct Counter {
  uint64_t last{},start{};
  uint32_t n{};
  int value{-1};
  bool started{};
  bool accept(uint64_t seq,uint64_t now){
    if(!started||now<start){
      start=now;n=0;value=-1;started=true;last=seq;
      return seq!=0;
    }
    bool fresh=seq && seq!=last;
    if(fresh){last=seq;++n;}
    const auto dt=now-start;
    if(dt>=1000000){
      value=dt>3000000?0:int((uint64_t(n)*1000000+dt/2)/dt);
      n=0; start=now;
    }
    return fresh;
  }
};
inline Counter counter;
inline void accepted(uint64_t sequence,uint64_t us){
  if(!running())return;
  if(counter.accept(sequence,us))sent.fetch_add(1,std::memory_order_relaxed);
  exported.store(counter.value,std::memory_order_relaxed);
}
}
