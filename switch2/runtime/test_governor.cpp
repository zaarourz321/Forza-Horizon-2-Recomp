#include "fh2_governor.h"
#include <cassert>
#include <random>
#include <cstdio>
namespace {
using fh2scale::Governor;
struct Test {
  Governor g;
  uint64_t frames=0,ns=0,now=0;
  unsigned changes=0;
  void feed(int n,unsigned dt,unsigned work,unsigned target=60) {
    for(int i=0;i<n;++i)changes+=g.frame(now+=dt,++frames,ns+=work*1000ull,target);
  }
};
}
int main(){
  Test t;
  t.g.setup(100,65,false);
  assert(t.g.middle==85);
  t.feed(1024,20000,6400);
  assert(t.changes==0); // CPU bound, no resolution penalty
  for(int i=0;i<500;++i){t.feed(1,85000,62000);t.feed(14,16667,14892);}
  assert(t.changes==0);
  t.feed(52,24400,23000); assert(t.g.current==85);
  t.feed(123,17400,16200); assert(t.g.current==85); // below overload threshold
  t.feed(70,20400,15800); assert(t.g.current==65);
  t.feed(100,13250,9500); assert(t.g.current==65);
  t.feed(70,13000,8200); assert(t.g.current==65);
  t.feed(170,14000,7350); assert(t.g.current==85);
  t.feed(200,10000,7000); assert(t.g.current==100);
  t.feed(200,29000,23000,30);assert(t.g.current==100);
  t.feed(220,9500,8450,120);assert(t.g.current==65);
  t.feed(220,11000,7410,60);assert(t.g.current==85);
  t.feed(220,12500,7300,60);assert(t.g.current==100);
  unsigned previous=t.changes;
  for(int i=0;i<512;++i)t.g.frame(t.now+=22000,t.frames,t.ns,60);
  assert(t.changes==previous&&t.g.current==100);
  t.feed(1000,180000,39000);assert(t.g.current==100);
  std::mt19937 random{785};
  unsigned trials=0;
  for(bool msaa:{true,false})for(unsigned hi:{50,60,65,70,75,85,90,100})
    for(unsigned lo:{0,50,60,65,70,75,85,90}){
      t.g.setup(hi,lo,msaa);
      uint64_t key=0xfffull<<20|0xfull<<16|1280;
      auto maxKey=fh2scale::targetKey(key,1280,t.g);
      assert(fh2scale::targetKey(key,1024,t.g)==key);
      for(unsigned j=0;j<20000;++j){
        auto old=t.g.current;
        t.feed(1,11000+(random()%23000),j%600<300?4000:25000);
        auto value=t.g.current;
        assert(value==hi||value==t.g.floor||(!msaa&&value==t.g.middle));
        assert(value<=hi&&value>=t.g.floor);
        assert((fh2scale::targetKey(key,1280,t.g)==maxKey)==(value==hi));
        if(!lo||lo>=hi)assert(old==value&&value==hi&&maxKey==key);
        ++trials;
      }
    }
  std::printf("Adaptive scaling OK. %u simulated frames, including bound checks with MSAA.\n",trials);
}