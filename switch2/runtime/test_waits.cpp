// g++ -std=c++20 -pthread -O2 test_waits.cpp -o test_waits && ./test_waits
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <atomic>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdint>
#include <mutex>
#include <thread>
#include <utility>
#include <vector>

enum class WaitResult { kSuccess, kFailed, kTimeout, kUserCallback };
struct Event {};
struct Semaphore {};
struct Mutant {};
#include "fh2_waits.h"

using namespace std::chrono_literals;
using Base = PosixConditionBase;
using Ev = PosixCondition<Event>;
using Sem = PosixCondition<Semaphore>;
using Mut = PosixCondition<Mutant>;
using Ms = std::chrono::milliseconds;
constexpr auto ok = WaitResult::kSuccess;
constexpr auto timeout = WaitResult::kTimeout;
constexpr auto failed = WaitResult::kFailed;

WaitResult wait(Base& obj, Ms duration = 0ms, Base* signal = nullptr,
                std::atomic<bool>* apc = nullptr) {
  Base* ptr = &obj;
  return Base::Dispatch(&ptr, 1, false, duration, signal, apc).first;
}

void handoff() {
  Ev request(false, false), reply(true, false);
  std::thread peer([&] {
    for (int i = 0; i < 5000; ++i) {
      assert(wait(request, 2s) == ok);
      reply.Signal();
      reply.Reset();  // the waiting thread may not have run yet
    }
  });
  for (int i = 0; i < 5000; ++i) {
    assert(wait(reply, 2s, &request) == ok);
    // If we resumed before peer's reset, don't mistake the same manual
    // event for the next reply. No subsequent request is outstanding yet.
    reply.Reset();
  }
  peer.join();
  assert(wait(reply) == timeout);
}

void waitSets() {
  Ev first(true, true), edge(true, false), last(true, true);
  Base* set[]{&first, &edge, &last};
  Sem registered(0, 8);
  std::vector<std::thread> workers;
  for (int i = 0; i < 8; ++i) {
    workers.emplace_back([&] {
      auto r = Base::Dispatch(set, 3, true, 2s, &registered);
      assert(r.first == ok && r.second == 0);
    });
  }
  for (int i = 0; i < 8; ++i) assert(wait(registered, 2s) == ok);
  edge.Signal();
  edge.Reset();
  for (auto& thread : workers) thread.join();
  assert(Base::Dispatch(set, 3, true, 2ms).first == timeout);
  first.Reset();
  assert(Base::Dispatch(set, 3, false, 0ms).second == 2);
  last.Reset();
  std::thread any([&] {
    auto r = Base::Dispatch(set, 3, false, 2s, &registered);
    assert(r.first == ok && r.second == 1);
  });
  assert(wait(registered, 2s) == ok);
  edge.Pulse();
  any.join();
  assert(wait(edge) == timeout);
  Ev token(false, true);
  Base* partial[]{&token, &edge};
  assert(Base::Dispatch(partial, 2, true, 3ms).first == timeout);
  assert(wait(token) == ok);
  assert(wait(token) == timeout);
  Base* duplicate[]{&token, &token};
  assert(Base::Dispatch(duplicate, 2, true, 0ms).first == failed);
}

void semaphoresAndMutants() {
  Sem tokens(0, 2);
  int previous = -1;
  assert(tokens.Release(2, &previous) && previous == 0);
  Ev done(false, true);
  assert(wait(done, 2s, &tokens) == failed);  // over-release cannot consume target
  assert(wait(done) == ok);
  assert(wait(tokens) == ok);
  assert(wait(tokens) == ok);
  assert(wait(tokens) == timeout);

  Mut owned(true);
  assert(wait(owned) == ok);
  std::thread other([&] {
    assert(!owned.Release());
    assert(wait(owned, 2s, &done) == ok);
    assert(owned.Release());  // must have been acquired as the waiter
  });
  assert(wait(done, 2s) == ok);
  assert(owned.Release());
  assert(owned.Release());
  other.join();
  assert(!owned.Release());
}

void alertAndTimeout() {
  Ev ready(false, false), obj(false, false);
  std::atomic<bool> pending{false};
  std::thread t([&] {
    assert(wait(obj, Ms::max(), &ready, &pending) == WaitResult::kUserCallback);
  });
  assert(wait(ready, 2s) == ok);
  pending.store(true);
  Base::NotifyCallback(&pending);
  t.join();
  obj.Signal();
  assert(wait(obj, 0ms, &ready, &pending) == WaitResult::kUserCallback);
  assert(wait(ready) == ok && wait(obj) == ok);
  auto start = std::chrono::steady_clock::now();
  assert(wait(obj, 15ms, &ready) == timeout);
  assert(std::chrono::steady_clock::now() - start >= 15ms);
  assert(wait(ready) == ok);
  obj.Signal();
  assert(wait(obj) == ok);  // expired waiter cannot absorb a later set
}

int main() {
  handoff();
  waitSets();
  semaphoresAndMutants();
  alertAndTimeout();
  std::puts("Registered waits passed (5000 handoffs, wait-all/any, pulse, semaphore, mutant, APC, timeout)");
}
