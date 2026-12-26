namespace rex::kernel::xboxkrnl {
static fh2::ldi::Streams decoders;
u32 CreateLdi(mapped_u32 block, mapped_u32 options, u32, u32, u32, mapped_u32 capacity, mapped_u32 handle) {
  if(!block || !options || !capacity || !handle) return 1;
  *handle=0;
  const uint32_t window=*options;
  const uint32_t id=decoders.create(window);
  if(!id) { REXKRNL_WARN("LDI invalid window or stream limit {}",window); return 1; }
  *block=32768;
  *capacity=32768+6144;
  *handle=id;
  return 0;
}
u32 DecodeLdi(u32 id,mapped_void src,u32 bytes,mapped_void dst,mapped_u32 count) {
  auto stream=decoders.find(id);
  if(!stream || !src || !dst || !count) return 1;
  const uint32_t n=*count;
  if(!stream->decode(static_cast<uint8_t*>(src.host_address()),bytes,static_cast<uint8_t*>(dst.host_address()),n)) {
    *count=0;
    REXKRNL_WARN("LDI failed, stream {} input {} output {}",id,bytes,n);
    return 2;
  }
  return 0;
}
u32 DestroyLdi(u32 id) {return decoders.destroy(id)?0:1;}
}
REX_EXPORT(__imp__LDICreateDecompression, rex::kernel::xboxkrnl::CreateLdi)
REX_EXPORT(__imp__LDIDecompress, rex::kernel::xboxkrnl::DecodeLdi)
REX_EXPORT(__imp__LDIDestroyDecompression, rex::kernel::xboxkrnl::DestroyLdi)
