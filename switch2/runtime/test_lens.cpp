#include "fh2_lens.h"
#include <cassert>
#include <map>
#include <cstdio>
#include <vector>
using namespace fh2lens;
int main(){
  constexpr uint32_t array=0x41d00000u,group=array+0x100000;
  std::map<uint32_t,uint32_t> data;
  data[group]=array;data[group+4]=array+stride*80;
  for(auto f:fov)data[f.address]=std::bit_cast<uint32_t>(f.defaultAngle);
  using U=uint32_t;
  unsigned writes=0;
  auto read=[&](U a){assert(data.count(a));return data.at(a);};
  auto write=[&](U a,U v){assert(data.count(a));data[a]=v;++writes;};
  for(U i=0;i<80;i++){
    auto start=array+i*stride;
    data[start+68]=i%38;
    data[start+72]=1;
    data[start+76]=i>51?8:2;
    for(auto offset:{224u,228u,232u})data[start+offset]=std::bit_cast<U>(float(1+i));
  }
  fh2settings::Model m;
  assert(m.parse("fov=130\ncamera=50\n"));
  configure(m);
  apply(configured,0x829cd27c,group,read,write);
  apply({},driveCaller,group,read,write);
  assert(!writes);
  auto info=apply(configured,driveCaller,group,read,write);
  assert(info.angles==5&&info.layers>15);
  for(auto f:fov)assert(std::fabs(std::bit_cast<float>(data[f.address])-1.30f*f.defaultAngle)<.00001f);
  auto value=[&](unsigned index){return std::bit_cast<float>(read(array+index*stride+224));};
  for(U i:{0,3,4,5,6,7,8,14,24,26,27,28,29,30,31,32,33,34,53,55,60,76,79})assert(value(i)==1+i);
  for(U i:{1,2,9,10,11,12,13,15,16,17,18,19,20,35,36})assert(value(i)==.5f*(1+i));
  for(U i=0;i<38;i++)assert(configured.factor(i,0,8)==100&&configured.factor(i,0,14)==100);
  assert(configured.factor(12,0,2)==100);
  for(U bad:{0u,12u,0x10000000u,0xfffffffeu}){writes=0;data[group+4]=bad;apply(configured,driveCaller,group,read,write);assert(!writes);}
  std::puts("Camera groups and angles, cinematic exclusion, collisions and malformed data OK");
}