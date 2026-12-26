#include <fh2_live.h>
#include <random>
#include <cassert>
#include <cstdio>
#include <array>
int main(){
  std::mt19937 rng(20261226);
  std::array<uint32_t,1024> words;
  for(auto& v:words)v=rng();
  auto saved=words;
  for(unsigned run=0;run<50000;++run){
    fh2live::Layout l{};
    unsigned n=rng()%33;
    unsigned row=rng()%9;
    unsigned expected=~0u;
    std::array<uint32_t,1024> reference{};
    if(!n){
      reference=words;
      expected=503;
    } else {
      while(l.count<n&&row<256) {
        unsigned count=std::min(256-row,1u+unsigned(rng()%31));
        l.ranges[l.count++]={uint16_t(row),uint16_t(count)};
        for(unsigned j=row*4;j<(row+count)*4;++j){
          unsigned idx=l.bytes/4+j-row*4;
          if(j==503)expected=idx;
          reference[idx]=words[j];
        }
        l.bytes+=count*16;
        row+=count+(rng()%6);
      }
    }
    auto bytes=l.size(sizeof(words));
    fh2live::Bank bank;
    assert(std::memcmp(bank.read(l,words.data()),reference.data(),bytes)==0);
    auto original=reference;
    if(expected!=~0u)reference[expected]=0;
    assert(std::memcmp(bank.noMotion(l,words.data(),bytes),reference.data(),bytes)==0);
    assert(words==saved);
    assert(std::memcmp(bank.read(l,words.data()),original.data(),bytes)==0);
  }
  puts("PASS 50000 motion constant layouts, source preserved");
}
