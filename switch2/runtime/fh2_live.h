#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <vector>
#if defined(__aarch64__)
#include <arm_neon.h>
#endif

namespace fh2live {
// A row is the exact 16-byte FP register, never converted through a host
// float. Like FH1's read masks, this comes from the shader, not a profile.
// Vulkan draws retain immutable UBO offsets, so collect rows into one dense
// prefix rather than overwriting a UBO that earlier queued draws still use.
struct Span { uint16_t first{}, rows{}; };
struct Layout {
  uint16_t count{}, bytes{};
  Span ranges[32]{};
  uint32_t size(uint32_t fallback) const {return count?bytes:fallback;}
  const uint32_t* pack(const uint32_t* src,uint32_t* __restrict out) const {
    if(!count) return src;
    if(count==1) return src+4*ranges[0].first;
    auto* dst=out;
    for(unsigned j=0;j<count;++j) {
      const auto [start,n]=ranges[j];
      const auto* input=src+4*start;
#if defined(__aarch64__)
      for(unsigned i=0;i<n;++i) vst1q_u32(dst+i*4,vld1q_u32(input+i*4));
#else
      std::memcpy(dst,input,16u*n);
#endif
      dst+=4*n;
    }
    return out;
  }
};
struct Bank {
  alignas(64) uint32_t tmp[1024];
  const Layout* prior{};
  bool different(const Layout& l) const { return prior!=(l.count?&l:nullptr); }
  const uint32_t* read(const Layout& l,const uint32_t* src) {
    prior=l.count?&l:nullptr;
    return l.pack(src,tmp);
  }
  // PS p_003929 reads c125.w as the strength of the velocity field.
  // Override only that component in our upload, never the game register bank.
  const uint32_t* noMotion(const Layout& l,const uint32_t* src,uint32_t bytes) {
    auto* data=read(l,src);
    if(bytes>sizeof(tmp)||(bytes&15))return data;
    uint32_t row=125;
    if(l.count) {
      row=0;
      unsigned j=0;
      for(;j<l.count;++j){
        const auto [first,count]=l.ranges[j];
        if(first<=125 && 125<first+count){row+=125-first;break;}
        row+=count;
      }
      if(j==l.count)return data;
    }
    if(row>=bytes/16)return data;
    if(data!=tmp)std::memcpy(tmp,data,bytes);
    tmp[4*row+3]=0;
    return tmp;
  }
};
// Restrict relocation to our translator's set 4, binding 0 or 1:
//   Block { float4[256] } with offset 0, stride 16, indexed directly by
//   32-bit OpConstants. Reject dynamic access, pointer arithmetic, aliases,
//   decorated variants, nonstandard layouts and unknown users. Only change
//   the array-index operand, never a shared constant definition. The shader
//   library, PPC registers, draw ordering and descriptor ranges stay intact.
inline Layout compact(std::vector<uint32_t>& w,bool vertex,uint32_t supplied) {
  if (w.size()<6 || w[0]!=0x07230203 || !w[3] || w[3]>131072 ||
      w.size()>0x100000 || supplied<64 || supplied>4096 || (supplied&15)) return {};
  const uint32_t bound=w[3];
  struct Decl {uint32_t at{};uint16_t binding=0xffff, set=0xffff;};
  std::vector<Decl> ids(bound);
  uint32_t functions=0;
  for (uint32_t p=5;p<w.size();) {
    const uint32_t n=w[p]>>16,op=w[p]&65535;
    if (!n||n>w.size()-p) return {};
    if (op==54) {functions=p;break;}  // OpFunction
    if (op==71 && n==4) {
      if(w[p+1]>=bound)return {};
      if(w[p+2]==33 && w[p+3]<65535) ids[w[p+1]].binding=uint16_t(w[p+3]);
      if(w[p+2]==34 && w[p+3]<65535) ids[w[p+1]].set=uint16_t(w[p+3]);
    }
    if (op==73 || op==74 || op==75 || op==332) return {};
    if (op==21 || op==22 || op==23 || op==28 || op==30 || op==32) {
      if (n<2 || w[p+1]>=bound) return {};
      ids[w[p+1]].at=p;
    }
    if (op==43 || op==59) {
      if (n<4 || w[p+2]>=bound) return {};
      if (op==59 && w[p+3]==9) return {}; // a push-constant alternative
      ids[w[p+2]].at=p;
    }
    p+=n;
  }
  if (!functions) return {};
  const auto decl=[&](uint32_t id,uint32_t op,uint32_t n)->uint32_t {
    const auto p=id<bound?ids[id].at:0;
    return p && w[p]==((n<<16)|op)?p:0;
  };
  uint32_t var=0;
  for(uint32_t i=1;i<bound;++i)
    if (ids[i].set==4 && ids[i].binding==(vertex?0:1)) {
      if(var) return {};
      var=i;
    }
  const uint32_t data=decl(var,59,4);
  if(!var || !data || w[data+3]!=2)return {};
  const uint32_t ptr=decl(w[data+1],32,4);
  if(!ptr || w[ptr+2]!=2)return {};
  const uint32_t block=decl(w[ptr+3],30,3);
  if(!block)return {};
  const uint32_t arr=decl(w[block+2],28,4);
  if(!arr)return {};
  const uint32_t vec=decl(w[arr+2],23,4),size=decl(w[arr+3],43,4);
  if(!vec || w[vec+3]!=4 || !size || w[size+3]!=256)return {};
  const uint32_t scalar=decl(w[vec+2],22,3);
  if(!scalar || w[scalar+2]!=32)return {};
  bool isBlock=false,stride=false,offset=false;
  for (uint32_t p=5;p<functions;p+=w[p]>>16) {
    if (w[p]==(3u<<16|71) && w[p+1]==w[block+1] && w[p+2]==2) isBlock=true;
    if (w[p]==(4u<<16|71) && w[p+1]==w[arr+1] && w[p+2]==6) stride=w[p+3]==16;
    if (w[p]==(5u<<16|72) && w[p+1]==w[block+1] && !w[p+2] && w[p+3]==35)
      offset=w[p+4]==0;
  }
  if(!isBlock || !stride || !offset)return {};
  uint32_t type=0;
  std::array<uint16_t,256> map{};
  std::vector<uint32_t> operands;
  for (uint32_t p=functions;p<w.size();) {
    const uint32_t n=w[p]>>16,op=w[p]&65535;
    if (!n || n>w.size()-p || op==67 || op==70) return {};
    if ((op==65||op==66) && (n==6||n==7) && w[p+3]==var) {
      const uint32_t zero=decl(w[p+4],43,4),lit=decl(w[p+5],43,4);
      if (!zero||w[zero+3]||!lit||w[lit+3]>=supplied/16) return {};
      if(type && w[lit+1]!=type)return {};
      type=w[lit+1];
      map[w[lit+3]]=1;
      operands.push_back(p+5);
    } else {
      // An OpExtInst instruction number (often 30..32), a storage
      // class, vector shuffle lanes, and switch case literals/labels
      // are not input operands. Keep all actual ID operands guarded.
      for (uint32_t j=1;j<n;++j) if(w[p+j]==var) {
        if ((op==12 && j==4) || (op==59 && j==3) || (op==79 && j>=5) ||
            (op==251 && j>1)) continue;
        return {};
      }
    }
    p+=n;
  }
  const uint32_t intType=decl(type,21,4);
  if(!intType || w[intType+2]!=32 || operands.empty())return {};
  Layout l{};
  unsigned rows=0;
  for(unsigned i=0;i<256;) {
    if(!map[i]){++i;continue;}
    if(l.count==std::size(l.ranges))return {};
    uint32_t start=i;
    do {map[i++]=uint16_t(rows++);} while(i<256 && map[i]);
    l.ranges[l.count++]={uint16_t(start),uint16_t(i-start)};
  }
  if(rows*16+32>supplied || rows>192) return {};
  l.bytes=uint16_t(rows*16);
  // New scalar constants go before the first function. Reuse existing
  // constants of exactly the same integer type whenever possible.
  uint32_t index[256]{};
  for (uint32_t p=5;p<functions;p+=w[p]>>16)
    if(w[p]==(4u<<16|43) && w[p+1]==type && w[p+3]<rows)
      index[w[p+3]]=w[p+2];
  uint32_t next=bound;
  std::vector<uint32_t> declarations;
  for(unsigned i=0;i<rows;++i) if(!index[i]) {
    index[i]=next++;
    declarations.insert(declarations.end(),{4u<<16|43,type,index[i],i});
  }
  w.reserve(w.size()+declarations.size());
  for (const uint32_t at:operands) {
    const uint32_t src=w[ids[w[at]].at+3];
    w[at]=index[map[src]];
  }
  if(!declarations.empty()) {
    w.insert(w.begin()+functions,declarations.begin(),declarations.end());
    w[3]=next;
  }
  return l;
}
} // namespace fh2live
