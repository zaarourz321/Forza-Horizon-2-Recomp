// Hull contacts. In the game's relocation routine at 82EC9340, byte 96
// counts both the 16-byte vertices and 12-byte adjacency records. Byte 98
// counts 8-byte polygon records. The low byte of a support point selects
// a *vertex*. A perfectly valid vertex number can exceed the face count.
REX_EXTERN(__imp__sub_82EC8960);

namespace {
inline uint8_t hullByte(const uint8_t* base, uint32_t a) {
#if defined(__SWITCH2__)
  return base[fh2mem::offset(a)];
#else
  return base[a];
#endif
}
inline void contactWord(uint8_t* base, uint32_t a, uint32_t data) {
  data=__builtin_bswap32(data);
#if defined(__SWITCH2__)
  __builtin_memcpy(fh2mem::store<4>(base,a), &data, 4);
#else
  __builtin_memcpy(base+a, &data, 4);
#endif
}
inline bool hullRange(uint32_t a, uint32_t n) {
  return a>=0x10000u && (n==0 || a<=UINT32_MAX-(n-1));
}
// Only malformed records take a diagnostic path. Avoid atomics, host clock
// calls and formatted logging on ordinary vehicle/world contacts.
extern "C" __attribute__((noinline)) void FH2BadFeature(uint32_t address, uint32_t index,
                                                         uint32_t n, const char* detail) {
  static std::atomic<unsigned> reports{0};
  if (reports.fetch_add(1,std::memory_order_relaxed)<8)
    REXLOG_WARN("[FH2] Hull {:08X} vertex {}/{}: {}",address,index,n,detail);
}
inline bool usableRecord(const uint8_t* base,uint32_t hull,uint32_t index,uint32_t nv) {
  const uint32_t table=CargarU32(base,hull+84);
  if (!hullRange(table,12*nv)) return false;
  const uint32_t record=table+12*index;
  const uint32_t count=hullByte(base,record+9);
  // Stack frame in 82EC93F8 has 8 x 544 bytes for per-face results.
  if (count>8) return false;
  if (count) {
    const uint32_t ids=CargarU32(base,record+4), faces=CargarU32(base,hull+92);
    const uint32_t nf=hullByte(base,hull+98);
    if (!hullRange(ids,count) || !hullRange(faces,nf*8)) return false;
    for (uint32_t i=0;i<count;++i) {
      const uint32_t id=hullByte(base,ids+i);
      if (id>=nf) return false;
      const uint32_t face=faces+id*8, points=CargarU32(base,face);
      // 82EC8640 reads three IDs before it tests the polygon size.
      const uint32_t n=hullByte(base,face+4);
      if (n<3 || n>32 || !hullRange(points,n)) return false;
    }
  }
  const uint32_t edges=hullByte(base,record+8);
  return !edges || (hullRange(CargarU32(base,record),edges) &&
                    hullRange(CargarU32(base,hull+88),2));
}
} // namespace

REX_HOOK_RAW(sub_82EC93F8) {
  const uint32_t hull=ctx.r3.u32, out=ctx.r5.u32;
  uint32_t feature=ctx.r4.u32 & 0xff;
  const uint32_t nv=hullRange(hull,100)?hullByte(base,hull+96):0;
  const uint32_t vertices=nv?CargarU32(base,hull+80):0;
  if (!hullRange(out,544)) return;
  if (!nv || !hullRange(vertices,16*nv)) {
    FH2BadFeature(hull,feature,nv,"missing vertex data");
    contactWord(base,out+528,0);
    contactWord(base,out+532,0);
    return;
  }
  if (feature>=nv) {
    // Ask the game's support mapper again, with the same local direction.
    // Do not fold the index modulo a count or select an unrelated face.
    FH2BadFeature(hull,feature,nv,"refreshing support vertex");
    const uint64_t r3=ctx.r3.u64,r4=ctx.r4.u64;
    ctx.r3.u64=out;
    ctx.r4.u64=hull;
    __imp__sub_82EC8960(ctx,base);
    feature=CargarU32(base,(out & ~15u)+12) & 0xff;
    ctx.r3.u64=r3;
    ctx.r4.u64=(r4 & ~uint64_t(255))|feature;
    if (feature>=nv) {
      contactWord(base,out+528,0);
      contactWord(base,out+532,0);
      return;
    }
  }
  if (usableRecord(base,hull,feature,nv)) {
    __imp__sub_82EC93F8(ctx,base);
    return;
  }
  // Missing adjacency. Use the same single-point result as 82EC9618.
  // VMX lanes are reversed on this host. Match translated vmaddfp (a
  // multiply and an add), and leave all unused output slots intact.
  FH2BadFeature(hull,feature,nv,"incomplete adjacency, point contact");
  ctx.fpscr.enableFlushMode();
  const uint32_t point=(vertices+feature*16) & ~15u;
  contactWord(base,out+528,0);
  for (uint32_t i=0;i<4;++i) {
    const float scale=__builtin_bit_cast(float,CargarU32(base,0x835fdcb0u+4*i));
    const float value=__builtin_bit_cast(float,CargarU32(base,point+4*i));
    const float result=ctx.v1.f32[3-i]*scale + value;
    contactWord(base,(out & ~15u)+4*i,__builtin_bit_cast(uint32_t,result));
  }
  contactWord(base,out+532,1);
}

// The title initializes distance^2 to +FLT_MAX and all three components
// of the empty simplex's closest point to -FLT_MAX. The translated dot
// product of the latter with itself is +inf. The convergence test then
// accepts a negative-infinite improvement BEFORE adding the first support
// pair. Both witnesses become the same midpoint and the contact normal is
// zero. Reject convergence only in that explicit, empty state. Leave the
// finite upper bound intact and let the title add its already computed pair.
// Subsequent iterations, cache hits and the contact solver run unmodified.
REX_EXTERN(__imp__sub_82ECD9E8);
REX_HOOK_RAW(sub_82ECD9E8) {
  const auto g=ctx.r3.u32;
  if(ctx.lr==0x82ecec38u && hullRange(g,160) && !CargarU32(base,g+144) &&
      CargarU32(base,g+128)==0x7f7fffffu){
    const auto simplex=CargarU32(base,g+156);
    if(hullRange(simplex,192) && !CargarU32(base,simplex+144) && !CargarU32(base,simplex+160) &&
        CargarU32(base,simplex+176)==0xff7fffffu &&
        CargarU32(base,simplex+180)==0xff7fffffu &&
        CargarU32(base,simplex+184)==0xff7fffffu){
      ctx.r3.u64=0;
      return;
    }
  }
  __imp__sub_82ECD9E8(ctx,base);
}
