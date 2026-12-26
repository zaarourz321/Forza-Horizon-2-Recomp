#pragma once
#include <atomic>
#include <cstdint>
namespace fh2settings {
struct Gate {
  enum State : unsigned { idle, request, showing, release };
  std::atomic<unsigned> state{idle};
  std::atomic<bool> ready{false};
  // Written only by the input driver, which already serializes Slot access.
  bool held=false;
  bool mask(bool chord,bool navigation) {
    if(!ready.load(std::memory_order_acquire)){held=chord;return false;}
    auto current=state.load(std::memory_order_acquire);
    if(current==idle && chord && !held){
      state.store(request,std::memory_order_release);
      current=request;
    }
    held=chord;
    // B and the shoulder keys must be released before the next game action.
    // Do not require releasing the accelerator or centering an analog stick.
    if(current==release && !navigation && !chord){
      state.store(idle,std::memory_order_release);
      return false;
    }
    return current!=idle;
  }
  void disconnect() {
    held=false;
    unsigned prev=release;
    state.compare_exchange_strong(prev,idle,std::memory_order_acq_rel);
  }
  bool openFromVideo(){
    unsigned before=idle;
    return ready.load(std::memory_order_acquire) &&
           state.compare_exchange_strong(before,request,std::memory_order_acq_rel);
  }
  bool take() {
    unsigned desired=request;
    return state.compare_exchange_strong(desired,showing,std::memory_order_acq_rel);
  }
  void close(){state.store(release,std::memory_order_release);}
};
inline Gate gate{};

// The platform's default UI redraw loop paints at the swapchain rate.
// While Advanced owns input, coalesce pending paints to 60 Hz. Never sleep
// in a GPU critical section or consume a pending paint before its deadline.
// Applet events and controller input still wake the normal message loop.
struct MenuMetrics {
  // The same UI thread owns dialog lifetime, drawing and heartbeat reads.
  bool open=false;
  uint64_t start{},used{},paints{};
  void enter(uint64_t now){if(!open){start=now;open=true;}}
  void leave(uint64_t now){if(open && now>=start)used+=now-start;open=false;}
  uint64_t take(uint64_t now) {
    auto elapsed=used;
    used=0;
    if(open){if(now>=start)elapsed+=now-start;start=now;}
    return elapsed;
  }
};
struct MenuPacing {
  static constexpr uint64_t period=16666667;
  uint64_t due{};
  uint64_t wait(bool active,uint64_t now,uint64_t usual) {
    if(!active){due=0;return usual;}
    if(!due||now>=due)return 0;
    return due-now<usual?due-now:usual;
  }
  bool paint(bool active,uint64_t now) {
    if(!active){due=0;return true;}
    if(due && now<due)return false;
    // Maintain an absolute cadence across small scheduling variations,
    // but never play catch-up paints after a late frame or HOME.
    due=(!due || now-due>period/4?now:due)+period;
    return true;
  }
};

}
