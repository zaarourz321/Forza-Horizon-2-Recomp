#pragma once
#include <atomic>
#include <chrono>
#include <cstdint>
#if defined(__SWITCH2__)
#include "fh2_stall.h"
#else
#include <condition_variable>
#include <mutex>
#endif

namespace fh2pm4 {
// Exactly one consumer, any number of publishers. A signal is a hint to
// recheck the game state. It never completes a guest fence by itself.
// arm/fetch are exchanges, so a producer that wins the race before arming
// publishes its changes to the predicate's second read.
class alignas(64) Progress {
  std::atomic<uint32_t> armed_{};
#if !defined(__SWITCH2__)
  std::mutex lock_;
  std::condition_variable changed_;
#endif
 public:
  void signal() {
    if(!armed_.exchange(0,std::memory_order_acq_rel)) return;
    notify();
  }
  // The guest can release WAIT_REG_MEM from a display interrupt without
  // advancing CP_RB_WPTR. Avoid waiting out a poll interval in that case.
  // Do not wake a consumer sleeping on a genuinely empty command queue.
  bool memoryProgress() {
    if(armed_.load(std::memory_order_acquire)!=2u)return false;
    uint32_t state=2;
    if(!armed_.compare_exchange_strong(state,0,std::memory_order_acq_rel))return false;
    notify();
    return true;
  }
 private:
  void notify() {
#if defined(__SWITCH2__)
    fh2stall::wake(armed_);
#else
    { std::lock_guard<std::mutex> hold(lock_); }
    changed_.notify_one();
#endif
  }
 public:
  template<class Duration,class Ready>
  bool wait(Duration d,Ready ready,bool watchMemory=false) {
    const uint32_t token=watchMemory?2u:1u;
    if(ready()) return true;
    armed_.exchange(token,std::memory_order_acq_rel);
    if (ready()) {
      armed_.exchange(0,std::memory_order_acq_rel);
      return true;
    }
#if defined(__SWITCH2__)
    fh2stall::wait(armed_,token,std::chrono::duration_cast<std::chrono::nanoseconds>(d).count());
#else
    {
      std::unique_lock<std::mutex> hold(lock_);
      changed_.wait_for(hold,d,[&] { return !armed_.load(std::memory_order_acquire); });
    }
#endif
    armed_.exchange(0,std::memory_order_acq_rel);
    return ready();
  }
};
constexpr uint32_t pauseUS(uint32_t loops,int32_t limit) {
  const uint32_t max=limit<50?50u:uint32_t(limit);
  // Tight for a short producer handoff, then back off while reading
  // streaming data. Timed checks cover stores with no CP submission.
  const uint32_t n=loops<3 ? 50 : loops<8 ? 100 : loops<24 ? 200 : loops<56 ? 350 : 750;
  return n<max?n:max;
}
} // namespace fh2pm4
