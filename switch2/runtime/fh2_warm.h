#pragma once
#include <atomic>
#include <cstdint>
#include <memory>

// Per-device, per-title pipeline handoff. There is one prewarm producer
// and one renderer. Neither waits for the other and hot lookups in the
// renderer's pipeline map never touch this table. Each slot is one-shot.
namespace fh2draw {
template<class T, uint32_t Limit=192>
class Ready {
  enum : uint32_t { Empty, Published, Claimed };
  struct Slot {
    std::atomic<uint32_t> state{Empty};
    T value{};
  };
  std::unique_ptr<Slot[]> slots;
  size_t size=0;
  std::atomic<uint32_t> pending{0};
public:
  void init(size_t n) {
    if (slots || !n) return;
    slots=std::make_unique<Slot[]>(n);
    size=n;
  }
  bool wanted(size_t i) const {
    return i<size && slots[i].state.load(std::memory_order_relaxed)==Empty;
  }
  // False means the caller still owns this object and must release it.
  bool publish(size_t i,T object) {
    if(!object || !wanted(i) || pending.load(std::memory_order_relaxed)>=Limit) return false;
    auto& s=slots[i];
    uint32_t state=Empty;
    // No consumer may read value until Published. The renderer can claim
    // an empty slot during compilation. In that case the CAS fails.
    s.value=object;
    pending.fetch_add(1,std::memory_order_relaxed);
    if(s.state.compare_exchange_strong(state,Published,std::memory_order_release,
                                       std::memory_order_relaxed)) return true;
    pending.fetch_sub(1,std::memory_order_relaxed);
    return false;
  }
  T take(size_t i) {
    if(i>=size) return {};
    auto& s=slots[i];
    if(s.state.exchange(Claimed,std::memory_order_acq_rel)!=Published) return {};
    pending.fetch_sub(1,std::memory_order_relaxed);
    return s.value;
  }
  uint32_t count() const { return pending.load(std::memory_order_relaxed); }
  // Called only after the worker has joined, before device teardown.
  template<class Release> void clear(Release release) {
    for(size_t i=0;i<size;++i) if(auto value=take(i)) release(value);
    slots.reset();
    size=0;
  }
};

template<class Key,class Entry,class Input,class Request>
inline bool compatible(const Key& key, const Entry& e, const Input& in, const Request& p) {
  if(__builtin_memcmp(&key,&e.clave,sizeof(key))!=0 || !p.vs || !p.vs->shader ||
     p.vs->shader->huella!=e.huella_vs ||
     (key.ps && (!p.ps || !p.ps->shader || p.ps->shader->huella!=e.huella_ps)) ||
     e.n_atributos!=in.atributos.size() || e.n_enlaces!=in.enlaces.size() ||
     e.n_atributos>Entry::kMaxAtributos || e.n_enlaces>Entry::kMaxEnlaces) return false;
  for(uint32_t k=0;k<e.n_atributos;++k) {
    const auto& a=e.atributos[k];
    const auto& b=in.atributos[k];
    if(a.ubicacion!=b.ubicacion || a.enlace!=b.enlace ||
        a.formato!=uint32_t(b.formato) || a.offset!=b.offset) return false;
  }
  for(uint32_t k=0;k<e.n_enlaces;++k)
    if(e.zancadas[k]!=in.enlaces[k].zancada) return false;
  return true;
}
} // namespace fh2draw
