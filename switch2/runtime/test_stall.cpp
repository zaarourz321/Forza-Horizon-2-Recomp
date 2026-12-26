#include "fh2_stall.h"
#include <cassert>
#include <string_view>
#include <thread>
#include <vector>
int main(){
  using namespace fh2stall;
  constexpr uint64_t vs=0x92ED1B390014EB4Dull, ps=0xDCA57B9428AAD110ull;
  assert(!omit(vs,ps,false));
  isolateBillboard.store(true);
  assert(!omit(0x4F0E70E78478BA6Eull,ps,false));
  assert(!omit(vs,ps+1,false));
  assert(!omit(vs,ps,true));
  assert(omit(vs,ps,false));
  assert(pairCalls.load()==3 && pairSuppressed.load()==1);
  { Stage draw(cp,"draw"); { Stage fence(cp,"fence"); assert(std::string_view(cp.load())=="fence"); }
    assert(std::string_view(cp.load())=="draw"); }
  assert(std::string_view(cp.load())=="startup");
  std::vector<std::thread> threads;
  for(unsigned i=1;i<=16;i++) threads.emplace_back([i] {
    for(unsigned j=0;j<256;j++) {
      Observe step("test",i,0x100+i,j);
      assert(step.w && step.w->pending.load()==1);
    }
  });
  for(auto& t:threads)t.join();
  assert(used==16);
  for(unsigned i=0;i<16;i++){
    auto& w=workers[i];
    assert(w.pc.load()==0x100+w.pcr.load());
    assert(w.hits==256 && w.arg==255 && w.pending==0);
  }
  startWorker(0x30065000,0x823f0000,5);
  auto* w=currentWorker;
  assert(w && w->host==5 && w->entry==0x823f0000);
  {
    Caller outer(0x82fd7580);
    event(0xf8001624,1);
    {
      Caller inner(0x823f94b4);
      vblank=390;
      Observe o("multi",0x30065000,0x82bf103c,3);
      waitSet(3,true,0xf8001618,0xf800161c,0xf8001620);
      assert(w->entered==390 && w->caller==0x823f94b4 && w->outer==0x82fd7580);
      assert(w->count==3 && w->all && w->handles[1]==0xf800161c);
      o.returned(0x102);
    }
    assert(w->timeoutCount==1 && w->finished==390 && !w->pending);
    assert(w->lastEventPC==0x82fd7580 && callerPC==0x82fd7580 && parentPC==0);
  }
  {
    Observe o("handoff",0x30065000,0x82bf0f8c,0xf8001624);
    assert(!w->caller && !w->outer && !w->count);
    waitSet(1,false,0xf8001614,0,0,0xf8001624);
    assert(w->signal==0xf8001624 && w->handles[0]==0xf8001614);
    o.returned(0);
  }
  endWorker();
  assert(w->result==0 && w->exited);
}
