#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <vector>

// A raster pipeline in the FH2 translator always declares all 22 Xbox
// interpolators, even for depth-only passes. Retain position, point size
// and the exact float4 locations consumed by the paired pixel program.
// Never modify the stored program, reorder instructions, or renumber slots.
namespace fh2link {
using Code=std::vector<uint32_t>;
constexpr uint32_t all=(1u<<22)-1;
// Only the single-entry-point interface emitted by the offline translator
// is recognized. A future layout or a custom shader takes the ordinary path.
struct Interface {
  struct Item {uint32_t type{},location{},builtin{};};
  std::array<Item,128> vars{};
  unsigned begin{},body{},entry{},first{},last{};
  bool parse(const Code& w,bool vertex) {
    if(w.size()<6 || w.size()>0x100000 || w[0]!=0x07230203 || !w[3] || w[3]>131072 ||
       w[4] || w[1]>0x10600 || w[1]<0x10000) return false;
    unsigned stage=vertex?0:4,storage=vertex?3:1;
    uint32_t scalar=0,vec=0,ptr=0;
    for(unsigned p=5;p<w.size();) {
      unsigned op=w[p]&65535,n=w[p]>>16;
      if(!n || n>w.size()-p) return false;
      if(op==15) { // OpEntryPoint with name "main"
        if(entry || n<6 || w[p+1]!=stage || w[p+3]!=0x6e69616d || w[p+4]!=0) return false;
        entry=p;first=p+5;last=p+n;
      } else if(op==17 && n>=2) {
        if(w[p+1]==53) return false; // TransformFeedback
      } else if(op==16 && n>=3 && w[p+2]==11) return false; // Xfb
      else if(op==71) {
        if(n<3 || w[p+1]>=w[3]) return false;
        if(w[p+2]==30 || w[p+2]==11) {
          if(n!=4 || w[p+1]>=vars.size()) return false;
          Item& it=vars[w[p+1]];
          if(it.location || it.builtin) return false;
          if(w[p+2]==11) it.builtin=1;
          else {
            if(w[p+3]>=22) return false;
            it.location=1u<<w[p+3];
          }
        }
      } else if(op==73 || op==74 || op==75 || op==332) return false;
      else if(op==22 && n==3 && w[p+2]==32) scalar=w[p+1];
      else if(op==23 && n==4 && scalar && w[p+2]==scalar && w[p+3]==4) vec=w[p+1];
      else if(op==32 && n==4 && vec && w[p+2]==storage && w[p+3]==vec) ptr=w[p+1];
      else if(op==59 && n>=4 && w[p+3]==storage) {
        unsigned id=w[p+2];
        if(n!=4 || !id || id>=vars.size() || id>=w[3]) return false;
        Item& it=vars[id];
        if(it.type || (!it.builtin && (!it.location || !ptr || w[p+1]!=ptr))) return false;
        if(!it.builtin) {
          if(begin&it.location || !entry ||
             std::count(w.begin()+first,w.begin()+last,id)!=1) return false;
          begin|=it.location;
        }
        it.type=w[p+1];
      } else if(op==54) {body=p;break;}
      p+=n;
    }
    return entry && body && (!vertex || begin==all);
  }
};
inline uint32_t inputs(const Code& w) {
  Interface info{};
  return info.parse(w,false)?info.begin:all;
}
// All IDs are kept stable. Direct stores are the only references allowed
// to discarded variables. Ambiguous pointer uses, attributes, components,
// transform feedback, signatures outside this ABI and indirect writes fall back.
inline Code link(const Code& w,uint32_t wanted) {
  if(wanted>=all) return {};
  Interface info{};
  if(!info.parse(w,true)) return {};
  const auto unused=[&](unsigned id) {
    if(id>=info.vars.size()) return false;
    const auto& v=info.vars[id];
    return v.type && v.location && !(v.location&wanted);
  };
  uint32_t written=0;
  Code dst;
  dst.reserve(w.size());
  unsigned base=0;
  for(unsigned p=5;p<w.size();) {
    unsigned op=w[p]&65535,n=w[p]>>16;
    if(!n || n>w.size()-p) return {};
    bool omit=false;
    if(p==info.entry) {
      dst.insert(dst.end(),w.begin()+base,w.begin()+info.first);
      const unsigned idx=unsigned(dst.size())-5;
      for(unsigned j=info.first;j<info.last;++j) if(!unused(w[j])) dst.push_back(w[j]);
      dst[idx]=(uint32_t(dst.size()-idx)<<16)|15u;
      base=info.last;
    } else if(op==71 && n>=3 && unused(w[p+1])) {
      if(w[p+2]!=30) return {};
      omit=true;
    } else if(op==5 && n>=2 && unused(w[p+1])) omit=true;
    else if(op==59 && n>=4 && unused(w[p+2])) omit=true;
    else if(op==62 && n>=2 && unused(w[p+1])) {
      const auto bit=info.vars[w[p+1]].location;
      if(n!=3 || (written&bit) || unused(w[p+2])) return {};
      written|=bit;
      omit=true;
    } else if(p>=info.body) {
      for(unsigned j=1;j<n;++j) if(unused(w[p+j])) {
        // Literals: extended instruction, variable storage class,
        // vector shuffle selectors and OpSwitch case values.
        if((op==12 && j==4)||(op==59 && j==3)||(op==79 && j>=5)||
           (op==251 && j>=3 && (j&1))) continue;
        return {};
      }
    }
    if(omit) {
      dst.insert(dst.end(),w.begin()+base,w.begin()+p);
      base=p+n;
    }
    p+=n;
  }
  if(written!=(all^wanted)) return {};
  dst.insert(dst.end(),w.begin()+base,w.end());
  return dst;
}
}
