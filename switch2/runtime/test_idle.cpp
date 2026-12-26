#include "fh2_idle.h"
#include <cassert>
#include <cstdio>
#include <thread>
using namespace std::chrono_literals;
using namespace fh2idle;

int main(){
  static_assert(!Gate::delay(4) && Gate::delay(5)==40 && Gate::delay(8)==95);
  static_assert(Gate::delay(14)==240 && Gate::delay(1000)==240);
  Gate g;
  constexpr uint32_t q=0x34000;
  unsigned streak=14;
  g.finish(g.begin(q),streak);
  assert(!streak && !g.waits && g.busy==1);
  auto t=g.begin(q);
  t.noWork=true;
  g.publish(0);
  g.publish(q+4);
  assert(!g.signals && g.epoch==t.epoch);
  for(unsigned i=0;i<4;++i)g.finish(t,streak);
  assert(streak==4 && !g.waits);
  auto before=std::chrono::steady_clock::now();
  g.finish(t,streak);
  assert(std::chrono::steady_clock::now()-before>=40us);
  assert(g.waits==1 && !g.wakes);
  g.publish(q);
  g.finish(t,streak);
  assert(!streak && g.waits==1 && g.signals==1);
  streak=14;
  t=g.begin(q);
  t.noWork=true;
  g.begin(q+24);
  g.finish(t,streak);
  assert(!streak && g.waits==1);
  g.epoch.store(UINT32_MAX);
  t=g.begin(q);
  t.noWork=true;
  g.publish(q);
  g.finish(t,streak);
  assert(!streak && g.waits==1 && !g.epoch);
  try {
    Pump::Scope scope(pump);
    assert(pump.active && !pump.noWork);
    pump.noWork=true;
    throw 1;
  } catch(int) {}
  assert(!pump.active);
  {
    Pump::Scope scope(pump);
    assert(!pump.noWork);
  }
  unsigned total=20000;
  std::atomic<unsigned> ask{},ack{};
  std::thread producer([&]{
    assert(!pump.active);
    for(unsigned i=1;i<=total;++i){
      while(ask.load(std::memory_order_acquire)<i) std::this_thread::yield();
      if(i%32==0)std::this_thread::sleep_for(20us);
      g.publish(q+4);
      g.publish(q);
      ack.store(i,std::memory_order_release);
    }
  });
  for(unsigned i=1;i<=total;++i){
    streak=14;
    t=g.begin(q);
    t.noWork=true;
    ask.store(i,std::memory_order_release);
    g.finish(t,streak);
    while(ack.load(std::memory_order_acquire)<i) std::this_thread::yield();
    assert(g.epoch==i);
    if(streak)g.finish(t,streak);
    assert(!streak);
  }
  producer.join();
  assert(g.wakes<=g.waits && g.signals==total+2);
  std::printf("PASS %u real producer handoffs, %llu waits, %llu wakeups, wraparound, stale tickets and unrelated queues\n",
    total,(unsigned long long)g.waits.load(),(unsigned long long)g.wakes.load());
}
