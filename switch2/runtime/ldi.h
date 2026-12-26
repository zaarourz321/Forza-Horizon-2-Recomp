#pragma once
#include <algorithm>
#include <bit>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <mutex>
#include <unordered_map>
#include <mspack.h>
#include <lzx.h>

// One FH2 LDI call supplies one aligned LZX frame. Carry the dictionary,
// Huffman tables and repeated offsets across frames, never guest pointers.
namespace fh2::ldi {
struct Span {
  uint8_t* data{};
  int remaining{};
  int copy(void* buf,int n,bool write) {
    if(n<0) return -1;
    n=std::min(remaining,n);
    if(n>0) {
      if(write) std::memcpy(data,buf,n); else std::memcpy(buf,data,n);
      data+=n;
      remaining-=n;
    }
    return n;
  }
};
class Decoder {
  mspack_system sys{};
  Span in,out;
  lzxd_stream* d=nullptr;
  std::mutex mutex;
  bool ended=false;
 public:
  explicit Decoder(uint32_t window) {
    if (!std::has_single_bit(window) || window<32768 || window>(1u<<21)) return;
    sys.read=[](mspack_file* f,void* p,int n){return reinterpret_cast<Span*>(f)->copy(p,n,false);};
    sys.write=[](mspack_file* f,void* p,int n){return reinterpret_cast<Span*>(f)->copy(p,n,true);};
    sys.alloc=[](mspack_system*,size_t n){return std::calloc(1,n);};
    sys.free=std::free;
    sys.copy=[](void* from,void* to,size_t n){std::memcpy(to,from,n);};
    d=lzxd_init(&sys,reinterpret_cast<mspack_file*>(&in),reinterpret_cast<mspack_file*>(&out),
                std::countr_zero(window),0,32768,0,0);
  }
  ~Decoder(){if(d) lzxd_free(d);}
  bool ready() const {return d!=nullptr;}
  bool decode(uint8_t* src,uint32_t bytes,uint8_t* dst,uint32_t n) {
    std::lock_guard lock(mutex);
    if(!d || d->error || ended || !src || !dst || bytes==0 || bytes>65536 || !n || n>32768) return false;
    in={src,int(bytes)}; out={dst,int(n)};
    d->input_end=0;
    d->i_ptr=d->i_end=d->inbuf;
    d->bit_buffer=d->bits_left=0;
    d->length=d->offset+n;
    // libmspack prefetches the next frame for an exact 32 KiB request.
    // Leave one byte in its output cache to avoid reading past the input.
    int rc=lzxd_decompress(d,n==32768 ? n-1 : n);
    if(!rc && n==32768) rc=lzxd_decompress(d,1);
    bool ok=rc==0 && !out.remaining;
    in={}; out={};
    ended=!ok || n<32768;
    return ok;
  }
};
class Streams {
  std::mutex mutex;
  std::unordered_map<uint32_t,std::shared_ptr<Decoder>> live;
  uint32_t next=0;
 public:
  uint32_t create(uint32_t window) {
    std::lock_guard lock(mutex);
    if(live.size()>=128)return 0;
    auto decoder=std::make_shared<Decoder>(window);
    if(!decoder->ready()) return 0;
    do {++next;} while(!next || live.contains(next));
    live.emplace(next,std::move(decoder));
    return next;
  }
  bool destroy(uint32_t id) {
    std::lock_guard lock(mutex);
    return live.erase(id)!=0;
  }
  std::shared_ptr<Decoder> find(uint32_t id) {
    std::lock_guard lock(mutex);
    auto i=live.find(id);
    return i==live.end() ? nullptr : i->second;
  }
};
}
