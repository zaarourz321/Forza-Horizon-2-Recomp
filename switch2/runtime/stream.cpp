// Ounce adaptations of the FH2 ARM ring wait and copy paths.
#include "fh2_render.inc"
#include <fh2_stall.h>
#include <fh2_native.h>
#include <fh2_fg.h>
#include <cstdio>
#include <cmath>
#include <cstring>
extern "C" {
#include <switch/kernel/svc.h>
#include <switch/kernel/thread.h>
#include <switch/services/psm.h>
#include <switch/display/native_window.h>
#include <switch2/services/vi2.h>
#include <switch/arm/counter.h>
extern std::atomic<uint32_t> rex_cp_rptr_seq, rex_cp_rptr_waiters;
}
static_assert(std::atomic<uint32_t>::is_always_lock_free && sizeof(rex_cp_rptr_seq)==4);

namespace fh2vk {
#include <fh2_battery.inc>
// Publish a single mode word. Only the serialized OunceVK presentation
// path may change the native window, never a controller or UI callback.
static constexpr unsigned noVrr=0x100u;
static std::atomic<unsigned> mode{},applied{~0u},windowHz{},vrrState{},requestedRC{~0u},observedRC{~0u};
static std::atomic<uint64_t> inspectAt{};
void requestRefresh(unsigned cap,bool allowVRR) {
  mode.store(cap|(allowVRR?0:noVrr),std::memory_order_release);
}
static unsigned displayRequest(){
  auto val=mode.load(std::memory_order_acquire);
  const auto cap=fh2fg::choose(val&255u,fh2fg::requested.load(std::memory_order_acquire),
                              fh2fg::failed.load(std::memory_order_acquire));
  return cap|(val&noVrr);
}
static void setRate(unsigned request) {
  const unsigned cap=request&255;
  realLimit.store(fh2fg::simulation(request,fh2sched::fallback(cap)),std::memory_order_release);
  windowHz.store(0);
  vrrState.store(0);
  observedRC.store(~0u);
  inspectAt.store(0);
  auto* w=nwindowGetDefault();
  const bool allow=!(request&noVrr);
  Result rc=~0u;
  if(w && nwindowIsValid(w))
    rc=nwindowSetFrameRates(w,fh2sched::forPanel(cap,allow),fh2sched::fallback(cap),allow);
  requestedRC.store(rc,std::memory_order_release);
  applied.store(request,std::memory_order_release);
}
void onSwapchain() {
  if(active.load(std::memory_order_acquire))setRate(displayRequest());
}
void onPresented() {
  if(!active.load(std::memory_order_acquire))return;
  const unsigned request=displayRequest();
  if(request!=applied.load(std::memory_order_acquire))setRate(request);
  if(requestedRC.load(std::memory_order_acquire)!=0)return;
  const uint64_t now=armGetSystemTick();
  auto due=inspectAt.load(std::memory_order_relaxed);
  if(now<due || !inspectAt.compare_exchange_strong(due,now+armGetSystemTickFreq(),std::memory_order_relaxed)) return;
  auto* w=nwindowGetDefault();
  Vi2Display* display=nullptr;
  u16 num=0,den=0;
  u32 hz=0;
  bool vrr=false;
  Result rc=w && nwindowIsValid(w)?nwindowGetPresentInterval(w,&num,&den):~0u;
  if(!rc) rc=nwindowGetVi2Display(w,&display);
  if(!rc && display) rc=vi2QueryDisplayRefreshRate(display,&hz,&vrr);
  else if(!rc) rc=~0u;
  const unsigned cap=request&255;
  const auto limit=rc?fh2sched::fallback(cap):fh2sched::rate(cap,num,den,hz,vrr && !(request&noVrr));
  windowHz.store(hz); vrrState.store(vrr);
  observedRC.store(rc);
  realLimit.store(fh2fg::simulation(request,limit),std::memory_order_release);
}
void describeRate(char* out,unsigned capacity) {
  const unsigned limit=realLimit.load(std::memory_order_acquire);
  std::snprintf(out,capacity,"Display request=%u (0=auto) hz=%u vrr=%u pacing=%u guestTicks=%u set=%08X query=%08X",
                displayRequest()&255u,windowHz.load(),vrrState.load(),limit,limit*2,requestedRC.load(),observedRC.load());
}
// Chosen once, before any renderer or game thread starts. Read back the
// effective mask so diagnostics never assume the request was honoured.
static fh2sched::Plan scheduling{};
static std::atomic<uint32_t> affinity[unsigned(fh2sched::Role::count)]{};
static std::atomic<uint32_t> rejected{};
void configureCores(bool requested) {
  uint64_t allowed=0;
  if (svcGetInfo(&allowed,InfoType_CoreMask,CUR_PROCESS_HANDLE,0)) allowed=0;
  scheduling=fh2sched::plan(allowed,requested);
}
void assign(fh2sched::Role role) {
  const auto target=scheduling[role];
  if (!target.mask) return;
  Handle thread=threadGetCurHandle();
  if (!thread || svcSetThreadCoreMask(thread,target.ideal,target.mask)) {
    thread=CUR_THREAD_HANDLE;
    if (svcSetThreadCoreMask(thread,target.ideal,target.mask)) {
      rejected.fetch_or(1u<<unsigned(role),std::memory_order_relaxed);
      return;
    }
  }
  int32_t preferred=-1;
  uint64_t mask=0;
  if(svcGetThreadCoreMask(&preferred,&mask,thread) || mask!=target.mask)
    rejected.fetch_or(1u<<unsigned(role),std::memory_order_relaxed);
  affinity[unsigned(role)].store(uint32_t(mask),std::memory_order_release);
}
void describeCores(char* out,unsigned capacity) {
  std::snprintf(out,capacity,"CPU plan=%s granted=%02X effective masks decoder=%02X recorder=%02X simulation=%02X render=%02X errors=%X",
      scheduling.split?"split":"system",scheduling.allowed,affinity[0].load(),affinity[1].load(),
      affinity[2].load(),affinity[3].load(),rejected.load());
}
bool canRecord() {
  uint64_t mask=0;
  return !svcGetInfo(&mask,InfoType_CoreMask,CUR_PROCESS_HANDLE,0) &&
         __builtin_popcountll(mask)>=4;
}
void initRecorder() {
  if (scheduling.split) assign(fh2sched::Role::record);
  // Permit migration. The process owns its core mask and priority range.
  uint64_t mask=0;
  if(!scheduling.split && !svcGetInfo(&mask,InfoType_CoreMask,CUR_PROCESS_HANDLE,0) && mask && mask<=UINT32_MAX)
    svcSetThreadCoreMask(CUR_THREAD_HANDLE,-1,static_cast<uint32_t>(mask));
  uint64_t priorities=0;
  if(!svcGetInfo(&priorities,InfoType_PriorityMask,CUR_PROCESS_HANDLE,0) &&
     (priorities & (1ull<<0x2d))) svcSetThreadPriority(CUR_THREAD_HANDLE,0x2d);
}
void sleepVblank(int64_t ns) { if(ns>0) svcSleepThread(std::min<int64_t>(ns,10000000)); }
}
void fh2stall::pausePoll() { svcSleepThread(50000); }
void fh2stall::wake(Word& seq) {
  if (svcSignalToAddress(&seq,SignalType_Signal,0,-1)) ++wakeFailures;
}
void fh2stall::wait(Word& seq, uint32_t expected, int64_t ns) {
  if (ns<=0) return;
  // Keep the wait bounded. A changed sequence or a timeout makes the CP
  // re-read the real guest register, never treating a wake as completion.
  svcWaitForAddress(&seq,ArbitrationType_WaitIfEqual,int32_t(expected),
                    std::min<int64_t>(ns,17000000));
}

// Adapt upstream fh2_pow (fh2_desempenho.cpp) only at the three display
// curve call sites in this translation. Leave gameplay and edge cases on
// the guest routine, including its exception handling and signed zeros.
REX_EXTERN(__imp__sub_82448CA8);
REX_HOOK_RAW(sub_82448CA8) {
  const uint32_t caller = uint32_t(ctx.lr);
  if (caller==0x82DAF688u || caller==0x82DAF85Cu || caller==0x82DAE570u) {
    const double x=ctx.f1.f64, y=ctx.f2.f64;
    if (x>=0x1p-32 && x<=0x1p32 && y>=-16.0 && y<=16.0) {
      ctx.f1.f64=std::pow(x,y);
      return;
    }
  }
  __imp__sub_82448CA8(ctx,base);
}

void FH2NoteStepReturn();
REX_EXTERN(__imp__sub_82475730);
REX_HOOK_RAW(sub_82475730) {
  const bool main_loop=uint32_t(ctx.lr)==0x823FDD48u;
  const bool render=uint32_t(ctx.lr)==0x8247DAE4u;
  // Identify the main and game-render lanes by their actual frame waits.
  // Don't apply a title-specific entry address to an unrelated service.
  if (main_loop || render) {
    static thread_local bool placed=false;
    if (!placed) {
      if(fh2vk::active.load(std::memory_order_acquire))
        fh2vk::assign(main_loop ? fh2sched::Role::simulation : fh2sched::Role::render);
      placed=true;
    }
  }
  if (main_loop) ++fh2stall::frameBegun;
  if (render) {
    fh2stall::effects.waitEvent=ctx.r3.u32;
    ++fh2stall::effects.waited;
  }
  __imp__sub_82475730(ctx,base);
  if (render) {
    if (ctx.r3.u32) ++fh2stall::effects.waitFailures;
    ++fh2stall::effects.resumed;
  }
  if (main_loop) {
    fh2stall::scene.lastStep.store(ctx.r3.u32);
    if (ctx.r3.u32) ++fh2stall::scene.stepErrors;
    else FH2NoteStepReturn();
    ++fh2stall::frameDone;
  }
}

// This job signals the event the render thread waits on at 8247DAE4.
// Count the entire job, with the original culling and event handling.
REX_EXTERN(__imp__sub_82E97350);
REX_HOOK_RAW(sub_82E97350) {
  auto& stats=fh2stall::effects;
  stats.worker=ctx.r13.u32;
  stats.owner=ctx.r4.u32;
  ++stats.jobs;
  __imp__sub_82E97350(ctx,base);
  ++stats.complete;
}

// Sample thread CPU only from the reporter, over the two stall snapshots.
// A pseudo-handle would describe the reporter itself. Do not use it.
int fh2stall::cpuPercent(Worker& w,bool baseline) {
  struct Sample {uint64_t cpu{},time{}; uint32_t owner{};};
  static Sample last[std::size(workers)]{};
  auto& s=last[&w-workers];
  uint32_t h=w.host.load(std::memory_order_acquire);
  uint64_t ticks=0;
  if (!h || h==CUR_THREAD_HANDLE || w.exited.load() ||
      svcGetInfo(&ticks,InfoType_ThreadTickCount,h,UINT64_MAX)) {
    s={};
    return -1;
  }
  const auto now=armGetSystemTick();
  int percent=-1;
  if (!baseline && h==s.owner && now>s.time && ticks>=s.cpu)
    percent=int((100*(ticks-s.cpu)+(now-s.time)/2)/(now-s.time));
  s={ticks,now,h};
  return percent;
}

// Capture call sites before the translated XAPI wrappers replace LR.
// These wrappers have no saved guest LR slot when the recompiler elides
// the register spill, so walking the stack at the import loses the caller.
#define FH2_CALLER(fn) REX_EXTERN(__imp__##fn); \
  REX_HOOK_RAW(fn) { fh2stall::Caller tag(uint32_t(ctx.lr)); __imp__##fn(ctx,base); }
FH2_CALLER(sub_823F94A0)
FH2_CALLER(sub_82475738)
FH2_CALLER(sub_82BF0F48)
FH2_CALLER(sub_82BF0FB8)
FH2_CALLER(sub_82BF0940)
FH2_CALLER(sub_8248A468)
FH2_CALLER(sub_823F4E38)
#undef FH2_CALLER

// Only the main game thread samples its own scene at known calls. Do not
// follow queued task pointers or inspect running guest state from the UI.
REX_EXTERN(__imp__sub_8248DF10);
REX_HOOK_RAW(sub_8248DF10) {
  const uint32_t game=ctx.r3.u32;
  if (uint32_t(ctx.lr)==0x823FDD18u) {
    auto& s=fh2stall::scene;
    s.instance=game;
    s.heapFlags=LoadGuestU32(base,game+664)>>16;
    s.retries=LoadGuestU32(base,0x83424378);
    const auto time=LoadGuestU32(base,0x82000790);
    if (time>=0x10000 && time<0x7effffecu)
      s.guestMillis=LoadGuestU32(base,time+16);
    // Sample the stream manager once per 16 passes. These fixed offsets
    // are from 82FD7528/82FD75F8 in this title revision. The read-only
    // sample can straddle a queue operation. Never pop or signal here.
    if ((s.heapChecks.load(std::memory_order_relaxed)&15)==0) {
      auto sample=[base](uint32_t addr) {
        return __builtin_bswap32(__atomic_load_n(
          reinterpret_cast<const uint32_t*>(base+fh2mem::offset(addr)),__ATOMIC_RELAXED));
      };
      const uint32_t m=sample(0x83607A88);
      s.manager=m;
      if (m>=0x10000 && m<0x7efff000 && !(m&3)) {
        s.startA=sample(m+84);
        s.startB=sample(m+88);
        s.busy=sample(m+1552)&0xffff;
        constexpr uint32_t offsets[]={580,600,680,700};
        for (unsigned i=0;i<4;++i) {
          const uint32_t q=m+offsets[i];
          const auto begin=sample(q+4),end=sample(q+8);
          s.queue[i]=(end>=begin && !((end-begin)&15)) ? (end-begin)/16 : UINT32_MAX;
        }
      }
    }
    ++s.heapChecks;
  }
  __imp__sub_8248DF10(ctx,base);
}
REX_EXTERN(__imp__sub_8248CA30);
REX_HOOK_RAW(sub_8248CA30) {
  const uint32_t game=ctx.r3.u32;
  if (uint32_t(ctx.lr)==0x823FE5D8u) {
    auto& s=fh2stall::scene;
    s.view=LoadGuestU32(base,game+4);
    s.elapsedBits=LoadGuestU32(base,game+448);
    s.device=LoadGuestU32(base,game+600);
    s.queueBytes=LoadGuestU32(base,game+672)-LoadGuestU32(base,game+668);
    s.flags=LoadGuestU32(base,game+684)>>8;
    ++s.control;
  }
  __imp__sub_8248CA30(ctx,base);
}
REX_EXTERN(__imp__sub_825F4E10);
REX_HOOK_RAW(sub_825F4E10) {
  const bool control=uint32_t(ctx.lr)==0x8248CACCu;
  __imp__sub_825F4E10(ctx,base);
  if (control) {fh2stall::scene.ready=ctx.r3.u32&255; ++fh2stall::scene.readyChecks;}
}
REX_EXTERN(__imp__sub_825F43E8);
REX_HOOK_RAW(sub_825F43E8) {
  if (uint32_t(ctx.lr)==0x823FE068u) ++fh2stall::scene.update;
  __imp__sub_825F43E8(ctx,base);
}
REX_EXTERN(__imp__sub_8248BB18);
REX_HOOK_RAW(sub_8248BB18) {
  if (uint32_t(ctx.lr)==0x823FE3D8u) ++fh2stall::scene.upload;
  __imp__sub_8248BB18(ctx,base);
}
REX_EXTERN(__imp__sub_8248BD00);
REX_HOOK_RAW(sub_8248BD00) {
  const bool loop=uint32_t(ctx.lr)==0x823FE648u;
  if (loop) ++fh2stall::scene.finish;
  __imp__sub_8248BD00(ctx,base);
  if (loop) ++fh2stall::scene.done;
}

void fh2load::wakeRing() {
  svcSignalToAddress(&rex_cp_rptr_seq, SignalType_Signal, 0, -1);
}

REX_HOOK_RAW(sub_82B72A90) {
  // The other callers check GPU fences rather than the ring read pointer.
  const auto pc=uint32_t(ctx.lr);
  if (pc==0x82B77C80 || pc==0x82B781CC || pc==0x82B72824) {
    fh2stall::pollPC.store(pc,std::memory_order_relaxed);
    if ((fh2stall::polls.fetch_add(1,std::memory_order_relaxed)&63)==63)
      fh2stall::pausePoll();
  }
  if (REXCVAR_GET(fh2_espera_anel) &&
      std::find(std::begin(kRingWaitReturns),std::end(kRingWaitReturns),
                uint32_t(ctx.lr)) != std::end(kRingWaitReturns)) {
    rex_cp_rptr_waiters.fetch_add(1);
    const uint32_t seq=rex_cp_rptr_seq.load();
    const uint32_t state=ctx.r3.u32;
    const uint32_t device=LoadGuestU32(base,state);
    const uint32_t copy=LoadGuestU32(base,device+kDeviceReadPointerCopy);
    if (copy && LoadGuestU32(base,copy)==LoadGuestU32(base,state+8)) {
      fh2load::tick(fh2load::stats.waits);
      svcWaitForAddress(&rex_cp_rptr_seq,ArbitrationType_WaitIfEqual,int32_t(seq),500000);
    }
    rex_cp_rptr_waiters.fetch_sub(1);
  }
  __imp__sub_82B72A90(ctx,base);
}

// Keep translated stores for GPU pages, alias crossings and forward overlaps.
// Normal virtual-memory copies are contiguous on the Ounce direct heap.
REX_EXTERN(__imp__sub_824032E0);
REX_EXTERN(__imp__sub_82C009E0);
namespace {
bool plainRange(uint32_t address, uint32_t length) {
  const uint64_t end=uint64_t(address)+length;
  return address>=0x10000 && (end<=0x7f000000 ||
         (address>=0x80000000 && end<=0x90000000));
}
bool fastCopy(PPCContext& ctx,uint8_t* base) {
  const auto dst=ctx.r3.u32,src=ctx.r4.u32,n=ctx.r5.u32;
  if (!plainRange(dst,n) || !plainRange(src,n) || (dst>src && dst-src<n)) return false;
  std::memmove(base+dst,base+src,n);
  return true;
}
}
REX_HOOK_RAW(sub_824032E0) {
  if (!fastCopy(ctx,base)) __imp__sub_824032E0(ctx,base);
}
REX_HOOK_RAW(sub_82C009E0) {
  if (!fastCopy(ctx,base)) __imp__sub_82C009E0(ctx,base);
}
