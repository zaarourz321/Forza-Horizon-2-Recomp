"""Check the staged recheck policy on the 64 KiB base and mip regression."""
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

src = Path('app/src/nativo/nfsmw_nativo_dibujos.cpp').read_text()
def take(start, stop):
    i = src.index(start)
    return src[i:src.index(stop, i)]

cpp = r'''
#define XXH_INLINE_ALL
#include "xxhash.h"
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>
'''
cpp += take('constexpr uint64_t kBloqueMuestra', '// First level of the packed tail')
cpp += r'''
namespace nfsmw::esperas { inline bool g_caches_antiguas=false; }
bool samples(uint64_t extension, uint64_t extension_mips, int n, bool valid=true, int every=8, bool movingPlane=false, bool missed=false) {
    int muestreo_huellas_=every;
    struct { struct {bool preparada;} imagen; int intervalo; bool sin_muestreo; } textura{{valid}, n, missed};
'''
cpp += take('const uint64_t bytes_completa = extension + extension_mips;', 'const bool muestra_util')
cpp += r'''
    return con_muestra;
}
int main() {
    constexpr size_t bytes=65536;
    std::vector<uint8_t> base(bytes,0),mip(bytes,0);
    auto hash = [&](bool partial) {
        if(partial) return HuellaMuestra(mip.data(),bytes,HuellaMuestra(base.data(),bytes,0));
        return XXH3_64bits_withSeed(mip.data(),bytes,XXH3_64bits(base.data(),bytes));
    };
    const auto full=hash(false),partial=hash(true);
    unsigned changed=0,missed=0;
    for(auto* buf:{&base,&mip}) for(size_t offset=0;offset<bytes;offset+=4096) {
        for(size_t edge:{size_t(0),size_t(4095)}) {
            auto& b=(*buf)[offset+edge];
            b=0x61;
            assert(full!=hash(false));
            missed+=partial==hash(true);
            ++changed;
            for (int interval:{1,2,4,8,16,32,39})
                assert(!samples(bytes,bytes,interval));
            b=0;
        }
    }
    assert(missed>0 && full==hash(false));
    for(uint64_t n:{0u,1u,4096u,32768u,65535u,65536u}){
        for(uint64_t m:{0u,1u,4096u,32768u,65536u,262144u}) assert(!samples(n,m,32));
    }
    for(uint64_t n:{262144u,1048576u,4194304u}){
        assert(samples(n,n/2,32));
        assert(!samples(n,n/2,32,true,8,true));
        assert(!samples(n,n/2,32,true,8,false,true));
        nfsmw::esperas::g_caches_antiguas=true;
        assert(!samples(n,n/2,32));
        nfsmw::esperas::g_caches_antiguas=false;
        assert(!samples(n,n/2,2));
        assert(!samples(n,n/2,32,false));
        assert(!samples(n,n/2,32,true,0));
    }
    printf("textures: full recheck caught %u/%u changes (%u missed by sparse check). Large texture guard intact.\n",changed,changed,missed);
}
'''
with TemporaryDirectory() as tmp:
    path = Path(tmp) / 'textures'
    subprocess.run(['g++', '-O2', '-std=c++20', '-Isdk/thirdparty/xxHash', '-Wall', '-Wextra',
                    '-Werror', '-x', 'c++', '-', '-o', path], input=cpp, text=True, check=True)
    subprocess.run([path], check=True)
