"""Validate the linked ZeroFG inputs and the staged strip-restart fast path."""
from pathlib import Path
from tempfile import TemporaryDirectory
import re, struct, subprocess as sp, sys
nro=Path(sys.argv[1]).read_bytes()
folder=Path('sdk/thirdparty/zerofg/shaders/prebuilt/rc3')
embedded=0
headers=list(folder.glob('*.h'))
for p in headers:
    words=[int(w,16) for w in re.findall(r'0x([0-9a-fA-F]{8})[uU]?',p.read_text())]
    assert words[0]==0x07230203,p
    code=struct.pack('<%dI'%len(words),*words)
    sp.run(['spirv-val','--target-env','vulkan1.3','-'],input=code,check=True)
    embedded+=code in nro
print(len(headers),'valid ZeroFG shaders,',embedded,'embedded')
assert embedded >= 10
s=Path('app/src/nativo/nfsmw_nativo_dibujos.cpp').read_text()
start=s.index('  static void IndicesDe16ConReinicio')
func=s[s.rindex('  template <bool girar>',0,start):s.index('#endif',start)]
test=r'''
#include <cstdint>
#include <cstring>
#include <cassert>
#include <random>
#include <algorithm>
#include <vector>
#include <cstdio>
'''+func+r'''
int main(){
  std::mt19937 rnd(1012);
  for(unsigned i=0;i<12000;++i){
    unsigned n=rnd()%2049, offset=i%8;
    std::vector<uint8_t> data(2*n+16,0x77);
    std::vector<uint16_t> expected(n+2,0x5678),actual=expected;
    uint32_t l=65535,h=0,m=0,M=0;
    bool swap=i&1;
    for(unsigned j=0;j<n;++j){
      uint16_t v=uint16_t(rnd());
      if(i%11==0 || rnd()%4==0)v=0xffff;
      else if(i%17==0)v=65534;
      expected[j+1]=v;
      data[offset+2*j+swap]=uint8_t(v);
      data[offset+2*j+!swap]=uint8_t(v>>8);
      if(v!=0xffff){l=std::min(l,uint32_t(v));h=std::max(h,uint32_t(v));}
    }
    (swap?IndicesDe16ConReinicio<true>:IndicesDe16ConReinicio<false>)(data.data()+offset,n,actual.data()+1,m,M);
    assert(actual==expected && m==l && M==h);
  }
  puts("PASS 12000 strip tests including restarts, bounds, byte orders, unaligned input and guard words");
}
'''
with TemporaryDirectory() as tmp:
    exe=Path(tmp)/'strip'
    sp.run(['g++','-x','c++','-','-std=c++20','-O3','-o',exe],input=test.encode(),check=True)
    sp.run([exe],check=True)
