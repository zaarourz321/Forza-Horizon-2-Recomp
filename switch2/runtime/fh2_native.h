#pragma once
#include <atomic>
#include <cstdint>
#include <fh2_loading.h>
#include <fh2_schedule.h>

namespace fh2vk {
// Only the command consumer updates the current frame. Publish totals once
// per game Swap, rather than touching a shared cache line at every draw.
inline std::atomic<bool> active{};
void sleepVblank(int64_t ns);
bool canRecord();
void initRecorder();
void configureCores(bool requested);
void assign(fh2sched::Role role);
void describeCores(char* out, unsigned capacity);
inline std::atomic<unsigned> facePeriod{};
inline unsigned firstBatch=100;
void requestRefresh(unsigned cap,bool allowVRR=true);
int checkPower(unsigned& result);
void closePower();
void onSwapchain();
void onPresented();
void describeRate(char* out,unsigned capacity);
inline std::atomic<unsigned> realLimit{60};
inline thread_local bool consumer=false;
struct Packet { uint64_t requests{}, draws{}, failed{}, commands{}, binds{}, reuse{}, cpu_ns{}; };
struct Totals {
  std::atomic<uint64_t> warmed{};
  // The consumer publishes batches here. All render loop counters are
  // monotonic for one game session, independent of the SDK log interval.
  std::atomic<uint64_t> ring_ns{}, guest_wait_ns{}, gpu_ns{}, gpu_jobs{};
  std::atomic<uint64_t> requests{}, draws{}, failed{}, commands{}, binds{}, reuse{}, cpu_ns{}, missed{};
};
inline Packet frame;
inline Totals total;
inline void swap() {
  fh2load::tick(fh2load::stats.draws,frame.draws);
  fh2load::tick(fh2load::stats.swaps);
  total.requests.fetch_add(frame.requests,std::memory_order_relaxed);
  total.draws.fetch_add(frame.draws,std::memory_order_relaxed);
  total.failed.fetch_add(frame.failed,std::memory_order_relaxed);
  total.commands.fetch_add(frame.commands,std::memory_order_relaxed);
  total.binds.fetch_add(frame.binds,std::memory_order_relaxed);
  total.reuse.fetch_add(frame.reuse,std::memory_order_relaxed);
  total.cpu_ns.fetch_add(frame.cpu_ns,std::memory_order_relaxed);
  frame={};
}
}
