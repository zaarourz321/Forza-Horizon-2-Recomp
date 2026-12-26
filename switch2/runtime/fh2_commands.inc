// FH2 gathers runs of 64-byte constant updates into a D3D packet.
// Process each contiguous run as one transfer. Keep the normal generator
// for wraparound, aliases, watched GPU pages and command-buffer refills.
#include <bit>
REX_EXTERN(__imp__sub_824266B0);
namespace fh2commands {
static inline void swapVector(void* dst,const uint8_t* src) {
  uint64_t hi,lo;
  std::memcpy(&hi,src,8);std::memcpy(&lo,src+8,8);
  hi=__builtin_bswap64(hi);lo=__builtin_bswap64(lo);
  std::memcpy(dst,&lo,8);std::memcpy(static_cast<uint8_t*>(dst)+8,&hi,8);
}
inline bool gather(PPCContext& ctx,uint8_t* base){
  const uint32_t dev=ctx.r3.u32,src=ctx.r6.u32,sp=ctx.r1.u32;
  uint64_t bits=ctx.r4.u64;
  if(!bits || ((dev|sp)&3) || (src&15) ||
     !fh2tone::stackRange(dev,56) || !fh2tone::stackRange(src,4096) ||
     !fh2tone::stackRange(sp-176,180))return false;
  uint32_t out=FH2_TONE_R32(dev+48),end=FH2_TONE_R32(dev+52);
  const unsigned runs=std::popcount(bits&~(bits>>1));
  const unsigned bound=64u*std::popcount(bits)+16u*runs;
  if((out&3)||out<0x10000u || end<=out || end-out<=bound+3)return false;
  auto overlap=[](uint32_t x,unsigned n,uint32_t y,unsigned m){
    return x<y+m && y<x+n;
  };
  // No write to the guest, including its stack, until all checks pass.
  if(overlap(sp-176,4,dev,56)||overlap(sp-176,4,src,4096))return false;
  const auto offset=fh2mem::offset(out+4);
  if(offset+bound>fh2mem::bytes || fh2mem::offset(out+3+bound)!=offset+bound-1)return false;
  if(offset>=fh2mem::physical){
    const auto first=(offset-fh2mem::physical)>>12;
    const auto last=(offset-fh2mem::physical+bound-1)>>12;
    for(auto p=first;p<=last;++p)
      if(__atomic_load_n(fh2mem::watched+p,__ATOMIC_ACQUIRE))return false;
  }else if(!fh2tone::stackRange(out+4,bound) ||
           overlap(out+4,bound,dev,56)||overlap(out+4,bound,src,4096)||
           overlap(out+4,bound,sp-176,4))return false;

  ctx.r12.u64=ctx.lr;
  ctx.lr=0x824266b8;
  FH2_TONE_W32(sp-176,sp);
  uint8_t* const start=base+offset;
  auto* dst=start;
  const uint8_t* in=base+src;
  auto emit=[&](uint32_t v){v=__builtin_bswap32(v);std::memcpy(dst,&v,4);dst+=4;};
  unsigned pad=((8u-out)>>2)&3u;
  do {
    const unsigned skip=std::countl_zero(bits);
    bits<<=skip;
    const unsigned row=std::countl_one(bits);
    const unsigned words=row*16;
    const uint64_t reg=ctx.r5.u64+16*skip;
    ctx.r8.u64=~bits;
    ctx.r9.u64=end;
    ctx.r10.u64=skip*16;
    if(pad>=2)ctx.r10.s64=-2147483648ll;
    if(pad==3)ctx.r9.s64=-2147483648ll;
    for(unsigned i=0;i<pad;++i)emit(0x80000000u);
    ctx.r11.u64=reg|uint64_t((words-1)<<16);
    ctx.r5.u64=reg+words;
    emit(ctx.r11.u32);
    in+=64*skip;
    if(row==1)std::memcpy(dst,in,64);
    else std::memcpy(dst,in,row*64);
    in+=row*64;dst+=row*64;
    bits=row==64?0:bits<<row;
    pad=3;
  }while(bits);
  swapVector(ctx.v63.u8,in-64);
  swapVector(ctx.v62.u8,in-48);
  swapVector(ctx.v61.u8,in-32);
  swapVector(ctx.v60.u8,in-16);
  ctx.r4.u64=out+uint32_t(dst-start);
  FH2_TONE_W32(dev+48,ctx.r4.u32);
  return true;
}
}
REX_HOOK_RAW(sub_824266B0){
  if(!fh2commands::gather(ctx,base))__imp__sub_824266B0(ctx,base);
}
