#pragma once
#include <atomic>
#include <cstdint>

// Updated by the associated worker, sampled from the existing UI message loop.
namespace fh2load {
struct Stats {
  std::atomic<uint64_t> reads{}, bytes{}, failed{}, compiling{}, compiled{}, swaps{},
                        presents{}, draws{}, waits{}, merged{}, placeholders{};
};
inline Stats stats;
inline void tick(std::atomic<uint64_t>& value, uint64_t by = 1) {
  value.fetch_add(by, std::memory_order_relaxed);
}
void poll();
void wakeRing();
}
