"""Prove every relocated input in the user's shader library still reads the same bytes."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys,subprocess
from concurrent.futures import ThreadPoolExecutor

r=Path(__file__).resolve().parent
renderer=Path('app/src/nativo')
source=(renderer/'nfsmw_nativo_shaders.cpp').read_text()
start=source.index('constexpr uint32_t kFetchConserva')
end=source.index('\n}',source.index('const char* Leer('))+2
a=source.index('    const auto key=e.shader->huella;')
b=source.index('    if(fold || compact) {',a)
code=r'''
#include "nfsmw_nativo_shaders.h"
#include "nfsmw_shader_library.cpp"
#include <random>
#include <chrono>
#include <cassert>
#include <cstdio>
#include <unordered_map>
namespace nfsmw::nativo {
''' +source[start:end]+r'''
}
using namespace nfsmw::nativo;
static std::vector<uint32_t> constants(const std::vector<uint32_t>& src,uint32_t& first) {
  std::vector<uint32_t> c(src[3],~0u);
  for(unsigned j=5;j<src.size();j+=src[j]>>16) {
    if(src[j]==(4u<<16|43))c.at(src[j+2])=src[j+3];
    if((src[j]&65535)==54) {first=j;break;}
  }
  return c;
}
int main(int argc,char** argv){
  assert(argc>=3);
  using Clock=std::chrono::steady_clock;
  nfsmw::native::BibliotecaShaders lib;
  lib.Cargar(std::filesystem::path(argv[1]));
  uint32_t packedCount=0,checked=0,removed=0;
  bool compact=true;
  std::vector<uint32_t> data(1024);
  std::mt19937 gen(803205);
  auto& units=lib.shaders_editables();
  double elapsed=0;
  auto it=std::ofstream(std::filesystem::path(argv[2])/"layout.tsv");
  std::ofstream traces(argc==4?std::filesystem::path(argv[3]):std::filesystem::path("/dev/null"),std::ios::binary);
  for(size_t i=0;i<units.size();i++) {
    auto& s=units[i];
    EntradaShader e{};e.shader=&s;
    assert(!Leer(s,e));
    auto original=s.spirv;
    auto begin=Clock::now();
    auto& biblioteca=lib;
    struct Item{nfsmw::native::BibliotecaShaders& biblioteca;};
    Item d{biblioteca};
''' +source[a:b]+r'''
    elapsed+=std::chrono::duration<double,std::milli>(Clock::now()-begin).count();
    const auto& l=e.layout;
    it<<i<<"\t"<<e.vertices<<"\t"<<e.constantes_bytes<<"\t"<<l.size(e.constantes_bytes)<<"\t"<<l.count<<'\n';
    traces.write(reinterpret_cast<const char*>(&l),sizeof(l));
    if(!l.count) {assert(original==s.spirv);continue;}
    const auto& w=s.spirv;
    std::ofstream f(std::filesystem::path(argv[2])/(std::to_string(i)+".spv"),std::ios::binary);
    f.write(reinterpret_cast<const char*>(w.data()),w.size()*4); f.close();
    assert(l.bytes<e.constantes_bytes && l.bytes%16==0);
    removed+=e.constantes_bytes-l.bytes;
    uint32_t before=0,after=0;
    const auto old=constants(original,before);
    const auto now=constants(w,after);
    const uint32_t diff=after-before;
    assert(before && after && diff==w.size()-original.size());
    assert((w[3]-original[3])*4==diff);
    for(uint32_t j=0;j<before;j++)if(j!=3)assert(w[j]==original[j]);
    for(uint32_t j=before;j<after;j+=4)assert(w[j]==(4u<<16|43));
    std::vector<uint32_t> mapping;
    for(uint32_t j=0;j<l.count;j++)
      for(uint32_t k=0;k<l.ranges[j].rows;k++)
        mapping.push_back(k+l.ranges[j].first);
    assert(mapping.size()*16==l.bytes);
    std::vector<uint32_t> binding(w[3],~0u),set(w[3],~0u);
    for(uint32_t j=5;j<before;j+=original[j]>>16) {
      if(w[j]==(4u<<16|71) && w[j+2]==33) binding.at(w[j+1])=w[j+3];
      if(w[j]==(4u<<16|71) && w[j+2]==34) set.at(w[j+1])=w[j+3];
    }
    for(uint32_t j=before;j<original.size();) {
      const uint32_t n=original[j]>>16,op=original[j]&65535;
      const auto k=j+diff;
      bool target=(op==65||op==66)&&n>=6&&set.at(original[j+3])==4&&binding.at(original[j+3])==unsigned(!e.vertices);
      for(unsigned m=0;m<n;m++){
        if(target && m==5) {
          const auto index=now.at(w[k+m]);
          assert(mapping.at(index)==old.at(original[j+m]));++checked;
        } else assert(w[k+m]==original[j+m]);
      }
      j+=n;
    }
    fh2live::Bank test;
    assert(test.different(l));
    for(int trial=0;trial<12;trial++){
      for(auto& x:data)x=gen();
      auto* out=test.read(l,data.data());assert(!test.different(l));
      for(size_t j=0;j<mapping.size();j++)assert(!std::memcmp(out+4*j,data.data()+4*mapping[j],16));
    }
    fh2live::Layout legacy{};
    assert(test.different(legacy));
    assert(test.read(legacy,data.data())==data.data());
    assert(test.different(l) && !test.different(legacy));
  }
  assert(checked && units.size()>3500 && packedCount>1000);
  std::printf("compact UBO: %u/%zu modules, %u remapped inputs verified, %u bytes saved across one of each, load pass %.1f ms\n",packedCount,units.size(),checked,removed,elapsed);
}
'''
def validate(p):
    subprocess.run(['spirv-val','--scalar-block-layout','--target-env','vulkan1.2',str(p)],check=True)
with TemporaryDirectory() as td:
    tmp=Path(td);src=tmp/'check.cpp';exe=tmp/'check'
    src.write_text(code)
    args=['g++','-std=gnu++23','-O3','-DFH2_RECOMP=1','-Isdk/thirdparty/xxHash','-I'+str(renderer),str(src),'-o',str(exe)]
    if '--sanitize' in sys.argv:
        args+=['-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-fno-sanitize-recover=all']
        sys.argv.remove('--sanitize')
    subprocess.run(args,check=True)
    subprocess.run([str(exe),sys.argv[1],str(tmp)]+sys.argv[2:3],check=True)
    paths=list(tmp.glob('*.spv'))
    with ThreadPoolExecutor(4) as workers:list(workers.map(validate,paths))
    if len(sys.argv)>2:
        Path(sys.argv[2]+'.tsv').write_bytes((tmp/'layout.tsv').read_bytes())
    print('Vulkan validation passed on',len(paths),'translated variants',flush=True)
