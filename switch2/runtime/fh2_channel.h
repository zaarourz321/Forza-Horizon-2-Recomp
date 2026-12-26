#pragma once
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <new>
#include <thread>
#include <utility>
#if defined(__SWITCH2__)
#include "fh2_stall.h"
#endif

// Bounded single-writer/single-reader hand-off. No heap allocations once
// running. The high bit of each sequence is a waiter registration, allowing
// uncontended publication to skip the kernel without losing a wakeup.
namespace fh2record {
struct alignas(128) Sequence {
  static constexpr uint32_t waiting=0x80000000u;
  static constexpr uint32_t mask=waiting-1;
  std::atomic<uint32_t> value{};
  uint32_t read() const {
    return value.load(std::memory_order_acquire)&mask;
  }
  void publish(uint32_t seq) {
    if(value.exchange(seq,std::memory_order_release)&waiting) {
#if defined(__SWITCH2__)
      fh2stall::wake(value);
#else
      value.notify_one();
#endif
    }
  }
  void sleep(uint32_t seq) {
    const auto expected=seq|waiting;
    if(value.compare_exchange_strong(seq,expected,std::memory_order_acq_rel,
                                    std::memory_order_acquire) || seq==expected) {
#if defined(__SWITCH2__)
      fh2stall::wait(value,expected,16000000);
#else
      value.wait(expected,std::memory_order_acquire);
#endif
    }
  }
  static inline void relax() {
#if defined(__aarch64__)
    asm volatile("yield" ::: "memory");
#elif defined(__x86_64__) || defined(_M_X64)
    __builtin_ia32_pause();
#else
    std::atomic_signal_fence(std::memory_order_seq_cst);
#endif
  }
};

template<class Item, unsigned Count=128, unsigned Batch=1>
class Channel {
  static_assert(Count>=4 && !(Count&(Count-1)) && Count<(1u<<29));
  static_assert(Batch && Batch<=Count/2);
  std::unique_ptr<Item[]> queue_;
  std::thread thread_;
  Sequence posted_,completed_;
  alignas(128) uint32_t write_{},read_{},published_{};
  bool available_=false;
  // The owner calls finish while it holds exclusive producer access.
  // An empty ring and one final publication with stop set are the sentinel.
  bool stop_=false;
  void publish() {
    if(published_!=write_) {
      published_=write_;
      posted_.publish(published_);
    }
  }
  void freeOne() {
    // A full ring only needs space for one new draw. Waiting for the
    // entire queue to empty would serialize the two sides in long passes.
    publish();
    for(unsigned i=0; ;++i) {
      read_=completed_.read();
      if(((write_-read_)&Sequence::mask)<Count) return;
      if(i<96) Sequence::relax();
      else completed_.sleep(read_);
    }
  }
  void await(uint32_t goal) {
    // No polling after a short hand-off. Both parties re-read the actual
    // position after waking, also handling spurious notifications.
    for(unsigned i=0; ;++i) {
      read_=completed_.read();
      if(read_==goal) return;
      if(i<96) Sequence::relax();
      else completed_.sleep(read_);
    }
  }
 public:
  Channel()=default;
  Channel(const Channel&)=delete;
  Channel& operator=(const Channel&)=delete;
  ~Channel() { finish(); }
  template<class Init,class Replay>
  bool start(Init init,Replay replay,uint32_t sequence=0) {
    if(available_) return true;
    queue_.reset(new(std::nothrow) Item[Count]);
    if(!queue_) return false;
    published_=write_=read_=sequence&Sequence::mask;
    posted_.publish(write_);
    completed_.publish(read_);
    stop_=false;
    try {
      // Use the initial index by value. The writer may publish before
      // the worker is scheduled for the first time.
      thread_=std::thread([this,init,replay,p=write_]() mutable {
        init();
        for(;;) {
          uint32_t end=posted_.read();
          if(p==end) {
            for(unsigned i=0;i<80 && p==end;++i) {
              Sequence::relax();
              end=posted_.read();
            }
            if(p==end) { posted_.sleep(p); continue; }
          }
          // A release from this worker has to reach the producer before
          // it can set stop_. All items before the sentinel are complete.
          if(stop_) return;
          // Return storage incrementally when the writer is ahead.
          // A delayed worker may wake up to a full queue.
          unsigned done=0;
          do {
            replay(queue_[p&(Count-1)]);
            p=(p+1)&Sequence::mask;
            if(++done==16 && p!=end) {
              completed_.publish(p);
              done=0;
            }
          } while(p!=end);
          completed_.publish(p);
        }
      });
    } catch(...) {
      queue_.reset();
      return false;
    }
    available_=true;
    return true;
  }
  bool running() const { return available_; }
  bool pending() const { return write_!=read_; }
  Item* acquire() {
    if(((write_-read_)&Sequence::mask)==Count) {
      read_=completed_.read();
      if(((write_-read_)&Sequence::mask)==Count) freeOne();
    }
    return &queue_[write_&(Count-1)];
  }
  void commit() {
    write_=(write_+1)&Sequence::mask;
    if(((write_-published_)&Sequence::mask)>=Batch) publish();
  }
  bool drain() {
    if(write_==read_) return false;
    publish();
    read_=completed_.read();
    if(write_==read_) return false;
    await(write_);
    return true;
  }
  template<class Replay>
  bool drainTail(Replay replay) {
    // A partial group was never visible to the worker. If it has already
    // completed the published prefix, replay only that tiny tail inline.
    // This includes short runs ending in a copy or a new render pass.
    if(write_!=published_ && completed_.read()==published_) {
      read_=published_;
      for(auto p=published_;p!=write_;p=(p+1)&Sequence::mask)
        replay(queue_[p&(Count-1)]);
      write_=published_;
      return false;
    }
    return drain();
  }
  void finish() {
    if(!available_) return;
    drain();
    stop_=true;
    posted_.publish((write_+1)&Sequence::mask);
    thread_.join();
    available_=false;
    queue_.reset();
  }
};
} // namespace fh2record
