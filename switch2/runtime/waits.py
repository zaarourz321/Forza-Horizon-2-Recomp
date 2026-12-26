"""Install the Switch dispatcher in the staged SDK after stall.py."""
from pathlib import Path

path = Path("sdk/src/core/threading_posix.cpp")
source = path.read_text()

def replace(old, new, count=1):
    global source
    if source.count(old) != count:
        raise ValueError((path, old, source.count(old), count))
    source = source.replace(old, new)

def section(first, after, new):
    begin = source.index(first)
    end = source.index(after, begin)
    replace(source[begin:end], new + "\n\n")

section("class PosixConditionBase {", "template <>\nclass PosixCondition<Timer>",
        Path(__file__).with_name("fh2_waits.h").read_text().rstrip())
replace("""  bool Signal() override {
    std::lock_guard<std::mutex> lock(mutex_);
    signal_ = true;
    cond_.notify_all();""", """  bool signalLocked() override {
    signal_ = true;""")
replace("    signal_ = false;\n    wait_item_", """    {
      std::lock_guard<std::mutex> guard(dispatch_);
      signal_ = false;
    }
    wait_item_""", 2)
replace("bool signal_;  // Protected by mutex_", "bool signal_;  // Protected by dispatch_")
replace("inline bool signaled() const override", "inline bool signaled(std::thread::id) const override", 2)
replace("inline void post_execution() override {\n    if (!manual_reset_)",
        "void consume(std::thread::id) override {\n    if (!manual_reset_)")
# Joining from the signalling thread would self-join. Only the waiting
# thread runs afterWait(), outside the dispatcher critical section.
replace("inline void post_execution() override {",
        "void consume(std::thread::id) override {}\n  void afterWait() override {")
replace("  bool Signal() override { return true; }", """  bool signalLocked() override { return true; }
  void PublishExit() {
    std::lock_guard<std::mutex> lock(dispatch_);
    signaled_ = true;
    notifyLocked();
  }
  std::atomic<bool>* PendingCallbacks() { return &has_pending_user_callbacks_; }""")
replace("      signaled_ = true;\n      cond_.notify_all();", "      PublishExit();")
replace("    thread->handle_.signaled_ = true;\n    thread->handle_.cond_.notify_all();",
        "    thread->handle_.PublishExit();")
replace("    // If the callback is queued on the current thread, don't self-signal.",
        """    NotifyCallback(PendingCallbacks());
    // If the callback is queued on the current thread, don't self-signal.""")
section("constexpr auto kAlertablePollSlice", "}  // namespace\n\n// This wraps",
        """class ScopedAlertableState {
 public:
  explicit ScopedAlertableState(bool enabled) : previous_(alertable_state_) {
    alertable_state_ = enabled;
  }
  ~ScopedAlertableState() { alertable_state_ = previous_; }
 private:
  bool previous_;
};

std::pair<WaitResult, size_t> RegisteredWait(PosixConditionBase* const* objects,
    size_t count, bool all, bool alertable, std::chrono::milliseconds timeout,
    PosixConditionBase* signal = nullptr) {
  ScopedAlertableState guard(alertable);
  if (alertable && !current_thread_condition_) Thread::GetCurrentThread();
  auto* pending = alertable && current_thread_condition_
      ? current_thread_condition_->PendingCallbacks() : nullptr;
  auto result = PosixConditionBase::Dispatch(objects, count, all, timeout, signal, pending);
  if (result.first == WaitResult::kUserCallback) DispatchCurrentThreadUserCallback();
  return result;
}""")
section("WaitResult Wait(WaitHandle* wait_handle, bool is_alertable,", "class PosixEvent :",
        """WaitResult Wait(WaitHandle* wait_handle, bool is_alertable, std::chrono::milliseconds timeout) {
  auto* handle = dynamic_cast<PosixWaitHandle*>(wait_handle);
  if (!handle) return WaitResult::kFailed;
  PosixConditionBase* obj = &handle->condition();
  return RegisteredWait(&obj, 1, false, is_alertable, timeout).first;
}

WaitResult SignalAndWait(WaitHandle* wait_handle_to_signal, WaitHandle* wait_handle_to_wait_on,
                         bool is_alertable, std::chrono::milliseconds timeout) {
  auto* from = dynamic_cast<PosixWaitHandle*>(wait_handle_to_signal);
  auto* to = dynamic_cast<PosixWaitHandle*>(wait_handle_to_wait_on);
  if (!from || !to) return WaitResult::kFailed;
  PosixConditionBase* obj = &to->condition();
  return RegisteredWait(&obj, 1, false, is_alertable, timeout, &from->condition()).first;
}

std::pair<WaitResult, size_t> WaitMultiple(WaitHandle* wait_handles[], size_t wait_handle_count,
                                           bool wait_all, bool is_alertable,
                                           std::chrono::milliseconds timeout) {
  if (!wait_handles || !wait_handle_count) return {WaitResult::kFailed, 0};
  std::vector<PosixConditionBase*> conditions;
  conditions.reserve(wait_handle_count);
  for (size_t i = 0; i < wait_handle_count; ++i) {
    auto* handle = dynamic_cast<PosixWaitHandle*>(wait_handles[i]);
    if (!handle) return {WaitResult::kFailed, 0};
    conditions.push_back(&handle->condition());
  }
  return RegisteredWait(conditions.data(), conditions.size(), wait_all, is_alertable, timeout);
}""")
section("  void Pulse() override {", "};\n\nstd::unique_ptr<Event> Event::CreateManualResetEvent",
        "  void Pulse() override { handle_.Pulse(); }")
path.write_text(source)
