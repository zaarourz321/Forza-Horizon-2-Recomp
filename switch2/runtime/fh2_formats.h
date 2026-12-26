#pragma once
#include <algorithm>
#include <bit>
#include <cstdint>
#include <cstring>
#include <iterator>
#include <vector>

namespace fh2formats {
// The shared block has 88 float4 rows. Copy only lines referenced by
// either shader. Keep the original allocation, alignment and ABI. Adjacent
// ranges are still independently readable by the queued draw recorder.
constexpr uint32_t allLines=(1u<<22)-1;
inline void writeLines(void* output,const uint32_t* input,uint32_t lines) {
  if(lines==allLines) {
    std::memcpy(output,input,1408);
    return;
  }
  auto* dst=static_cast<unsigned char*>(output);
  for(;lines;lines&=lines-1) {
    unsigned i=std::countr_zero(lines);
    std::memcpy(dst+64*i,input+16*i,64);
  }
}
// Bit zero remains alphaToCoverageEnable. Both flags take part in the full
// pipeline key including the warm table, fast path, hash and equality tests.
constexpr uint32_t vertexFlag = 0x10000, pixelFlag = 0x20000;
constexpr uint32_t flags = vertexFlag | pixelFlag;
struct Word { uint32_t slot, bits; };
struct Profile { uint64_t shader; uint16_t index, first, count; };
#include "fh2_formats.inc"

inline uint32_t canonical(uint32_t code) {
  // remapInput leaves selectors 6 and 7 unchanged. Collapse only a whole
  // identity. Do this after applying all writes, including repeated lanes.
  for (unsigned i=0; i<4; ++i) {
    unsigned s=(code>>(3*i))&7;
    if (s<6 && s!=i) return code;
  }
  return 4095;
}
inline const Profile* lookup(uint32_t i, uint64_t shader) {
  const auto* p=std::lower_bound(std::begin(profiles),std::end(profiles),i,
    [](const Profile& a,uint32_t b){return a.index<b;});
  if(p==std::end(profiles) || p->index!=i || p->shader!=shader || !p->count ||
     p->first+p->count>std::size(predictions)) return nullptr;
  return p;
}
// Untagged pipeline lists from older builds can prewarm the common variant.
// A prediction never authorizes a draw. The actual shared register values
// are verified below, even on a previously warmed pipeline.
inline uint32_t predict(uint32_t v,uint64_t vkey,uint32_t p,uint64_t pkey) {
  return (v && lookup(v-1,vkey)?vertexFlag:0u) |
         (p && lookup(p-1,pkey)?pixelFlag:0u);
}
struct Guard {
  const Word* words{};
  uint32_t count{};
  uint32_t select(const uint32_t* data,uint32_t flag) const {
    if (!count) return 0;
    uint32_t diff=0;
    for(unsigned i=0;i<count;++i) diff|=data[words[i].slot]^words[i].bits;
    return diff?0u:flag;
  }
};

// Model the translation in the existing NFSP pack, without editing files.
// For a scalar OpBitcast fed by a constant-indexed load from the shared
// uniform block, keep the original value as the false arm. A specialization
// constant permits the driver to fold only *verified* input declarations.
// All frame-specific pointers, transforms, vertex data, textures, dynamic
// indices and unrecognized operations stay live on both paths.
inline Guard prepare(std::vector<uint32_t>& w,bool vertex,uint32_t number,uint64_t shader,
                     uint32_t* lineMask=nullptr, bool specialize=true) {
  if(lineMask) *lineMask=allLines;
  auto* layout=specialize?lookup(number,shader):nullptr;
  if((!layout && !lineMask) || w.size()<6 || w[0]!=0x07230203 || !w[3] ||
     w[3]>131072 || w.size()>0x100000) return {};
  const uint32_t spec=vertex?2:3, bound=w[3];
  struct Decl {uint32_t at{};bool set{},binding{};};
  std::vector<Decl> ids(bound);
  uint32_t firstType=0, body=0, boolType=0;
  for(uint32_t p=5;p<w.size();) {
    const uint32_t n=w[p]>>16,op=w[p]&65535;
    if(!n || n>w.size()-p) return {};
    if(op>=19 && op<=39 && !firstType) firstType=p;
    if(op==54 && !body) body=p;
    if(op==71 && n==4) {
      if(w[p+1]>=bound) return {};
      auto& d=ids[w[p+1]];
      if(w[p+2]==1 && w[p+3]==spec) return {};
      if(w[p+2]==34) d.set=w[p+3]==4;
      if(w[p+2]==33) d.binding=w[p+3]==2;
    }
    if(op==20 && n==2) boolType=w[p+1];
    if(op==73 || op==74 || op==75 || op==332) return {};
    if(op>=19 && op<=39) {
      if(n<2 || w[p+1]>=bound) return {};
      ids[w[p+1]].at=p;
    }
    if(op==43 || op==59 || op==61 || op==65 || op==66) {
      if(n<4 || w[p+2]>=bound) return {};
      ids[w[p+2]].at=p;
    }
    p+=n;
  }
  if(!firstType || !body || firstType>=body || boolType>=bound) return {};
  auto decl=[&](uint32_t id,uint32_t op,uint32_t n) {
    uint32_t p=id<bound?ids[id].at:0;
    return p && w[p]==((n<<16)|op)?p:0u;
  };
  uint32_t var=0;
  for(uint32_t i=1;i<bound;++i) if(ids[i].set && ids[i].binding) {
    if(var) return {};
    var=i;
  }
  auto d=decl(var,59,4);
  if(!d || w[d+3]!=2) return {};
  auto ptr=decl(w[d+1],32,4);
  if(!ptr || w[ptr+2]!=2) return {};
  auto block=decl(w[ptr+3],30,3);
  if(!block) return {};
  auto arr=decl(w[block+2],28,4);
  if(!arr) return {};
  auto len=decl(w[arr+3],43,4), vec=decl(w[arr+2],23,4);
  if(!len || w[len+3]!=88 || !vec || w[vec+3]!=4) return {};
  auto scalar=decl(w[vec+2],22,3);
  if(!scalar || w[scalar+2]!=32) return {};
  bool okBlock=false, okStride=false, okOffset=false;
  for(uint32_t p=5;p<body;p+=w[p]>>16) {
    if(w[p]==(3u<<16|71) && w[p+1]==w[block+1] && w[p+2]==2) okBlock=true;
    if(w[p]==(4u<<16|71) && w[p+1]==w[arr+1] && w[p+2]==6) okStride=w[p+3]==16;
    if(w[p]==(5u<<16|72) && w[p+1]==w[block+1] && !w[p+2] && w[p+3]==35)
      okOffset=!w[p+4];
  }
  if(!(okBlock && okStride && okOffset)) return {};
  if(lineMask) {
    uint32_t required=0;
    for(uint32_t p=body;p<w.size();p+=w[p]>>16) {
      uint32_t n=w[p]>>16,op=w[p]&65535;
      if((op==65 || op==66) && (n==6 || n==7) && w[p+3]==var) {
        const auto zero=decl(w[p+4],43,4),row=decl(w[p+5],43,4);
        if(!zero || w[zero+3] || !row || w[row+3]>=88) {required=allLines;break;}
        required|=1u<<(w[row+3]/4);
      } else {
        // An opaque pointer use, alias or dynamic access forces the full
        // block. False positives from literal operands are conservative.
        if(op==67 || op==70) {required=allLines;break;}
        for(uint32_t j=1;j<n;++j) if(w[p+j]==var) {
          if((op==12 && j==4) || (op==59 && j==3) || (op==79 && j>=5) ||
             (op==251 && j>1)) continue;
          required=allLines;break;
        }
      }
      if(required==allLines) break;
    }
    if(required) *lineMask=required;
  }
  if(!layout) return {};
  const Guard guard{predictions+layout->first,layout->count};
  const Word* expected[352]{};
  for(unsigned i=0;i<guard.count;++i) {
    const Word& q=guard.words[i];
    if(q.slot>=352 || expected[q.slot]) return {};
    expected[q.slot]=&q;
  }
  uint32_t next=bound;
  std::vector<uint32_t> defs;
  if(!boolType) {
    boolType=next++;
    defs.insert(defs.end(),{2u<<16|20,boolType});
  }
  auto enabled=next++;
  defs.insert(defs.end(),{3u<<16|49,boolType,enabled}); // OpSpecConstantFalse
  std::vector<uint32_t> code;
  uint32_t left=body;
  for(uint32_t p=body;p<w.size();p+=w[p]>>16) {
    if(w[p]!=(4u<<16|124)) continue; // OpBitcast
    auto asInt=decl(w[p+1],21,4);
    auto load=decl(w[p+3],61,4);
    if(!load || !asInt || w[asInt+2]!=32 || w[load+1]!=w[scalar+1]) continue;
    uint32_t chain=decl(w[load+3],65,7);
    if(!chain) chain=decl(w[load+3],66,7);
    if(!chain || w[chain+3]!=var) continue;
    auto zero=decl(w[chain+4],43,4), row=decl(w[chain+5],43,4), col=decl(w[chain+6],43,4);
    if(!zero || w[zero+3] || !row || !col || w[row+3]>=88 || w[col+3]>=4) continue;
    auto* q=expected[4*w[row+3]+w[col+3]];
    if(!q) continue;
    if(next-bound>512) return {};
    const uint32_t original=next++,predicted=next++;
    defs.insert(defs.end(),{4u<<16|43,w[p+1],predicted,q->bits});
    code.insert(code.end(),w.begin()+left,w.begin()+p);
    code.insert(code.end(),{w[p],w[p+1],original,w[p+3],
      6u<<16|169,w[p+1],w[p+2],enabled,predicted,original});
    left=p+4;
  }
  if(code.empty()) return {};
  std::vector<uint32_t> newCode;
  newCode.reserve(w.size()+defs.size()+(next-bound)*3+4);
  newCode.insert(newCode.end(),w.begin(),w.begin()+firstType);
  newCode.insert(newCode.end(),{4u<<16|71,enabled,1,spec});
  newCode.insert(newCode.end(),w.begin()+firstType,w.begin()+body);
  newCode.insert(newCode.end(),defs.begin(),defs.end());
  newCode.insert(newCode.end(),code.begin(),code.end());
  newCode.insert(newCode.end(),w.begin()+left,w.end());
  newCode[3]=next;
  w.swap(newCode);
  return guard;
}
}
