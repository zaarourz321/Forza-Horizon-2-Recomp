#include "ldi.h"
#include <cassert>
#include <vector>
#include <cstdio>
// Two frames in one uncompressed LZX block. The second has no header.
int main(){
  fh2::ldi::Streams streams;
  assert(!streams.create(123));
  uint32_t id=streams.create(524288);
  assert(id!=0);
  auto d=streams.find(id);
  const int tail=100;
  uint32_t bits=(3u<<28)|((32768u+tail)<<4);
  std::vector<uint8_t> input(16+32768),output(32768);
  for(int i=0;i<4;++i)input[i]=bits>>((i^2)*8);
  input[4]=input[8]=input[12]=1;
  for(size_t i=16;i<input.size();++i)input[i]=uint8_t(i*13);
  assert(d->decode(input.data(),input.size(),output.data(),32768));
  assert(std::equal(output.begin(),output.end(),input.begin()+16));
  std::fill_n(input.begin(),tail,42);
  assert(d->decode(input.data(),tail,output.data(),tail));
  assert(std::equal(output.begin(),output.begin()+tail,input.begin()));
  assert(!d->decode(input.data(),tail,output.data(),tail));
  assert(streams.destroy(id) && !streams.find(id));
  std::puts("LDI streaming test passed");
}
