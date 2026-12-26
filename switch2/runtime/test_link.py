"""Check the actual post-compaction programs and the trimmed raster interfaces."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import collections
import struct
import subprocess
import tempfile

CPP = r'''
#include "fh2_link.h"
#include <filesystem>
#include <cassert>
#include <cstdio>
#include <fstream>
#include <random>
#include "nfsmw_nativo_shaders.h"
#include "nfsmw_shader_library.cpp"
namespace nfsmw::nativo {
@DEFINITIONS@
}
using namespace nfsmw::nativo;
int main(int argc,char** argv) {
  assert(argc==4);
  auto out=std::filesystem::path(argv[2]);
  nfsmw::native::BibliotecaShaders lib;
  lib.Cargar(std::filesystem::path(argv[1]));
  auto& units=lib.shaders_editables();
  const bool compact=true;
  std::vector<unsigned> v,p;
  std::ofstream mask(out/"masks");
  for(uint32_t i=0;i<units.size();++i){
    auto& s=units[i];
    EntradaShader e{};
    e.numero=i;
    e.shader=&s;
    assert(!Leer(s,e));
    struct Item {nfsmw::native::BibliotecaShaders& biblioteca;};
    Item d{lib};
    uint32_t packedCount=0,formatPrograms=0;
    const bool fold=true;
    @BODY@
    if(!e.vertices) {
      auto inputs=fh2link::inputs(s.spirv);
      assert(inputs!=fh2link::all);
      p.push_back(inputs);
      mask<<i<<" "<<inputs<<"\n";
    } else v.push_back(i);
  }
  assert(v.size()==1805 && p.size()==1925);
  auto save=[&](const std::string& name,const auto& code) {
    std::ofstream f(out/name,std::ios::binary);
    f.write(reinterpret_cast<const char*>(code.data()),code.size()*4);
    assert(f.good());
  };
  unsigned total=0,before=0,after=0,draws=0;
  auto trial=[&](unsigned id,unsigned mask,unsigned n){
    const auto& words=units.at(id).spirv;
    auto op=fh2link::link(words,mask);
    assert(!op.empty() && op.size()<words.size());
    assert(fh2link::link(op,mask).empty());
    if(n) {before+=22*n;after+=__builtin_popcount(mask)*n;draws+=n;}
    save(std::to_string(id)+"."+std::to_string(mask)+".spv",op);
    ++total;
  };
  unsigned j=0;
  for(unsigned id:v){
    auto& words=units.at(id).spirv;
    save(std::to_string(id)+".base",words);
    assert(fh2link::link(words,fh2link::all).empty());
    assert(fh2link::inputs(words)==fh2link::all);
    trial(id,0,0);
    trial(id,p[(j++*911)%p.size()],0);
    auto bad=words;bad.pop_back();bad[5]=0;
    assert(fh2link::link(bad,0).empty());
    bad=words;
    for(unsigned k=5;k<bad.size();k+=bad[k]>>16) {
      if((bad[k]&65535)==71 && bad[k+2]==30){
        bad[k+3]=33;
        assert(fh2link::link(bad,0).empty());
        break;
      }
    }
  }
  std::ifstream in(argv[3]); unsigned a,b,c;
  while(in>>a>>b>>c){
    auto used=b==65535?0:fh2link::inputs(units.at(b).spirv);
    trial(a,used,c);
  }
  printf("interfaces %zu VS %zu PS, %u cases. Recorded %u draws, varyings %u to %u\n",v.size(),p.size(),total,draws,before,after);
}
'''

def ops(path):
    b=path.read_bytes()
    w=struct.unpack('<%dI'%(len(b)//4),b)
    i=5
    while i<len(w):
        n=w[i]>>16
        assert 0<n<=len(w)-i
        yield w[i:i+n]
        i+=n

def locations(path,storage):
    data=list(ops(path))
    ids={w[2] for w in data if w[0]&65535==59 and w[3]==storage}
    return {w[1]:w[3] for w in data if w[0]&65535==71 and w[2]==30 and w[1] in ids}

def compare(f,score):
    parent=f.parent
    i,mask=map(int,f.stem.split('.'))
    base=parent/(str(i)+'.base')
    slots=locations(base,3)
    assert set(slots.values())==set(range(22))
    drop={idx for idx,k in slots.items() if not (mask>>k)&1}
    ref=[]
    for w in ops(base):
        op=w[0]&65535
        if op==15:
            q=tuple(x for x in w[5:] if x not in drop)
            w=((5+len(q))<<16|15,)+w[1:5]+q
        elif (op in (5,62,71) and w[1] in drop) or (op==59 and w[2] in drop):
            continue
        ref.append(w)
    assert list(ops(f))==ref
    subprocess.run(['spirv-val','--scalar-block-layout','--target-env','vulkan1.2',str(f)],check=True)
    if (i,mask) in score:
        def optimized(path):
            b=subprocess.check_output(['spirv-opt','--skip-validation','--set-spec-const-default-value','2:true',
                '--freeze-spec-const','--fold-spec-const-op-composite','-O','--strip-debug','--compact-ids',str(path),'-o','-'])
            return len(b)//4
        return optimized(base),optimized(f)

def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument("library")
    arg.add_argument("--pairs")
    arg.add_argument("--sanitize",action="store_true")
    args=arg.parse_args()
    renderer=Path("app/src/nativo")
    s=(renderer/"nfsmw_nativo_shaders.cpp").read_text()
    defs=s[s.index("constexpr uint32_t kFetchConserva"):s.index("\n}",s.index("const char* Leer("))+2]
    b=s.index("    const auto key=e.shader->huella;")
    e=s.index("    (e.vertices ? vertex : pixel)",b)
    cpp=CPP.replace('@DEFINITIONS@',defs).replace('@BODY@',s[b:e])
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        (root/'test.cpp').write_text(cpp)
        extra=['-fsanitize=address,undefined','-no-pie','-fno-omit-frame-pointer'] if args.sanitize else []
        subprocess.run(['g++','-std=gnu++23','-O2','-DFH2_RECOMP=1','-Isdk/thirdparty/xxHash','-I'+str(renderer),'-Iapp/src','-I'+str(Path(__file__).parent),
                        *extra,str(root/'test.cpp'),'-o',str(root/'program')],check=True)
        subprocess.run([str(root/'program'),args.library,d,args.pairs or '/dev/null'],check=True)
        masks={int(i):int(m) for i,m in (l.split() for l in (root/'masks').read_text().splitlines())}
        scores=collections.Counter()
        if args.pairs:
            for line in Path(args.pairs).read_text().splitlines():
                i,j,n=map(int,line.split())
                scores[i,0 if j==65535 else masks[j]]+=n
        files=sorted(root.glob('*.spv'))
        with ThreadPoolExecutor(4) as pool:
            rows=list(pool.map(lambda f:compare(f,scores),files))
        print(f"{len(rows)} unique valid vertex modules with exact retained instructions")
        if scores:
            orig=opt=0
            for f,row in zip(files,rows):
                if not row:continue
                count=scores[tuple(map(int,f.stem.split('.')))]
                orig+=count*row[0]
                opt+=count*row[1]
            print("Optimized SPIR-V words weighted by recorded draws",orig,opt)
if __name__=='__main__':
    main()