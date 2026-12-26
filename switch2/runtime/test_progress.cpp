#include "fh2_progress.h"
#include <cassert>
#include <chrono>
#include <cstdio>
#include <thread>
using namespace std::chrono_literals;
static_assert(fh2pm4::pauseUS(0,250)==50);
static_assert(fh2pm4::pauseUS(2,0)==50);
static_assert(fh2pm4::pauseUS(3,85)==85);
static_assert(fh2pm4::pauseUS(30,1000)==350);
static_assert(fh2pm4::pauseUS(60,5000)==750);
static_assert(fh2pm4::pauseUS(600,-5)==50);
int main(){
  fh2pm4::Progress queue;
  assert(queue.wait(10s,[]{return true;}));
  assert(!queue.memoryProgress());
  int probes=0;
  assert(queue.wait(1s,[&]{
    if(++probes==2)assert(!queue.memoryProgress());
    return probes==2;
  }));
  probes=0;
  assert(!queue.wait(1s,[&]{
    if(++probes==2)assert(queue.memoryProgress());
    return false;
  },true));
  assert(probes==3);
  probes=0;
  assert(queue.wait(1s,[&]{
    if(++probes==2)assert(queue.memoryProgress());
    return probes==3;
  },true));
  probes=0;
  assert(queue.wait(1s,[&]{
    if(++probes==2)queue.signal();
    return probes==3;
  },true));
  bool armed=false;
  assert(queue.wait(10s,[&]{ if(armed)return true; armed=true;queue.signal();return false;}));
  auto begin=std::chrono::steady_clock::now();
  assert(!queue.wait(300us,[]{return false;}));
  assert(std::chrono::steady_clock::now()-begin>=300us);
  // A wake by itself cannot complete a fence.
  int n=0;
  assert(!queue.wait(10s,[&]{if(++n==2)queue.signal();return false;}));
  constexpr unsigned total=100000;
  std::atomic<unsigned> fence{0},consumed{0};
  std::atomic<bool> exit{false};
  std::thread publisher([&]{
    for(unsigned i=1;i<=total;++i) {
      while(consumed.load(std::memory_order_acquire)+1<i) std::this_thread::yield();
      if(i%64==0)std::this_thread::sleep_for(12us);
      fence.store(i,std::memory_order_release);
      queue.signal();
    }
  });
  std::thread noise([&]{
    while(!exit.load(std::memory_order_acquire)) {
      queue.signal();
      std::this_thread::sleep_for(80us);
    }
  });
  unsigned received=0;
  for(unsigned i=1;i<=total;++i){
    auto ready=[&]{return fence.load(std::memory_order_acquire)>=i;};
    while(!queue.wait(100us,ready)){}
    assert(ready());++received;
    consumed.store(i,std::memory_order_release);
  }
  exit.store(true,std::memory_order_release);
  publisher.join(); noise.join();
  assert(received==total);
  std::thread finish([&]{std::this_thread::sleep_for(1ms);fence.store(total+1);queue.signal();});
  assert(queue.wait(1s,[&]{return fence.load()==total+1;}));finish.join();
  puts("progress: 100000 fence handoffs with unrelated signal traffic, timeouts, wake during arming, shutdown passed");
}
