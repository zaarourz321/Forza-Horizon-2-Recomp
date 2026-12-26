#include "fh2_idle.h"

REX_EXTERN(__imp__sub_82616D90);
REX_EXTERN(__imp__sub_82D93F28);
REX_EXTERN(__imp__sub_82BF09D0);

// A producer updates object+120 on either submission route, then drops its
// lock. Only notify after the original function returns and for this queue.
REX_HOOK_RAW(sub_82D93F28) {
  const uint32_t q=ctx.r3.u32;
  __imp__sub_82D93F28(ctx,base);
  fh2idle::gate.publish(q);
}

// Never change a title wait, the APC checks, or SleepEx's return value.
// 82617594 is the only SleepEx(0, TRUE) in the render pump's empty branch.
REX_HOOK_RAW(sub_82BF09D0) {
  const bool empty=uint32_t(ctx.lr)==0x82617594u && !ctx.r3.u32 && ctx.r4.u32==1;
  __imp__sub_82BF09D0(ctx,base);
  if(empty && !ctx.r3.u32 && fh2idle::pump.active)fh2idle::pump.noWork=true;
}
REX_HOOK_RAW(sub_82616D90) {
  if(uint32_t(ctx.lr)!=0x82620300u || ctx.r3.u32<0x10000 || ctx.r3.u32>0xffff0000u || fh2idle::pump.active){
    __imp__sub_82616D90(ctx,base);return;
  }
  // Keep the epoch from before the original guest predicate, so a producer
  // finishing between that predicate and our wait cannot be missed.
  auto& g=fh2idle::gate;
  auto t=g.begin(ctx.r3.u32+2520u);
  {
    fh2idle::Pump::Scope scope(fh2idle::pump);
    __imp__sub_82616D90(ctx,base);
    t.noWork=fh2idle::pump.noWork;
  }
  g.finish(t,fh2idle::streak);
#if !defined(__SWITCH2__)
  static thread_local auto report=std::chrono::steady_clock::now();
  if(std::chrono::steady_clock::now()-report>std::chrono::seconds(5)){
    report=std::chrono::steady_clock::now();
    REXLOG_INFO("[FH2 idle] busy={} idle={} signals={} waits={} wakes={}",g.busy.load(),g.idle.load(),g.signals.load(),g.waits.load(),g.wakes.load());
  }
#endif
}
