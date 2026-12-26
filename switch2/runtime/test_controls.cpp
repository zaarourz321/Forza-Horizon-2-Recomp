#include "fh2_editor.h"
#include "fh2_tuning.h"
#include "fh2_menu_gate.h"
#include "fh2_schedule.h"
#include <cassert>
#include <filesystem>
#include <fstream>
#include <map>
#include <random>
#include <set>
#include <unistd.h>

using namespace fh2settings;
int main(){
  {
    MenuMetrics metrics;
    metrics.enter(17);metrics.leave(20);
    metrics.enter(25);metrics.enter(26);
    assert(metrics.take(35)==13 && metrics.take(40)==5);
    metrics.leave(44);metrics.leave(47);
    assert(metrics.take(55)==4 && metrics.take(66)==0);
    MenuPacing limit;
    constexpr uint64_t idleNs=100000000;
    assert(limit.wait(false,0,idleNs)==idleNs);
    assert(limit.wait(true,0,idleNs)==0);
    unsigned visible=0,unlimited=0;
    for(unsigned i=0;i<120*120;++i){
      auto now=(uint64_t(i)*1000000000+60)/120+i/2;
      if(limit.paint(true,now)) ++visible;
      assert(limit.wait(true,now,idleNs)<=MenuPacing::period);
    }
    assert(visible==7200);
    assert(limit.paint(true,210000000000ull));
    assert(!limit.paint(true,210000000001ull));
    assert(limit.paint(false,210000000002ull));
    for(unsigned i=0;i<120*120;++i)unlimited+=limit.paint(false,i);
    assert(unlimited==14400 && limit.due==0);
    // An event arriving before the deadline must not discard the paint.
    assert(limit.paint(true,0));
    for(uint64_t t=1;t<MenuPacing::period;t+=7919){
      assert(!limit.paint(true,t));
      assert(limit.wait(true,t,idleNs)==MenuPacing::period-t);
    }
    assert(limit.wait(true,MenuPacing::period,idleNs)==0);
    assert(limit.paint(true,MenuPacing::period));
    std::puts("PASS Advanced 120 to 60 repaints/sec, uninterrupted gameplay, late-frame recovery and menu exit");
  }
  Model fresh;
  assert(fresh.token(frameLimit)=="auto" && fresh.token(preset)=="original");
  std::set<Text> keys;
  unsigned count=0;
  for(unsigned i=0;i<fields;i++){
    const auto& r=rows[i];
    assert(!r.title.empty() && !r.tip.empty() && !r.key.empty());
    assert(keys.insert(r.key).second);
    std::set<Text> choices;
    for(unsigned j=0;j<r.count();j++){
      assert(!r.token(j).empty()&&!r.label(j).empty());
      assert(choices.insert(r.token(j)).second);
      Model m;
      assert(m.set(i,r.token(j)));
      assert(m.selected[i]==j);
      if(i==cameraPreset)m.useCameraPreset();
      m.identifyCamera();
      std::string cfg=renderIni(m,"# keep me\nurl=external\n# end\nrefresh = 60 ; keep too\nfps = off\nfps = broken\r\n");
      assert(cfg.find("# keep me\r\nurl=external\r\n# end\r\n")!=std::string::npos);
      assert(cfg.find("; keep too")!=std::string::npos && cfg.find("broken")==std::string::npos);
      Model copy;
      assert(!copy.parse(cfg));
      assert(m==copy);
      assert(cfg==renderIni(copy,cfg));
      assert(Model().parse(renderIni(m,{})));
      ++count;
    }
  }
  Editor t(fresh);
  assert(t.start()==0&&t.page()==0);
  for(unsigned i=0;i<unsigned(Page::count);++i){
    assert(t.page()==i);
    auto first=t.start();
    t.push(Action::up);assert(t.selected==t.end()-1);
    t.push(Action::down);assert(t.selected==first);
    t.push(Action::next);
  }
  assert(t.page()==0);
  assert(t.push(Action::exit)==Event::close);
  t.push(Action::right);
  assert(t.dirty());
  t.push(Action::exit);
  assert(t.prompt==Prompt::discard);
  auto old=t.edit;
  t.push(Action::left); assert(t.edit==old);
  t.push(Action::exit); assert(t.prompt==Prompt::none&&t.dirty());
  assert(t.push(Action::apply)==Event::save);t.savedResult(Save::write);
  assert(t.dirty()&&!t.confirmed);
  t.savedResult(Save::ok);assert(!t.dirty()&&t.confirmed);
  t.push(Action::defaults);t.push(Action::apply);
  assert(t.edit==fresh && t.dirty());
  Gate g;
  assert(!g.mask(true,true));g.ready=true;
  assert(!g.mask(true,true));
  assert(!g.mask(false,false));
  assert(g.mask(true,true));
  assert(g.take()&&!g.take());
  assert(g.mask(false,false));
  g.close();assert(g.mask(false,true));assert(!g.mask(false,false));
  assert(g.mask(true,true));g.close();g.disconnect();assert(!g.mask(false,false));
  for(int rate:{30,40,45,50,60,90,120}){
    assert(fh2sched::rate(rate,1,rate,120,true)==unsigned(rate));
    auto limit=fh2sched::forPanel(rate,false);
    assert(120%limit==0 && limit<=unsigned(rate));
    assert(fh2sched::rate(rate,1,rate,120,false)==limit);
    assert(fh2sched::rate(rate,1,60,60,false)==(rate<60?30u:60u));
  }
  fh2sched::FacePattern pattern;
  for(int k:{1,2,4,6}){
    int n=0;
    for(int i=0;i<120;i++){
      int q=pattern.count(k,6);assert(q>0&&q<=6);n+=q;
    }
    assert(n*k==720);
  }
  // An unplugged profile can only lower a user's ceiling. Reconnecting
  // is a pure read of the original settings and never rewrites the INI.
  for(auto base:{"original","performance","balanced"}){
    for(unsigned i=0;i<rows[frameLimit].count();++i){
      for(unsigned j=0;j<rows[batteryCap].count();++j){
        Model m;
        m.selected[frameLimit]=uint8_t(i);m.selected[batteryCap]=uint8_t(j);
        auto original=m;
        auto a=unsigned(m.value(frameLimit)),b=unsigned(m.value(batteryCap));
        assert(activeLimit(m,false)==a);
        assert(activeLimit(m,true)==(!a?b:!b?a:std::min(a,b)));
        assert(m==original);
      }
    }
    for(unsigned i=0;i<rows[mirrorRate].count();++i){
      for(unsigned j=0;j<rows[batteryMirrors].count();++j){
        Model m;
        m.selected[mirrorRate]=uint8_t(i);m.selected[batteryMirrors]=uint8_t(j);
        auto plain=facePeriod(m.token(mirrorRate)),limit=facePeriod(m.token(batteryMirrors));
        auto orig=plain?plain:Text(base)=="original"?1u:Text(base)=="performance"?3u:6u;
        auto effective=activePeriod(m,true,base);
        assert((effective?effective:orig)==std::max(orig,limit));
        assert(activePeriod(m,false,base)==plain);
      }
    }
  }
  std::mt19937 rng(7048);
  std::map<std::string,std::string> registry;
  for(unsigned i=0;i<20000;++i){
    t.selected=rng()%fields;t.change(int(rng()%3)-1);
    assert(t.edit.value(renderScale)>=t.edit.value(adaptiveFloor));
    assert(t.edit.token(renderScale)!="off");
    fh2perf::Options o;
    o.parse(renderIni(t.edit,{}));
    assert(o.valid && o.model==t.edit);
    setStartup(o,[&](auto key,auto value){registry[key]=value;});
    assert(registry.at("fh2_nativo_escala")==t.edit.token(renderScale));
    assert(registry.at("fh2_nativo_envio_parcial")==t.edit.token(submit));
  }
  char folder[]="/tmp/fh2prefsXXXXXX";
  assert(mkdtemp(folder));
  const std::string file=std::string(folder)+"/performance.ini";
  assert(save(file,t.edit)==Save::ok);
  std::string bytes;
  assert(load(file,bytes)==Read::ok);
  assert(save(file,fresh)==Save::ok);
  std::remove(file.c_str());
  std::string original;
  assert(load(file,original)==Read::ok && original==bytes);
  assert(save(file,fresh)==Save::ok);
  std::ofstream(file,std::ios::binary)<<std::string(16385,'x');
  assert(save(file,fresh)==Save::read);
  assert(std::filesystem::file_size(file)==16385);
  std::remove(file.c_str());std::remove((file+".bak").c_str());rmdir(folder);
  std::printf("PASS %u controls / %u choices / 20000 transitions, persistence, input, cap fallback, reflection scheduling\n",fields,count);
}
