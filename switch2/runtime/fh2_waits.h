// Included in rex::thread by waits.py and directly by test_waits.cpp.
// Completion is committed by the signalling thread, before Reset can run.
// No guest callbacks or thread joins while holding the dispatcher lock.
class PosixConditionBase {
  using Clock = std::chrono::steady_clock;
  using Ms = std::chrono::milliseconds;
  using Id = std::thread::id;
  using Result = std::pair<WaitResult, size_t>;

  struct Request {
    PosixConditionBase* const* objects;
    size_t count;
    bool all;
    std::atomic<bool>* pending;
    Clock::time_point deadline;
    Id owner = std::this_thread::get_id();
    Result result{WaitResult::kTimeout, 0};

    bool ready() {
      if (pending && pending->load(std::memory_order_acquire)) {
        result = {WaitResult::kUserCallback, 0};
        return true;
      }
      for (size_t i = 0; i < count; ++i) {
        if (!objects[i]->signaled(owner)) {
          if (all) return false;
        } else if (!all) {
          objects[i]->consume(owner);
          result = {WaitResult::kSuccess, i};
          return true;
        }
      }
      if (!all) return false;
      for (size_t i = 0; i < count; ++i) objects[i]->consume(owner);
      result = {WaitResult::kSuccess, 0};
      return true;
    }
  };

  // One stack entry per blocked thread. No wake-all on the hot auto-reset
  // path, and objects without waiters skip the FIFO altogether.
  struct Entry {
    Request& req;
    std::condition_variable changed;
    Entry* prev;
    Entry* next = nullptr;
    bool done = false;

    explicit Entry(Request& r) : req(r), prev(last_) {
      if (prev) prev->next = this;
      else first_ = this;
      last_ = this;
      for (size_t i = 0; i < req.count; ++i) ++req.objects[i]->waiting_;
    }
    ~Entry() {
      if (prev) prev->next = next;
      else first_ = next;
      if (next) next->prev = prev;
      else last_ = prev;
      for (size_t i = 0; i < req.count; ++i) --req.objects[i]->waiting_;
    }
    void check() {
      if (done) return;
      if (req.deadline != Clock::time_point::max() && Clock::now() >= req.deadline) {
        done = true;
      } else {
        done = req.ready();
      }
      if (done) changed.notify_one();
    }
  };
  inline static Entry* first_ = nullptr;
  inline static Entry* last_ = nullptr;
  size_t waiting_ = 0;

  bool fireLocked() {
    if (!signalLocked()) return false;
    notifyLocked();
    return true;
  }

 public:
  virtual ~PosixConditionBase() = default;
  virtual void* native_handle() const {
    return const_cast<std::condition_variable&>(cond_).native_handle();
  }
  bool Signal() {
    std::lock_guard<std::mutex> lock(dispatch_);
    return fireLocked();
  }

  static void NotifyCallback(std::atomic<bool>* pending) {
    std::lock_guard<std::mutex> lock(dispatch_);
    for (Entry* e = first_; e; e = e->next) {
      if (e->req.pending == pending) e->check();
    }
  }

  static Result Dispatch(PosixConditionBase* const* objects, size_t count, bool all,
                         Ms timeout, PosixConditionBase* signal = nullptr,
                         std::atomic<bool>* pending = nullptr) {
    if (!objects || !count) return {WaitResult::kFailed, 0};
    for (size_t i = 0; i < count; ++i) {
      if (!objects[i]) return {WaitResult::kFailed, 0};
      if (all) {
        for (size_t j = 0; j < i; ++j)
          if (objects[i] == objects[j]) return {WaitResult::kFailed, 0};
      }
    }

    auto deadline = Clock::time_point::max();
    if (timeout > Ms::zero() && timeout != Ms::max()) {
      const auto now = Clock::now();
      if (timeout < std::chrono::duration_cast<Ms>(deadline - now)) deadline = now + timeout;
    }
    Request r{objects, count, all, pending, deadline};
    {
      std::unique_lock<std::mutex> lock(dispatch_);
      // Signal and registration are one transaction even if an APC is queued.
      if (signal && !signal->fireLocked()) return {WaitResult::kFailed, 0};
      if (!r.ready()) {
        if (timeout <= Ms::zero()) return r.result;
        Entry entry(r);
        auto done = [&entry] { return entry.done; };
        if (deadline == Clock::time_point::max()) entry.changed.wait(lock, done);
        else entry.changed.wait_until(lock, deadline, done);
      }
    }
    if (r.result.first == WaitResult::kSuccess) {
      if (all) {
        for (size_t i = 0; i < count; ++i) objects[i]->afterWait();
      } else {
        objects[r.result.second]->afterWait();
      }
    }
    return r.result;
  }

 protected:
  inline static std::mutex dispatch_;
  // Preserve independent locks for timer callbacks and thread lifetime.
  std::condition_variable cond_;
  std::mutex mutex_;
  virtual bool signalLocked() = 0;
  virtual bool signaled(Id) const = 0;
  virtual void consume(Id) = 0;
  virtual void afterWait() {}

  void notifyLocked() {
    if (!waiting_) return;
    for (Entry* e = first_; e; e = e->next) {
      if (e->done) continue;
      for (size_t i = 0; i < e->req.count; ++i) {
        if (e->req.objects[i] == this) {
          e->check();
          break;
        }
      }
    }
  }
};

template <typename T>
class PosixCondition {};

template <>
class PosixCondition<Event> : public PosixConditionBase {
 public:
  PosixCondition(bool manual, bool initial) : active_(initial), manual_(manual) {}
  void Reset() {
    std::lock_guard<std::mutex> lock(dispatch_);
    active_ = false;
  }
  void Pulse() {
    std::lock_guard<std::mutex> lock(dispatch_);
    active_ = true;
    notifyLocked();
    active_ = false;
  }
 private:
  bool signalLocked() override { active_ = true; return true; }
  bool signaled(std::thread::id) const override { return active_; }
  void consume(std::thread::id) override { if (!manual_) active_ = false; }
  bool active_;
  const bool manual_;
};

template <>
class PosixCondition<Semaphore> : public PosixConditionBase {
 public:
  PosixCondition(uint32_t count, uint32_t maximum) : count_(count), max_(maximum) {}
  bool Release(uint32_t n, int* previous) {
    std::lock_guard<std::mutex> lock(dispatch_);
    if (n > max_ - count_) return false;
    if (previous) *previous = int(count_);
    count_ += n;
    notifyLocked();
    return true;
  }
 private:
  bool signalLocked() override {
    if (count_ == max_) return false;
    ++count_;
    return true;
  }
  bool signaled(std::thread::id) const override { return count_ != 0; }
  void consume(std::thread::id) override { --count_; }
  uint32_t count_;
  const uint32_t max_;
};

template <>
class PosixCondition<Mutant> : public PosixConditionBase {
 public:
  explicit PosixCondition(bool owned) {
    if (owned) consume(std::this_thread::get_id());
  }
  bool Release() { return Signal(); }
  void* native_handle() const override { return const_cast<std::mutex&>(mutex_).native_handle(); }
 private:
  bool signalLocked() override {
    if (!count_ || owner_ != std::this_thread::get_id()) return false;
    --count_;
    return true;
  }
  bool signaled(std::thread::id id) const override { return count_ == 0 || owner_ == id; }
  void consume(std::thread::id id) override { ++count_; owner_ = id; }
  uint32_t count_ = 0;
  std::thread::id owner_{};
};
