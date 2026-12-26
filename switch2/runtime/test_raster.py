"""Check the optimized CPU extent decoder and tiny render target ordering loop."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
shader=Path('sdk/src/graphics/pipeline/shader/interpreter.cpp').read_text()
target=Path('sdk/src/graphics/pipeline/render_target/cache.cpp').read_text()
setup=shader[shader.index('    uint32_t packed_components ='):shader.index('      case xenos::VertexFormat::k_16_16_16_16_FLOAT:')]
unpack=shader[shader.index('    packed_components &= used_result_components;'):shader.index('\n  }\n\n  int32_t exp_adjust = instr.exp_adjust();',shader.index('    packed_components &= used_result_components;'))]
order=target[target.index('  std::pair<uint32_t, uint32_t> edram_bases_sorted['):target.index('  // "As if it was 64bpp"')]
program=r"""
#include <algorithm>
#include <cstdint>
#include <random>
#include <cassert>
#include <cstdio>
#include <utility>
#include <bit>
#include <cmath>
namespace xenos {
enum class VertexFormat {k_8_8_8_8,k_2_10_10_10,k_10_11_11,k_11_11_10,k_16_16,k_16_16_16_16};
enum class SignedRepeatingFractionMode {kNoZero,kZeroClampMinusOne};
constexpr uint32_t kMaxColorRenderTargets=4;
}
namespace rex {
bool bit_scan_forward(uint32_t mask,uint32_t* i){
  if (!mask) return false;
  *i=std::countr_zero(mask);
  return true;
}
}
struct Fetch {
  int format;bool sign,norm,mode;
  auto data_format() {return xenos::VertexFormat(format);}
  bool is_signed(){return sign;}
  bool is_normalized(){return norm;}
  auto signed_rf_mode(){return xenos::SignedRepeatingFractionMode(mode);}
};
void decode(Fetch instr,uint32_t* data,float* result,uint32_t used_result_components) {
""" + setup + '\n    }\n' + unpack + r"""
}
bool sorted(uint32_t* edram_bases,uint32_t depth_and_color_rts_used_bits){
  uint32_t rts_remaining=0,rt_index=0;
""" + order + r"""
  std::pair<uint32_t,uint32_t> ref[5]{};
  uint32_t n=0;
  for(uint32_t i=0;i<5;++i)if ((depth_and_color_rts_used_bits>>i)&1u)ref[n++]={edram_bases[i],i};
  std::sort(ref,ref+n);
  return n==edram_bases_sorted_count && std::equal(ref,ref+n,edram_bases_sorted);
}
int main(){
  std::mt19937 rng(0xf021);
  int widths[][4]={{8,8,8,8},{10,10,10,2},{11,11,10,0},{10,11,11,0},{16,16,0,0},{16,16,16,16}};
  unsigned runs=0;
  for(unsigned j=0;j<512;++j){
    uint32_t raw[2]{uint32_t(rng()),uint32_t(rng())};
    if (j<2) raw[0]=raw[1]=j ? ~0u : 0u;
    for(int f=0;f<6;++f)for(unsigned bits=0;bits<8;++bits)for(unsigned mask=0;mask<16;++mask){
      Fetch fetch{f,bool(bits&1),bool(bits&2),bool(bits&4)};
      float out[4]{};
      decode(fetch,raw,out,mask);
      uint64_t src=uint64_t(raw[0])|(uint64_t(raw[1])<<32);
      for(unsigned i=0;i<4;++i) {
        unsigned width=widths[f][i];
        if (!width || !(mask&(1<<i))) {assert(!out[i]);src>>=width;continue;}
        int limit=1<<width;
        int v=src&(limit-1);
        src>>=width;
        if (fetch.sign && v>=limit/2) v-=limit;
        float expected=float(v);
        if (fetch.norm) {
          if (!fetch.sign)expected/=limit-1;
          else if (fetch.mode)expected=std::max(-1.f,expected/(limit/2-1));
          else expected=(expected+.5f)*2.f/(limit-1);
        }
        assert(std::abs(expected-out[i])<1e-6f);
      }
      ++runs;
    }
  }
  for(uint32_t t=0;t<4096;t++) {
    uint32_t bases[5]{};
    for (auto& b:bases)b=rng()%(t%2 ? 3 : 2048);
    for(uint32_t mask=0;mask<32;++mask)assert(sorted(bases,mask));
  }
  std::printf("PASS: %u signed/unsigned packed cases and 131072 attachment sets with ties\n",runs);
}
"""
with TemporaryDirectory() as td:
    exe=Path(td)/'raster'
    subprocess.run(['g++','-std=gnu++23','-O3','-fsanitize=undefined','-fno-sanitize-recover=undefined',
                    '-x','c++','-','-o',str(exe)],input=program,text=True,check=True)
    subprocess.run([str(exe)],check=True)
