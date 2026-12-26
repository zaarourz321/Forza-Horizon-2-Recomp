#pragma once
#include "fh2_controls.h"
#include <cerrno>
#include <cstdio>
#include <string>

namespace fh2settings {
constexpr size_t maxBytes=16384;
inline constexpr const char* settingsPath="sdmc:/switch/FH2/performance.ini";

enum class Read { missing, ok, bad };
inline Read readFile(const std::string& path,std::string& bytes) {
  bytes.clear();
  std::FILE* input=std::fopen(path.c_str(),"rb");
  if(!input) return errno==ENOENT?Read::missing:Read::bad;
  bytes.resize(maxBytes+1);
  auto n=std::fread(bytes.data(),1,bytes.size(),input);
  bool ok=!std::ferror(input)&&n<=maxBytes;
  if(std::fclose(input)!=0)ok=false;
  bytes.resize(n);
  if(!ok||bytes.find('\0')!=std::string::npos){bytes.clear();return Read::bad;}
  return Read::ok;
}
inline Read load(const std::string& path,std::string& text) {
  Read state=readFile(path,text);
  if(state!=Read::missing)return state;
  // A loss of power between the two renames leaves the original in .bak.
  return readFile(path+".bak",text);
}

// Replace values in place, including duplicate recognized entries. Preserve
// unknown lines and comments so a later build can read its own options.
inline std::string renderIni(const Model& model,Text input) {
  std::array<bool,fields> saved{};
  std::string out;
  out.reserve(input.size()+1500);
  if(input.starts_with("\xef\xbb\xbf")){out+="\xef\xbb\xbf";input.remove_prefix(3);}
  if(input.empty())out+="# FH2 Ounce   L + R + Minus   Performance and display\r\n";
  while(!input.empty()){
    auto n=input.find('\n');
    auto line=input.substr(0,n);
    input=n==Text::npos?Text{}:input.substr(n+1);
    if(line.ends_with('\r'))line.remove_suffix(1);
    auto body=line.substr(0,line.find_first_of(";#"));
    auto eq=body.find('=');
    auto id=eq==Text::npos?fields:find(trim(body.substr(0,eq)));
    if(id<fields){
      auto rhs=body.substr(eq+1);
      auto start=rhs.find_first_not_of(" \t");
      auto end=rhs.find_last_not_of(" \t");
      if(start==Text::npos)start=0;
      out.append(line.substr(0,eq+1+start));
      out.append(model.token(id));
      out.append(line.substr(eq+1+(end==Text::npos ? 0 : end+1)));
      saved[id]=true;
    } else out.append(line);
    out+="\r\n";
  }
  Page last=Page::count;
  for(unsigned i=0;i<fields;++i)if(!saved[i]){
    if(last!=rows[i].page){
      last=rows[i].page;
      out+="\r\n# ";out.append(pages[unsigned(last)]);out+="\r\n";
    }
    out.append(rows[i].key);out+='=';out.append(model.token(i));out+="\r\n";
  }
  return out;
}

enum class Save { ok, read, large, write, verify, replace };
inline Save save(const std::string& path,const Model& model) {
  std::string current,verified;
  const std::string bak=path+".bak", temp=path+".tmp";
  auto state=readFile(path,current);
  if(state==Read::bad)return Save::read;
  if(state==Read::missing&&readFile(bak,current)==Read::bad)return Save::read;
  auto bytes=renderIni(model,current);
  if(bytes.size()>maxBytes)return Save::large;
  if(bytes==current && state==Read::ok)return Save::ok;
  auto* f=std::fopen(temp.c_str(),"wb");
  if(!f)return Save::write;
  bool written=std::fwrite(bytes.data(),1,bytes.size(),f)==bytes.size();
  if(std::fflush(f)!=0)written=false;
  if(std::fclose(f)!=0)written=false;
  if(!written){ std::remove(temp.c_str());return Save::write; }
  Model check;
  if(readFile(temp,verified)!=Read::ok||verified!=bytes)return Save::verify;
  check.parse(verified);
  if(!(check==model))return Save::verify;
  if(state==Read::ok) {
    if(std::remove(bak.c_str())!=0 && errno!=ENOENT)return Save::replace;
    if(std::rename(path.c_str(),bak.c_str())!=0)return Save::replace;
  }
  if(std::rename(temp.c_str(),path.c_str())!=0){
    if(state==Read::ok)std::rename(bak.c_str(),path.c_str());
    return Save::replace;
  }
  return Save::ok;
}

// A nearest sampler is immutable for the lifetime of this Vulkan device.
// Other effects can be exchanged while the game is running.
inline bool live(unsigned id,const Model& boot,const Model& edited) {
  if(id==outputFilter &&
      (boot.token(outputFilter)=="nearest" || edited.token(outputFilter)=="nearest"))
    return false;
  return rows[id].live;
}
inline unsigned pending(const Model& boot,const Model& edited){
  unsigned changes=0;
  for(unsigned i=0;i<fields;++i)
    changes+=boot.selected[i]!=edited.selected[i] && !live(i,boot,edited);
  return changes;
}
}
