"""Compile the staged PM4 span writer and compare it with the baseline.
No graphics API, real game data or user configuration is needed.
"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
source=Path('app/src/nativo/nfsmw_nativo_sistema.cpp').read_text()
base=(Path(os.environ.get('FH2_REFERENCE','/arm'))/'app/src/nativo/nfsmw_nativo_sistema.cpp').read_text()
def take(s,start,end):
    x=s.index(start)
    return s[x:s.index(end,x)]
def span(s):
    return take(s,'  bool EscribirRegistrosEnBloque(','\n  }\n')+'\n  }\n'
cpp=r'''
#include <array>
#include <cassert>
#include <cstdint>
#include <vector>
#include <algorithm>
#include <cstring>
#include <cstdio>
#include <random>
#include <chrono>
#include "fh2_pm4.h"
#define REXLOG_INFO(...) ((void)0)
#define REXCVAR_GET(...) (true)
#define FH2_RECOMP 1
namespace rex::memory {
template<class T> T load_and_swap(const void* p) {
  T v;
  std::memcpy(&v,p,sizeof v);
  return __builtin_bswap32(v);
}
}
namespace rex::graphics {
constexpr uint32_t XE_GPU_REG_COHER_STATUS_HOST=0xa31,XE_GPU_REG_SCRATCH_REG0=0x578,XE_GPU_REG_SCRATCH_REG7=0x57f;
}
constexpr uint32_t kRegRampaPrimero=0x1921,kRegRampaUltimo=0x1927,kNumRegistros=0x5003;
'''
cpp+=take(source,'constexpr uint32_t kRegFetchPrimero','constexpr uint32_t kMuestrasOclusion')
cpp+=take(source,'struct Lector {','bool Compara(')
cpp+=r'''
struct Stats {
  uint64_t generacion_constantes_vs_{},generacion_constantes_ps_{},generacion_fetch_{},generacion_encuadre_{};
  uint64_t constantes_escritas_{},fetch_escritas_{},encuadre_escritas_{},bloques_constantes_sin_cambio_{},bloques_constantes_{};
  bool operator==(const Stats&) const =default;
};
struct Registers:Stats {
  int registros_vectoriales_=1,registros_en_bloque_=1;
  uint64_t bloques_verificados_=200000,kBloquesAVerificar=200000;
  std::array<uint32_t,kNumRegistros> registros_{};
  std::vector<unsigned> copia_verificacion_,mips_reflejo_;
  template<class... Args> void VerificarBloque(Args...) { assert(false); }
};
struct Reference :Registers {
'''
cpp+=span(base)+'};\nstruct Candidate :Registers {\n'+span(source)+'};\n'
cpp+=r'''
struct Input { unsigned start,words; };
static uint8_t bytes[65536];
template<class R>
void bench(R& r, const std::vector<Input>& cases, const char* name) {
  using Clock=std::chrono::steady_clock;
  const auto start=Clock::now();
  for (unsigned rep=0;rep<96;++rep) {
    unsigned i=rep;
    for(auto q:cases) {
      Lector x{bytes,0u,(i++ & 255),2000};
      if(!r.EscribirRegistrosEnBloque(q.start,q.words,x)) std::abort();
    }
  }
  const double ns=std::chrono::duration<double,std::nano>(Clock::now()-start).count();
  std::printf("%s: %.2f ns/packet, gen %llu\n",name,ns/cases.size()/96,(unsigned long long)r.generacion_constantes_vs_);
}
int main() {
  Reference ref;
  Candidate cur;
  std::mt19937 rng(47325);
  for(auto& v:bytes)v=rng();
  unsigned fast=0,held=0,all=0;
  auto check=[&](uint32_t first,uint32_t n,unsigned mask,unsigned start,bool mip) {
    if (mip) ++held;
    ref.mips_reflejo_.resize(mip);
    cur.mips_reflejo_.resize(mip);
    Lector a{bytes,mask,start,0}, b=a;
    const auto ok=ref.EscribirRegistrosEnBloque(first,n,a);
    const auto actual=cur.EscribirRegistrosEnBloque(first,n,b);
    assert(ok==actual && a.pos==b.pos && (ok || a.pos==start));
    assert(static_cast<Stats&>(ref)==static_cast<Stats&>(cur));
    if(ok) {
      if (fh2pm4::domain(first,n)!=fh2pm4::Domain::slow)++fast;
      assert(std::equal(ref.registros_.begin()+first,ref.registros_.begin()+first+n,cur.registros_.begin()+first));
    }
    if((++all&1023)==0)assert(cur.registros_==ref.registros_);
  };
  for (uint32_t i=0;i<=kNumRegistros;++i) {
    for(unsigned n:{0u,1u,2u,3u,4u,5u,6u,8u,12u,16u,32u,127u,256u}) {
      check(i,n,0,0,false);
      check(i,n,0,0,false);
      check(i,n,511,509,false);
    }
  }
  for(unsigned i=0;i<200000;++i) {
    check(rng()%0x5080,2+rng()%387,511,rng()%512,(rng()&15)==0);
  }
  assert(cur.registros_==ref.registros_ && held>9000 && fast>350000);
  std::printf("PM4: %u reference packets, %u linear-domain matches, %u reflection holds, all generation counters matched\n",all,fast,held);
  cur.mips_reflejo_.clear();
  ref.mips_reflejo_.clear();
  std::vector<Input> cases;
  unsigned sizes[]={2,4,4,6,8,8,12,16,16,32,48};
  for(unsigned i=0;i<50000;++i) {
    unsigned offset[]={0x4000,0x4400,0x4800,0x2080,0x2204,0x2000,0x4900};
    unsigned tag=rng()%7;
    unsigned n=tag==3 || tag==4?3:sizes[rng()%11];
    cases.push_back({offset[tag]+(n==3?0:((unsigned(rng())&31u)*4)),n});
  }
  bench(ref,cases,"reference");
  bench(cur,cases,"candidate");
  assert(cur.registros_==ref.registros_ && static_cast<Stats&>(ref)==static_cast<Stats&>(cur));
}
'''
if __name__=='__main__':
    with TemporaryDirectory() as t:
        p=Path(t)/'registers.cpp'
        p.write_text(cpp)
        exe=p.with_suffix('')
        subprocess.run(['g++','-std=c++20','-O3','-I'+str(Path(__file__).parent),str(p),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
