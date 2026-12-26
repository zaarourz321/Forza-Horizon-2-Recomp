// Ounce application mode. A contiguous aligned arena holds data, never executable code.
// Canonical offsets are shared with the translator. The page tables describe the guest
// API state, not host permissions. GPU write notifications are issued by translated stores.
#include "guest_memory_switch.h"
#include <fh2_memory.h>
#include <cstdlib>
#include <cstring>
#include <malloc.h>
#include <mutex>
#include <atomic>
extern "C" void FH2BootEvent(const char*);
#if defined(__SWITCH2__)
extern "C" {
#include <switch2/memory/heap.h>
}
#include <cstdio>
static void reportHeap() {
  char text[120];
  std::snprintf(text,sizeof text,"App heap free %llu MiB / %llu MiB",
      static_cast<unsigned long long>(heapGetFreeSize()>>20),
      static_cast<unsigned long long>(heapGetTotalSize()>>20));
  FH2BootEvent(text);
}
#else
static void reportHeap() {}
#endif
namespace {
constexpr size_t block = 4096;
constexpr size_t count = fh2mem::bytes/block+1;
std::mutex guard;
std::atomic<uint8_t*> arena{};
std::atomic<size_t> span{},used{};
std::atomic<uint32_t> last{};
uint8_t committed[count],rights[count];
bool range(size_t start,size_t n) {
  const size_t end=span.load();
  return start<end && n<=end-start;
}
bool location(uint64_t addr,size_t n,size_t& pos) {
  auto base=arena.load();
  if (!base || addr<uintptr_t(base)) return false;
  pos=addr-uintptr_t(base);
  return range(pos,n);
}
size_t canonical(size_t p) {
  return p<fh2mem::physical ? fh2mem::offset(uint32_t(p)) : p;
}
}
extern "C" {
uint8_t* RexGmInit(size_t n) {
  std::lock_guard lock(guard);
  if (arena.load()) return n==span.load()?arena.load():nullptr;
  if (n<fh2mem::bytes || n>count*block || (n%block)!=0) {
    FH2BootEvent("Unexpected RAM size");
    return nullptr;
  }
  reportHeap();
  FH2BootEvent("Allocating direct guest RAM (4608 MiB)");
  auto* buffer=static_cast<uint8_t*>(memalign(65536,n));
  if (!buffer) {
    last=REX_GM_ERR_NOMEM;
    FH2BootEvent("Direct RAM allocation failed");
    return nullptr;
  }
  FH2BootEvent("Clearing guest RAM");
  std::memset(buffer,0,n);
  std::memset(committed,0,sizeof committed);
  std::memset(rights,0,sizeof rights);
  std::memset(fh2mem::watched,0,sizeof fh2mem::watched);
  used=0; last=0; span=n; arena=buffer;
  FH2BootEvent("Direct RAM ready");
  reportHeap();
  return buffer;
}
void RexGmShutdown() {
  std::lock_guard lock(guard);
  auto* old=arena.exchange(nullptr);
  span=0; used=0;
  std::free(old);
}
uint8_t* RexGmBase(){return arena.load();}
size_t RexGmSize(){return span.load();}
size_t RexGmCommittedBytes(){return used.load();}
size_t RexGmMappedBytes(){return span.load();}
int RexGmModoProteccion(){return 0;}
uint32_t RexGmLastResult(){return last.load();}
bool RexGmWindowToOffset(uint64_t addr,size_t* out){
  size_t p;
  if (!out || !location(addr,1,p)) return false;
  *out=canonical(p);
  return true;
}
bool RexGmAddView(uint8_t* ptr,size_t offset,size_t n) {
  size_t p;
  return n && location(uintptr_t(ptr),n,p) && canonical(p)==offset;
}
bool RexGmCommit(size_t pos,size_t n,RexGmAccess access) {
  if (!n) return true;
  std::lock_guard lock(guard);
  if (!range(pos,n)) return false;
  const size_t end=(pos+n+block-1)/block;
  size_t added=0;
  for (size_t i=pos/block;i<end;++i) {
    if (!committed[i]) {
      committed[i]=1;
      rights[i]=access;
      added+=block;
    }
  }
  used.fetch_add(added);
  return true;
}
bool RexGmDecommit(size_t pos,size_t n) {
  std::lock_guard lock(guard);
  if (!range(pos,n)) return false;
  if (!n) return true;
  for (size_t i=pos/block;i<=(pos+n-1)/block;++i) {
    if (committed[i]) {
      std::memset(arena.load()+i*block,0,block);
      committed[i]=0;
      rights[i]=REX_GM_NONE;
      used.fetch_sub(block);
    }
  }
  return true;
}
bool RexGmProtect(uint8_t* ptr,size_t n,RexGmAccess access,RexGmAccess* old) {
  std::lock_guard lock(guard);
  size_t pos;
  if (!location(uintptr_t(ptr),n,pos)) return false;
  if (old) *old=static_cast<RexGmAccess>(rights[pos/block]);
  if (n) std::memset(rights+pos/block,access,1+(pos+n-1)/block-pos/block);
  return true;
}
bool RexGmQueryProtect(uint8_t* ptr,size_t* n,RexGmAccess* access) {
  std::lock_guard lock(guard);
  size_t pos;
  if (!n || !access || !location(uintptr_t(ptr),1,pos)) return false;
  const auto mode=rights[pos/block];
  const size_t end=pos+(*n && *n<span.load()-pos?*n:span.load()-pos);
  size_t limit=(pos/block+1)*block;
  while (limit<end && rights[limit/block]==mode) limit+=block;
  *access=static_cast<RexGmAccess>(mode);
  *n=(limit<end?limit:end)-pos;
  return true;
}
bool RexGmFaultIn(uint64_t){return false;}
void* RexGmShadowFor(uint64_t addr) {
  std::lock_guard lock(guard);
  size_t pos;
  if (!RexGmWindowToOffset(addr,&pos) || !committed[pos/block]) return nullptr;
  return arena.load()+pos;
}
}
