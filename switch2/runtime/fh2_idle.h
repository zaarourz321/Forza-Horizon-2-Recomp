#pragma once
#include "nativo/fh2_progress.h"
#include <atomic>
#include <chrono>
#include <cstdint>

// The render pump's no-work branch asks for an alertable zero-length sleep.
// A completed push wakes that same queue. We never infer fence completion
// or change a guest counter. Even if a new code path writes without going
// through the producer, the original loop runs again within a short timeout.
namespace fh2idle {
struct Ticket {
  uint32_t stream{},epoch{};
  bool noWork=false;
};
struct Gate {
  alignas(64) std::atomic<uint32_t> stream{},epoch{};
  alignas(64) std::atomic<uint64_t> waits{},signals{},wakes{},busy{},idle{};
  fh2pm4::Progress ready;
  Ticket begin(uint32_t q){
    if(stream.load(std::memory_order_relaxed)!=q)stream.store(q,std::memory_order_release);
    return {q,epoch.load(std::memory_order_acquire),false};
  }
  void publish(uint32_t q){
    if(!q||q!=stream.load(std::memory_order_acquire))return;
    epoch.fetch_add(1,std::memory_order_release);
    ready.signal();
    signals.fetch_add(1,std::memory_order_relaxed);
  }
  static constexpr unsigned delay(unsigned polls){
    return polls<5 ? 0u : polls<8 ? 40u : polls<14 ? 95u : 240u;
  }
  void finish(Ticket t,unsigned& streak){
    if(!t.noWork || !t.stream){
      busy.fetch_add(1,std::memory_order_relaxed);
      streak=0;return;
    }
    idle.fetch_add(1,std::memory_order_relaxed);
    const auto changed=[&]{return epoch.load(std::memory_order_acquire)!=t.epoch ||
                                  stream.load(std::memory_order_acquire)!=t.stream;};
    if(changed()){streak=0;return;}
    if(streak<14)++streak;
    const unsigned us=delay(streak);
    if(!us)return;
    waits.fetch_add(1,std::memory_order_relaxed);
    if(ready.wait(std::chrono::microseconds(us),changed)){
      wakes.fetch_add(1,std::memory_order_relaxed);streak=0;
    }
  }
};
inline Gate gate{};
// Keep the pump marker in TLS. Never keep a guest hook's stack address
// past a possible non-local exit from the emulated code.
struct Pump {
  bool active=false, noWork=false;
  struct Scope {
    Pump& state;
    explicit Scope(Pump& s):state(s){state.noWork=false;state.active=true;}
    ~Scope(){state.active=false;}
  };
};
inline thread_local Pump pump;
inline thread_local unsigned streak{};
}
