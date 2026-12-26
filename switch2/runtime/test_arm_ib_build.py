"""ARM64 replay fixture for validated command spans. The fast consumer must
touch the same bytes and produce the same counts for every span. Build with
the Ounce compiler. Use test_ib.py to compare with the full packet consumer."""
from pathlib import Path
import sys,subprocess
from test_pm4 import cpp as regs
t=Path(__file__).with_name("test_ib.py").read_text()
d={}
exec(t[:t.index("cpp+=method('void EscribirRegistro(")],d)
cpp=d["cpp"]
cpp=cpp.replace('#include <fstream>', '').replace('std::vector<unsigned> copia_verificacion_,mips_reflejo_;','struct Empty { bool empty() const {return true;} } mips_reflejo_;')
cpp=cpp[:cpp.index('struct Memory {')]+cpp[cpp.index('constexpr uint64_t kCronometroPaquetesCada'):]
cpp=cpp[:cpp.index('  Memory mem;')]+cpp[cpp.index('  void SumarSoloAnillo('):cpp.index('  // The prefix')]
cpp+=r'''
  void init() {
    registros_vectoriales_=registros_en_bloque_=1;
    bloques_verificados_=kBloquesAVerificar=200000;
  }
'''
names=[]
for i,path in enumerate(sys.argv[2:]):
    name='consume'+str(i)
    names.append(name)
    cpp+=Path(path).read_text().replace('Fh2PrefijoIB(',name+'(')+'\n'
cpp+='};\nstatic_assert(sizeof(Context)<0x20000);\n'
for idx,name in enumerate(names):
    cpp+=r'''
extern "C" uint32_t replayID(Context* ctx,const uint8_t* raw,uint32_t length){
  ctx->init();
  uint32_t pos=0;
  while(length-pos>=4) {
    uint32_t count;
    std::memcpy(&count,raw+pos,4);
    pos+=4;
    if(count>(length-pos)/4)return 0;
    Lector r{raw+pos,0u,0u,count};
    ctx->cronometro_paquetes_=0;
    while(r.Pendientes()) {
      const auto old=r.pos;
      ctx->consumeID(r);
      if (old==r.pos){
        if((ctx->cronometro_paquetes_&1023)==1023){++ctx->cronometro_paquetes_; continue;}
        // Spans can also contain special register ranges. Include the
        // fallback boundary in the state fingerprint. test_ib.py replays
        // those packets through the complete handler on the native host.
        const auto h=r.Mirar();
        ctx->other=ctx->other*131u+pos+r.pos*4+h;
        const unsigned skip=h==0 || h>>30==2?1 : h>>30==1?3 : 2+((h>>16)&0x3fff);
        if(skip>r.Pendientes())return pos+r.pos*4;
        r.Avanzar(skip);
        ctx->cronometro_paquetes_+=(h!=0);
      }
    }
    if(r.Pendientes())return 0;
    pos+=4u*count;
  }
  return pos;
}
'''.replace('ID',str(idx))
dest=Path(sys.argv[1])
dest.mkdir(exist_ok=True,parents=True)
p=dest/'commands.cpp'
p.write_text(cpp)
exe=p.with_suffix('.elf')
subprocess.run(['aarch64-none-elf-g++','-std=gnu++23','-mcpu=cortex-a78c+crypto',
                '-fno-exceptions','-fno-strict-aliasing','-fwrapv','-nostdlib',
                '-O3','-Wl,-Ttext,0x100000,-e,replay0','-I'+str(Path(__file__).parent),str(p),'-o',str(exe)],check=True)
subprocess.run(['aarch64-none-elf-objcopy','-O','binary',str(exe),str(p.with_suffix('.bin'))],check=True)
with p.with_suffix('.sym').open('w') as f:subprocess.run(['aarch64-none-elf-nm','-S',str(exe)],stdout=f,check=True)
print('Compiled',len(names),'ARM command paths')
