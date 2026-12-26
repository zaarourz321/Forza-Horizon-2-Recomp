#pragma once
#include <atomic>
#include <cstdint>
#include <mutex>

namespace fh2stall {
using Word=std::atomic<uint32_t>;
using Total=std::atomic<uint64_t>;
using Label=std::atomic<const char*>;
inline Label cp{"startup"}, display{"idle"};
inline Word packet{}, read{}, write{}, waitAddress{}, waitMask{}, waitRef{}, waitValue{},
            pollPC{}, spinOwner{}, spinWaiter{}, spinPC{}, spins{}, irqWaiting{}, irqSource{},
            irqActive{}, vblank{}, vblankDone{}, submits{}, complete{}, fenceTimeouts{},
            frameBegun{}, frameDone{}, pairCalls{}, pairSuppressed{}, wakeFailures{};
inline Total lastVS{}, lastPS{}, polls{};
inline std::atomic<bool> isolateBillboard{false};
inline bool omit(uint64_t vs, uint64_t ps, bool writes) {
  if (vs!=0x92ED1B390014EB4Dull || ps!=0xDCA57B9428AAD110ull) return false;
  pairCalls.fetch_add(1,std::memory_order_relaxed);
  if (writes || !isolateBillboard.load(std::memory_order_relaxed)) return false;
  pairSuppressed.fetch_add(1,std::memory_order_relaxed);
  return true;
}
inline std::recursive_mutex interrupts;
inline void set(Label& out,const char* stage) {out.store(stage,std::memory_order_relaxed);}
struct Stage {
  Label& out;
  const char* previous;
  Stage(Label& o,const char* where):out(o),previous(o.load(std::memory_order_relaxed)) {set(out,where);}
  ~Stage() {set(out,previous);}
};
struct Worker {
  Word pcr{}, pc{}, arg{}, hits{}, pending{}, entry{}, host{}, exited{}, caller{}, outer{},
       handles[3]{}, count{}, all{}, signal{}, result{}, entered{}, finished{}, timeoutCount{},
       eventCount{}, lastEvent{}, lastEventPC{}, eventAction{};
  Label call{};
};
inline Worker workers[128]{};
inline Word used{};
inline thread_local Worker* currentWorker=nullptr;
inline thread_local uint32_t callerPC{},parentPC{};
struct Caller {
  uint32_t prior;
  explicit Caller(uint32_t pc):prior(parentPC) {parentPC=callerPC; callerPC=pc;}
  ~Caller() {callerPC=parentPC; parentPC=prior;}
};
inline Worker* slot(uint32_t pcr) {
  if (!currentWorker) {
    auto n=used.fetch_add(1,std::memory_order_relaxed);
    if(n>=128) return nullptr;
    currentWorker=&workers[n];
  }
  currentWorker->pcr.store(pcr,std::memory_order_relaxed);
  return currentWorker;
}
inline void startWorker(uint32_t pcr,uint32_t start,uint32_t host) {
  if(auto* w=slot(pcr)) {
    w->entry.store(start,std::memory_order_relaxed);
    w->host.store(host,std::memory_order_release);
  }
}
inline void endWorker() {
  if(currentWorker) currentWorker->exited.store(1,std::memory_order_release);
}
inline void event(uint32_t handle,uint32_t action) {
  if(auto* w=currentWorker) {
    w->lastEvent.store(handle,std::memory_order_relaxed);
    w->lastEventPC.store(callerPC,std::memory_order_relaxed);
    w->eventAction.store(action,std::memory_order_relaxed);
    w->eventCount.fetch_add(1,std::memory_order_relaxed);
  }
}
inline void waitSet(uint32_t n, bool all, uint32_t a, uint32_t b=0, uint32_t c=0, uint32_t signal=0) {
  if(auto* w=currentWorker) {
    w->handles[0].store(a,std::memory_order_relaxed);
    w->handles[1].store(b,std::memory_order_relaxed);
    w->handles[2].store(c,std::memory_order_relaxed);
    w->signal.store(signal,std::memory_order_relaxed);
    w->all.store(all,std::memory_order_relaxed);
    w->count.store(n,std::memory_order_release);
  }
}
struct Observe {
  Worker* w;
  Observe(const char* name,uint32_t pcr,uint32_t pc,uint32_t arg):w(slot(pcr)) {
    if (!w) return;
    w->call.store(name,std::memory_order_relaxed);
    w->pc.store(pc,std::memory_order_relaxed);
    w->arg.store(arg,std::memory_order_relaxed);
    w->caller.store(callerPC,std::memory_order_relaxed);
    w->outer.store(parentPC,std::memory_order_relaxed);
    w->count.store(0,std::memory_order_relaxed);
    w->entered.store(vblank.load(std::memory_order_relaxed),std::memory_order_relaxed);
    w->hits.fetch_add(1,std::memory_order_relaxed);
    w->pending.store(1,std::memory_order_release);
  }
  void returned(uint32_t code) {
    if(!w) return;
    w->result.store(code,std::memory_order_relaxed);
    if(code==0x102) w->timeoutCount.fetch_add(1,std::memory_order_relaxed);
  }
  ~Observe() {
    if(w) {
      w->finished.store(vblank.load(std::memory_order_relaxed),std::memory_order_relaxed);
      w->pending.store(0,std::memory_order_release);
    }
  }
};
struct Scene {
  Word update{}, upload{}, control{}, finish{}, done{}, instance{}, view{}, device{},
       queueBytes{}, flags{}, elapsedBits{}, guestMillis{}, ready{}, readyChecks{},
       heapFlags{}, retries{}, heapChecks{}, stepErrors{}, lastStep{},
       manager{}, startA{}, startB{}, busy{}, queue[4]{};
};
inline Scene scene;
struct Effects {
  Word jobs{}, complete{}, worker{}, owner{}, waited{}, resumed{}, waitEvent{}, waitFailures{};
};
inline Effects effects;
int cpuPercent(Worker& w,bool baseline);
void pausePoll();
void wake(Word& seq);
void wait(Word& seq, uint32_t expected, int64_t ns);
void report();
}
