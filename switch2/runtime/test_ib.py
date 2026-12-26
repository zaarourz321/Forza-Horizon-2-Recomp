"""Differential test of the staged, linear PM4 consumer against Paquete.
Optional private fixtures are u32le word counts + raw BE contiguous IB intervals.
No dump, device, game image or Vulkan installation is required for the default run.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess, sys
from test_pm4 import cpp as regs, source, take, span

def method(anchor):
    return take(source,'  '+anchor,'\n  }\n')+'\n  }\n'
pre=regs[:regs.index('struct Reference :Registers')]
cpp=pre+r'''
#include <atomic>
#include <fstream>
namespace rex::graphics {
constexpr uint32_t XE_GPU_REG_SCRATCH_UMSK=0x1dc,XE_GPU_REG_SCRATCH_ADDR=0x1dd;
}
namespace xenos {
enum {PM4_INDIRECT_BUFFER=0x3f, PM4_INDIRECT_BUFFER_PFD=0x37, PM4_WAIT_REG_MEM=0x3c,
      PM4_SET_BIN_MASK_LO=0x60, PM4_SET_BIN_MASK_HI=0x61};
}
struct Memory {
  uint32_t buffer[16384]{};
  uint8_t* TranslatePhysical(uint32_t x) { return reinterpret_cast<uint8_t*>(&buffer[(x/4)&16383]); }
};
namespace rex::memory {
template<class T> void store_and_swap(uint8_t* p,T v){v=__builtin_bswap32(v); std::memcpy(p,&v,4);}
}
using Reloj=std::chrono::steady_clock;
uint64_t NanosegundosDesde(Reloj::time_point t){
  return std::chrono::duration_cast<std::chrono::nanoseconds>(Reloj::now()-t).count();
}
constexpr uint64_t kCronometroPaquetesCada=1024;
struct Context:Registers {
  uint64_t fetch_sin_cambio_{},constantes_sin_cambio_{},encuadre_sin_cambio_{};
  uint64_t palabras_sueltas_{},palabras_bloque_{},cuenta_registros_{},cronometro_paquetes_{};
  uint64_t bin_mask_{UINT64_C(0xffffffff)},tiempo_registros_ns_{},fh2_wait_ns_{};
  uint64_t gamma{},other{};
  std::array<uint64_t,128> tiempo_opcode_ns_{},cuenta_opcode_{};
  std::array<std::atomic<uint64_t>,128> opcodes_{};
  std::atomic<uint64_t> paquetes_{},escrituras_memoria_{};
  bool trazando_=false;
  Memory mem;
  Memory* memory_=&mem;
  struct Delta {uint32_t key,a,b;bool operator==(const Delta&)const=default;};
  std::vector<Delta> mips_cambios_;
  std::vector<int> fh2_diferidas_;
  void Fh2ProcesarDiferidas(bool){assert(false);}
  void AnotarRampaGamma(uint32_t x,uint32_t y){gamma=gamma*37u+(x^y);}
  void VaciarMipsReflejo(){mips_reflejo_.clear();}
  void SumarSoloAnillo(std::atomic<uint64_t>& n,uint64_t v=1) {
    n.store(n.load(std::memory_order_relaxed)+v,std::memory_order_relaxed);
  }
  // The prefix may accept exactly the two unpredicated one-word masks.
  // All other opcodes are counted here so a dropped one is detected.
  void PaqueteTipo3(Lector& datos,uint32_t h,uint32_t n,int) {
    uint32_t op=h>>8&127;
    SumarSoloAnillo(opcodes_[op]);
    if (h==0xc0006000u) bin_mask_=(bin_mask_&0xffffffff00000000ULL)|datos.Leer();
    else if (h==0xc0006100u) bin_mask_=(bin_mask_&0xffffffffULL)|(uint64_t(datos.Leer())<<32);
    else {other=other*131+h+n+datos.Mirar();}
  }
'''
cpp+=method('void EscribirRegistro(')+span(source)
cpp+=method('bool Paquete(').replace('bool Paquete(', '[[gnu::noinline]] bool Paquete(')
cpp+=method('void Fh2PrefijoIB(')
cpp+=r'''
  template<bool fast> [[gnu::noinline]] unsigned run(const uint8_t* src,uint32_t size) {
    Lector l{src,0u,0u,size};
    while(l.Pendientes()) {
      if constexpr(fast) {
        Fh2PrefijoIB(l);
        if(!l.Pendientes())break;
      }
      if (!Paquete(l,1)) break;
    }
    return l.pos;
  }
  void same(Context& b) {
    assert(static_cast<Stats&>(*this)==static_cast<Stats&>(b));
    assert(registros_==b.registros_);
    assert(constantes_sin_cambio_==b.constantes_sin_cambio_ && fetch_sin_cambio_==b.fetch_sin_cambio_ &&
           encuadre_sin_cambio_==b.encuadre_sin_cambio_);
    assert(palabras_sueltas_==b.palabras_sueltas_ && palabras_bloque_==b.palabras_bloque_ &&
           cuenta_registros_==b.cuenta_registros_ && cronometro_paquetes_==b.cronometro_paquetes_);
    assert(cuenta_opcode_==b.cuenta_opcode_);
    for(int i=0;i<128;++i)assert(opcodes_[i].load()==b.opcodes_[i].load());
    assert(paquetes_.load()==b.paquetes_.load() && escrituras_memoria_.load()==b.escrituras_memoria_.load());
    assert(!std::memcmp(&mem,&b.mem,sizeof(Memory)));
    assert(gamma==b.gamma && other==b.other && bin_mask_==b.bin_mask_);
    assert(mips_cambios_==b.mips_cambios_);
  }
};
using V=std::vector<uint32_t>;
using Stream=std::vector<V>;
void test() {
  Context a,b;
  std::mt19937 rng(7224);
  unsigned starts[]={0x1dc,0x1dd,0x578,0x57e,0x57f,0x857e,0x857f,0x1fff,0x2000,0x2080,0x20fe,
    0x210f,0x2204,0x2301,0x2302,0x2319,0x3fff,0x4000,0x43f1,0x4400,0x47ff,0x4800,0x48bf,0x4900,
    0x5000,0x5002,0x5003,0xffff,0x1922,0xa31};
  for(unsigned i=0;i<4200;i++) {
    const bool hold=i%25==0;
    a.mips_reflejo_.resize(hold);b.mips_reflejo_.resize(hold);
    a.trazando_=b.trazando_=i%31==0;
    a.bloques_verificados_=b.bloques_verificados_=i%37==0?199999:200000;
    a.registros_vectoriales_=b.registros_vectoriales_=i%37==0?0:1;
    a.registros_[0x1dc]=b.registros_[0x1dc]=(i%5)?0:rng();
    V d;
    const auto put=[&](uint32_t v){d.push_back(__builtin_bswap32(v));};
    for(unsigned j=0;j<333;j++) {
      const unsigned op=rng()%16;
      if (op<4){put(0x80000000u|(rng()&0x3fffffff));continue;}
      if (op<7) {put(0xc0006000u|((op&1)<<8)|(op==6));put(rng());continue;}
      if(op==7){put((rng()&0x3fffffff)|0x40000000);put(rng());put(rng());continue;}
      if(op==8){put(0);continue;}
      unsigned x=(op==9)?rng()%0x6000:starts[rng()%std::size(starts)];
      unsigned n=1+((op==10)?rng()%144:rng()%8);
      put(((n-1)<<16)|x);
      for(unsigned k=0;k<n;k++)put((i%3==0)?0:rng());
    }
    if(i%7==1)d.resize(rng()%d.size());
    auto* data=reinterpret_cast<uint8_t*>(d.data());
    assert(a.run<false>(data,d.size())==b.run<true>(data,d.size()));
    a.same(b);a.mips_cambios_.clear();b.mips_cambios_.clear();
  }
  const uint32_t pad=0x80u;
  Lector ring{reinterpret_cast<const uint8_t*>(&pad),7,0,1};
  b.Fh2PrefijoIB(ring);assert(!ring.pos);
  std::printf("linear IB differential: %llu packets, %llu CPU writes, all state and generation counters match\n",
   (unsigned long long)a.paquetes_.load(),(unsigned long long)a.escrituras_memoria_.load());
}
template<bool fast> double play(Context& c,const Stream& stream) {
  auto begin=Reloj::now();
  for(const auto& chunk:stream) {
    auto* ptr=reinterpret_cast<const uint8_t*>(chunk.data());
    assert(c.run<fast>(ptr,chunk.size())==chunk.size());
  }
  return double(NanosegundosDesde(begin))*1e-6;
}
int main(int argc,char** argv) {
  test();
  if(argc<=1)return 0;
  Context a,b;
  Stream stream;
  for(int i=1;i<argc;i++){
    std::ifstream f(argv[i],std::ios::binary);assert(f);
    uint32_t n;
    while(f.read((char*)&n,4)){
      assert(n && n<2000000);
      auto& v=stream.emplace_back(n);
      assert(f.read((char*)v.data(),n*4));
    }
  }
  play<false>(a,stream);play<true>(b,stream);a.same(b);
  auto packets=a.paquetes_.load();
  std::vector<double> t0,t1;
  for(int i=0;i<21;i++){
    if (i%2==0) t0.push_back(play<false>(a,stream));
    t1.push_back(play<true>(b,stream));
    if (i%2) t0.push_back(play<false>(a,stream));
    a.same(b);
  }
  std::sort(t0.begin(),t0.end());std::sort(t1.begin(),t1.end());
  std::printf("IB packet replay: %d frames, %zu spans, %llu packets, median old %.3f ms => new %.3f ms (%.1f%% lower). All counters and state match.\n",
        argc-1,stream.size(),(unsigned long long)packets,t0[10],t1[10],100*(1-t1[10]/t0[10]));
}
'''
with TemporaryDirectory() as tmp:
    test=Path(tmp)/'ib.cpp'
    test.write_text(cpp)
    exe=test.with_suffix('')
    args=['g++','-std=gnu++23','-O3','-I'+str(Path(__file__).parent)]
    if '--sanitize' in sys.argv:
        args+=['-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-fno-sanitize-recover=all']
        sys.argv.remove('--sanitize')
    subprocess.run(args+[str(test),'-o',str(exe)],check=True)
    subprocess.run([str(exe)]+sys.argv[1:],check=True)
