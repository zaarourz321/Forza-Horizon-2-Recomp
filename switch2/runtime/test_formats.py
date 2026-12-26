"""Validate both decisions for every specialized program in the user's shader pack."""
from pathlib import Path
import sys
import subprocess
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from collections import Counter

renderer = Path("app/src/nativo")
source = (renderer/"nfsmw_nativo_shaders.cpp").read_text()
start = source.index("constexpr uint32_t kFetchConserva")
end = source.index("\n}", source.index("const char* Leer("))+2
a = source.index("    const auto key=e.shader->huella;")
b = source.index("    if(fold || compact) {", a)
code = r'''
#include "nfsmw_nativo_shaders.h"
#include "nfsmw_shader_library.cpp"
#include <cassert>
#include <cstdio>
#include <chrono>
#include <fstream>
#include <random>
#include <array>
namespace nfsmw::nativo {
''' + source[start:end] + r'''
}
using namespace nfsmw::nativo;
using namespace fh2formats;
int main(int argc,char**argv){
  assert(argc==3);
  using Clock=std::chrono::steady_clock;
  auto out=std::filesystem::path(argv[2]);
  nfsmw::native::BibliotecaShaders lib;
  lib.Cargar(std::filesystem::path(argv[1]));
  auto& units=lib.shaders_editables();
  bool compact=true;
  uint32_t packedCount=0,n=0,branches=0,sparse=0;
  std::mt19937 rng(777);
  std::ofstream masks(out/"masks.txt");
  double ms=0;
  for(unsigned value=0;value<4096;++value) {
    auto mapped=[](unsigned v,unsigned k){
      auto src=(v>>(3*k))&7;
      return src>=6?k:src;
    };
    for(unsigned k=0;k<4;++k) assert(mapped(value,k)==mapped(canonical(value),k));
  }
  for(size_t i=0;i<units.size();++i) {
    auto& s=units[i];
    EntradaShader e{};e.shader=&s;
    assert(!Leer(s,e));
    struct Item { nfsmw::native::BibliotecaShaders& biblioteca; };
    Item d{lib};
''' + source[a:b] + r'''
    auto original=s.spirv;
    assert(!lookup(i,key^1u));
    auto start=Clock::now();
    uint32_t lines=0;
    const auto guard=prepare(s.spirv,e.vertices,i,key,&lines);
    ms+=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    assert(lines && !(lines&~allLines));
    masks<<i<<" "<<lines<<"\n";
    sparse+=lines!=allLines;
    std::array<uint32_t,352> src,dst{};
    for(auto& x:src) x=rng();
    writeLines(dst.data(),src.data(),lines);
    for(unsigned j=0;j<352;++j)assert(dst[j]==((lines&(1u<<(j/16)))?src[j]:0u));
    if(!guard.count) {assert(original==s.spirv);continue;}
    const auto flag=e.vertices?vertexFlag:pixelFlag;
    assert(predict(e.vertices?i+1:0,key,e.vertices?0:i+1,key)==flag);
    std::array<uint32_t,352> test{};
    for(uint32_t k=0;k<guard.count;++k) test.at(guard.words[k].slot)=guard.words[k].bits;
    assert(guard.select(test.data(),flag)==flag);
    for(uint32_t k=0;k<guard.count;++k) {
      for(uint32_t b=0;b<32;++b) {
        test.at(guard.words[k].slot)^=1u<<b;
        assert(!guard.select(test.data(),flag));++branches;
        test.at(guard.words[k].slot)^=1u<<b;
      }
    }
    assert(guard.select(test.data(),flag)==flag);
    auto save=[&](const char* ext,const auto& words) {
      auto filename=std::to_string(i)+(e.vertices?".v":".p")+ext;
      std::ofstream f(out/filename,std::ios::binary);
      f.write(reinterpret_cast<const char*>(words.data()),words.size()*4);
      assert(f.good());
    };
    save(".base",original);save(".spv",s.spirv);
    assert(!prepare(s.spirv,e.vertices,i,key).count);
    ++n;
  }
  assert(n>100 && sparse>2500);
  std::printf("Sparse shared UBOs: %u/%zu modules\n",sparse,units.size());
  std::printf("Format guards: %u/%zu candidates, %u one-bit changes rejected, %.2f ms load pass\n",
              n,std::size(profiles),branches,ms);
}
'''


def call(cmd):
    subprocess.run(cmd,check=True)


def validate(f):
    def check(path):
        call(["spirv-val", "--scalar-block-layout", "--target-env", "vulkan1.2", str(path)])
    def opt(path, ext, spec=None):
        new = path.with_suffix(ext)
        args = ["spirv-opt", "--skip-validation"]
        if spec is not None:
            args.extend(["--set-spec-const-default-value", ("2:" if ".v." in f.name else "3:")+spec])
        call(args+["--freeze-spec-const", "--fold-spec-const-op-composite", "-O", "--strip-debug",
                   "--compact-ids", str(path), "-o", str(new)])
        check(new)
        return new.read_bytes()
    check(f)
    generic = opt(f.with_suffix(".base"), ".orig")
    fallback = opt(f, ".off", "false")
    fast = opt(f, ".on", "true")
    return int(f.name.split(".")[0]),len(generic)//4,len(fast)//4,generic==fallback


def verify_masks(pack,mask_file):
    import struct
    # Independent parser over the original pack. Dynamic row selection must
    # keep all 1,408 bytes, even if static accesses to that block also exist.
    masks=dict(tuple(map(int,row.split())) for row in mask_file.read_text().splitlines())
    data=memoryview(Path(pack).read_bytes())
    amount=struct.unpack_from('<I',data,12)[0]
    assert len(masks)==amount
    off=24
    required=0
    for index in range(amount):
        size,length=struct.unpack_from('<II',data,off)
        off+=16+size
        s=data[off:off+length*4].cast("I")
        off+=length*4
        k=5; sets={}; binding={}; literal={}
        while k<len(s):
            n,op=divmod(s[k],65536)
            assert n and k+n<=len(s)
            if op==71 and n==4 and s[k+2] in (33,34):
                (sets if s[k+2]==34 else binding)[s[k+1]]=s[k+3]
            if op==43 and n==4:literal[s[k+2]]=s[k+3]
            if op in (65,66,67,70) and binding.get(s[k+3])==2 and sets.get(s[k+3])==4:
                row=literal.get(s[k+5]) if n>=6 else None
                if op in (67,70) or row is None:
                    assert masks[index]==(1<<22)-1
                else:
                    assert row<88 and masks[index]&(1<<(row//4)),(index,row,masks[index])
                required+=1
            k+=n
    assert off==len(data) and required>10000
    print("Verified",required,"shared accesses including dynamic address fallback")


def main():
    with TemporaryDirectory() as td:
        tmp = Path(td)
        if "--keep" in sys.argv:
            tmp = Path(sys.argv[sys.argv.index("--keep")+1])
            tmp.mkdir(parents=True,exist_ok=True)
        src,exe = tmp/"formats.cpp",tmp/"formats"
        src.write_text(code)
        args = ["g++","-std=gnu++23","-O2","-DFH2_RECOMP=1","-Isdk/thirdparty/xxHash",
                "-I"+str(renderer),str(src),"-o",str(exe)]
        if "--sanitize" in sys.argv:
            args += ["-g","-fsanitize=address,undefined","-fno-omit-frame-pointer",
                     "-fno-sanitize-recover=all"]
        call(args)
        call([str(exe),sys.argv[1],str(tmp)])
        verify_masks(sys.argv[1],tmp/"masks.txt")
        with ThreadPoolExecutor(4) as workers:
            stats=list(workers.map(validate, tmp.glob("*.spv")))
        diffs=[s for s in stats if not s[-1]]
        print("Validated variants",len(stats),"disabled path byte-identical",len(stats)-len(diffs),
              "different",diffs[:5])
        print("SPIR-V optimized words before/after",sum(s[1] for s in stats),sum(s[2] for s in stats))
        print("Largest differences",sorted(stats,key=lambda x:x[2]-x[1])[:5])
        print("Key inputs",[s for s in stats if s[0] in [7,1117,1962,3624,3239,578]])
        assert stats and not diffs


if __name__ == '__main__':
    main()
